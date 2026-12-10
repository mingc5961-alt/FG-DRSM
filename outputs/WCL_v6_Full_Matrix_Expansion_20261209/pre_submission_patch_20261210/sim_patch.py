from common_patch import *
from revised_closed_loop import Service,simulate
from l7_cache_replay import matching_requests
from slot_queue import dual
import latency_replay as frozen
from aggregate_results import contrasts
from fine_grid import frontier_at_one

collect=FunctionType(frozen.run_edf.__code__,dict(vars(frozen),score=lambda *args:None),argdefs=frozen.run_edf.__defaults__)

def fixed_job(key):
    scene,seed,method,alpha,scale,ledgers,archive=key
    w=world(scene,seed)
    stats=[]
    def generate():
        if method=='L7':
            path=HERE/'wireless'/scene/str(seed)/'849/L7_ideal.npz'
            with np.load(path) as z:
                return [(u,t,p.closed.Purchase(t,plan,h,'C6'),h) for u,t,plan,h in zip(z['uid'],z['time'],z['plan'],z['hold'])]
        return collect(w,seed,849,Service(method,alpha,scale).buy,0.)[0]
    records=generate()
    u,t,_,h=zip(*records)
    for name,delay in ledgers:
        current=records
        if not matching_requests(np.array(u),np.array(t),np.array(h),delay):
            if method=='L7':
                with np.load(path_for(scene,seed,f'L7_{name}.npz')) as z:
                    assert matching_requests(z['uid'],z['time'],z['hold'],delay)
                    current=[(uid,end,p.closed.Purchase(end,plan,v,'C6'),v) for uid,end,plan,v in zip(z['uid'],z['time'],z['plan'],z['hold'])]
            else:current=collect(w,seed,849,Service(method,alpha,scale).buy,delay)[0]
        rate=dual(w,current,seed,delay,'old')
        scored=[r for r in current if r[1]+10<=180.]
        life=p.geometry(np.stack([r[2].center for r in scored]),np.stack([p.truth(w,uid,end,np.arange(501)*.02) for uid,end,_,_ in scored]))['life_s']
        holds=np.array([r[3] for r in scored])
        row=dict(scene=scene,seed=seed,method=method,alpha=alpha,scale=scale,ledger=name,risk_pct=100*(holds>life+1e-8).mean(),effective_s=np.minimum(life,holds).mean(),**rate)
        if archive:
            file=(f'L7_{name}.json' if method=='L7' else f'{method}_0.05_1.0_{delay}_old.json')
            old=json.loads(path_for(scene,seed,file).read_bytes())
            row['archive_error_bits']=abs(old['load_650_mbps']-row['load_650_mbps'])*180e6
            row['archive_unlock_error_pp']=abs(old['tx_unlock_pct']-row['permitted_window_unlock_pct'])
            if max(row['archive_error_bits'],row['archive_unlock_error_pp'])>1e-9:raise AssertionError((scene,seed,file,row))
        stats.append(row)
    return stats

def path_for(scene,seed,file):return HERE/'wireless'/scene/str(seed)/'849'/file

def simjob(key):return cached('fixed_v2',key,lambda:fixed_job(key))

def blind():
    q=PROTOCOL;lock=(ROOT/'dev_selection_audit.json').read_bytes()
    selected=json.loads(lock)['selected']
    jobs={};labels={}
    for name,config in selected.items():
        for scene in q['deployments'][name]['scenes']:
            for seed in q['blind_seeds']:
                for method,cfg in config.items():
                    key=(scene,seed,method,cfg['alpha'],cfg['scale'],(('zero_delay',0.),('cpu_p95_delay',q['p95_ms'][method]/1000)),False)
                    labels.setdefault(key,[]).append(name)
    rows=[]
    for key,result in zip(labels,pool_map(simjob,labels)):
        for label in labels[key]:rows.extend(dict(r,deployment=label,selection_sha256=hashlib.sha256(lock).hexdigest()) for r in result)
    tab=p.pd.DataFrame(rows)
    p.csvwrite(ROOT/'blind_worlds.csv',tab)
    metrics=['risk_pct','effective_s','load_650_mbps','permitted_window_unlock_pct','active_tx_unlock_pct']
    res=contrasts(tab.assign(cluster=tab.seed),['deployment','scene','ledger'],metrics,'L0',serial=True)
    res['L0_minus_arm']=-res.pop('arm_minus_main');lo=res.pop('delta_lo95');res['L0_minus_arm_lo95']=-res.pop('delta_hi95');res['L0_minus_arm_hi95']=-lo
    p.csvwrite(ROOT/'blind_fixed_deployment.csv',res)

def original():
    timing=json.loads((HERE/'E5/service_latency.json').read_bytes())
    jobs=[(scene,seed,m,.05,1.,tuple((name,0. if name=='ideal' else timing[m][name]/1000) for name in ('ideal','P50','P95')),True) for seed in range(821100,821148) for scene in ('R16','M8') for m in ('L0','L1','L2_natural','L2_calibrated','L3_native','L5_CQR','L7')]
    p.csvwrite(ROOT/'archived_delay_dual_denominators.csv.gz',p.pd.DataFrame([r for result in pool_map(simjob,jobs) for r in result]))

def finejob(key):
    seed,alpha,scale=key
    return cached('fine',key,lambda:simulate('M8',seed,849,'L0',alpha,scale))

def fine():
    extra=[(.015,1.05),(.015,1.15),(.02,.85),(.02,.90),(.02,.95)]
    new=p.pd.DataFrame(pool_map(finejob,[(s,a,k) for s in range(821100,821148) for a,k in extra]))
    p.csvwrite(ROOT/'m8_additional_worlds.csv',new)
    base=p.pd.read_csv(p.D/'module1_closed_loop/world_metrics.csv.gz',float_precision='round_trip')
    base=base[(base.scene=='M8')&(base.budget==849)&(base.group=='all')&(base.arm==p.PS)&(base.calibration=='mixed')]
    prev=p.pd.read_csv(HERE/'tables_csv/fine_wireless.csv.gz',float_precision='round_trip')
    points=p.pd.concat([base,prev,new]).drop_duplicates(['seed','alpha','scale'])
    tab=points.groupby(['alpha','scale'],as_index=False).agg(risk_pct=('risk_pct','mean'),net_mbps=('load_650_mbps','mean'),n_seeds=('seed','nunique'))
    assert (tab.n_seeds==48).all()
    res=frontier_at_one(tab)
    tab['row_type']='fixed_configuration';tab['additional']=[(a,k) in extra for a,k in zip(tab.alpha,tab.scale)]
    picks=p.pd.DataFrame([dict(res['best_single_config_le_one_pct'],row_type='best_single_le_1pct'),dict(risk_pct=1.,net_mbps=res['empirical_hull_at_one_pct_mbps'],row_type='interpolated_upper_hull_1pct')])
    p.csvwrite(ROOT/'m8_fixed_configurations_extended.csv',p.pd.concat([tab,picks],ignore_index=True))

if __name__=='__main__':
    import sys
    {'blind':blind,'original':original,'fine':fine}[sys.argv[1]]()
