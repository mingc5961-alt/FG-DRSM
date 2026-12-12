"""Versioned task receipts. No interim scientific summaries."""
from calibration import *
from flight import replay
import csv,gzip,shutil,fcntl
from concurrent.futures import as_completed
def tasks_csv():
    with open(D/'tasks.csv') as f:return list(csv.DictReader(f))
def worldfile(g,s):return D/f'world_cache/physical-v1-{s}-{g}.npz'
def prepare(k):
    g,s=k
    w=world_for(g,s)
    assert w.positions.shape==(16,len(w.times),3) and np.isfinite(w.positions).all()
    file=worldfile(g,s);file.chmod(0o444)
    return file.name,sha(file)
def select_scale(r):
    key=(r['method'],r['target_pct'],r['op_dev_panel'],r['op_dev_budget'] if r['op_dev_budget']!='DEFAULT' else '849')
    return scales[key]
def identity(r):
    token=inputs.get(worldfile(r['panel'],r['cluster_key']).name,version)
    return hashlib.sha256(json.dumps([version,token,r,select_scale(r)],sort_keys=True).encode()).hexdigest()
def paths(r):
    prefix=root/r['cell_id']/r['task_id']
    return [prefix.with_suffix(s) for s in ('.json','.json.gz','.npz')]
def complete(r,deep=False):
    f,e,s=paths(r)
    if not f.is_file():return False
    try:
        meta=json.loads(f.read_bytes())
        return (meta['id']==identity(r) and e.stat().st_size==meta['bytes'] and
          (not deep or sha(e)==meta['sha']) and (not meta['sample'] or sha(s)==meta['sample']))
    except (OSError,KeyError,ValueError):return False
def job(r):
    start=time.process_time()
    f,e,s=paths(r)
    f.parent.mkdir(parents=True,exist_ok=True)
    try:
        scale=select_scale(r)
        if r['unit']=='logged_day_nominal':
            a,ev,slots=replay(r,int(r['cluster_key'][-2:]),scale)
        else:
            seed=int(r['cluster_key']);a,ev,slots=run(r,seed,scale,seed==9614000)
        assert a['events']<=a['issued']<=a['eligible'] and a['opportunities']==len(ev)
        centers=hashlib.sha256(''.join(x.get('center','-') for x in ev).encode()).hexdigest()
        tmp=e.with_suffix('.tmp')
        with gzip.open(tmp,'wt',compresslevel=4) as stream:
            for x in ev:stream.write(json.dumps(x,default=native,allow_nan=False,separators=(',',':'))+'\n')
        tmp.replace(e)
        if slots is not None:
            with s.with_suffix('.tmp').open('wb') as fp:np.savez_compressed(fp,segments=slots)
            s.with_suffix('.tmp').replace(s)
        store(f,dict(id=identity(r),sha=sha(e),bytes=e.stat().st_size,sample=sha(s) if slots is not None else '',
            centers=centers,scale=scale,summary=a,cpu_s=time.process_time()-start))
        return True
    except Exception:
        with open(D/'failures.log','a') as f:f.write(str(time.time())+' '+version+' '+r['task_id']+' '+traceback.format_exc()+'\n')
        return False
def progress(tasks,done,failures):
    from collections import Counter
    n=Counter(k.split('_')[0] for k in done)
    frame=pd.read_csv(D/'plan/matrix.csv')
    frame['done']=frame.cell_id.map(n).fillna(0)
    frame['status']=np.where(frame.done==frame.n_units,'完成',np.where(frame.done>0,'运行中','待运行'))
    frame.to_csv(D/'cell_status.tmp',index=False);(D/'cell_status.tmp').replace(D/'cell_status.csv')
    store(D/'run_manifest.json',dict(version=version,total=len(tasks),completed=len(done),failed=failures,free_bytes=shutil.disk_usage(D).free,
           updated_utc=datetime.datetime.now(datetime.timezone.utc).isoformat()))
def freeze():
    global inputs,version,root,scales
    paths=[D/k for k in ['calibration_lock.json','calibration_choices.csv','precision.csv','risk_and_calibration.csv','latency.csv','formula.json',
      'development_probes.csv','preregister.completed.json','fit/trees.joblib','timing.csv','world_hashes.json','plan/preregister.json','tasks.csv','day_map.csv','environment.txt','protocol.md']]
    paths+=sorted(D.glob('*.py'))+sorted((D/'latency').glob('*.npz'))
    prev=json.loads((D/'calibration_lock.json').read_bytes())
    for k,digest in prev['files'].items():
        if sha(D/k)!=digest:raise ValueError(k)
    version=lock('freeze.json',paths,dict(head=HEAD,grid=GRIDS,owner='WCL validation run01',test=[9614000,9614191],diagnostic=[9614000,9614047]))
    root=D/'shards'/version
    inputs=json.loads((D/'world_hashes.json').read_bytes())
    scales={(r['method'],r['target'],r['domain'],r['budget']):float(r['scale']) for r in csv.DictReader(open(D/'calibration_choices.csv'))}
def main():
    from sign import sign
    sign()
    tasks=tasks_csv();assert len(tasks)==len(set(r['task_id'] for r in tasks))==56222
    n=int(os.getenv('WCL_WORKERS','8'))
    keys=list(itertools.product(['R16','M8'],range(9614000,9614192)))
    with ProcessPoolExecutor(n) as pool:manifest=dict(pool.map(prepare,keys))
    hashes=D/'world_hashes.json'
    if hashes.exists():assert json.loads(hashes.read_bytes())==manifest
    else:store(hashes,manifest)
    freeze()
    for r in tasks:select_scale(r)
    done={r['task_id'] for r in tasks if complete(r,True)}
    progress(tasks,done,0)
    p.warm()
    for attempt in range(2):
        fail=0
        with ProcessPoolExecutor(n) as pool:
            fs={pool.submit(job,r):r for r in tasks if r['task_id'] not in done}
            for i,f in enumerate(as_completed(fs),1):
                r=fs[f]
                if f.result():done.add(r['task_id'])
                else:fail+=1
                if i%50==0 or i==len(fs):
                    progress(tasks,done,fail)
                    print(len(done),'of',len(tasks),'failures',fail,flush=True)
        if len(done)==len(tasks):break
    if len(done)!=len(tasks):raise RuntimeError('incomplete, see failures.log')
    assert all(complete(r,True) for r in tasks)
    from reporting import summarize
    summarize(tasks,root)
if __name__=='__main__':
    with open(D/'runner.lock','w') as fp:
        fcntl.flock(fp,fcntl.LOCK_EX|fcntl.LOCK_NB);main()
