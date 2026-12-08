"""Extend the standard retrospective 12/7-day LODO with strictly historical-only donors."""
from stats import *
def main():
    df=pd.read_csv(D/'real_bank_lodo.csv')
    df['bank_protocol']='leave_day_out';more=[];folds=[]
    for scene,days in [('AMOVFLY',{u:r['session'].split()[0] for u,r in wins.items()}),('IDF_DS',{u:r['date'] for u,r in logs.items()})]:
        z=collect(scene)
        for mode in ['lodo','historical']:
            own=collect(scene,mode);np.testing.assert_array_equal(z['key'],own['key'])
            nd={}
            for unit,test in days.items():
                path=D/'holds'/f'{mode}-{scene}-{unit}-849.npz'
                with np.load(path) as arc: ids=arc['donors'].tolist()
                assert len(ids)==len(set(ids)) and unit not in ids and all(days[u]!=test for u in ids)
                if mode=='historical':assert all(pd.Timestamp(days[u])<pd.Timestamp(test) for u in ids)
                nd[unit]=len(ids);folds.append(dict(panel=scene,unit=unit,heldout_day=test,mode=mode,n=len(ids),donors='|'.join(ids),dates='|'.join(sorted({days[u] for u in ids}))))
            if mode=='lodo':continue
            for day in ['ALL',*np.unique(z['cluster'])]:
                mask=np.ones(len(z['key']),bool) if day=='ALL' else z['cluster']==day
                v=own['geo'][mask].mean(0)
                for view,ds,life in [('own',own['own'],own['geo'][:,3]),('same_sim_old',own['common'],z['L'])]:
                    x=100*(ds[:,mask]>life[mask]+1e-8).mean(1);y=np.minimum(ds[:,mask],life[mask]).mean(1);ee=edge_all(x[None],y[None])[0]
                    donors=[nd[u] for u in np.unique(z['unit'][mask])]
                    for j,t in [(0,1),(2,5)]:
                        e=ee[j];use=risk=np.nan
                        if np.isfinite(e).all():
                            a,b,w=e;use=(1-w)*y[int(a)]+w*y[int(b)];risk=(1-w)*x[int(a)]+w*x[int(b)]
                        more.append(dict(panel=scene,day=day,arm='real_bank',center_for_deadline=view,n=int(mask.sum()),donors_min=min(donors),donors_max=max(donors),tube_hit_pct=100*np.mean(own['src'][mask]%2),position_3s=v[0],angle_3s=v[1],L_s=v[3],scored_center_L_s=life[mask].mean(),target=t,risk_pct=risk,use_s=use,bank_protocol='past_days_only'))
    df=pd.concat([df, pd.DataFrame(more)],ignore_index=True)
    keys=['panel','day','center_for_deadline','target'];metrics=['position_3s','angle_3s','L_s','use_s']
    ref=df[df.arm=='sim_bank'][keys+metrics].rename(columns={s:s+'_sim' for s in metrics})
    df=df.merge(ref,on=keys,validate='many_to_one')
    for s in metrics:df[s+'_minus_sim']=df[s]-df.pop(s+'_sim')
    df.to_csv(D/'real_bank_lodo.csv',index=False);pd.DataFrame(folds).to_csv(D/'lodo_donors.csv',index=False)
if __name__=='__main__':main()

