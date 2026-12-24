"""Pair fixed-observation worlds; preserve failures at both gates in every table."""
from metrics5 import os,Path,sha,read,save,pd,np,weights,interval,write,cfg
from functools import lru_cache
import sys
plan=read('config/plan.json')
B=cfg['budgets']
P=plan['panels']
targets=plan['targets_pct']
A=plan['arms']
def load_group(group,stage):
    parent=None
    for st in ['TUNE','CHECK','TEST']:
        file=f'config/{group}-{st}.json'
        z=read(file)
        assert z['protocol']==sha('config/plan.json') and z['design']==sha('config/design.json')
        assert z['grid_sha']==sha(f'results/{group}_grid.csv')
        if parent:
            assert z['parent']==sha(parent)
            assert z['data_sha']==sha(f'results/{group}_{st}.csv')
            assert z['seeds_sha']==sha(f'results/{group}_{st}_seeds.csv.gz')
            old=read(parent)['rows']
            assert [(q['arm'],q['budget'],q['alpha'],q['target']) for q in old]==[(q['arm'],q['budget'],q['alpha'],q['target']) for q in z['rows']]
        parent=file
        if st==stage:break
    return pd.read_csv(f'results/{group}_{stage}.csv'),pd.read_csv(f'results/{group}_{stage}_seeds.csv.gz',float_precision='round_trip')
def validate(groups,stage):
    obs=[load_group(g,stage) for g in groups]
    s=pd.concat([pair[0] for pair in obs],ignore_index=True)
    d=pd.concat([pair[1] for pair in obs],ignore_index=True)
    names=A if 'K' in groups else A[:-1]
    start,n=cfg['seeds'][stage]
    assert len(s)==len(P)*len(B)*len(targets)*len(names)
    assert set(s.arm)==set(names) and set(s.budget)==set(B) and set(s.panel)==set(P) and set(s.target)==set(targets)
    assert not s.duplicated(['arm','budget','panel','target']).any()
    assert set(d['mode'])=={'OPEN'} and set(d.split)=={stage}
    assert d.delay_ms.eq(0).all() and not d.duplicated(['arm','budget','panel','alpha','seed']).any()
    assert (d.groupby(['budget','panel','seed']).L.agg(lambda v:v.max()-v.min())<1e-7).all()
    assert (d['T']+d.U-d.L).abs().max()<1e-7 and (d['T']+d.O-d.D).abs().max()<1e-7
    assert ((d.events>=0)&(d.events<=d.N)&(d['T']>=0)&(d['T']<=d.L+1e-7)).all()
    bykey={}
    for key,y in d.groupby(['arm','budget','panel','alpha']):
        assert y.seed.tolist()==list(range(start,start+n)) and set(y.N)=={cfg['slots'][str(key[1])]['n']}
        bykey[key]=y
    assert set(bykey)==set(s[s.T_s.notna()][['arm','budget','panel','alpha']].itertuples(index=False,name=None))
    for key,y in s.groupby(['arm','budget','target']):
        assert len(y)==2 and y.status.nunique()==1
        ok=True
        for r in y.itertuples():
            if pd.isna(r.T_s):
                assert r.status in ['CHECK_failed','infeasible'] and not r.qualified and not r.cell_pass
                ok=False
                continue
            z=bykey[r.arm,r.budget,r.panel,r.alpha]
            assert abs(r.T_s-z['T'].sum()/z.N.sum())<1e-10
            assert abs(r.R_pct-100*z.events.sum()/z.N.sum())<1e-10
            assert abs(r.util_pct-100*z['T'].sum()/z.L.sum())<1e-10
            passed=bool(not r.R_pct_uncertain and r.R_pct<=r.target and r.R_pct_upper<=r.target)
            assert r.cell_pass==passed
            ok=ok and passed
        assert y.qualified.eq(ok).all() and (y.status.iloc[0]==('checked' if stage=='CHECK' else 'qualified'))==ok
    return s.sort_values(['target','panel','arm','budget'],ascending=[False,True,True,True]),d
def contrasts(s,d,names):
    start,n=cfg['seeds']['TEST']
    w=weights(n)
    @lru_cache(None)
    def values(a,b,g,k):
        y=d[(d.arm==a)&(d.budget==b)&(d.panel==g)&(d.alpha==k)].sort_values('seed')
        assert y.seed.tolist()==list(range(start,start+n))
        totals=w@y[['T','events','N','L']].to_numpy(float)
        return [1000*totals[:,0]/totals[:,2],100*totals[:,1]/totals[:,2],100*totals[:,0]/totals[:,3]]
    rows=[]
    for (b,g,t),q in s.groupby(['budget','panel','target']):
        tab=q.set_index('arm')
        f=tab.loc['F']
        for a in names[1:]:
            y=tab.loc[a]
            eq=bool(f.qualified and y.qualified)
            result=dict(panel=g,budget=b,target=t,other=a,comparable=eq,F_status=f.status,other_status=y.status,
                        F_alpha=f.alpha,other_alpha=y.alpha,F_T_s=f.T_s,other_T_s=y.T_s,F_R_pct=f.R_pct,
                        other_R_pct=y.R_pct,F_upper=f.R_pct_upper,other_upper=y.R_pct_upper)
            if eq:
                xx=values('F',b,g,f.alpha)
                yy=values(a,b,g,y.alpha)
                for name,left,right in zip(['delta_ms','delta_R_pp','delta_util_pp'],xx,yy):
                    u=interval(left-right)
                    result[name]=u['value']
                    for col in ('lo','hi','uncertain'):result[name+'_'+col]=u[col]
                result['relative_pct']=100*(f.T_s/y.T_s-1) if y.T_s else np.nan
                assert abs(result['delta_ms']-1000*(f.T_s-y.T_s))<1e-6
            rows.append(result)
    assert len(rows)==len(B)*len(P)*s.target.nunique()*(len(names)-1)
    return pd.DataFrame(rows)
if __name__=='__main__':
    kind=sys.argv[1]
    assert kind in ['partial','final']
    groups=['first'] if kind=='partial' else ['first','K']
    names=A[:-1] if kind=='partial' else A
    for stage in ('CHECK','TEST'):
        s,d=validate(groups,stage)
        save(kind+'_'+stage,s)
    pairs=contrasts(s,d,names)
    save(kind+'_pairs',pairs)
    print(kind,'verified',len(s),'panel estimates,',len(pairs),'planned comparisons,',pairs.comparable.sum(),'eligible')
