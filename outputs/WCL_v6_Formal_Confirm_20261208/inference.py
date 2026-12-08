from common import *
from analyze import frontier,edge
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from functools import lru_cache
B=LOCK['ci']['repetitions']
@lru_cache(None)
def weights(n):
    ids=np.random.default_rng(LOCK['ci']['seed']).integers(0,n,(B,n))
    return np.vstack([np.ones(n,int),np.stack([np.bincount(r,minlength=n) for r in ids])])
def bounds(a):
    if not np.isfinite(a[0]):return np.nan,np.nan
    v=np.sort(a[1:][np.isfinite(a[1:])]);missing=B-len(v)
    i=int(np.ceil(.025*B))-1;j=int(np.ceil(.975*B))-1
    return v[i-missing] if i>=missing else -np.inf,v[j] if j<len(v) else np.inf
def estimate(a):
    l,h=bounds(a);return dict(estimate=a[0],lo95=l,hi95=h,valid_boot_pct=100*np.isfinite(a[1:]).mean())
def weighted_mean(arr):
    arr=np.asarray(arr);return weights(len(arr))@arr/len(arr)
def ordinate(X,Y,targets):
    o=np.full((len(X),len(targets)),np.nan)
    for i,(x,y) in enumerate(zip(X,Y)):
        h=frontier(x,y);xx=x[h]
        for j,t in enumerate(targets):
            s=np.searchsorted(xx,t-1e-10)
            if s<len(xx) and abs(xx[s]-t)<1e-10:o[i,j]=y[h[s]]
            elif 0<s<len(h):o[i,j]=np.interp(t,xx[s-1:s+1],y[np.array(h[s-1:s+1])])
    return o
def contrasts(vals,targets,meta,ref=PS):
    rows=[]
    for arm,arr in vals.items():
        for j,t in enumerate(targets):
            row=dict(**meta,method=arm,target_pct=t,**estimate(arr[:,j]))
            row.update({'main_minus_'+k:v for k,v in estimate(vals[ref][:,j]-arr[:,j]).items()})
            rows.append(row)
    return rows
def plot_save(fig,name):
    fig.tight_layout()
    for ext in ('png','pdf'):fig.savefig(D/'figures'/f'{name}.{ext}',dpi=155)
    plt.close(fig)
def loopstats():
    f=D/'module1_closed_loop'
    parts=[pd.read_csv(f/f'{g}-{s}-{b}.csv') for s in SEEDS for g in LOCK['scenes'] for b in (433,849)]
    x=pd.concat(parts,ignore_index=True)
    sk=['scene','group','seed','budget','policy']
    u=pd.concat([pd.read_csv(f/f'M8-{s}-{b}.subgroups.csv') for s in SEEDS for b in (433,849)]).set_index(sk)
    x=x.set_index(sk)
    assert x.index.is_unique and u.index.is_unique and len(x.index.intersection(u.index))==len(u)
    x.update(u);x=x.reset_index()
    assert x.load_650_mbps.notna().all()
    assert not x.duplicated(['scene','seed','budget','policy','group']).any()
    csvwrite(f/'world_metrics.csv.gz',x)
    targets=[1,1.5,2];rows=[];points=[];nominal=[];sparse=[]
    fig,axes=plt.subplots(1,2,figsize=(12,4.5))
    for (g,group),z in x.groupby(['scene','group']):
        allworld=group=='all'
        dense=z[z.budget==849];vals={}
        for arm,a in dense.groupby('arm'):
            v=a.pivot(index='seed',columns='policy',values='risk_pct').sort_index()
            assert list(v.index)==list(SEEDS) and v.shape[1]==9
            for col in v:
                sel=a[a.policy==col];q=sel.iloc[0]
                points.append(dict(scene=g,group=group,arm=arm,policy=col,risk_pct=sel.risk_pct.mean(),net_mbps=sel.load_650_mbps.mean(),mean_hold_s=sel.mean_hold_s.mean(),zero=sel.zero.sum()))
                if (q.arm==NAT and q.alpha in (.03,.05)) or (q.arm!=NAT and q.scale==1 and q.alpha in (.03,.05)):
                    for metric in ('risk_pct','mean_hold_s','effective_s','load_650_mbps','zero','rank_collapse','geometric_20ms'):
                        nominal.append(dict(scene=g,group=group,arm=arm,alpha=q.alpha,metric=metric,**estimate(weighted_mean(sel.sort_values('seed')[metric].to_numpy()))))
            y=a.pivot(index='seed',columns='policy',values='load_650_mbps').loc[v.index,v.columns]
            X=weighted_mean(v.to_numpy());Y=weighted_mean(y.to_numpy());vals[arm]=ordinate(X,Y,targets)
            if not allworld:continue
            h=frontier(X[0],Y[0]);ax=axes[LOCK['scenes'].index(g)];ax.plot(X[0,h],Y[0,h],'-o',ms=3,label=arm);ax.scatter(X[0],Y[0],s=7)
            ax.set(title=g,xlabel='Measured expiry (%)',ylabel='Delivered Mbps',xscale='symlog')
        if vals:rows.extend(contrasts(vals,targets,dict(scene=g,group=group)))
        z=z[z.budget==433]
        strict=z[z.calibration=='strict_dense'].sort_values('seed')
        for p,a in z.groupby('policy'):
            a=a.sort_values('seed');assert list(a.seed)==list(SEEDS)
            rank=int(a.rank_collapse.sum());geom=int(a.geometric_20ms.sum());n=int(a.receipts.sum());zero=int(a.zero.sum());risk=weighted_mean(a.risk_pct)
            row=dict(scene=g,group=group,policy=p,arm=a.arm.iat[0],calibration=a.calibration.iat[0],receipts=n,zero=zero,zero_pct=100*zero/n,rank_collapse=rank,
                geometric_20ms=geom,geometric_20ms_pct=100*geom/n,other_zero=zero-rank-geom,risk_pct=risk[0],risk_lo=bounds(risk)[0],risk_hi=bounds(risk)[1],hold_s=a.mean_hold_s.mean(),
                **{f'src{i}_pct':100*a[f'src{i}'].sum()/n for i in range(4)})
            dl=weighted_mean(a.load_650_mbps.to_numpy()-strict.load_650_mbps.to_numpy())
            q=a.load_650_mbps.to_numpy()-strict.load_650_mbps.to_numpy()
            row.update(net_mbps=a.load_650_mbps.mean(),delta_mbps=dl[0],delta_lo=bounds(dl)[0],delta_hi=bounds(dl)[1],
                positive_seeds=int((q>0).sum()),negative_seeds=int((q<0).sum()),tied_seeds=int((q==0).sum()),delta_seed_sd=q.std(ddof=1))
            if allworld and row['arm']==PS and row['calibration']=='mixed':row.update(pass_rank=rank==0,pass_geometric=100*geom/n<=1.5,pass_risk=risk[0]<=5,pass_throughput=row['delta_lo']>0)
            sparse.append(row)
    axes[1].legend(fontsize=7);plot_save(fig,'fig1_849_frontier')
    for name,r in [('equal_risk',rows),('grid_points',points),('nominal',nominal),('sparse',sparse)]:csvwrite(f/(name+'.csv'),pd.DataFrame(r))
    z=pd.DataFrame(sparse).query("group=='all' and arm==@PS and calibration=='mixed'")
    fig,ax=plt.subplots(1,2,figsize=(8,3.5))
    for a,k,t in zip(ax,['risk_pct','geometric_20ms_pct'],[5,1.5]):
        a.bar(z.scene,z[k]);a.axhline(t,color='r',ls='--');a.set_ylabel(k+' (%)')
    plot_save(fig,'fig2_433_safety')
def rawstats(src,files,subgroup,mode,folder,rows,nom,grid,diagnostics,daysout):
    from panels import GRID,PANEL_POLS,INFO,wp
    paired=[];targets=[1,1.5,2,5]
    for unit,day,path in files:
        raw=pd.read_csv(path.with_suffix('.csv'))
        mask=(raw.lap==2).to_numpy() if src=='IDF' else np.ones(len(raw),bool)
        with np.load(path) as ar:
            assert np.array_equal(ar['keys'],raw.key)
            choices=[(a,[p for p in GRID if p.arm==a],ar['holds'][[p.arm==a for p in GRID]],'') for a in sorted({p.arm for p in GRID})]
            if src=='IDF':choices.append(('No-local',PANEL_POLS,ar['nolocal'],'nolocal_'))
            if src=='sim':
                for a in wp.base[6:9]:choices.append((a,None,ar[a],''))
            z={}
            for a,ps,hold,pr in choices:
                hs=hold[:,mask];life=raw[pr+'life_s'].to_numpy()[mask]
                j=next(i for i,p in enumerate(ps) if p.alpha==.05 and (p.arm==NAT or p.scale==1)) if ps else INFO['external_default_grid_indices'].get(a,int(np.flatnonzero(np.isclose(wp.SCALES,1))[0]))
                z[a]=(len(life),100*(hs>life+1e-8).sum(1),np.minimum(hs,life).sum(1),j)
            if src=='IDF':
                n,r,y,j=z[PS];nn,rr,yy,jj=z['No-local']
                daysout.append(dict(subgroup=subgroup,unit=unit,day=day,n=n,delta_effective_s=(y[j]-yy[jj])/n,
                    delta_life_s=(raw.life_s-raw.nolocal_life_s)[mask].mean(),delta_angle_deg=(raw.angle_deg_3s-raw.nolocal_angle_deg_3s)[mask].mean()))
            if src!='sim':
                diagnostics.append(dict(source=src,subgroup=subgroup,mode=mode,flight=unit,day=day,n=int(mask.sum()),donors=(16384 if mode=='sim_bank' else len(ar['donors'])),donor_ids='|'.join(ar['donors']),**{k:raw.loc[mask,k].mean() for k in ('position_m_3s','angle_deg_3s','beam_pass_pct_3s','life_s')}, gate_adopted_pct=100*raw.loc[mask,'choice'].ne('native').mean(),local_available_pct=100*raw.loc[mask,'source'].ge(2).mean(),external_available_pct=100*(raw.loc[mask,'source']%2).mean()))
            paired.append((day,z))
    ids=sorted({d for d,z in paired});w=weights(len(ids));val={};fixed_points={};meta=dict(source=src,subgroup=subgroup,mode=mode,clusters=len(ids))
    for a in paired[0][1]:
        gs=[]
        for day in ids:
            zv=[z[a] for d,z in paired if d==day];n=sum(v[0] for v in zv);rx=sum(v[1] for v in zv);uy=sum(v[2] for v in zv);j=zv[0][3]
            gs.append((1,rx/n,uy/n) if src=='IDF' else (n,rx,uy))
        den=w@np.array([v[0] for v in gs]);X=(w@np.stack([v[1] for v in gs]))/den[:,None];Y=(w@np.stack([v[2] for v in gs]))/den[:,None]
        val[a]=ordinate(X,Y,targets)
        for i,(x,y) in enumerate(zip(X[0],Y[0])):grid.append(dict(**meta,method=a,index=i,risk_pct=x,use_s=y))
        for metric,arr in [('risk_pct',X),('effective_s',Y)]:
            fixed_points[a,metric]=arr[:,j]
    for (method,metric),a in fixed_points.items():
        diff=fixed_points[PS,metric]-a
        nom.append(dict(**meta,method=method,metric=metric,**estimate(a),**{'main_minus_'+k:v for k,v in estimate(diff).items()}))
    rows.extend(contrasts(val,targets,meta))
def fieldstats():
    from panels import F3,panel
    tab=pd.read_csv(F3/'screening.csv').query('eligible');r=[];n=[];p=[];diag=[];days=[]
    for group in ['original59','new_task','manual','all']:
        sel=tab if group=='all' else tab[tab.group==group]
        for mode in (('LODO','past_days_only','sim_bank') if group=='original59' else ('LODO','past_days_only')):
            files=[(v.flight_id,v.date,F3/f'AMOVFLY-{v.flight_id}-{mode}.npz') for v in sel.itertuples()]
            rawstats('AMOVFLY',files,group,mode,F3,r,n,p,diag,days)
    for key in ('cohort','eligible_logs'):
        files=[(v['log'],v['date'],F3/f"IDF-{v['log']}-sim_bank.npz") for v in panel.idf[key]]
        rawstats('IDF',files,key,'sim_bank',F3,r,n,p,diag,days)
    day=pd.DataFrame(days);csvwrite(F3/'idf_log_pairs.csv',day)
    # Within-date pool by second-lap scored receipts, then equal weight over dates.
    cols=['delta_effective_s','delta_life_s','delta_angle_deg']
    day[cols]=day[cols].multiply(day.n,axis=0)
    d=day.groupby(['subgroup','day'])[['n',*cols]].sum();d[cols]=d[cols].divide(d.n,axis=0)
    csvwrite(F3/'idf_day_pairs.csv',d.reset_index())
    for (group,),v in d.reset_index().groupby(['subgroup']):
        for k in cols:
            n.append(dict(source='IDF',subgroup=group,mode='sim_bank',clusters=len(v),method='Full minus No-local',metric=k,positive_days=int((v[k]>0).sum()),**estimate(weighted_mean(v[k].to_numpy()))))
    cirows=[]
    geo=pd.DataFrame(diag)
    for (src,grp,mode),v in geo.groupby(['source','subgroup','mode']):
        for metric in ('position_m_3s','angle_deg_3s','beam_pass_pct_3s','life_s','gate_adopted_pct','local_available_pct','external_available_pct'):
            dv=v.assign(weighted=v[metric]*v.n).groupby('day')[['weighted','n']].sum()
            ws=weights(len(dv))
            a=weighted_mean((dv.weighted/dv.n).to_numpy()) if src=='IDF' else (ws@dv.weighted.to_numpy())/(ws@dv.n.to_numpy())
            cirows.append(dict(source=src,subgroup=grp,mode=mode,metric=metric,flights=len(v),days=len(dv),**estimate(a)))
    for name,rr in [('geometry',cirows),('equal_risk',r),('nominal',n),('grid',p),('flights',diag)]:csvwrite(F3/(name+'.csv'),pd.DataFrame(rr))
    df=pd.DataFrame(n).query("source=='AMOVFLY' and metric=='effective_s' and mode=='past_days_only'")
    fig,ax=plt.subplots(figsize=(9,4));df.pivot(index='subgroup',columns='method',values='estimate').plot.bar(ax=ax);ax.set(xlabel='',ylabel='Nominal effective geometric lifetime (s)');ax.legend(fontsize=6);plot_save(fig,'fig4_flight')
def simstats():
    from panels import F2
    r=[];n=[];p=[];cent=[]
    for scene in LOCK['scenes']:
        files=[(s,s,F2/f'{scene}-{s}.npz') for s in SEEDS]
        rawstats('sim',files,scene,'fixed849',F2,r,n,p,[],[])
        z=pd.concat([pd.read_csv(path.with_suffix('.centers.csv.gz')).assign(seed=s) for s,d,path in files])
        for grp,zz in [('all',z),*list(z.groupby('group'))]:
            for bend,sel in [('all',zz),*list(zz.groupby('bend'))]:
                for (method,h),v in sel.groupby(['method','horizon']):
                    cent.append(dict(scene=scene,group=grp,bend=bend,method=method,horizon=h,n=len(v),rmse_m=np.sqrt(np.mean(v.error_m**2)),median_m=v.error_m.median(),p90_m=v.error_m.quantile(.9),
                        angle_deg=v.angle_deg.mean(),hit_pct=v.hit_pct.mean(),**({f'gate_{k}_pct':100*(v.choice==k).mean() for k in ('native','external','local')} if method=='IMM dual' else {}),
                        **({f'source_{i}_pct':100*(v.source==i).mean() for i in range(4)} if method=='IMM dual' else {})))
    for name,rr in [('equal_risk',r),('nominal',n),('grid',p),('center_metrics',cent)]:csvwrite(F2/(name+'.csv'),pd.DataFrame(rr))
    z=pd.DataFrame(cent).query("group=='all' and horizon==3 and bend!='all'")
    fig,axes=plt.subplots(1,2,figsize=(11,4))
    for (g,v),a in zip(z.groupby('scene'),axes):
        v.pivot(index='bend',columns='method',values='rmse_m').reindex(['straight','moderate','strong']).plot.bar(ax=a);a.set(title=g,ylabel='3 s position RMSE (m)',xlabel='');a.legend(fontsize=6)
    plot_save(fig,'fig3_turn_angle')
if __name__=='__main__':
    {'1':loopstats,'2':simstats,'3':fieldstats}[sys.argv[1]]()
