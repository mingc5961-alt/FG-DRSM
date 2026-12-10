from collections import defaultdict
from common_patch import *
from fixed_replay import OUT,COHORT,PROTOCOLS,ORIG_LOGS,jobs,data_and_bank,models
from revised_heads import zhang_delta,features
from revised_closed_loop import Service
from aggregate_results import bootstrap_frontiers,contrasts

def panel_labels(scene,unit):
    if scene!='IDF_DS':return [scene]
    return ['IDF_DS_18_logs']+(['IDF_DS_8_days'] if unit in COHORT else [])

def cluster(scene,unit):
    return str(PROTOCOLS[unit]['day'] if scene=='AMOVFLY' else ORIG_LOGS[unit]['date'] if scene=='IDF_DS' else unit)

def permitted(scene,mode):
    return mode in ({'past_days_only','past_days_other_uav'} if scene=='AMOVFLY' else {'past_days_only','sim_bank'} if scene=='IDF_DS' else {'sim_bank'})

def prefix(spec):
    scene,unit,mode=spec
    fn=CACHE/'prefix'/scene/unit/(mode+'.csv.gz')
    if fn.exists():return fn
    folder=OUT/'fixed_prefix'/scene/unit/mode
    users,obs,ix,_,_,_,_=data_and_bank(*spec)
    history=defaultdict(list);indices={int(j):k for k,j in enumerate(ix)}
    directions=[]
    for i,(u,o) in enumerate(zip(users,obs)):
        ray=p.m.m4.direction(o.position)
        history[u].append((o.t,ray))
        if i in indices:directions.append(history[u][-3:])
    with np.load(folder/'C0.npz') as z:
        order=z['order'];life0=z['life_s'];keys=z['key']
        np.testing.assert_array_equal(z['time'],[obs[i].t for i in ix])
    masks={'all':np.ones(len(ix),bool),'order==1':order==1,'order==2':order==2,'order>=3':order>=3}
    rows=[]
    def add(arm,grid,holds,life):
        for label,mask in masks.items():
            if not mask.any():continue
            hh=holds[:,mask];ll=life[mask]
            rows.extend(dict(method=arm,workpoint=str(g),order=label,n=int(mask.sum()),risk_pct=float(r),effective_s=float(e)) for g,r,e in zip(grid,100*(hh>ll+1e-8).mean(1),np.minimum(hh,ll).mean(1)))
    with np.load(folder/'T0.npz') as z:
        np.testing.assert_array_equal(z['keys'],keys);add('T0',z['grid'],z['holds'],life0)
    for arm,center in [('T3_2A','C0'),('T3_2B','C2')]:
        with np.load(folder/(center+'.npz')) as z:plans,life=z['plan'],z['life_s']
        with np.load(folder/(arm+'.npz')) as z:
            np.testing.assert_array_equal(z['keys'],keys);old=z['grid'];arch=z['holds']
        widths=np.unique(np.r_[old,np.geomspace(1e-14,.0625,60)])
        holds=np.empty((len(widths),len(order)))
        for i,hist in enumerate(directions):
            if order[i]==1:holds[:,i]=arch[0,i];continue
            delta=np.maximum.accumulate(zhang_delta(hist,plans[i]))
            count=np.searchsorted(delta,p.wp.HP*widths,side='right')
            holds[:,i]=np.where(count==len(delta),10.,np.maximum(0,count-1)/50)
        np.testing.assert_array_equal(holds[np.searchsorted(widths,old)],arch)
        add(arm,widths,holds,life)
    frame=p.pd.DataFrame(rows).assign(scene=scene,unit=unit,protocol=mode,cluster=cluster(scene,unit))
    fn.parent.mkdir(parents=True,exist_ok=True);p.csvwrite(fn,frame);return fn

def open_real(key):
    spec,config=key
    scene,unit,mode=spec
    users,obs,ix,_,_,_,_=data_and_bank(*spec)
    mapping={int(n):k for k,n in enumerate(ix)}
    folder=OUT/'fixed_prefix'/scene/unit/mode
    with np.load(folder/'C0.npz') as z:life=z['life_s'];plans=z['plan']
    tr=defaultdict(p.ReceiptTrack);xx=[];src=[];holds=[]
    c0=config['L0'];policy=p.cg.Policy('old',p.PS,c0['alpha'],c0['scale'])
    for i,(uid,o) in enumerate(zip(users,obs)):
        tracker=tr[uid];mu,var=tracker.update_kf(o.t,o.position)
        (plan,_),_,c=tracker.paid(o,True,False,True)
        if i not in mapping:continue
        np.testing.assert_array_equal(plan,plans[mapping[i]])
        (h,_),=p.core.sign(c,plan,o,mu,var,[policy])
        holds.append(h);xx.append(features(c,plan,o,mu,var));src.append(p.core.group(c))
    nominal=Service('L0').nominal
    out={'L0':np.array(holds)}
    for arm,est in [('L5_Direct','direct'),('L5_CQR','cqr')]:
        y=models()[est].predict(np.stack(xx))
        if est=='direct':y*=nominal['direct_scale']
        else:y-=np.array([nominal['cqr_subtract_s'][str(g)] for g in src])
        out[arm]=np.minimum(10.,np.floor(np.clip(y,0,10)*config[arm]['scale']*50+1e-8)/50)
    return [dict(scene=scene,unit=unit,cluster=cluster(scene,unit),protocol=mode,method=a,alpha=config[a]['alpha'],scale=config[a]['scale'],n=len(h),risk_pct=100*(h>life+1e-8).mean(),effective_s=np.minimum(h,life).mean()) for a,h in out.items()]

def crossjob(key):return cached('cross',key,lambda:open_real(key))

def with_cohort(frame):
    idf=frame.scene=='IDF_DS'
    return p.pd.concat([frame.assign(scene=frame.scene.replace({'IDF_DS':'IDF_DS_18_logs'})),frame[idf&frame.unit.isin(COHORT)].assign(scene='IDF_DS_8_days')],ignore_index=True)

def cross():
    config=json.loads((ROOT/'dev_selection_audit.json').read_bytes())['selected']['both_1p5']
    specs=[(s,config) for s in jobs() if s[0] in ('AMOVFLY','IDF_DS') and s[2] in ('past_days_only','past_days_other_uav')]
    tab=p.pd.DataFrame([r for v in pool_map(crossjob,specs) for r in v])
    p.csvwrite(ROOT/'cross_domain_units.csv.gz',tab)
    out=contrasts(with_cohort(tab),['scene','protocol'],['risk_pct','effective_s'],'L0',serial=True)
    p.csvwrite(ROOT/'cross_domain_fixed_deployment.csv',out)

def front_group(key):
    from aggregate_results import bootstrap_frontiers
    g,data=key
    tab=bootstrap_frontiers(data,['scene','protocol','order'],'risk_pct','effective_s','T0',serial=True)
    tab=tab.replace([np.inf,-np.inf],np.nan)
    return tab

def zhang():
    files=pool_map(prefix,[k for k in jobs() if permitted(k[0],k[2])])
    data=with_cohort(p.pd.concat([p.pd.read_csv(f,dtype={'unit':str,'cluster':str,'workpoint':str}) for f in files],ignore_index=True))
    result=p.pd.concat(pool_map(front_group,data.groupby(['scene','protocol','order'])),ignore_index=True)
    p.csvwrite(ROOT/'zhang_fine_by_order.csv',result)
    p.csvwrite(ROOT/'zhang_fine_equal_risk.csv',result[result.order=='all'])

if __name__=='__main__':
    import sys
    {'cross':cross,'zhang':zhang}[sys.argv[1]]()
