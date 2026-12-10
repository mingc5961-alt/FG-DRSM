"""Finish the outstanding independent clocks and ACI, retaining audited shards."""
import hashlib
import json
import os
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, as_completed
from stage_e1 import update, digest
from e1_tables import aggregate
from progress_report import GROUPS
import subprocess
import sys
from fixed_replay import jobs, HERE, OUT,p
from e1_supplement import clock_scores,aci


def work(task):
    kind,scene,unit,mode=task
    folder=(OUT/'clocks'/scene/unit if kind=='C3' else OUT/'aci'/scene/unit/mode)
    receipt=folder/'receipt.json'
    version=digest(HERE/'e1_supplement.py')
    if receipt.is_file():
        cached=json.loads(receipt.read_bytes())
        if cached['version']==version and all((folder/name).is_file() and digest(folder/name)==sha for name,sha in cached['outputs'].items()):
            return task
    if kind=='C3':
        clock_scores(scene,unit)
        files=['in_phase.npz','async.npz']
    else:
        aci((scene,unit,mode))
        files=['T5b.npz']
    p.jsonwrite(receipt,dict(version=version,outputs={key:digest(folder/key) for key in files}))
    return task


def main():
    todo=list(jobs())
    if any(not (OUT/'fixed_prefix'/scene/unit/mode/'receipt.json').exists() for scene,unit,mode in todo):
        raise RuntimeError('固定评分尚未全部验收')
    tasks=[('C3',a,b,'sim_bank') for a,b in sorted({(a,b) for a,b,_ in todo})]
    tasks.extend(('T5b',*j) for j in todo)
    states={'E1 物理中心':{'C3':'运行中'},'E1 期限头':{'T5b':'运行中'}}
    update('补充 1 Hz 双时钟与在线 ACI',True,method_status=states)
    p.warm()
    with ProcessPoolExecutor(int(os.environ['WCL_WORKERS'])) as pool:
        for i,_ in enumerate(pool.map(work,tasks,chunksize=1),1):
            update(f'1 Hz 双时钟与在线 ACI 已核验 {i}/{len(tasks)}')
    update('全量固定前缀与补充分片已验收，正在汇总',True)
    with ProcessPoolExecutor(int(os.environ['WCL_WORKERS'])) as pool:
        for i,_ in enumerate(pool.map(aggregate,todo,chunksize=1),1):
            update(f'E1 单元级指标汇总 {i}/{len(todo)}')
    proc=subprocess.run([sys.executable,'-B',HERE.parent/'WCL_v6_Freeze_20261208/verify_freeze.py'],capture_output=True,text=True)
    tmp=HERE/'hashes/hash_after_E1.txt.tmp'
    tmp.write_text(proc.stdout+proc.stderr)
    os.replace(tmp,HERE/'hashes/hash_after_E1.txt')
    proc.check_returncode()
    assert proc.stdout.splitlines()==['formal_freeze.sha256: ok=49, bad=0, missing=0','formal_freeze_v6.sha256: ok=128, bad=0, missing=0']
    states={group:dict.fromkeys(ids,'完成') for group,ids in GROUPS.items() if group.startswith('E1')}
    update('E1 分片、单元级汇总与阶段后冻结验签完成',True,method_status=states,completed_stages=['E0','E1'],eta_s=None)



if __name__=='__main__':main()
