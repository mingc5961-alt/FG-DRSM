import os
for key in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS','BLIS_NUM_THREADS'):os.environ[key]='1'
allowed=sorted(os.sched_getaffinity(0))
os.sched_setaffinity(0,{allowed[-1]})
from common import *
from module1 import world_for
from service import V5Service
import service as old_service
import time,platform,subprocess
from importlib.metadata import distributions
from threadpoolctl import threadpool_info,threadpool_limits
F=D/'module4_latency'
def bench():
    warm()
    default=load_service().policy.tag
    cases=[]
    for s in list(SEEDS)[:3]:
        for scene in LOCK['scenes']:
            w=world_for(scene,s)
            trace=pd.read_csv(D/'module1_closed_loop'/f'{scene}-{s}-849.receipts.csv.gz',float_precision='round_trip')
            v=trace[trace.policy==default].sort_values('receipt');assert len(v)==849
            obs=[(int(r.uid),w.observe(int(r.uid),float(closed.SLOTS[r.tick]+closed.COST))) for r in v.itertuples()]
            cases.append((s,scene,obs,v.hold.to_numpy()))
    ticks=time.perf_counter_ns
    sums={}
    def instrument(fn,name):
        def measured(*a,**kw):
            t=ticks();result=fn(*a,**kw);sums[name]=ticks()-t;return result
        return measured
    from model import Track
    Track.paid=instrument(Track.paid,'center')
    core.OnlineTrack.update_kf=instrument(core.OnlineTrack.update_kf,'kf')
    core.sign=instrument(core.sign,'head')
    old_service.deadlines=instrument(old_service.deadlines,'head')
    rows=[];elapsed=time.monotonic()
    completed=[]
    for arm in (PS,OLD,NAT):
        jsonwrite(F/'progress.json',dict(completed=completed,current=arm,measured=0))
        def create():
            if arm==OLD:return V5Service(849)
            obj=load_service(849)
            if arm==NAT:obj.policy=cg.Policy('old',NAT,.05,LOCK['849']['natural_width_nominal_5'])
            return obj
        svc=create()
        for u,o in cases[0][2][:256]:svc.buy(u,o)
        for s,g,obs,hs in cases:
            svc=create()
            for i,(u,o) in enumerate(obs):
                sums.clear();begin=ticks();result=svc.buy(u,o);total=ticks()-begin
                if arm==PS:assert result.hold==hs[i]
                rows.append(dict(arm=arm,seed=s,scene=g,receipt=i,uid=u,total_ms=total/1e6,center_ms=sums['center']/1e6,kf_ms=sums.get('kf',0)/1e6,head_ms=sums['head']/1e6,tube_with_kf_ms=(sums['head']+sums.get('kf',0))/1e6))
            jsonwrite(F/'progress.json',dict(completed=completed,current=arm,measured=sum(r['arm']==arm for r in rows)))
        completed.append(arm)
        jsonwrite(F/'progress.json',dict(completed=completed,current=None,measured=0))
    raw=pd.DataFrame(rows);csvwrite(F/'updates.csv.gz',raw)
    stats=[]
    for (a,g),v in pd.concat([raw,raw.assign(scene='all')]).groupby(['arm','scene']):
        for c in ['total_ms','center_ms','kf_ms','head_ms','tube_with_kf_ms']:
            k=v[c];stats.append(dict(arm=a,scene=g,component=c,n=len(k),mean=k.mean(),p50=k.median(),p95=k.quantile(.95),p99=k.quantile(.99),maximum=k.max()))
    csvwrite(F/'summary.csv',pd.DataFrame(stats))
    info=dict(host=platform.node(),os=platform.platform(),os_release=platform.freedesktop_os_release(),cpu=json.loads(subprocess.check_output(['lscpu','-J'])),affinity_before=allowed,affinity=sorted(os.sched_getaffinity(0)),
        cpu_quota=Path('/sys/fs/cgroup/cpu.max').read_text().strip(),memory_limit=Path('/sys/fs/cgroup/memory.max').read_text().strip(),
        memory_info=Path('/proc/meminfo').read_text(),python=sys.version,executable=sys.executable,packages={d.metadata['Name']:d.version for d in distributions() if d.metadata['Name']},
        threading=threadpool_info(),thread_env={k:os.environ[k] for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS')},pythonhashseed=os.getenv('PYTHONHASHSEED'),benchmark_seconds=time.monotonic()-elapsed,
        host_threads=len(os.listdir('/proc/self/task')),timing='Wall time using perf_counter_ns with timers inside paid, update_kf and sign/deadlines; repeated exact frozen main-policy EDF paid traces for all arms; 256 warmup updates per arm before 5094 measured updates; clean tracks per world.')
    assert info['host_threads']==1 and all(v['num_threads']==1 for v in info['threading'])
    from datetime import datetime,timezone
    def utc(ts):return datetime.fromtimestamp(ts,timezone.utc).isoformat()
    stamps={'start_verification_finished':(D/'hash_before.txt').stat().st_mtime,'closed_loop_last_shard':max(p.stat().st_mtime for p in (D/'module1_closed_loop').glob('*-849.csv')),
        'field_scores_finished':max(p.stat().st_mtime for p in (D/'module3_real_flight').glob('*.npz')),
        'prefix_scores_finished':max(p.stat().st_mtime for p in (D/'module2_fixed_prefix').glob('*.npz')),'latency_finished':time.time()}
    info['milestones_utc']={k:utc(t) for k,t in stamps.items()}
    info['elapsed_since_preflight_s']=stamps['latency_finished']-stamps['start_verification_finished']
    jsonwrite(D/'runtime_env.json',info)
if __name__=='__main__':
    with threadpool_limits(limits=1):bench()
