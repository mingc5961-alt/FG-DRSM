"""Stage E5: one fresh, single-threaded CPU process per service configuration."""
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import time

HERE=Path(__file__).resolve().parent
D=HERE/'E5'
ARMS={'D0':'L0','D1a':'CV','D1b':'L2_calibrated','D2a':'L3_native','D2b':'L4_native',
      'D3a':'L5_Direct','D3b':'L5_CQR','D4a':'C4','D4b':'C5','D5a':'C6','D5b':'C7','D6':'C8',
      'L1':'L1','L2_natural':'L2_natural'}


def least_busy():
    def sample():
        result={}
        for line in Path('/proc/stat').read_text().splitlines():
            fields=line.split()
            if fields[0].startswith('cpu') and fields[0][3:].isdigit():
                v=list(map(int,fields[1:9]));result[int(fields[0][3:])]=(sum(v),v[3]+v[4])
        return result
    a=sample();time.sleep(.3);b=sample()
    groups={}
    for idx in b:
        root=Path(f'/sys/devices/system/cpu/cpu{idx}/topology')
        key=tuple((root/n).read_text().strip() for n in ('physical_package_id','core_id'))
        groups.setdefault(key,[]).append(idx)
    allowed=os.sched_getaffinity(0);scores=[]
    for siblings in groups.values():
        pick=sorted(set(siblings)&allowed)
        if not pick:continue
        total=sum(b[i][0]-a[i][0] for i in siblings)
        idle=sum(b[i][1]-a[i][1] for i in siblings)
        scores.append((1-idle/max(1,total),pick[0]))
    return min(scores)[1]


def bench(label):
    if os.environ.get('CUDA_VISIBLE_DEVICES')!='':raise RuntimeError('E5 must mask GPU before import')
    core=int(os.environ['WCL_BENCH_CORE'])
    os.sched_setaffinity(0,{core})
    import numpy as np
    import torch
    from threadpoolctl import threadpool_limits
    from revised_closed_loop import Service
    from foundation_service import DeepService
    from fixed_replay import p
    from collections import defaultdict
    torch.set_num_threads(1);torch.set_num_interop_threads(1)
    method=ARMS[label]
    def factory():
        if method.startswith('C') and method!='CV':return DeepService(method,'cpu')
        if method=='CV':
            class CV:
                def __init__(self):self.tracks=defaultdict(p.core.OnlineTrack)
                def buy(self,u,o):
                    mu,var=self.tracks[u].update_kf(o.t,o.position)
                    h=p.core.natural.holds(p.core.limit(mu[None],mu[None],var[None]),[p.core.config()['default_width']])[0,0]
                    return p.closed.Purchase(o.t,mu,h,'CV')
            return CV()
        return Service(method)
    cases=[]
    p.warm()
    for seed in range(821100,821103):
        for scene in ('R16','M8'):
            world=p.world_for(scene,seed)
            trace=p.pd.read_csv(p.D/'module1_closed_loop'/f'{scene}-{seed}-849.receipts.csv.gz',float_precision='round_trip')
            default=p.load_service().policy.tag
            rec=trace[trace.policy==default].sort_values('receipt')
            assert len(rec)==849
            cases.append([(int(r.uid),world.observe(int(r.uid),float(p.closed.SLOTS[r.tick]+p.closed.COST))) for r in rec.itertuples()])
    heavy=label in ('D5a','D5b','D6')
    def rss():return int(Path('/proc/self/statm').read_text().split()[1])*os.sysconf('SC_PAGE_SIZE')/2**20
    initial=rss();N=512 if heavy else 5094;n_warm=16 if heavy else 128
    model=factory()
    with threadpool_limits(1):
        for uid,obs in cases[0][:n_warm]:model.buy(uid,obs)
        elapsed=[];heads=[];center=[]
        for inputs in cases:
            if hasattr(model,'reset'):model.reset()
            else:model=factory()
            # Mark the boundary after center computation using the KF head, frozen
            # tube signer or native feature routine actually called by this method.
            import revised_closed_loop as cl
            boundary=[None]
            def mark(fn):
                def measured(*a,**kw):
                    if boundary[0] is None:boundary[0]=time.perf_counter_ns()
                    return fn(*a,**kw)
                return measured
            changes=[]
            def instrument(obj,name):
                original=getattr(obj,name)
                changes.append((obj,name,original));setattr(obj,name,mark(original))
            if hasattr(model,'issue'):instrument(model,'issue')
            elif method in ('L3_native','L4_native'):instrument(cl,'cheng_single' if method.startswith('L3') else 'zhang_delta')
            elif method.startswith('L5'):instrument(cl,'features')
            elif method in ('L1','L2_natural','CV'):instrument(p.core,'limit')
            else:instrument(model,'sign')
            for uid,obs in inputs:
                boundary[0]=None
                start=time.perf_counter_ns();model.buy(uid,obs);stop=time.perf_counter_ns()
                split=boundary[0]
                if split is None:raise RuntimeError(f'missing timing boundary {label}')
                elapsed.append((stop-start)/1e6);heads.append((stop-split)/1e6);center.append((split-start)/1e6)
                if len(elapsed)==N:break
            for obj,name,original in changes:setattr(obj,name,original)
            if len(elapsed)==N:break
    def stats(x):
        v=np.asarray(x);p50,p95,p99=np.percentile(v,[50,95,99])
        return dict(mean=v.mean(),P50=p50,P95=p95,P99=p99,max=v.max(),over20=int(sum(v>20)),over20_pct=100*np.mean(v>20))
    assert len(elapsed)==N
    p.jsonwrite(D/f'{label}.json',dict(label=label,method=method,core=core,n=N,warmup=n_warm,device='cpu',batch=1,
                end_to_end=stats(elapsed),center=stats(center),head=stats(heads),
                rss_delta_mib=rss()-initial,peak_rss_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024))
    p.write_npz(D/f'{label}_samples.npz',total_ms=elapsed,center_ms=center,head_ms=heads)


def main():
    from fixed_replay import p
    from stage_e1 import update
    D.mkdir(exist_ok=True)
    core=least_busy()
    rows={}
    statuses=json.loads((HERE/'state/progress.json').read_bytes())['method_status']
    for label,method in ARMS.items():
        path=D/f'{label}.json'
        if not path.exists() or not (D/f'{label}_samples.npz').exists():
            key=label[:2]
            if key in statuses['E5 单核延迟与内存']:statuses['E5 单核延迟与内存'][key]='运行中'
            update(f'E5 正在单核 {core} 顺序实测 {label}（{method}）',True,stage='E5',method_status=statuses)
            env=dict(os.environ,CUDA_VISIBLE_DEVICES='',WCL_BENCH_CORE=str(core))
            subprocess.run([sys.executable,'-B',__file__,label],env=env,check=True)
        rows[method]=json.loads(path.read_bytes())['end_to_end']
        key=label[:2]
        if key in statuses['E5 单核延迟与内存'] and all((D/(lab+'.json')).exists() for lab in ARMS if lab[:2]==key):
            statuses['E5 单核延迟与内存'][key]='完成'
    rows['L7']=rows['C6']
    p.jsonwrite(D/'service_latency.json',rows)


if __name__=='__main__':
    if len(sys.argv)==2:bench(sys.argv[1])
    else:main()
