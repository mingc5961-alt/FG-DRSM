"""Signed task evaluation, compact arrays and atomic receipts."""
from run03_service import *
from scoring import HZ,issued,score,errors,truth_at
import multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor,as_completed
import gzip,traceback
@lru_cache(1)
def testgrid():
    with gzip.open(KIT/'reference/test_grid.csv.gz','rt') as f:
        data=list(csv.DictReader(f))
    idx={(x['arm'],x['panel'],int(x['seed']),x['mode'],x['clock']):x['delay_ms'] for x in data}
    assert len(idx)==len(data)==19584
    return idx
def location(job):
    k=job['stage']
    root=N if k=='TEST' else N/'staging'/k
    group=f"{job['arm']}/{job['mode']}_{job['clock']}_{job['scale']:g}/{job['panel']}"
    path=Path(group)/str(job['seed'])
    return (root/'receipts'/path.with_suffix('.json'),root/'events'/path.with_suffix('.json.zst'),
            root/'trajectories'/path.with_suffix('.npy.zst'))
def select(stage,arm,panel,seed,mode,clock,scale,version,local=None):
    assert stage in SPLITS and arm in ALL+MATCH and panel in PANELS and scale in GRID
    s,n=SPLITS[stage]
    assert s<=seed<s+n and mode in ('OPEN','EDF')
    assert (mode=='OPEN')==(clock=='NA')
    if stage=='TEST':
        token=testgrid()[arm,panel,seed,mode,clock]
    else:
        assert clock in ('NA','HIST') and (arm in TRAINED or stage=='FIT')
        if stage=='TUNE' and mode=='OPEN':assert scale==1
    sec={'NA':0.,'HIST':CLOCKS[arm.split('-')[0]],'ZERO':0.,'COMMON8':.008,'LOCAL95':local}[clock]
    assert sec is not None and (sec>0 or clock in ('ZERO','NA'))
    if stage=='TEST' and token!='LOCK':assert abs(1000*sec-float(token))<1e-8
    return dict(stage=stage,arm=arm,panel=panel,seed=int(seed),mode=mode,clock=clock,scale=float(scale),seconds=sec,version=version)
def receipt(job,verify=True):
    f,e,c=location(job)
    data=read(f)
    assert data['job']==job and data['signature']==digest(job)
    assert data['checksum']==digest({k:x for k,x in data.items() if k!='checksum'})
    if verify:
        assert sha(e)==data['event_sha'] and sha(c)==data['trajectory_sha']
    return data
def compute(job):
    stage=job['stage'];arm=job['arm']
    if stage=='TEST':
        assert sha(N/'test_lock.json')==job['version']==(L/'test_lock.sha256').read_text().strip()
        lock=read(N/'test_lock.json')
        assert job['scale']==lock['scales'][arm] and job==select(stage,arm,job['panel'],job['seed'],job['mode'],job['clock'],job['scale'],job['version'],lock['local'].get(arm))
        if job['seed']>=9624048:assert read(L/'first48.json')['version']==job['version']
    elif stage=='CHECK':
        assert sha(N/'choice_lock.json')==job['version'] and read(N/'choice_lock.json')['choices'][arm]['scale']==job['scale']
    elif stage=='TUNE' and (L/f'tune_inputs_{arm}.json').is_file():
        assert sha(L/f'tune_inputs_{arm}.json')==job['version']
    elif stage in ('TUNE','FIT'):assert sha(L/'development.json')==job['version']
    f,e,c=location(job)
    if f.exists():
        try:
            receipt(job,True)
            return False
        except Exception as err:
            q=N/'staging/quarantine'/str(time.time_ns());q.mkdir(parents=True)
            for src in (f,e,c):
                if src.exists():src.rename(q/src.name)
            save(q/'failure.json',dict(error=repr(err),job=job))
    v.space()
    t=time.monotonic();cpu=time.process_time()
    a,ev,ct=simulate(arm,job['panel'],job['seed'],stage,job['mode'],job['seconds'],job['scale'])
    eb,cb=packed(ev,ct)
    write(e,eb);write(c,cb)
    scores=[]
    if stage in ('TUNE','CHECK'):
        life=np.array([x['L'] for x in ev[:803]])
        raw=np.array([x['raw'] for x in ev[:803]])
        for k in GRID if stage=='TUNE' and job['mode']=='OPEN' else [job['scale']]:
            s=score(raw,life,k)
            if k==job['scale']:assert all(s[key]==a[key] for key in s)
            scores.append(dict(scale=k,**s))
    if stage=='FIT':
        assert job['mode']=='OPEN' and arm in MATCH+['C4-8','C7-8']
        w=world(job['panel'],job['seed'],stage)
        truth=truth_at(w,np.arange(803)%16,np.array([x['t'] for x in ev[:803]]),HZ)
        a['fit_metrics']=errors(ct[:803],truth)[:,2,:].mean(0).tolist()
    obj=dict(job=job,signature=digest(job),summary=a,event_sha=sha(e),trajectory_sha=sha(c),scores=scores,
             cpu_s=time.process_time()-cpu,wall_s=time.monotonic()-t,pss=v.pss(),peak_rss_mib=rss(),utc=v.now(),
             size=len(eb)+len(cb))
    save(f,dict(obj,checksum=digest(obj)))
    receipt(job,True)
    return True
def dispatch(jobs,label,workers=8):
    assert len({str(location(j)[0]) for j in jobs})==len(jobs)
    if not jobs:return
    assert len({j['arm'].startswith('C') for j in jobs})==1
    # No global state shared across classic and neural processes.
    start=time.monotonic();done=actual=0
    print(v.now(),'start',label,len(jobs),workers,flush=True)
    with ProcessPoolExecutor(workers,mp_context=mp.get_context('fork')) as pool:
        tasks={pool.submit(compute,j):j for j in jobs}
        for fut in as_completed(tasks):
            j=tasks[fut]
            try:actual+=int(fut.result())
            except BaseException:
                save(N/'logs'/f'failure-{time.time_ns()}.json',dict(job=j,error=traceback.format_exc(),utc=v.now()))
                for pending in tasks:pending.cancel()
                raise
            done+=1
            if done==1 or done%8==0 or done==len(jobs):
                elapsed=time.monotonic()-start
                status=dict(utc=v.now(),phase=label,completed=done,total=len(jobs),new=actual,seconds=elapsed,
                    remaining_h=elapsed*(len(jobs)-done)/max(actual,1)/3600,free_gib=shutil.disk_usage(N).free/2**30,active_mib=v.memory()/2**20)
                save(N/'progress.json',status)
                print(json.dumps(status),flush=True)
def fit_diagnostics(version):
    jobs=[select('FIT',a,g,s,'OPEN','NA',1.,version) for a in ['C4-8','C4-MATCH','C7-8','C7-MATCH'] for s in range(9623000,9623032) for g in PANELS]
    dispatch(jobs,'FIT_compute')
    records=[]
    for j in jobs:
        a=receipt(j)['summary']
        sq,ang,hit,rad=a['fit_metrics']
        records.append(dict(arm=j['arm'],panel=j['panel'],seed=j['seed'],mse=sq,angle=ang,hit=hit,radial=rad,prefix=a['prefix_hash']))
    table(R/'fit_by_seed.csv',records)
    for s in range(9623000,9623032):
        for g in PANELS:assert len({r['prefix'] for r in records if r['panel']==g and r['seed']==s})==1
    df=v.pd.DataFrame(records).groupby(['arm','panel'])[['mse','angle','hit','radial']].mean().reset_index()
    df['rmse']=np.sqrt(df.mse)
    table(N/'fit_diagnostics.csv',df.to_dict('records'))
