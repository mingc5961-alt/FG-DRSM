from panel import *
rows=[]
for scene in m.SCENES:
    for seed in m.TEST:
        for fold,allowed in [(D/'blind_runs',None),(F/'worlds',['old-ps-0.05-1-mixed','old-ps-0.05-1-strict_dense'])]:
            p=fold/f'{scene}-{seed}-433.csv'
            d=pd.read_csv(p);tr=pd.read_csv(p.with_suffix('.csv.gz'))
            if allowed:d=d[d.policy.isin(allowed)]
            for r in d.itertuples():
                rec=tr[tr.policy==r.policy];assert len(rec)==433 and abs(r.sensing_s-1.3423)<1e-7
                paid=rec.dropna(subset=['life_s']);assert len(paid)==410
                row={k:getattr(r,k) for k in ('scene','seed','policy','sensing_s','load_150_mbps','load_650_mbps','load_1400_mbps','risk_pct','zero','service_pct')}
                row['tx_loss_pct']=r.loss_pct
                for g in range(4):
                    z=paid[paid.source==g];row[f'n_{g}']=len(z);row[f'over_{g}']=(z.hold>z.life_s+1e-8).sum()
                rows.append(row)
d=pd.DataFrame(rows);avg=d.groupby(['scene','policy']).mean(numeric_only=True).reset_index()
for g in range(4):
    for metric in ('n','over'):avg[f'{metric}_{g}']*=5
avg['seed']='ALL'
df=pd.concat([d,avg],ignore_index=True)
for g in range(4):df[f'risk_pct_src{g}']=100*df[f'over_{g}']/df[f'n_{g}'].replace(0,np.nan)
df.to_csv(D/'sparse433_vs_blind.csv',index=False)
diff=[]
for scene,vals in d.groupby('scene'):
    aa=vals[vals.policy=='old-ps-0.05-1-mixed'].sort_values('seed')
    for name,bb in vals.groupby('policy'):
        bb=bb.sort_values('seed');np.testing.assert_array_equal(aa.seed,bb.seed)
        rng=np.random.default_rng(12082026);ii=rng.integers(5,size=(4000,5))
        for metric in ('load_650_mbps','risk_pct','tx_loss_pct','service_pct','zero'):
            x=aa[metric].to_numpy()-bb[metric].to_numpy();lo,hi=np.quantile(x[ii].mean(1),[.025,.975])
            diff.append(dict(scene=scene,ref=name,metric=metric,delta=x.mean(),lo=lo,hi=hi))
pd.DataFrame(diff).to_csv(D/'sparse433_paired.csv',index=False)

