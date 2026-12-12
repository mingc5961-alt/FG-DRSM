from binding import *
from wcl_inference import primary,test,weights,estimate
from functools import lru_cache
weights=lru_cache(None)(weights)

def summarize(tasks,root):
    assert len(tasks)==56222
    rows=[];flights=[];users=[];resolution=[]
    for r in tasks:
        obj=json.loads((root/r['cell_id']/(r['task_id']+'.json')).read_bytes())
        a=obj['summary']
        for v in a.pop('users',[]):users.append(dict(task=r['task_id'],**v))
        for v in a.pop('flights',[]):
            resolution.extend(dict(task=r['task_id'],**z) for z in v.pop('resolution',[]))
            flights.append(dict(task=r['task_id'],**v))
        rows.append(dict(**r,**a,scale=obj['scale'],centers=obj['centers'],cpu_s=obj['cpu_s']))
    data=pd.DataFrame(rows)
    main=data[data.block.isin(['OPEN','DEPLOY','RR_CONTROL'])].copy()
    assert len(main)==58*192 and main.issued.gt(0).all()
    main['arm']=np.where(main.block=='OPEN','OPEN',np.where(main.block=='RR_CONTROL','CONTROL',main.schedule))
    matched=main[(main.arm!='EDF')&(main.method!='NM')].groupby(['panel','seed'])
    assert (matched.centers.nunique()==1).all()
    for name,frame in [('per_world',data[data.seed.notna()]),('per_day',data[data.day.notna()]),('per_aircraft',pd.DataFrame(users)),('per_flight',pd.DataFrame(flights)),('geometry_resolution',pd.DataFrame(resolution))]:
        frame.to_csv(D/(name+'.csv.gz'),index=False)
    primary(main,range(9614000,9614192),D)
    from subgroup import audit
    audit(data,root)
    summary=[];diffs=[];daily=[];cache={}
    def effects(a,n):
        a=a.iloc[:n]
        w=weights(n)
        return dict(risk=estimate(w,a.events,a.issued),effective_s=estimate(w,a.effective,a.eligible),
                    mbps=estimate(w,a.mbps,np.ones(n)))
    for key,a in data.groupby('cell_id'):
        a=a.sort_values('cluster_key');r=a.iloc[0]
        assert len(a)==int(r.n_units)
        for metric,x in effects(a,len(a)).items():
            if metric=='mbps' and r['mode']=='OPEN':continue
            rec=test(x);rec.pop('p')
            summary.append(dict(cell_id=key,metric=metric,n=len(a),events=a.events.sum(),issued=a.issued.sum(),
                           coverage=a.issued.sum()/max(1,a.eligible.sum()),delay_s=a.delay_s.mean(),**rec))
        index=(r.panel,r['mode'],r.schedule,r.budget,r.cadence_s,r.target_pct,r.bank,r.delay,r.load_mbps,r.aperture,r.amc,
               r.shift,r.pilot,r.recovery_ms,r.op_dev_panel,r.op_dev_budget)
        if r.method in ['K','DQ','CQR','F'] and r.variant=='BASE' and r.center_sources=='EL' and r.lap_hint=='ON' and (r.method!='F' or r.head_sources=='EL'):
            cache[index,r.method]=a
    for key,a in data.groupby('cell_id'):
        a=a.sort_values('cluster_key');r=a.iloc[0]
        index=(r.panel,r['mode'],r.schedule,r.budget,r.cadence_s,r.target_pct,r.bank,r.delay,r.load_mbps,r.aperture,r.amc,
               r.shift,r.pilot,r.recovery_ms,r.op_dev_panel,r.op_dev_budget)
        for baseline in ['K','DQ','CQR','F']:
            b=cache.get((index,baseline))
            if b is None or b.iloc[0].cell_id==key:continue
            n=min(len(a),len(b))
            assert list(a.cluster_key[:n])==list(b.cluster_key[:n])
            vals=effects(b,n)
            for metric,x in effects(a,n).items():
                if metric=='mbps' and r['mode']=='OPEN':continue
                rec=test(x-vals[metric]);rec.pop('p')
                diffs.append(dict(cell_id=key,mode=r['mode'],panel=r.panel,baseline=baseline,metric=metric,n=n,**rec))
                if pd.notna(r.day):
                    numerator,denominator={'risk':('events','issued'),'effective_s':('effective','eligible'),'mbps':('mbps',None)}[metric]
                    def value(t):
                        u=t[numerator].to_numpy()
                        v=t[denominator].to_numpy() if denominator else np.ones(len(t))
                        return u/v,(u.sum()-u)/(v.sum()-v)
                    i,j=value(a);k,l=value(b)
                    for day,d,loo in zip(a.day,i-k,j-l):daily.append(dict(cell_id=key,baseline=baseline,metric=metric,day=day,delta=d,leave_one_out=loo))
    contrasts=pd.DataFrame(diffs)
    contrasts[contrasts['mode']=='OPEN'].to_csv(D/'horizon_paired.csv',index=False)
    contrasts[contrasts['mode']!='OPEN'].to_csv(D/'closed_loop_paired.csv',index=False)
    pd.DataFrame(daily).to_csv(D/'daily_differences.csv',index=False)
    cells=pd.DataFrame(summary).merge(pd.read_csv(D/'plan/matrix.csv'),on='cell_id',validate='many_to_one')
    cells.to_csv(D/'all_cells.csv',index=False)
    cells[cells.block.isin(['RF','WIDTH','SERVICE'])].to_csv(D/'latency_and_rf.csv',index=False)
    cells[~cells.block.isin(['OPEN','DEPLOY','RR_CONTROL'])].to_csv(D/'transfer_and_subgroups.csv',index=False)
    primary_results=pd.read_csv(D/'primary.csv')
    with open(D/'decision.md','w') as f:
        print('# 冻结配置确认结果\n',file=f)
        for scene in ['R16','M8']:
            print('##',scene,file=f)
            for z in primary_results[primary_results.panel==scene].itertuples():
                print(f'- {z.claim} / {z.method} 的 Holm 调整 p 为 {z.adjusted:.6g}，'+('通过。' if z.adjusted<=.05 else '证据不足。'),file=f)
        print('\nAMOV 与 IDF 是冻结轨迹回放。逐日差和去一日分析见 daily_differences.csv。无线结果由模型计算。',file=f)
