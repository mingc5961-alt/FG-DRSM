"""Paired cluster inference for the five result blocks; shared draws across methods."""
from functools import lru_cache
from concurrent.futures import ProcessPoolExecutor
import os
from pathlib import Path
import json
import numpy as np
import pandas as pd
from fixed_replay import HERE,CAL,ORIG_LOGS,PROTOCOLS,COHORT,p
from stage_e1 import update
from stage_wireless import verify
from wireless_matrix import FULL,REP

TAB=HERE/'tables_csv'
FIG=HERE/'figures_ieee'
TARGETS=(1.,1.5,2.,5.)


@lru_cache(maxsize=128)
def weights(n):
    rng=np.random.default_rng(12072026)
    idx=rng.integers(0,n,size=(4000,n))
    return np.vstack([np.ones(n),np.stack([np.bincount(i,minlength=n) for i in idx])])/n


def interval(v):
    finite=np.sort(v[1:][np.isfinite(v[1:])]);missing=4000-len(finite)
    a,b=99,3899
    if not np.isfinite(v[0]):return np.nan,np.nan
    return (finite[a-missing] if 0<=a-missing<len(finite) else -np.inf,
            finite[b] if b<len(finite) else np.inf)


def part(task):
    name,subset,groups,args=task
    func=contrasts if name=='means' else bootstrap_frontiers
    return func(subset,groups,*args,serial=True)

def parallel_groups(name,data,groups,columns,args):
    workers=int(os.environ.get('WCL_WORKERS','1'))
    if workers<=1:return None
    frame=data[list(dict.fromkeys(groups+['cluster','method']+columns))]
    split=frame.groupby(groups,dropna=False)
    if len(split)<2:return None
    with ProcessPoolExecutor(min(workers,len(split))) as pool:
        results=list(pool.map(part,((name,g,groups,args) for _,g in split)))
    return pd.concat(results,ignore_index=True)

def contrasts(data,groups,metrics,baseline,serial=False):
    if not serial:
        combined=parallel_groups('means',data,groups,metrics,(metrics,baseline))
        if combined is not None:return combined
    result=[]
    for keys,d in data.groupby(groups,dropna=False):
        meta=dict(zip(groups,keys if isinstance(keys,tuple) else [keys]))
        clusters=d.groupby(['cluster','method'])[metrics].mean()
        for metric in metrics:
            matrix=clusters[metric].unstack()
            for arm in matrix:
                values=matrix[arm].dropna()
                if len(values)==0:continue
                sims=weights(len(values))@values.to_numpy()
                lo,hi=interval(sims)
                rec=dict(**meta,method=arm,metric=metric,n_clusters=len(values),mean=sims[0],lo95=lo,hi95=hi)
                if baseline in matrix:
                    pair=(matrix[arm]-matrix[baseline]).dropna()
                    if len(pair):
                        sims=weights(len(pair))@pair.to_numpy()
                        rec.update(paired_clusters=len(pair),arm_minus_main=sims[0],delta_lo95=interval(sims)[0],delta_hi95=interval(sims)[1])
                result.append(rec)
    return pd.DataFrame(result)


def bootstrap_frontiers(data,groups,risk,value,baseline,serial=False):
    if not serial:
        combined=parallel_groups('fronts',data,groups,['workpoint',risk,value],(risk,value,baseline))
        if combined is not None:return combined
    from analyze import frontier
    rows=[]
    for keys,d in data.groupby(groups,dropna=False):
        meta=dict(zip(groups,keys if isinstance(keys,tuple) else [keys]))
        clusters=d.groupby(['method','cluster','workpoint'])[[risk,value]].mean()
        align=sorted(set(d.cluster))
        estimates={}
        for method in sorted(set(d.method)):
            panel=clusters.loc[method]
            x=panel[risk].unstack().reindex(align);y=panel[value].unstack().reindex(align)
            complete=(x.notna()&y.notna()).all()
            if not complete.any():continue
            w=weights(len(align));xx=w@x.loc[:,complete].to_numpy();yy=w@y.loc[:,complete].to_numpy()
            out=np.full((len(xx),len(TARGETS)),np.nan)
            for i,(a,b) in enumerate(zip(xx,yy)):
                ids=frontier(a,b);xs,ys=a[ids],b[ids]
                if len(xs):
                    out[i]=np.interp(np.clip(TARGETS,xs[0],xs[-1]),xs,ys)
                    out[i,(np.array(TARGETS)<xs[0]-1e-10)|(np.array(TARGETS)>xs[-1]+1e-10)]=np.nan
            estimates[method]=out
        for method,e in estimates.items():
            for j,target in enumerate(TARGETS):
                v=e[:,j];low,high=interval(v)
                rec=dict(**meta,method=method,target_pct=target,mean=v[0],lo95=low,hi95=high,
                         valid_bootstrap_pct=100*np.isfinite(v[1:]).mean())
                if baseline in estimates:
                    delta=v-estimates[baseline][:,j];low,high=interval(delta)
                    rec.update(arm_minus_main=delta[0],delta_lo95=low,delta_hi95=high)
                rows.append(rec)
    return pd.DataFrame(rows)


def read_e1():
    geo=[];points=[]
    for path in sorted((TAB/'E1').glob('*/*/*/centers.csv')):
        # Keep identifiers identical to the E2 JSON index at the CSV boundary.
        identifiers={'unit':str,'cluster':str}
        geo.append(pd.read_csv(path,dtype=identifiers))
        points.append(pd.read_csv(path.with_name('holds.csv.gz'),dtype={**identifiers,'workpoint':str}))
    return pd.concat(geo,ignore_index=True),pd.concat(points,ignore_index=True)


def deep_rows():
    centers=[];tubes=[]
    for idx in sorted((HERE/'E2').glob('C*/index.json')):
        arm=idx.parent.name
        for r in json.loads(idx.read_bytes()):
            scene,unit,mode=[r[k] for k in ('scene','unit','protocol')]
            path=HERE/'E2'/r['shard']
            method=arm
            if arm in ('C4','C5','C7'):
                method+=('_history' if path.stem!='sim_bank' else '_simtrain')
            ref=HERE/'E1/fixed_prefix'/scene/unit/mode/'C0.npz'
            from e1_tables import strata
            with np.load(ref) as z:masks=strata(scene,unit,z);keys=z['key']
            day=PROTOCOLS[unit]['day'] if scene=='AMOVFLY' else ORIG_LOGS[unit]['date'] if scene=='IDF_DS' else unit
            with np.load(path) as z:
                np.testing.assert_array_equal(keys,z['key'])
                for group,mask in masks.items():
                    meta=dict(scene=scene,unit=str(unit),cluster=str(day),bank=mode,method=method,subgroup=group,n=int(mask.sum()))
                    row=dict(meta)
                    for h in (1,2,3):
                        errs=z[f'position_m_{h}s'][mask];row[f'rmse_{h}s_m']=np.sqrt(np.mean(errs**2));row[f'p90_{h}s_m']=np.quantile(errs,.9)
                    row.update(angle_deg_3s=z['angle_deg_3s'][mask].mean(),hit_pct_3s=z['beam_pass_pct_3s'][mask].mean(),geometry_life_s=z['life_s'][mask].mean())
                    centers.append(row)
                    life=z['life_s'][mask]
                    for k,hold in zip(z['grid'],z['holds']):
                        delta=hold[mask]-life
                        tubes.append(dict(**meta,center=method,workpoint=str(k),risk_pct=100*np.mean(delta>1e-8),effective_s=np.minimum(hold[mask],life).mean(),mean_hold_s=hold[mask].mean(),U_s=np.maximum(0,-delta).mean(),O_s=np.maximum(0,delta).mean()))
    def complete_first_days(rows):
        df=pd.DataFrame(rows)
        # Empty causal donor sets deploy simulation-trained checkpoints on those days.
        from deep_replay import adaptive_units
        candidates=df[df.method.str.endswith('_simtrain') & df.bank.isin(['past_days_only','past_days_other_uav'])]
        no_donors={(a,b,c) for a,b,c in candidates[['scene','unit','bank']].drop_duplicates().itertuples(index=False,name=None) if not adaptive_units(a,b,c)}
        fallback=candidates[[tuple(r) in no_donors for r in candidates[['scene','unit','bank']].itertuples(index=False,name=None)]].copy()
        fallback['method']=fallback.method.str.replace('_simtrain','_history',regex=False)
        return pd.concat([df,fallback],ignore_index=True)
    return complete_first_days(centers),complete_first_days(tubes)


def nominal(row):
    name=str(row.method);k=str(row.workpoint)
    if name.startswith(('T0','T6','T7','T8','T9','C10_T7','C11_T8')):return '-0.05-1-mixed' in k
    if name=='T1_2A':return k==next(q.tag for q in p.GRID if q.arm==p.NAT and q.alpha==.05)
    v=float(k)
    if name.startswith('T1'):return np.isclose(v,p.core.config()['default_width'])
    if name.startswith('T2'):return np.isclose(v,p.wp.WIDTH[p.INFO['external_default_grid_indices']['Cheng Margin']])
    if name.startswith('T3'):return np.isclose(v,NOM_ZHANG)
    return np.isclose(v,.05 if name=='T5b' or name.startswith('C') else 1.)


NOM_ZHANG=json.loads((CAL/'zhang_v2.json').read_bytes())['nominal_width']


def closed_tables():
    d=pd.read_csv(TAB/'E3A_wireless.csv.gz')
    fine=pd.read_csv(TAB/'fine_wireless.csv.gz')
    old=pd.read_csv(p.D/'module1_closed_loop/world_metrics.csv.gz')
    old=old[old.group=='all'].copy()
    old['method']=old.arm.map({p.PS:'L0',p.NAT:'L1',p.STRAT:'L8'})
    old=old[old.method.notna()&(old.calibration=='mixed')].copy()
    zero=[json.loads(x.read_bytes()) for x in (HERE/'wireless').glob('*/*/849/L7_ideal.json')]
    for row in zero:row.update(alpha=.05,scale=1.)
    table=pd.concat([d,fine,old,pd.DataFrame(zero)],ignore_index=True)
    table['cluster']=table.seed
    table['workpoint']=table.alpha.astype(str)+'/'+table.scale.astype(str)
    comparable=table[(table.scale==1)&(table.alpha.isin([.03,.05]))]
    # The reference natural widths use width itself as scale and carry exact nominal alpha.
    comparable=pd.concat([comparable,old[(old.method=='L1')&(old.alpha.isin([.03,.05]))].assign(cluster=lambda v:v.seed)],ignore_index=True).drop_duplicates(['scene','seed','budget','method','alpha'])
    return table,contrasts(comparable,['scene','budget','alpha'],['load_650_mbps','risk_pct','effective_s'],'L0')


def tables():
    global TAB
    geo,open_=read_e1();deep,tube=deep_rows()
    geo=pd.concat([geo,deep],ignore_index=True);open_=pd.concat([open_,tube],ignore_index=True)
    groups=['scene','bank','subgroup']
    metrics=[f'{m}_{h}s_m' for h in (1,2,3) for m in ('rmse','p90')]+['angle_deg_3s','hit_pct_3s','geometry_life_s']
    center=contrasts(geo,groups,metrics,'C0')
    opt=open_[['method','workpoint']].drop_duplicates()
    opt=opt[[nominal(r) for r in opt.itertuples()]]
    open_nom=contrasts(open_.merge(opt,on=['method','workpoint']),groups,['risk_pct','effective_s','mean_hold_s','U_s','O_s'],'T0')
    fronts=bootstrap_frontiers(open_,groups,'risk_pct','effective_s','T0')
    closed,deploy=closed_tables()
    panel=closed[(closed.scene=='M8')&(closed.budget==849)&closed.method.isin(['L0','L1'])].copy()
    panel['config']=panel.method+'/'+panel.workpoint
    nat=panel[(panel.method=='L1')&(panel.alpha==.05)].config.unique()
    if len(nat)!=1:raise ValueError('Natural KF 名义 5% 配置不唯一')
    fixed_m8=contrasts(panel.drop(columns='method').rename(columns={'config':'method'}),['scene','budget'],['risk_pct','load_650_mbps'],nat[0])
    radio=bootstrap_frontiers(closed,['scene','budget'],'risk_pct','load_650_mbps','L0')
    parts=[pd.read_csv(x) for x in (HERE/'wireless_real').glob('*/*/*/*.csv')]
    for x in (HERE/'wireless_real').glob('*/*/L7/*.json'):
        r=json.loads(x.read_bytes());modes=r.pop('protocols')
        day=PROTOCOLS[r['unit']]['day'] if r['scene']=='AMOVFLY' else ORIG_LOGS[r['unit']]['date']
        parts.append(pd.DataFrame([dict(r,protocol=k,day=day) for k in modes]))
    real=pd.concat(parts,ignore_index=True).rename(columns={'day':'cluster'})
    real['subgroup']='all'
    idfc=real[(real.scene=='IDF_DS')&real.unit.isin(COHORT)].assign(subgroup='two_lap_cohort')
    real=pd.concat([real,idfc],ignore_index=True)
    links=contrasts(real,['scene','protocol','cadence_s','subgroup'],['net_mbps','spectral_efficiency','tx_unlock_pct','duty_pct','mean_tx_bler'],'L0')
    def protocols(df,condition,cols,metrics):
        groups=df.loc[condition].rename(columns={'method':'system','bank':'protocol'})
        groups=groups.rename(columns={'protocol':'method'})
        return contrasts(groups,cols+['system'],metrics,'sim_bank')
    cross_geo=protocols(geo,(geo.scene=='AMOVFLY')&(geo.subgroup=='all'),['scene'],['rmse_3s_m','geometry_life_s','hit_pct_3s'])
    nom=open_.merge(opt,on=['method','workpoint'])
    cross_tube=protocols(nom,(nom.scene=='AMOVFLY')&(nom.subgroup=='all'),['scene'],['risk_pct','effective_s'])
    cross_radio=protocols(real,(real.scene=='AMOVFLY')&(real.subgroup=='all'),['scene','cadence_s'],['net_mbps','tx_unlock_pct'])
    budget=pd.read_csv(TAB/'E4_wireless.csv.gz').assign(cluster=lambda v:v.seed,workpoint=lambda v:v.scale.astype(str))
    bnom=contrasts(budget[budget.scale==1],['scene','budget'],['load_650_mbps','risk_pct','tx_unlock_pct'],'L0')
    bfront=bootstrap_frontiers(budget,['scene','budget'],'risk_pct','load_650_mbps','L0')
    delays=pd.read_csv(TAB/'delay_wireless.csv.gz')
    # Delayed points carry method-specific measured times. Join by named percentile.
    stats=json.loads((HERE/'E5/service_latency.json').read_bytes())
    lag=[]
    for method,df in delays.groupby('method'):
        lag.append(df[df.delay_s==0].assign(delay_quantile='zero'))
        for quant in ('P50','P95'):
            lag.append(df[np.isclose(df.delay_s,stats[method][quant]/1e3)].assign(delay_quantile=quant))
    for x in (HERE/'wireless').glob('*/*/849/L7_P*.json'):
        lag.append(pd.DataFrame([dict(json.loads(x.read_bytes()),delay_quantile=x.stem.split('_')[-1])]))
    zero7=pd.DataFrame([json.loads(x.read_bytes()) for x in (HERE/'wireless').glob('*/*/849/L7_ideal.json')])
    lag.append(zero7.assign(delay_quantile='zero'))
    ld=pd.concat(lag,ignore_index=True).assign(cluster=lambda v:v.seed)
    latency=contrasts(ld,['scene','delay_quantile'],['load_650_mbps','risk_pct','tx_unlock_pct'],'L0')
    metrics=['load_650_mbps','risk_pct','tx_unlock_pct']
    loss_vs_zero=contrasts(ld.rename(columns={'method':'system','delay_quantile':'method'}),['scene','system'],metrics,'zero')
    silent=pd.DataFrame([json.loads(f.read_bytes()) for pattern in ('*/*/849/L7_charged_P50.json','*/*/849/L0_*_silent.json') for f in (HERE/'wireless').glob(pattern)])
    charge=pd.concat([ld[(ld.delay_quantile=='zero')&ld.method.isin(['L0','L7'])],silent.assign(delay_quantile='charged_P50',cluster=silent.seed)],ignore_index=True)
    charged=contrasts(charge,['scene','delay_quantile'],metrics,'L0')
    order=closed[closed.method.str.startswith('L4')&(closed.scale==1)]
    orderstats=contrasts(order,['scene','budget','alpha'],[f'{k}_{m}' for k in ('order1','order2','order3plus') for m in ('risk_pct','effective_s','n')],'L4_shared')
    perf=[]
    for f in (HERE/'E5').glob('*.json'):
        d=json.loads(f.read_bytes())
        if 'n' not in d:continue
        for part in ('center','head','end_to_end'):
            perf.append(dict(label=d['label'],method=d['method'],component=part,n=d['n'],rss_mib=d['peak_rss_mib'],**d[part]))
    results=dict(m8_fixed_configurations=fixed_m8,center=center,open_nominal=open_nom,open_equal_risk=fronts,closed_nominal=deploy,
                 closed_equal_risk=radio,real_link=links,budget_nominal=bnom,budget_equal_risk=bfront,delay_sensitivity=latency,
                 protocol_centers=cross_geo,protocol_horizons=cross_tube,protocol_radio=cross_radio,
                 cpu_latency=pd.DataFrame(perf),delay_vs_zero=loss_vs_zero,charged_ledger=charged,closed_zhang_orders=orderstats)
    for key,df in results.items():p.csvwrite(TAB/(key+'.csv'),df)
    return results
