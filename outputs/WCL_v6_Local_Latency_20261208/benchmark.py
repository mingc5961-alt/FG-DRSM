"""Local one-core WCL latency replay. Invoke with -B; workers run serially."""
import csv
import gc
import hashlib
import json
import os
import platform
import subprocess
import sys
from pathlib import Path
from time import perf_counter_ns
from collections import defaultdict

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = HERE.parent
STAGE = OUT / 'WCL_v5_PathB_Stage2_Loop_20261208'
THREAD_KEYS = ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMEXPR_NUM_THREADS')
for key in THREAD_KEYS:
    os.environ[key] = '1'
os.environ['PYTHONDONTWRITEBYTECODE'] = '1'
sys.dont_write_bytecode = True
import psutil

ARMS = ('KF-PS-Centered', 'Old-PS', 'KF_plan_width_natural')
SEEDS = (819974, 819975, 819976)
proc = psutil.Process()
def dump(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding='utf8')

def load_sample():
    psutil.cpu_percent()
    per_core = psutil.cpu_percent(interval=1, percpu=True)
    return dict(system_pct=psutil.cpu_percent(), by_core_pct=per_core)

def guard(event, args):
    if event == 'open':
        path, mode, flags = args
        if not flags & (os.O_CREAT | os.O_WRONLY | os.O_RDWR | os.O_TRUNC | os.O_APPEND):
            return
    elif event in ('os.mkdir', 'os.remove', 'os.rmdir', 'os.rename'):
        path = args[0]
        if event == 'os.mkdir' and Path(path).is_dir():
            return
    else:
        return
    if isinstance(path, (str, bytes)):
        p = Path(os.fsdecode(path)).resolve()
        if p.is_relative_to(ROOT) and not p.is_relative_to(HERE):
            raise PermissionError(f'Historical workspace is read-only: {p}')

def worker(arm, iteration, cpu):
    proc.cpu_affinity([cpu])
    assert proc.cpu_affinity() == [cpu] and gc.isenabled()
    sys.addaudithook(guard)
    sys.path.insert(0, str(OUT))
    from formal_service import load_service
    v6 = load_service(849)
    import pathb_edf_service as core
    import service as old
    assert Path(old.__file__).resolve() == OUT/'WCL_v5_Fix123/service.py'
    import numpy as np
    import pandas as pd
    import scipy
    from threadpoolctl import threadpool_info, threadpool_limits
    limits = threadpool_limits(limits=1)
    pools = threadpool_info()
    assert all(p['num_threads'] == 1 for p in pools)
    assert core.PS == v6.policy.arm and v6.policy.alpha == .05
    class Natural:
        def __init__(self):
            self.tracks = defaultdict(core.OnlineTrack)
            self.policy = core.cg.Policy('old', core.NAT, .05, core.config()['default_width'])
        def buy(self, uid, obs):
            tr = self.tracks[uid]
            mu, var = tr.update_kf(obs.t, obs.position)
            (plan, _), choice, c = tr.paid(obs, need_old=True, need_smooth=False, need_sources=True)
            (hold, _), = core.sign(c, plan, obs, mu, var, [self.policy])
            return core.closed.Purchase(obs.t, plan, hold, choice)
    factory = {ARMS[0]: lambda: load_service(849), ARMS[1]: lambda: old.V5Service(849), ARMS[2]: Natural}[arm]
    # Reconstruct exactly the archived EDF sequence and materialize noisy fixes before timing.
    blocks = []
    audit = []
    for seed in SEEDS:
        for scene in ('R16','M8'):
            file = ROOT/'work/local_dec02_engine/world_cache'/f'physical-v1-{seed}-{scene}.npz'
            assert file.is_file()
            w = core.closed.world_for(scene, seed)
            receipt = STAGE/'worlds'/f'{scene}-{seed}-849.csv.gz'
            tr = pd.read_csv(receipt)
            tr = tr[tr.policy == v6.policy.tag]
            assert len(tr) == 849
            expiry = [0.]*16
            origin = [0.]*16
            sequence = []
            digest = hashlib.sha256()
            for i, (tick,r) in enumerate(zip(core.closed.calendar(849), tr.itertuples())):
                uid = i if i < 16 else min(range(16),key=lambda u:(expiry[u],origin[u],u))
                end = float(core.closed.SLOTS[tick] + core.closed.COST)
                assert (uid,i,tick)==(r.uid,r.receipt,r.tick) and abs(end-r.end)<1e-12
                obs = w.observe(uid,end)
                sequence.append((uid,obs,r.prefix,r.center_hash,r.hold))
                digest.update(np.asarray([i,uid,tick,end,*obs.position,*obs.covariance.ravel()],dtype='<f8').tobytes())
                origin[uid], expiry[uid] = end, end + r.hold
            audit.append(dict(seed=seed, scene=scene, n=len(sequence), sha256=digest.hexdigest()))
            blocks.append((seed, scene, sequence))
    core.closed.world_for.cache_clear()
    del w, tr
    # Actual frozen buy() calls; wrap the three non-overlapping component boundaries only.
    parts = [0,0,0]
    def watch(obj, name, index):
        original = getattr(obj, name)
        def timed(*args, **kwargs):
            begin = perf_counter_ns()
            result = original(*args, **kwargs)
            parts[index] += perf_counter_ns() - begin
            return result
        setattr(obj, name, timed)
    watch(core.Track, 'paid', 0)
    watch(core.OnlineTrack, 'update_kf', 1)
    if arm == ARMS[1]:
        watch(old,'deadlines',2)
    else:
        watch(core,'sign',2)
    svc = factory()
    for uid, obs, *_ in blocks[0][2][:256]:
        svc.buy(uid, obs)
    del svc
    gc.collect()
    # Prefer a quiet starting window on the historical core without changing OS settings.
    pre = []
    for _ in range(12):
        sample = load_sample()
        pre.append(sample)
        if sample['system_pct'] <= 15 and sample['by_core_pct'][cpu] <= 15:
            break
    rows = []
    for seed, scene, seq in blocks:
        svc = factory()
        for i, (uid, obs, prefix, center, expected_hold) in enumerate(seq):
            parts[:] = (0,0,0)
            start = perf_counter_ns()
            issue = svc.buy(uid,obs)
            elapsed = perf_counter_ns()-start
            cen,kf,head = parts
            assert cen>0 and head>0 and ((kf==0) == (arm==ARMS[1]))
            assert 0 < sum(parts) <= elapsed and svc.tracks[uid].key.hex()==prefix
            assert core.closed.signature(issue.center)==center
            if arm==ARMS[0]:
                assert issue.hold==expected_hold
            mi = proc.memory_info()
            rows.append((iteration,arm,seed,scene,i,elapsed/1e6,cen/1e6,kf/1e6,head/1e6,(kf+head)/1e6,mi.rss/2**20))
        del svc
    post = load_sample()
    peak = proc.memory_info().peak_wset/2**20
    filename = f'r{iteration}-{arm}'
    fields = ['round','arm','seed','scene','receipt','total_ms','center_ms','kf_ms','head_ms','tube_with_kf_ms','rss_MiB']
    with (HERE/(filename+'.csv')).open('w',newline='',encoding='utf8') as f:
        wr = csv.writer(f)
        wr.writerow(fields)
        wr.writerows(rows)
    dump(HERE/(filename+'.json'),dict(arm=arm,iteration=iteration,affinity=proc.cpu_affinity(),gc_enabled=gc.isenabled(),
            pre_samples=pre,after=post,matched_input_and_center=len(rows),matched_v6_hold=len(rows) if arm==ARMS[0] else None,
            replay=audit,warmup=256,process_peak_working_set_MiB=peak,threadpools=pools,
            python=sys.version, numpy=np.__version__, scipy=scipy.__version__, pandas=pd.__version__,psutil=psutil.__version__))
    print(filename, len(rows), 'complete', flush=True)

def orchestrate():
    history = OUT/'WCL_v5_PreUnseal_Check_20261208/cpu_latency.csv'
    with history.open() as f:
        hist = next(r for r in csv.DictReader(f) if r['mode']=='chronos' and r['component']=='total')
    before = load_sample()
    allowed = proc.cpu_affinity()
    pref = int(hist['cpu_id'])
    cpu = pref if pref in allowed else min(allowed,key=lambda i:before['by_core_pct'][i])
    env = dict(cpu=json.loads((HERE/'cpu.json').read_text(encoding='utf-8-sig')),power_mode=(HERE/'power.txt').read_text(encoding='utf-8-sig').strip(),
               windows=platform.platform(),logical_cpu=cpu,affinity_allowed=allowed,thread_env={k:os.environ[k] for k in THREAD_KEYS},
               before=before,historical_chronos_total=hist, order=[],conditions='serial fresh interpreter per arm per round; default GC; same pinned core')
    dump(HERE/'runtime_env.json',env)
    for it in (1,2,3):
        order = ARMS[it-1:] + ARMS[:it-1]
        for arm in order:
            subprocess.run([sys.executable,'-B',__file__,'worker',arm,str(it),str(cpu)],check=True)
            env['order'].append(json.loads((HERE/f'r{it}-{arm}.json').read_bytes()))
            dump(HERE/'runtime_env.json',env)
    assert len({json.dumps(w['replay']) for w in env['order']})==1
    env['after'] = load_sample()
    dump(HERE/'runtime_env.json',env)
if __name__=='__main__':
    if sys.argv[1:] and sys.argv[1]=='worker':
        worker(sys.argv[2],int(sys.argv[3]),int(sys.argv[4]))
    else:
        orchestrate()
