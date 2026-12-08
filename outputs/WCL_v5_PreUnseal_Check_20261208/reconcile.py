from banks import *
def run():
    hit=pd.read_csv(D/'retrieval_hit_audit.csv')
    results=pd.read_csv(D/'real_bank_lodo.csv')
    added=[];r1=[]
    for scene in ['R16','M8','AMOVFLY','IDF_DS']:
        z=collect(scene); idx,ws,inv=sample(z['cluster'])
        n=ws@np.bincount(idx)
        def cmean(x):return ((ws@np.bincount(idx,weights=x))/n)[inv]
        for j,label in enumerate(['position_3s','angle_3s','beam_pass_3s_pct','L_s']):
            diff=cmean(z['geo'][:,j]-z['hz'][:,j]);lo,hi=interval(diff[1:]);r1.append(dict(panel=scene,metric=label,FG_minus_1Hz=diff[0],lo=lo,hi=hi))
        if scene not in ('AMOVFLY','IDF_DS'):continue
        reference=one(z[base[0]],z['L'],idx,ws,inv,3)[0]
        for mode,name in [('lodo','leave_day_out'),('historical','past_days_only')]:
            alt=collect(scene,mode)
            for j,lab in [(0,'position_3s'),(1,'angle_3s'),(3,'L_s')]:
                dx=cmean(alt['geo'][:,j]-z['geo'][:,j]);lo,hi=interval(dx[1:])
                added.append(dict(panel=scene,bank_protocol=name,center='own',target='all',metric=lab,real_minus_sim=dx[0],lo=lo,hi=hi))
            for view,life in [('own',alt['L']),('common',z['L'])]:
                a=one(alt[view],life,idx,ws,inv,3)[0]
                for j in [0,2]:
                    dx=a[:,j,1]-reference[:,j,1];lo,hi=interval(dx[1:]) if np.isfinite(dx[0]) else (np.nan,np.nan)
                    added.append(dict(panel=scene,bank_protocol=name,center=view,target=targets[j],metric='use_s',real_minus_sim=dx[0],lo=lo,hi=hi))
    for i,row in results.iterrows():
        if row.arm=='IMM-Native':results.loc[i,'center_hit_pct']=0;continue
        mode='val' if row.arm=='sim_bank' else 'lodo' if row.bank_protocol=='leave_day_out' else 'historical'
        h=hit[(hit.panel==row.panel)&(hit['mode']==mode)]
        if row.day!='ALL':h=h[h.day==row.day]
        assert h.n.sum()==row.n
        assert abs(100*h.tube_hits.sum()/h.n.sum()-row.tube_hit_pct)<1e-8
        results.loc[i,'center_hit_pct']=100*h.center_hits.sum()/row.n
        results.loc[i,'eligible_origins']=h.eligible.sum()
    results.to_csv(D/'real_bank_lodo.csv',index=False)
    pd.DataFrame(added).to_csv(D/'real_bank_paired.csv',index=False)
    pd.DataFrame(r1).to_csv(D/'remote_id_paired.csv',index=False)
if __name__=='__main__':run()

