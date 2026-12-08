"""Validation only. Each paired bootstrap draw recomputes the convex envelopes."""
from pathb_edf_service import *
from analyze import frontier,edge
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from collections import Counter
BOOT=np.random.default_rng(12072026).integers(0,5,(4000,5))
METRICS=['load_150_mbps','load_650_mbps','load_1400_mbps','capacity_mbps','service_pct','risk_pct','loss_pct','zero','sensing_s','effective_s']
ARMS=[PS,BLIND,STRAT,NAT,OLD]
def interval(arr):
    finite=np.sort(arr[np.isfinite(arr)]);n=len(arr);miss=n-len(finite)
    # Conservative empirical percentile ranks (1-indexed ceil(p*N)).
    il=int(np.ceil(.025*n))-1;iu=int(np.ceil(.975*n))-1
    return (finite[il-miss] if il>=miss else -np.inf,finite[iu] if iu<len(finite) else np.inf)
def olddata():
    frames=[];hashes=[];layers=[]
    independent=pd.read_csv(F/'all_runs.csv');worlds=D/'worlds'
    for s in TEST:
        for g in SCENES:
            world=closed.world_for(g,s)
            for b in (433,849):
                filename=f'{g}-{s}-{b}.csv';p=F/'worlds'/filename
                r=pd.read_csv(p).query("center=='old' and arm=='ps' and calibration=='mixed'")
                if b==433:r=r.query("alpha==0.05 and scale==1")
                assert len(r)==(9 if b==849 else 1)
                hist=independent.query("scene==@g and seed==@s and budget==@b").set_index('policy').loc[r.policy]
                # Independent saved aggregate plus primary receipt file.
                for k in METRICS+['over','signs']:np.testing.assert_allclose(r[k],hist[k],atol=1e-9,rtol=0)
                t=pd.read_csv(p.with_suffix('.csv.gz'));t=t[t.policy.isin(r.policy)]
                newp=worlds/filename
                nr=pd.read_csv(newp);assert len(nr)==(36 if b==849 else 6)
                nt=pd.read_csv(newp.with_suffix('.csv.gz'))
                k=t[['prefix','center_hash']].drop_duplicates().merge(nt[['prefix','center_hash']].drop_duplicates(),on='prefix')
                assert len(k)>=16 and (k.center_hash_x==k.center_hash_y).all()
                ticks=np.array(closed.calendar(b)); times=closed.SLOTS[ticks]+closed.COST
                cache={}
                for policy,seq in t.groupby('policy'):
                    seq=seq.sort_values('receipt')
                    np.testing.assert_array_equal(seq.tick,ticks)
                    np.testing.assert_allclose(seq.end,times,atol=1e-11,rtol=0)
                    past=[b'']*16;expiry=np.zeros(16);origin=np.zeros(16)
                    for j,u in enumerate(seq.uid.to_numpy(int)):
                        expected=j if j<16 else np.lexsort((np.arange(16),origin,expiry))[0]
                        # Full-precision EDF is compared through the archive's round-trip decimal input.
                        assert u==expected,(g,s,b,policy,j,u,expected)
                        if (j,u) not in cache:
                            obs=world.observe(int(u),float(times[j]))
                            cache[j,u]=np.asarray([obs.t,*obs.position,*obs.covariance.ravel()],dtype='<f8').tobytes()
                        past[u]=hashlib.sha256(past[u]+cache[j,u]).digest()
                        assert past[u].hex()==seq.prefix.iat[j]
                        origin[u]=times[j];expiry[u]=times[j]+seq.hold.iat[j]
                    v=seq.life_s.notna();rec=r[r.policy==policy].iloc[0]
                    assert v.sum()==rec.signs and (seq.hold==0).sum()==rec.zero and (seq.loc[v,'hold']>seq.loc[v,'life_s']+1e-8).sum()==rec.over
                hashes.append(dict(scene=g,seed=s,budget=b,world_sha=sha(PRE.parents[1]/'work/local_dec02_engine/world_cache'/f'physical-v1-{s}-{g}.npz'),
                                   archived_summary_sha=sha(p),archived_trace_sha=sha(p.with_suffix('.csv.gz')),
                                   old_policies=len(r),old_receipts_checked=len(t),shared_center_fingerprints=len(k),matched=True))
                r=r.assign(arm=OLD)
                both=pd.concat([r,nr],ignore_index=True)
                assert both.offered_650_mbps.max()-both.offered_650_mbps.min()<1e-9
                frames.append(both)
                if b==433:
                    for policy,seq in pd.concat([nt,t],ignore_index=True).groupby('policy'):
                        for src in range(4):
                            sub=seq[seq.source==src];v=sub.life_s.notna()
                            layers.append(dict(scene=g,seed=s,policy=policy,source=src,n_signed=len(sub),n_scored=int(v.sum()),
                                               over=int((sub.loc[v,'hold']>sub.loc[v,'life_s']+1e-8).sum()),zero=int((sub.hold==0).sum())))
    pd.DataFrame(hashes).to_csv(D/'archive_audit.csv',index=False)
    x=pd.concat(frames);x.to_csv(D/'world_metrics.csv',index=False);return x,pd.DataFrame(layers)
def sparse(x,layers):
    rows=[];paired=[]
    for g,sub in x[x.budget==433].groupby('scene'):
        old=sub[sub.arm==OLD].sort_values('seed')
        strict=sub[sub.calibration=='strict_dense'].sort_values('seed')
        for policy,v in sub.groupby('policy'):
            v=v.sort_values('seed');assert list(v.seed)==list(TEST)
            row=dict(scene=g,arm=v.arm.iat[0],policy=policy,alpha=v.alpha.iat[0],calibration=v.calibration.iat[0],
                     zero_total=v.zero.sum(),worlds_over_5=int((v.risk_pct>5).sum()),zero_worlds=int((v.zero>0).sum()))
            for k in METRICS:
                arr=v[k].to_numpy();row[k]=arr.mean()
                row[k+'_lo'],row[k+'_hi']=interval(arr[BOOT].mean(1))
            for refname,ref in [(OLD,old),('KF-PS-strict_dense',strict)]:
                rr=dict(scene=g,policy=policy,reference=refname)
                for k in METRICS:
                    arr=v[k].to_numpy()-ref[k].to_numpy()
                    rr[k]=arr.mean();rr[k+'_lo'],rr[k+'_hi']=interval(arr[BOOT].mean(1))
                paired.append(rr)
            for src in range(4):
                l=layers[(layers.scene==g)&(layers.policy==policy)&(layers.source==src)]
                n=int(l.n_scored.sum());late=int(l.over.sum())
                row[f'src{src}_n']=n;row[f'src{src}_over']=late;row[f'src{src}_zero']=int(l.zero.sum())
                row[f'src{src}_risk_pct']=100*late/n if n else np.nan
            assert sum(row[f'src{i}_over'] for i in range(4))==v.over.sum()
            rows.append(row)
    pd.DataFrame(rows).to_csv(D/'stage2_433_summary.csv',index=False)
    pd.DataFrame(paired).to_csv(D/'stage2_433_paired.csv',index=False)
    layers.to_csv(D/'stage2_433_source_by_seed.csv',index=False)
def ordinate(x,y,t):
    e=edge(x,y,t)
    if e is None:return np.nan
    i,j,w=e;return (1-w)*y[i]+w*y[j]
def dense(x):
    rows=[];nominal=[];points=[];fixed_pair=[]
    fig,axes=plt.subplots(1,2,figsize=(13,5.4))
    for g,ax in zip(SCENES,axes):
        part=x[(x.budget==849)&(x.scene==g)];values={};singles={}
        for arm in ARMS:
            sub=part[part.arm==arm]
            pp=sub.pivot(index='seed',columns='policy',values='risk_pct').loc[list(TEST)]
            xx=pp.to_numpy();yy=sub.pivot(index='seed',columns='policy',values='load_650_mbps').loc[list(TEST),pp.columns].to_numpy()
            assert xx.shape==(5,9)
            X=np.vstack([xx.mean(0),xx[BOOT].mean(1)]);Y=np.vstack([yy.mean(0),yy[BOOT].mean(1)])
            values[arm]={t:np.array([ordinate(a,b,t) for a,b in zip(X,Y)]) for t in (1.,1.5,2.)}
            hull=frontier(X[0],Y[0]);color='C'+str(ARMS.index(arm))
            ax.plot(X[0,hull],Y[0,hull],'-',color=color,label=arm)
            ax.scatter(X[0],Y[0],s=19,color=color,alpha=.65)
            for i,name in enumerate(pp.columns):
                points.append(dict(scene=g,arm=arm,policy=name,risk_pct=X[0,i],load_650_mbps=Y[0,i],on_hull=i in hull))
            for a in (.03,.05):
                v=sub[np.isclose(sub.scale,config()['width3' if a==.03 else 'default_width'])] if arm==NAT else sub[(sub.alpha==a)&(sub.scale==1)]
                v=v.sort_values('seed');assert len(v)==5
                singles[arm,a]=v
                row=dict(scene=g,arm=arm,nominal_alpha=a,scale=v.scale.iat[0],zero_total=v.zero.sum())
                for metric in METRICS:row[metric]=v[metric].mean()
                nominal.append(row)
                if a==.05:ax.scatter(row['risk_pct'],row['load_650_mbps'],marker='*',s=135,c=color,edgecolors='black',linewidth=.6,zorder=5)
        for arm in ARMS[1:]:
            for t in (1.,1.5,2.):
                ap,bp=values[PS][t],values[arm][t];df=ap-bp;lo,hi=interval(df[1:])
                rows.append(dict(scene=g,target_risk_pct=t,reference=arm,ps_mbps=ap[0],reference_mbps=bp[0],delta_mbps=df[0],
                                 lo95_mbps=lo if np.isfinite(df[0]) else np.nan,hi95_mbps=hi if np.isfinite(df[0]) else np.nan,
                                 valid_boot_pct=100*np.isfinite(df[1:]).mean(),bootstrap_draws=4000))
            for a in (.03,.05):
                v,b=singles[PS,a],singles[arm,a];rr=dict(scene=g,nominal_alpha=a,reference=arm)
                for k in ['risk_pct','load_650_mbps']:
                    diff=v[k].to_numpy()-b[k].to_numpy()
                    rr[k+'_delta']=diff.mean();rr[k+'_lo'],rr[k+'_hi']=interval(diff[BOOT].mean(1))
                dx,dy=rr['risk_pct_delta'],rr['load_650_mbps_delta']
                rr['point_relation']='PS dominates' if dx<=0 and dy>=0 and (dx<0 or dy>0) else 'reference dominates' if dx>=0 and dy<=0 and (dx>0 or dy<0) else 'tradeoff' if dx!=0 or dy!=0 else 'tie'
                fixed_pair.append(rr)
        from matplotlib.ticker import FixedLocator,ScalarFormatter
        upper=ax.get_xlim()[1];ax.set_xscale('symlog',linthresh=2)
        ticks=[v for v in [0,1,2,5,10,20,40,60,80,100] if v<=upper]
        ax.xaxis.set_major_locator(FixedLocator(ticks));ax.xaxis.set_major_formatter(ScalarFormatter())
        ax.set(xlim=(0,upper),xlabel='Measured expiry risk (%)',ylabel='Net delivered throughput (Mbps)',title=g);ax.grid(alpha=.2)
    axes[0].scatter([],[],marker='*',s=105,c='white',edgecolors='black',label='Frozen 5% point')
    fig.legend(*axes[0].get_legend_handles_labels(),loc='lower center',ncol=3,frameon=False)
    fig.tight_layout(rect=[0,.14,1,1]);fig.savefig(D/'stage2_849_frontier.png',dpi=180);plt.close(fig)
    for name,items in [('stage2_849_contrasts',rows),('stage2_849_frozen',nominal),('stage2_849_points',points),('stage2_849_frozen_pairs',fixed_pair)]:
        pd.DataFrame(items).to_csv(D/(name+'.csv'),index=False)
if __name__=='__main__':
    x,layers=olddata();sparse(x,layers);dense(x)

