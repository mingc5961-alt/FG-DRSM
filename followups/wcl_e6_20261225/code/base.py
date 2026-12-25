"""E6 CPU-only common utilities. Requires the controller lock."""
import os, sys, types, time, json, resource, hashlib, math, fcntl
from pathlib import Path
base = Path("/data/E6_reuse_cpu")
here = base/"planning"
assert Path.cwd()==base and base.resolve()==base and __debug__
assert os.environ['CUDA_VISIBLE_DEVICES']=='' and all(os.environ[k+'_NUM_THREADS']=='1' for k in ['OMP','OPENBLAS','MKL','NUMEXPR'])
def allow(name):
    if isinstance(name,(str,bytes,os.PathLike)) and not Path(os.fsdecode(name)).resolve().is_relative_to(base):
        raise PermissionError(name)
def audit(event, args):
    if event=='open' and (args[2] or 0)&(os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND):
        allow(args[0])
    if event in {'os.mkdir','os.remove','os.rmdir','os.chmod','os.utime'}:allow(args[0])
    if event in {'os.link','os.rename','os.symlink'}:allow(args[1])
    if event=='os.rename':allow(args[0])
sys.addaudithook(audit)
O=Path(os.environ['OUT'])
R=Path('/data/E13_recal')
E=Path('/data/E5_risk_throughput/cache')
sys.path[:0]=[str(O/'code'),str(R/'code')]
import v2_common as v, geometry, numpy as np
assert Path(geometry.__file__)==R/'code/geometry.py'
assert v.sha(O/'final_lock.json')=='38f04e3a93e7671862476dd16151d6736890b9d58fdb4e56b38ca65c1aed5143'
assert v.sha(O/'tune_scores.csv')=='75f37ee64eae86fe18582bfc38d2acf473f229fe1bdaabbe713ee3ef098e9ad1'
assert v.sha(R/'code/geometry.py')==v.read(R/'results/design.json')['signature']['code']['geometry.py']
C={r['path']:float(r['P95'])/1000 for r in v.rows(O/'latency.csv')}
def load(panel,seed):
    f=v.worldfile(panel,seed)
    meta=v.read(f.with_suffix('.json'))
    assert meta['sha']==v.sha(f)
    eng=v.engine
    scene={'R16':'all_regular','M8':'mixed_balanced'}[panel]
    rows=eng.assign(seed,eng.block_index(seed),scene)
    w=eng.World.__new__(eng.World)
    w.cfg=eng.config();w.n=16;w.dt=w.cfg['simulation']['truth_step_s']
    w.groups=[eng.GROUPS[r['motion_type']] for r in rows]
    with np.load(f,allow_pickle=False) as data:
        for k in ('positions','velocities','noise','shadows','times'):setattr(w,k,data[k])
    assert w.groups==meta['groups'] and v.stress.physical_hash(w)==meta['world']
    return w,meta
import csv, shutil, multiprocessing as mp, traceback, itertools, functools, gzip, io, datetime, collections
from concurrent.futures import ProcessPoolExecutor,as_completed
from collections import defaultdict,Counter
from functools import lru_cache
import heads,simulation
from binding import p
if not os.path.exists('/proc/self/fd/9') or not os.path.samefile('/proc/self/fd/9',base/'run.lock'):
    raise RuntimeError('Use RUN_COMMANDS.sh')
fcntl.flock(9,fcntl.LOCK_EX|fcntl.LOCK_NB)
P=('R16','M8')
ARMS=('F','SEL','NOE','SHUF','MIN','WQ','DISP')
FIX=('F','SEL','NOE','SEL_KEEP','DUP','SHUF_E','SHUF_L','SHUF','SHUF1','SHUF2','SHUF3','SHUF4')
CAPS=(1.5,.5,1.,2.,3.,5.)
GRID=[k/100 for k in range(10,181,5)]
DATA={'dev':range(9623000,9623008),'pool':range(9623008,9623032),'fixed':range(9624000,9624192),'TUNE':range(9623100,9623164),'CHECK':range(9623200,9623264),'TEST':range(10862400,10862592)}
trial=int(os.getenv('E6_TRIAL','1'))
cfg=base/'config';res=base/'results';cache=base/'cache'
sha=v.sha;digest=v.digest;read=v.read
def save(f,x):v.save(Path(f),x)
def seal(f,x):
    f=Path(f)
    if f.exists():
        if digest(read(f))!=digest(x):raise RuntimeError('frozen content changed '+str(f))
    else:save(f,x)
def table(f,rows):
    f=Path(f);rows=list(rows)
    if not rows: v.write(f,b'status\n');return
    v.table(f,rows)
def log(*x):
    line=datetime.datetime.now().astimezone().isoformat(timespec='seconds')+' '+' '.join(map(str,x))
    print(line,flush=True)
    with open('logs/status','a') as f:f.write(line+'\n')
def mem():
    return v.memory()/2**30
def disk():return shutil.disk_usage(base).free/2**30
def cpuuse():
    return int(Path('/sys/fs/cgroup/cpu.stat').read_text().split()[1])/1e6
def available():
    cores,period=Path('/sys/fs/cgroup/cpu.max').read_text().split()
    a=cpuuse();time.sleep(.35)
    n=min(len(os.sched_getaffinity(0)),int(cores)//int(period) if cores!='max' else 24)
    busy=max(0,round((cpuuse()-a)/.35))
    room=int(Path('/sys/fs/cgroup/memory.max').read_text())/2**30-8-mem()
    return max(1,min(20,n-4-busy,int(room/1.6))//(2**(trial-1)))
def wrapped(fn,j):
    start=time.monotonic()
    x=fn(j)
    return x,time.monotonic()-start,resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024
def batch(name,fn,jobs,limit=20):
    jobs=list(jobs)
    if not jobs:return []
    if disk()<10: raise OSError('disk reserve')
    n=min(limit,available(),len(jobs));t=time.monotonic()
    log(name,'start',len(jobs),'workers',n,'availGiB',round(disk(),2))
    mx=0;last=0;out=[None]*len(jobs);ma=0
    with ProcessPoolExecutor(n,mp_context=mp.get_context('fork')) as pool:
        todo={pool.submit(wrapped,fn,j):k for k,j in enumerate(jobs)}
        for i,ft in enumerate(as_completed(todo),1):
            try:out[todo[ft]],dt,m=ft.result()
            except BaseException:
                log('FAIL',name,jobs[todo[ft]]);[f.cancel() for f in todo];raise
            ma=max(ma,mem());mx=max(mx,m);elapsed=time.monotonic()-t
            if i==len(jobs) or elapsed-last>35:
                log(name,f'{i}/{len(jobs)}','sec',round(elapsed,1),'eta_s',round(elapsed*(len(jobs)-i)/i),'maxRSS_MiB',round(mx),'workingGiB',round(ma,2),'freeGiB',round(disk(),2));last=elapsed
                if mem()>41 or disk()<10:raise MemoryError('resource reserve')
    return out
def snapshot(f,version,fn):
    f=Path(f)
    if f.exists():
        try:
            z=read(f)
            if z['v']==version and digest(z['data'])==z['digest']:return z['data']
        except (ValueError,KeyError):pass
        f.rename(f.with_suffix('.invalid.'+str(time.time_ns())))
    x=fn()
    save(f,dict(v=version,data=x,digest=digest(x)))
    return x
def spec(g,s,m):
    c=dict(panel=g,arm='F',mode=m,budget='849',aperture='32x32',bank='NATIVE',block='B1_MAIN',shift='NONE')
    r=v.config(c,C);r.update(diagnostics=True)
    return c,r
def frame(c):
    vel=(c['native'][1]-c['native'][0])*2
    h=math.hypot(*vel[:2]);x,y=vel[:2]/h if h>1e-9 else (1.,0.)
    return float(np.linalg.norm(vel)),np.array([[x,-y,0],[y,x,0],[0,0,1.]])
def slots(c,k):
    w=c[k+'_weights']
    ix=np.flatnonzero(w>0)
    return ix[np.argsort(-w[ix],kind='stable')]
tags=('donor','local');paths=('donor_paths_bias','local_paths')
def npfile(f,**kw):
    f=Path(f);f.parent.mkdir(exist_ok=True,parents=True)
    tmp=f.with_suffix('.partial')
    with tmp.open('wb') as out:np.savez_compressed(out,**kw)
    tmp.replace(f)
def init():
    for row in v.rows(here/'inputs.csv'):
        assert sha(Path(row['path']))==row['sha256'],row['path']
    for stage in ('timing','tune','check','final'):
        for key,h in read(O/(stage+'_lock.json'))['files'].items():assert sha(v.R/key)==h,key
    p.warm()
