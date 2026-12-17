"""Paired mother-seed inference. No calls to a prediction model or parameter selection."""
from study_config import *
import paired as bt
import pandas as pd
from dataclasses import dataclass
TEST_N=192
DIAG='F-Phys432'
OP=ALL+[DIAG]
NEURAL=['C4','C7']
CLOCKS_TEST=['HIST','ZERO','COMMON8','LOCAL95']
RISK=[1.,1.5,2.]
UNIT={'rmse':'m','angle':'deg','radial':'m','hit_pct':'pp','R_pct':'pp',
      'mbps':'Mbps','min_user':'Mbps','capacity_mbps':'Mbps','bad_pct':'pp','serving_pct':'pp',
      'zero_pct':'pp','capped_pct':'pp','tail_bits':'bit','overlap_pct':'pp','over_next_pct':'pp'}
LOWER=set('rmse angle radial R_pct bad_pct zero_pct U O tail_bits mean_gap p95_gap overlap_pct over_next_pct'.split())
REL=set('rmse angle radial mbps min_user capacity_mbps'.split())
def comparisons(arms):
    pairs=[('F',a) for a in ALL if a!='F']
    for a in NEURAL:
        pairs.extend((a+'-'+x,a+'-'+y) for x,y in [('81','G'),('81','A'),('R','A'),('G','R'),('8','G'),('32','G'),('81','8'),('81','32')])
        pairs.append((DIAG,a+'-81'))
    pairs += [('F',DIAG),('K',DIAG),('C4-81','C7-81')]
    return [(x,y) for x,y in pairs if x in arms and y in arms]
def frame(file):
    return pd.read_csv(N/(file+'.csv'),keep_default_na=False,na_values=[''],float_precision='round_trip')
def emit(name,data):
    if not data:return
    df=pd.DataFrame(data)
    assert all(not np.isinf(df[c]).any() for c in df.select_dtypes(include=np.number))
    write(N/(name+'.csv'),df.to_csv(index=False,na_rep='').encode())
def parts(df,cols):
    for key,d in df.groupby(cols,sort=False,dropna=False):
        yield dict(zip(cols,key if isinstance(key,tuple) else [key],strict=True)),d
def ordered(d):
    d=d.sort_values('seed')
    assert np.array_equal(d.seed, np.arange(9624000,9624000+TEST_N))
    return d
@dataclass
class Estimate:
    point:float
    samples:np.ndarray
    seeds:np.ndarray
    def interval(self):return bt.ci(self.point,self.samples)
def est(x,den=None,root=False,mul=1.):
    x=np.asarray(x,dtype=float);den=np.ones_like(x) if den is None else np.asarray(den,dtype=float)
    assert x.shape==den.shape==(TEST_N,) and np.all(den>=0) and np.isfinite(x).all()
    def f(z):return mul*(np.sqrt(z) if root else z)
    w=bt.weights(TEST_N)
    return Estimate(float(f(bt.safe(x.sum(),den.sum()))),f(bt.safe(w@x,w@den)),f(bt.safe(x,den)))
def center(d,strata):
    return dict(rmse=est(d.sse,d.n,True),angle=est(d.angle_sum if strata else d.angle*d.n,d.n),
        hit_pct=est(d.hit_n,d.n,mul=100.),radial=est(d.radial_sum if strata else d.radial*d.n,d.n))
def hold(d,edf):
    m={'T':est(d.effective,d.n),'R_pct':est(d.events,d.n,mul=100.)}
    for col in ['mean_L','mean_d','U','O']:m[col]=est(d[col]*d.n,d.n)
    for col in ['capped','zero']:m[col+'_pct']=est(d[col]*d.n,d.n,mul=100.)
    if edf:
        for col in ['mbps','min_user','capacity_mbps','p95_gap','mean_gap','tail_bits','active_s','no_plan_s','empty_s']:
            m[col]=est(d[col])
        m.update(bad_pct=est(d.bad_s,d.active_s,mul=100.),serving_pct=est(d.permitted_s,d.available_s,mul=100.),
                 overlap_pct=est(d.overlap,mul=100.),over_next_pct=est(d.over_next_start,mul=100.))
    return m
def difference(t,k,l,r,x,y,qual=None):
    sign=-1 if k in LOWER else 1
    left=x.point;right=y.point;delta=left-right
    samples=x.samples-y.samples
    lo,hi=bt.ci(delta,samples)
    wins=(x.seeds-y.seeds)*sign;wins=wins[np.isfinite(wins)]
    result=dict(**t,left=l,right=r,metric=k,unit=UNIT.get(k,'s'),n_pairs=TEST_N,left_value=left,right_value=right,
                left_minus_right=delta,lo95=lo,hi95=hi,prefer='lower' if sign==-1 else 'higher',
                n_valid=len(wins),win_pct=100*np.mean(wins>0) if len(wins) else np.nan,
                ties=int(np.sum(wins==0)),uncertain=int(not np.isfinite(lo)))
    if k in REL:
        rel=float(bt.safe(delta*100*sign,right));rep=bt.safe(samples*100*sign,y.samples)
        a,b=bt.ci(rel,rep)
        result.update(relative_gain_pct=rel,rel_lo95=a,rel_hi95=b)
    if qual is not None and k=='mbps':
        ok=bool(qual[l] and qual[r])
        result.update(both_risk_ok=int(ok),supported_left_advantage=int(ok and lo>0),
                      supported_right_advantage=int(ok and hi<0))
    return result
def summarize(df,fields,kind,contrasts,fail,positive=None):
    out=[];is_center=kind in ('center','strata');edf=kind=='edf'
    for t,p in parts(df,fields):
        arms=(CORE if edf and t['clock']!='HIST' else ALL) if kind!='hold' else OP
        assert set(p.arm)==set(arms)
        models={};qual={}
        for a in arms:
            d=ordered(p[p.arm==a]);row=dict(t,arm=a,seeds=TEST_N,n=int(d.n.sum()))
            m=center(d,kind=='strata') if is_center else hold(d,edf)
            for k,s in m.items():
                row[k]=s.point
                row[k+'_lo95'],row[k+'_hi95']=s.interval()
            if not is_center:
                for f in ['scale','tune_ok','check_ok','risk_ok','delay_ms']:
                    assert d[f].nunique(dropna=False)==1
                    row[f]=d[f].iloc[0]
                row['events']=int(d.events.sum())
                row['p95_positive_O']=positive[t['panel'],a,t['clock']]
                assert abs(row['T']+row['U']-row['mean_L'])<1e-10 and abs(row['T']+row['O']-row['mean_d'])<1e-10
                z=m['R_pct'];up=bt.upper(z.point,z.samples)
                qual[a]=row['risk_ok']==1 and np.isfinite(up) and up<=1.5
                row.update(upper95_pct=up,qualified_here=int(qual[a]) if a!=DIAG else np.nan)
                if a!=DIAG and not qual[a]:fail.append(dict(**t,arm=a,reason='development or TEST risk not qualified',upper95_pct=up,development_ok=row['risk_ok']))
            out.append(row);models[a]=m
        for l,r in comparisons(arms):
            for k,x in models[l].items():
                if not is_center and k not in ['T','mean_L','mean_d','R_pct','U','O','mbps','min_user','capacity_mbps','bad_pct','serving_pct','p95_gap','tail_bits']:continue
                contrasts.append(difference(dict(section=kind,**t),k,l,r,x,models[r][k],qual if edf else None))
    return out
def hull(r,t):
    """Sort by increasing risk then decreasing T. Discard tied risk and dominated duration."""
    assert r.shape==t.shape and r.ndim==2 and np.isfinite(r).all() and np.isfinite(t).all()
    seq=np.lexsort((-t,r),axis=1)
    x,y=(np.take_along_axis(q,seq,axis=1) for q in (r,t))
    keep=np.ones_like(x,dtype=bool)
    keep[:,1:]=(x[:,1:]>x[:,:-1]) & (y[:,1:]>np.maximum.accumulate(y,axis=1)[:,:-1])
    return x,y,keep,seq
def interpolation(curve,target):
    x,y,keep,_=curve
    i=np.arange(len(x))
    j=np.where(keep & (x<=target),np.arange(x.shape[1]),-1).max(1)
    k=np.where(keep & (x>=target),np.arange(x.shape[1]),x.shape[1]).min(1)
    valid=(j>=0)&(k<x.shape[1])
    k=k.clip(0,x.shape[1]-1)
    lo=x[i,j];hi=x[i,k]
    frac=np.divide(target-lo,hi-lo,out=np.zeros_like(lo),where=hi>lo)
    return np.where(valid,y[i,j]+frac*(y[i,k]-y[i,j]),np.nan)
def curve_est(panel,records,frontier):
    g=records[records.panel==panel]
    assert len(g)==len(OP)*TEST_N*len(GRID)
    w=bt.weights(TEST_N);vals={}
    for a in OP:
        z=g[g.arm==a].sort_values(['seed','scale'])
        assert np.array_equal(z.seed,np.repeat(np.arange(9624000,9624000+TEST_N),9)) and np.array_equal(z.scale,np.tile(GRID,TEST_N)) and (z.n==803).all()
        scale_data=[]
        for col in ['events','effective']:
            raw=z[col].to_numpy().reshape(TEST_N,9)
            scale_data.append(np.vstack([raw.sum(0),w@raw])/(TEST_N*803))
        risks,times=scale_data
        curve=hull(risks,times)
        chosen=curve[3][0,curve[2][0]]
        for i,scale in enumerate(GRID):
            l,h=bt.ci(times[0,i],times[1:,i]);rl,rh=bt.ci(risks[0,i],risks[1:,i])
            frontier.append(dict(panel=panel,arm=a,scale=scale,R_pct=100*risks[0,i],T=times[0,i],non_dominated=int(i in chosen),
                                 T_lo95=l,T_hi95=h,R_lo95_pct=100*rl,R_hi95_pct=100*rh,n=TEST_N*803))
        vals[a]={r:interpolation(curve,r/100) for r in RISK}
    return vals
def matched_support(records,fail):
    out=[];front=[]
    for panel in PANELS:
        vals=curve_est(panel,records,front)
        for r in RISK:
            for a,b in [(a,'') for a in OP]+comparisons(OP):
                x=vals[a][r];y=vals[b][r] if b else np.zeros_like(x)
                diff=x-y;valid=diff[1:][np.isfinite(diff[1:])];pct=len(valid)/100.
                ok=np.isfinite(diff[0]) and pct>=95
                lo,hi=bt.ci(diff[0],valid) if ok else (np.nan,np.nan)
                status='CI' if np.isfinite(lo) else ('outside support' if not np.isfinite(diff[0]) else 'exploratory' if not ok else 'degenerate')
                obj=dict(panel=panel,target_pct=r,left=a,right=b or 'single',left_T=x[0],right_T=y[0] if b else np.nan,
                         estimate_s=diff[0],lo95=lo,hi95=hi,valid_pct=pct,status=status)
                out.append(obj)
                if status!='CI':fail.append(dict(section='curve',**obj,reason=status))
    emit('hold_frontier',front);emit('equal_risk',out)
def paired_clocks(data,contrasts):
    for g in PANELS:
        for a in CORE:
            d=data[(data.arm==a)&(data.panel==g)]
            z={c:hold(ordered(d[d.clock==c]),True) for c in CLOCKS_TEST}
            for c,ref in [('LOCAL95','ZERO'),('COMMON8','HIST'),('LOCAL95','COMMON8')]:
                for k in ['mbps','min_user','R_pct','serving_pct','bad_pct','T']:
                    contrasts.append(difference(dict(section='clock',panel=g,arm=a),k,c,ref,z[c][k],z[ref][k]))
def analyze():
    fail=[dict(section='restore',reason='AVX512 native prefix and center mismatch, original AVX2 passed',source='cpu_discrepancy.json'),
          dict(section='restore',reason='Optional C7 event archive HTTP 404, direct archived event_sha matched',source='anchor_audit.csv'),
          dict(section='preflight',reason='Setup and cache diagnostics, interrupted first launch. Rerun before formal training',source='EXPERIMENT_TRACKER.md')]
    for p in sorted(list((N/'logs').glob('failure*'))+list((N/'staging/quarantine').glob('**/failure.json'))):
        fail.append(dict(section='execution',reason=p.name,source=str(p.relative_to(N))))
    for row in rows(N/'check_groups.csv'):
        if row['passed']=='0':fail.append(dict(section='CHECK',reason='UCB or degenerate',**row))
    for a,x in read(N/'choice_lock.json')['choices'].items():
        if not x['tune_ok']:fail.append(dict(section='TUNE',arm=a,reason='no feasible scale'))
    pos=frame('results/positive_o').set_index(['panel','arm','clock']).p95_positive_O.to_dict()
    contrasts=[]
    for kind,src,target,group in [('center','center','center_summary',['panel','horizon']),
             ('hold','hold','hold_summary',['panel','clock']),('edf','edf','edf_summary',['panel','clock']),
             ('strata','strata','turn_strata',['panel','stratum','horizon'])]:
        print(v.now(),kind,flush=True)
        data=frame(src+'_by_seed')
        emit(target,summarize(data,group,kind,contrasts,fail,pos))
        if kind=='edf':paired_clocks(data,contrasts)
    matched_support(frame('frontier_by_seed'),fail)
    emit('contrasts',contrasts)
    for z in contrasts:
        if z['uncertain']:fail.append(dict(**z,reason='nonfinite or bootstrap range below threshold'))
    emit('failures',fail)
if __name__=='__main__':
    from test_matrix import locked
    assert read(L/'test_complete.json')['version']==locked()[1]
    analyze()
