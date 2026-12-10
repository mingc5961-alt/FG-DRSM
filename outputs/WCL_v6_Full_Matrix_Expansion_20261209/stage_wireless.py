"""Stage boundaries for radio jobs and the post-E5 latency-dependent E3A replay."""
import json
import os
import sys
import subprocess
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from fixed_replay import HERE,p,jobs
from progress_report import GROUPS
from stage_e1 import update
from wireless_matrix import run,work as world_job


def verify(filename):
    proc=subprocess.run([sys.executable,'-B',HERE.parent/'WCL_v6_Freeze_20261208/verify_freeze.py'],text=True,capture_output=True)
    dest=HERE/'hashes'/filename
    tmp=dest.with_suffix('.tmp');tmp.write_text(proc.stdout+proc.stderr);os.replace(tmp,dest)
    proc.check_returncode()
    if proc.stdout.splitlines()!=['formal_freeze.sha256: ok=49, bad=0, missing=0','formal_freeze_v6.sha256: ok=128, bad=0, missing=0']:raise ValueError(filename)


def child(file,*args,gpu=False):
    subprocess.run([sys.executable,'-B',HERE/file,*args],env=dict(os.environ,CUDA_VISIBLE_DEVICES='0' if gpu else ''),check=True)


def main(stage):
    ledger=json.loads((HERE/'state/progress.json').read_bytes())
    already=ledger['completed_stages']
    expected={'E3':'E2','E4':'E3','E5':'E4'}
    if expected[stage] not in already:raise ValueError('缺少前置阶段验收')
    verify(f'hash_before_{stage}.txt')
    states=ledger['method_status']
    for group,ids in GROUPS.items():
        if group.startswith(stage):states[group]=dict.fromkeys(ids,'排队')
    update(f'{stage} 阶段前验签通过',True,stage=stage,method_status=states)
    if stage=='E3':
        from nominal_points import prepare
        prepare()
        states['E3A 仿真闭环']=dict.fromkeys(GROUPS['E3A 仿真闭环'],'运行中')
        update('E3A 仿真 CPU 池与 L7 GPU 工作者已启动',True,method_status=states)
        # The two independent engines use disjoint caches and devices.
        gpu_job=subprocess.Popen([sys.executable,'-B',HERE/'large_closed.py','ideal'],env=dict(os.environ,CUDA_VISIBLE_DEVICES='0'))
        try:
            run('fine');run('E3A')
        except BaseException:
            gpu_job.terminate();gpu_job.wait();raise
        if gpu_job.wait():raise RuntimeError('E3 L7 GPU 工作进程中断')
        import real_link
        items=[(a,b,c,f) for a,b,c in jobs() if a in ('AMOVFLY','IDF_DS') for f in (3.4,6.7)]
        states['E3A 仿真闭环']=dict.fromkeys(GROUPS['E3A 仿真闭环'],'完成')
        states['E3A 仿真闭环']['L7']='排队'
        states['E3B 实飞链路']=dict.fromkeys(GROUPS['E3B 实飞链路'],'运行中')
        update('E3B 实飞链路重放启动',True,method_status=states)
        with ProcessPoolExecutor(int(os.environ['WCL_WORKERS'])) as pool:
            for i,_ in enumerate(pool.map(real_link.work,items,chunksize=1),1):
                if i%8==0:update(f'E3B 实飞链路 {i}/{len(items)}')
    elif stage=='E4':
        states['E4 定位预算扫描']=dict.fromkeys(GROUPS['E4 定位预算扫描'],'运行中')
        update('E4 预算扫描启动',True,method_status=states)
        run('E4')
    elif stage=='E5':
        child('cpu_benchmark.py')
    verify(f'hash_after_{stage}.txt')
    states=ledger['method_status']
    for group,ids in GROUPS.items():
        if group.startswith(stage):
            states[group]=dict.fromkeys(ids,'完成')
    if stage=='E3':states['E3A 仿真闭环']['L7']='排队'
    update(f'{stage} 阶段验签通过',True,method_status=states,completed_stages=[*already,stage])


def delay_addendum():
    if (HERE/'state/delay_complete.json').exists():return
    if 'E5' not in json.loads((HERE/'state/progress.json').read_bytes())['completed_stages']:raise RuntimeError('缺少 E5 实测数据')
    # The sensitivity addendum consumes measured delays. It runs before E6 stats.
    verify('hash_before_E3_delay_addendum.txt')
    run('delay')
    stats=json.loads((HERE/'E5/service_latency.json').read_bytes())
    jobs_paid=[('delay',(scene,seed,849,'L0',.05,1.,stats['L0']['P50']/1000,'silent'))
                for scene in p.m.SCENES for seed in range(821100,821148)]
    with ProcessPoolExecutor(int(os.environ['WCL_WORKERS'])) as pool:
        list(pool.map(world_job,jobs_paid))
    child('large_closed.py','delay',gpu=True)
    verify('hash_after_E3_delay_addendum.txt')
    ledger=json.loads((HERE/'state/progress.json').read_bytes())
    states=ledger['method_status']
    states['E3A 仿真闭环']['L7']='完成'
    update('E3A 延迟生效和实测扣费重放验收通过',True,method_status=states)
    p.jsonwrite(HERE/'state/delay_complete.json',dict(seeds=48,scenes=2,p50=True,p95=True))

if __name__=='__main__':
    if sys.argv[1]=='delay':delay_addendum()
    else:main(sys.argv[1])
