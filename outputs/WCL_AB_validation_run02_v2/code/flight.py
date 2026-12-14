from simulation import *
import real_link,inspect
from collections import defaultdict
def panel_days(panel):
    src=PROTOCOLS if panel=='AMOV' else ORIG_LOGS
    key='day' if panel=='AMOV' else 'date'
    a=defaultdict(list)
    for unit,x in src.items():a[str(pd.Timestamp(x[key]).date())].append(unit)
    assert len(a)==(17 if panel=='AMOV' else 8)
    return {d:sorted(a[d]) for d in sorted(a)}
def delayed_measure(delay):
    text=inspect.getsource(real_link.measure)
    for a,b in [('end,end-p.closed.COST,horizon','end,end+delay,end-p.closed.COST,horizon'),
                ("ids=np.searchsorted(end,mid,side='right')-1","ids=np.searchsorted(end+delay,mid,side='right')-1"),
                ('next_id=np.minimum(ids+1,len(end)-1)','next_id=np.minimum(np.searchsorted(end,mid),len(end)-1)')]:
        assert text.count(a)==1
        text=text.replace(a,b)
    env=dict(vars(real_link),delay=delay);exec(text,env)
    return env['measure']
def replay(r,slot,scale):
    days=panel_days(r['panel']);day=list(days)[slot-1]
    scene='AMOVFLY' if r['panel']=='AMOV' else 'IDF_DS'
    cadence=float(r['cadence_s']);method=r['method']
    delay=r['seconds']
    measure=delayed_measure(delay)
    units=[];events=[];bits=seconds=0.
    for unit in days[day]:
        reset_bank()
        mode={'SIM_BANK':'sim_bank','PAST_DAY':'past_days_only','PAST_OTHER_UAV':'past_days_other_uav','NO_BANK':None}[r['bank']]
        donors=[]
        if mode:
            *_,donors=data_and_bank(scene,unit,mode)
            if mode=='past_days_other_uav':
                assert all(PROTOCOLS[k]['uav']!=PROTOCOLS[unit]['uav'] and PROTOCOLS[k]['day']<day for k in donors)
            if mode!='sim_bank':
                info=PROTOCOLS if scene=='AMOVFLY' else ORIG_LOGS
                date_key='day' if scene=='AMOVFLY' else 'date'
                assert all(str(pd.Timestamp(info[k][date_key]).date())<day for k in donors)
        else:empty_bank()
        parts,times,obs=real_link.traces(scene,unit,cadence)
        svc=Head(r,scale,trees() if method in ('DQ','CQR') else None)
        plans=[]
        for lap,((lo,hi,w),seq) in enumerate(zip(parts,obs),1):
            issued=[]
            for o in seq:
                q=svc.buy(0,o);issued.append(q)
                e=dict(svc.extra,unit=unit,lap=lap,t=o.t,d=q.hold,center=p.closed.signature(q.center))
                if o.t+10<=hi:
                    ts=o.t+np.arange(501)*.02
                    actual=p.truth(w,0,o.t,np.arange(501)*.02) if hasattr(w,'positions') else w.truth(0,ts)[0]
                    e['L']=lifetime(q.center[None],actual[None])[0]
                events.append(e)
            plans.append(issued)
        rec=dict(unit=unit,bank=r['bank'],donor_units=donors,day=day)
        if r['block']=='REAL_OPEN' and method=='F' and r['bank']==('PAST_OTHER_UAV' if scene=='AMOVFLY' else 'SIM_BANK'):
            from resolution import compare
            rec['resolution']=compare(unit,scene,plans)
        if r['mode']=='TRACE_RADIO':
            rec.update(measure(unit,parts,times,plans))
            seconds+=rec['duration_s'];bits+=rec['net_mbps']*rec['duration_s']*1e6
        units.append(rec)
    selected=[e for e in events if 'L' in e]
    a=summary(np.array([e['L'] for e in selected]),np.array([e['d'] for e in selected]),len(selected))
    a.update(day=day,flights=units,opportunities=len(events),censored=len(events)-len(selected),delay_s=delay,
             bits=bits,duration=seconds,mbps=bits/seconds/1e6 if seconds else 0.)
    reset_bank()
    return a,events,None
if __name__=='__main__':
    pd.DataFrame([(panel,i,day,k) for panel in ('AMOV','IDF') for i,(day,v) in enumerate(panel_days(panel).items(),1) for k in v],
        columns=['panel','slot','day','unit']).to_csv(D/'day_map.csv',index=False)
