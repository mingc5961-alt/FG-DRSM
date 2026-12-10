"""Single-GPU E2 runner with checkpoint- and calibration-bound prediction shards."""
import gc
import hashlib
import json
import os
import sys
import subprocess
from pathlib import Path
from collections import defaultdict
from deep_training import simulation_samples,development_samples,train_or_load,model_for,checkpoint,fingerprint
from deep_replay import HERE,DEEP,p,ARMS,adaptive_units,score,calibrate_head
from fixed_replay import jobs
from stage_e1 import update
from progress_report import GROUPS
from gpu_models import torch


def verify(name):
    proc=subprocess.run([sys.executable,'-B',HERE.parent/'WCL_v6_Freeze_20261208/verify_freeze.py'],capture_output=True,text=True)
    tmp=HERE/'hashes'/(name+'.tmp')
    tmp.write_text(proc.stdout+proc.stderr);os.replace(tmp,HERE/'hashes'/name)
    proc.check_returncode()
    if proc.stdout.splitlines()!=['formal_freeze.sha256: ok=49, bad=0, missing=0','formal_freeze_v6.sha256: ok=128, bad=0, missing=0']:
        raise ValueError(name)


def accepted_index(arm,version):
    index=DEEP/arm/'index.json'
    if not index.is_file():return False
    rows=json.loads(index.read_bytes())
    if {(r['scene'],r['unit'],r['protocol']) for r in rows}!=set(jobs()):return False
    for path in {DEEP/r['shard'] for r in rows}:
        receipt=path.with_suffix('.json')
        head=path.parents[2]/'calibration.json'
        if not all(f.is_file() for f in (path,receipt,head)):return False
        if json.loads(head.read_bytes()).get('version')!=version:return False
        stamp=json.loads(receipt.read_bytes())
        if stamp.get('calibration')!=fingerprint(head) or stamp.get('sha256')!=fingerprint(path):return False
    return True


def main():
    # The imported frozen CPU evaluator sets its own process mask during import.
    os.environ["CUDA_VISIBLE_DEVICES"]="0"
    ledger=json.loads((HERE/'state/progress.json').read_bytes())
    if 'E1' not in ledger['completed_stages']:raise ValueError('E1 阶段尚未验收')
    if not torch.cuda.is_available():raise RuntimeError('E2 需要 cuda:0')
    verify('hash_before_E2.txt')
    states=ledger['method_status']
    states.setdefault('E2 深度与基础模型',dict.fromkeys(ARMS,'排队'))
    update('E2 正在准备开发训练样本',True,stage='E2',method_status=states)
    DEEP.mkdir(exist_ok=True)
    torch.set_num_threads(1);device='cuda:0'
    sim=simulation_samples();dev=development_samples()
    version=hashlib.sha256(b''.join((HERE/f).read_bytes() for f in ('deep_training.py','deep_replay.py','gpu_models.py'))).hexdigest()
    for arm in ARMS:
        if states['E2 深度与基础模型'].get(arm)=='完成' and accepted_index(arm,version):continue
        if arm=='C8':
            import numpy as np
            import deep_replay
            from tabpfn_runtime import center
            from gpu_models import tabpfn_center
            # Validate the optimized checkpoint path on disjoint synthetic inputs.
            errors=[]
            for length in (2,7,4):
                t=np.arange(length)*1.7;x=np.stack([np.sin(t),t*t,np.cos(t)],1)
                expected=tabpfn_center(t,x,device);actual=center(t,x,device)
                np.testing.assert_array_equal(expected,actual);errors.append(float(abs(actual-expected).max()))
            p.jsonwrite(HERE/'state/tabpfn_weight_reuse.json',dict(device=device,max_abs=max(errors),lengths=[2,7,4]))
            deep_replay.tabpfn_center=center
        states['E2 深度与基础模型'][arm]='运行中'
        groups=defaultdict(list)
        for scene,unit,mode in jobs():
            # Stateless predictors share zero-shot outputs across all bank views.
            base_mode=mode if arm=='C9' else 'sim_bank'
            groups['sim',()].append((scene,unit,base_mode))
            if arm in ('C4','C5','C7'):
                donors=tuple(sorted(adaptive_units(scene,unit,mode)))
                if donors:groups[scene,donors].append((scene,unit,mode))
        cases=sum(len(set(g)) for g in groups.values());done=0
        index={}
        for (domain,donors),cases_group in groups.items():
            update(f'E2 {arm} 训练或载入模型，已验收 {done}/{cases} 个预测分片',True,method_status=states)
            if arm in ('C4','C5','C7'):
                model=train_or_load(arm,sim,dev,domain,donors)
                weight=checkpoint(arm,domain,donors);tag=weight.parent.name
                model_sha=fingerprint(weight)
            else:
                model=model_for('C6',device) if arm in ('C6','C9') else None
                from gpu_models import CACHE
                base=next((CACHE/('amazon/chronos-2' if arm!='C8' else 'Prior-Labs/TabPFN-v2-reg')).glob('*/*'+('safetensors' if arm!='C8' else 'ckpt')))
                tag=base.parent.name;model_sha=fingerprint(base)
            folder=DEEP/arm/tag;folder.mkdir(parents=True,exist_ok=True)
            file=folder/'calibration.json'
            meta=json.loads(file.read_bytes()) if file.exists() else {}
            if meta.get('version')!=version or meta.get('weight_sha256')!=model_sha:
                meta=dict(version=version,weight_sha256=model_sha,**calibrate_head(arm,model,device))
                p.jsonwrite(file,meta)
            source=digest_head=fingerprint(file)
            for scene,unit,mode in sorted(set(cases_group)):
                path=folder/scene/unit/(mode+'.npz')
                receipt=path.with_suffix('.json')
                stamp=json.loads(receipt.read_bytes()) if receipt.exists() else {}
                if not (path.exists() and stamp.get('calibration')==source and stamp.get('sha256')==fingerprint(path)):
                    score(arm,model,meta,scene,unit,mode,device,path)
                    p.jsonwrite(receipt,dict(calibration=digest_head,sha256=fingerprint(path)))
                index[scene,unit,mode,tag]=str(path.relative_to(DEEP))
                done+=1
                update(f'E2 {arm} 已验收 {done}/{cases} 个预测分片',method_status=states)
            del model;gc.collect();torch.cuda.empty_cache()
        # Explicit mapping of every bank condition to its reusable zero-shot and adapted shard.
        entries=[]
        for scene,unit,mode in jobs():
            paired=[(key[-1],value) for key,value in index.items() if key[:2]==(scene,unit) and key[2] in (mode,'sim_bank')]
            # C9 uses its own bank-specific center output.
            if arm=='C9':paired=[(key[-1],value) for key,value in index.items() if key[:3]==(scene,unit,mode)]
            for tag,value in paired:entries.append(dict(scene=scene,unit=unit,protocol=mode,checkpoint=tag,shard=value))
        p.jsonwrite(DEEP/arm/'index.json',entries)
        states['E2 深度与基础模型'][arm]='完成'
    verify('hash_after_E2.txt')
    update('E2 GPU 预测与校准完成',True,method_status=states,completed_stages=['E0','E1','E2'])


if __name__=='__main__':
    try:main()
    except Exception as error:
        update(f'E2 中断：{error}',True)
        raise
