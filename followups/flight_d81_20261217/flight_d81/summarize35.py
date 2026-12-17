"""Extend v6's center and open_nominal tables using its original per-flight, per-day averaging."""
from legacy35 import *
import aggregate_results as ag
import pandas as pd
R=FL/'results'
MET=[f'{m}_{j}s_m' for j in (1,2,3) for m in ('rmse','p90')]+['angle_deg_3s','hit_pct_3s','geometry_life_s']
HOLD=['risk_pct','effective_s','mean_hold_s','U_s','O_s']
GROUPS=['scene','bank','subgroup']
KEY=GROUPS+['method','metric']
NEURAL=['C4-81','C7-81']
def writecsv(name,df):
    write(R/(name+'.csv'),df.to_csv(index=False,na_rep='').encode())
def archive():
    c=[];h=[]
    for g,u in cases():
        for bank in MODES35[g]:
            folder=V6/'tables_csv/E1'/SCENES[g]/u/bank
            cent=pd.read_csv(folder/'centers.csv',dtype={'unit':str,'cluster':str})
            assert set(cent.method)=={'C0','C1','C2','C10','C11','C3_async','C3_in_phase'}
            c.append(cent)
            # T0 and single-source, plus the corresponding variants of the centers.
            holds=pd.read_csv(folder/'holds.csv.gz',dtype={'unit':str,'cluster':str,'workpoint':str})
            subset=holds[holds.method.isin(['T0','T6','T7','T8','T9','C10_T7','C11_T8']) & holds.workpoint.str.contains('-0.05-1-mixed')]
            assert (subset.groupby(['method','subgroup']).size()==1).all()
            assert set(subset.method)=={'T0','T6','T7','T8','T9','C10_T7','C11_T8'}
            h.append(subset)
    return pd.concat(c,ignore_index=True),pd.concat(h,ignore_index=True)
def new_rows():
    proofs=pd.read_csv(R/'v6_old_check.csv',keep_default_na=False)
    deep=pd.read_csv(R/'v6_deep_check.csv')
    assert len(deep)==398 and (deep.guard_hits==0).all() and (deep.lock==VER).all()
    assert len(proofs[(proofs.subgroup=='all') & (proofs.arm=='C0')])==778
    assert proofs.max_abs_error.max()<1e-9
    assert proofs.loc[proofs.arm=='C0','T0_max_abs_error'].astype(float).max()<1e-9
    deep=deep.set_index(['panel','unit','arm'])
    proofs=proofs[proofs.arm=='C0'].set_index(['panel','unit','bank','subgroup'])
    c=[];h=[]
    for g,u in cases():
        scene=SCENES[g]
        day=fix.PROTOCOLS[u]['day'] if g=='AMOV' else fix.ORIG_LOGS[u]['date']
        for arm in NEURAL:
            a=deep.loc[g,u,arm]
            path=ROOM/arm/g/(u+'.npz')
            assert sha(path)==a.sha256
            with np.load(path,allow_pickle=False) as z:
                assert v.digest(z['key'].tolist())==a['keys']
                masks=e1_tables.strata(scene,u,dict(lap=z['lap'],order=z['order'],flight_group=[fix.AMOV_GROUPS()[u]] if g=='AMOV' else []))
                for label,mask in masks.items():
                    rec=dict(scene=scene,unit=u,cluster=str(day),method=arm,subgroup=label,n=int(mask.sum()))
                    geo={}
                    for j in [1,2,3]:
                        errors=z[f'position_m_{j}s'][mask]
                        geo[f'rmse_{j}s_m']=np.sqrt(np.mean(errors**2));geo[f'p90_{j}s_m']=np.quantile(errors,.9)
                    life=z['life_s'][mask]
                    geo.update(angle_deg_3s=z['angle_deg_3s'][mask].mean(),hit_pct_3s=z['beam_pass_pct_3s'][mask].mean(),geometry_life_s=life.mean())
                    idx=z['grid'].tolist().index('0.05')
                    hold=hold35(life,z['holds'][idx][mask])
                    for bank in MODES35[g]:
                        old=proofs.loc[g,u,bank,label]
                        assert old['keys']==a['keys'] and old.truth==a.truth and old.n==rec['n']
                        c.append(dict(rec,bank=bank,**geo));h.append(dict(rec,bank=bank,center=arm,workpoint='0.05',**hold))
    return pd.DataFrame(c),pd.DataFrame(h)
def extend(name,table,metrics,anchor,check_only):
    path=V6/'tables_csv'/(name+'.csv')
    repro=ag.contrasts(table,GROUPS,metrics,anchor,serial=True)
    archived=pd.read_csv(path)
    archive=archived[archived.scene.isin(SCENES.values())]
    assert not archive.method.isin(NEURAL).any()
    idx=archive.set_index(KEY)
    assert idx.index.is_unique
    added=repro[repro.method.isin(NEURAL)]
    recalc=repro[~repro.method.isin(NEURAL)].set_index(KEY)
    baseline=idx.loc[recalc.index]
    assert len(baseline)==len(recalc)
    diff=(baseline-recalc).abs()
    assert (baseline.isna()==recalc.isna()).all().all()
    print(name,len(baseline),'old rows, delta max',diff.max().max(),len(added),'new rows',flush=True)
    assert diff.max().max()<1.e-10
    writecsv('v6_'+name+'_regression',diff.reset_index())
    if check_only:return
    assert len(added)==(4*4+3*3)*len(metrics)*len(NEURAL)
    writecsv('v6_'+name+'_append',added)
    # Preserve original decimal strings. Include only the real flight panels.
    old=[x for x in v.rows(path) if x['scene'] in SCENES.values()]
    v.table(R/('v6_'+name+'_merged.csv'),old+v.rows(R/('v6_'+name+'_append.csv')))
    assert v.rows(R/('v6_'+name+'_merged.csv'))[:len(old)]==old
    return pd.concat([archive,added],ignore_index=True)
def main(check_only):
    c,h=archive()
    if not check_only:
        newc,newh=new_rows()
        writecsv('v6_neural_flight',newc.merge(newh,how='inner',on=['scene','bank','unit','cluster','method','subgroup','n'],validate='one_to_one'))
        c=pd.concat([c,newc],ignore_index=True);h=pd.concat([h,newh],ignore_index=True)
    geo=extend('center',c,MET,'C0',check_only)
    tubes=extend('open_nominal',h,HOLD,'T0',check_only)
    if not check_only:
        for k,z in [('center',geo),('open_nominal',tubes)]:
            z=z[z.subgroup=='all']
            d=z.pivot(index=['scene','bank','method','n_clusters'],columns='metric',values='mean').reset_index()
            writecsv('v6_'+k+'_wide',d)
        print('v6 validated',flush=True)
if __name__=='__main__':main('old' in sys.argv)
