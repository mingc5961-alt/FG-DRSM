"""Deterministic TUNE -> CHECK -> TEST. The two groups share no fitted parameters."""
import sys,os,hashlib,datetime
from collections import Counter
from metrics5 import save,weights,interval,calc,pd
from open_receipts import (plan, cfg, E4, E5, seeds, original, extra, compare, grid, panels,
                           arms, np, read, receipt, write, sha, Path, fill, v)
budgets=cfg['budgets']
targets=plan['targets_pct']
protocol=sha('config/plan.json')
def collect(stage,req):
    rows=[]
    for b,items in req.items():
        for g in panels:
            for s in seeds(stage):
                life=None
                for a,ks in items.items():
                    if not ks:continue
                    base=original(stage,b,g,s,a)
                    if stage=='TUNE':assert set(base)==set(grid)
                    new={}
                    if not set(ks)<=set(base):
                        new={r['alpha']:r for r in receipt(extra(stage,b,g,s,a))}
                        assert set(new)==set(grid)
                        for k,x in base.items():compare(x,new[k])
                    for k in sorted(ks):
                        row=base[k] if k in base else new[k]
                        assert (row['arm'],row['panel'],row['split'],row['seed'],row['alpha'],row['budget'],row['mode'])==(a,g,stage,s,k,b,'OPEN')
                        if life is None:life=row['L']
                        assert abs(row['L']-life)<1e-7 and row['N']==cfg['slots'][str(b)]['n'],(b,g,s,a,life,row['L'])
                        rows.append(dict({t:row[t] for t in ('arm','panel','budget','alpha','seed','split','mode','N','T','events','L','U','D','O','zero','delay_ms')},
                                         source=('E5' if b in (433,849) else 'E4') if k in base else 'replay'))
    frame=pd.DataFrame(rows)
    assert not frame.duplicated(['arm','budget','panel','seed','alpha']).any()
    return frame
def choose(y,t):
    candidates=[]
    for k,z in y.groupby('alpha'):
        assert len(z)==2 and set(z.panel)==set(panels)
        risk=z.R_pct.max()
        if risk<=plan['tune_fraction']*t:
            candidates.append((-z.T_s.mean(),risk,float(k)))
    return min(candidates)[2] if candidates else None
def tune(group,names):
    x=collect('TUNE',{b:{a:grid for a in names} for b in budgets})
    z=x.groupby(['arm','budget','panel','alpha'],as_index=False).agg(N=('N','sum'),events=('events','sum'),T=('T','sum'),n=('seed','size'))
    assert len(z)==len(names)*len(budgets)*len(panels)*len(grid) and z.n.eq(len(seeds('TUNE'))).all()
    z['R_pct']=100*z.events/z.N
    z['T_s']=z['T']/z.N
    save(group+'_grid',z)
    picks=[]
    for (a,b),y in z.groupby(['arm','budget']):
        for t in targets:
            k=choose(y,t)
            picks.append(dict(arm=a,budget=int(b),target=t,alpha=k,status='chosen' if k else 'infeasible'))
    return dict(rows=picks,grid_sha=sha('results/'+group+'_grid.csv'),protocol=protocol,design=sha('config/design.json'))
def estimates(y):
    assert y.seed.is_monotonic_increasing
    scaled=calc(y)
    w=weights(len(y))
    scaled['util_pct']=100*(w@y['T'].to_numpy(float))/(w@y.L.to_numpy(float))
    out={}
    for k,vv in scaled.items():
        tag='R_pct' if k=='R' else k
        out[tag]=vv[0]
        if k in ['R','T_s','util_pct']:
            u=interval(vv)
            out.update({tag+'_'+c:u[c] for c in ('lo','hi','upper','uncertain')})
    return out
def passrisk(q,target):
    return bool(not q['R_pct_uncertain'] and q['R_pct']<=target and q['R_pct_upper']<=target)
def evaluate(group,stage,prev,workers):
    parent='config/'+group+'-'+prev+'.json'
    lock=read(parent)
    assert lock['protocol']==protocol and lock['design']==sha('config/design.json')
    assert lock['grid_sha']==sha('results/'+group+'_grid.csv')
    if stage=='TEST':assert lock['data_sha']==sha('results/'+group+'_CHECK.csv')
    keep='chosen' if stage=='CHECK' else 'checked'
    req={b:{} for b in budgets}
    for r in lock['rows']:
        if r['status']==keep:req[r['budget']].setdefault(r['arm'],set()).add(r['alpha'])
    fill(stage,req,workers)
    x=collect(stage,req)
    print(stage,'rows by source',x.source.value_counts().to_dict())
    cells={}
    for key,q in x.groupby(['arm','budget','alpha','panel']):
        assert list(q.seed)==list(seeds(stage))
        cells[key]=dict(estimates(q),source=q.source.iloc[0] if q.source.nunique()==1 else 'mixed',
                        units=len(q),windows=q.N.sum(),overruns=q.events.sum())
    rows=[];summary=[]
    for r in lock['rows']:
        t=r['target']
        a,b,k=r['arm'],r['budget'],r['alpha']
        if r['status']!=keep:
            rows.append(r)
            summary.extend(dict(r,panel=g,cell_pass=False,qualified=False) for g in panels)
            continue
        by_panel=[cells[a,b,k,g] for g in panels]
        ok=all(passrisk(c,t) for c in by_panel)
        z=dict(r,status=('checked' if stage=='CHECK' else 'qualified') if ok else stage+'_failed')
        rows.append(z)
        for g,c in zip(panels,by_panel):
            summary.append(dict(z,panel=g,cell_pass=passrisk(c,t),qualified=ok,boundary_hit=k in (grid[0],grid[-1]),**c))
    name=group+'_'+stage
    save(name,summary)
    x.to_csv('results/'+name+'_seeds.csv.gz',index=False,compression={'method':'gzip','mtime':0})
    return dict(rows=rows,protocol=protocol,design=lock['design'],grid_sha=lock['grid_sha'],
                parent=sha(parent),data_sha=sha('results/'+name+'.csv'),seeds_sha=sha('results/'+name+'_seeds.csv.gz'))
def main(group,stage):
    names=arms[:-1] if group=='first' else ['K']
    assert group in ('first','K') and stage in ('TUNE','CHECK','TEST')
    print(datetime.datetime.now().isoformat(),group,stage,flush=True)
    name=f'config/{group}-{stage}.json'
    if stage=='TUNE':
        result=tune(group,names)
    else:
        result=evaluate(group,stage, 'TUNE' if stage=='CHECK' else 'CHECK',int(os.getenv('DEADLINE_WORKERS','4')))
    assert len(result['rows'])==len(names)*len(budgets)*len(targets)
    write(name,result,True)
    print(name,Counter(r['status'] for r in result['rows']))
if __name__=='__main__':
    main(*sys.argv[1:])
