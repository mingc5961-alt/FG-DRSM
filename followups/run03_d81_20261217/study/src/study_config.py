"""Shared paths, version checks, input lookup and atomic records for WCL run03."""
import os,sys,math,io,hashlib,json,csv,time,resource,shutil,datetime,subprocess
from pathlib import Path
from collections import defaultdict,deque,Counter
from functools import lru_cache
from types import FunctionType
import numpy as np
assert sys.flags.optimize==0
P=Path(__file__).resolve().parent
N=P.parent
H=N.parents[1]
KIT=Path(os.environ['KIT'])
E=H/'src-edf/followups/run02_edf_20261215'
W=H/'assets/weights/run02_edf_20261215'
OUT=Path(os.environ['OUT'])
V6=Path(os.environ['FG_ROOT'])/'outputs/WCL_v6_Full_Matrix_Expansion_20261209'
C=N/'cache';L=N/'locks';R=N/'results';M=N/'models'
BANK=V6.parents[1]/'work/raw180/public_bank/coordinates.npy'
sys.path[:0]=[str(KIT/'tools'),str(OUT/'code')]
from check_run02 import sha,rows,SPLITS
from matrix import HIST_MS,ALL,CORE,LEVELS,PANELS
from replay_anchor import bind
import donor_windows as dw
import v2_common as v
read,write,save,digest,table=v.read,v.write,v.save,v.digest,v.table
assert read(N/'verdict.json')['pass_gate'] and read(N/'inputs.json')['files_checked']==704
assert read(N/'check.json')['fresh_EDF']=='6/6 matched' and len(rows(N/'anchor_audit.csv'))==8
assert os.environ['OPENBLAS_CORETYPE']=='Haswell' and 'X86_V4' in os.environ['NPY_DISABLE_CPU_FEATURES']
assert sha(V6/'gpu_models.py')=='9f24e2d21699a79ec4e3dce38988f2bf605111376851ebb945813eab9342bd85'
assert sha(OUT/'final_lock.json')=='38f04e3a93e7671862476dd16151d6736890b9d58fdb4e56b38ca65c1aed5143'
SEED=12072026
QKEY=read(E/'C7/audit/development_inputs.json')['calibration_keys']
GRID=[.25,.4,.55,.7,.8,.9,1.,1.15,1.4]
OLD={'C4':'C6_C4','C7':'C7'}
BASE=['F','K','NM','C4-A','C7-A']
TRAINED=[x for x in ALL if x not in BASE]
MATCH=['C4-MATCH','C7-MATCH']
WORLDS={r['name']:r for r in rows(N/'world_inputs.csv')}
assert len(WORLDS)==710
def signed(paths):return {str(p):sha(p) for p in paths}
def frozen(path,obj):
    if path.exists():
        if digest(read(path))!=digest(obj):raise ValueError('Signature conflict '+str(path))
    else:save(path,obj)
    return sha(path)
def rawsha(x):return hashlib.sha256(np.ascontiguousarray(x).tobytes()).hexdigest()
def archive(a):return W/OLD[a]/'models/FG-DSRM'/a/'cpu-retrain-001'
def mdl(arm):
    return archive(arm[:2]) if arm.endswith('-A') else M/arm
def rss():return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024
def env_model():
    import torch, gpu_models as gm
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    gm.CACHE=W/'C7/models'
    f,=(gm.CACHE/'amazon/chronos-2').glob('*/model.safetensors')
    assert f.parent.name=='29ec3766d36d6f73f0696f85560a422f50e8498c'
    assert sha(f)=='ddcda3c7508bf2528087723e98a20707cc04b7f370ae275a9fd88078ddba4f42'
    return gm
def world(panel,seed,stage):
    assert panel in PANELS
    path=v.worldfile(panel,seed)
    info=WORLDS[path.name]
    assert info['split']==stage and path.is_file() and sha(path)==info['world']
    if stage!='timing':
        start,size=SPLITS[stage]
        assert start<=seed<start+size
    w=v.world_for(panel,seed)
    assert v.stress.physical_hash(w)==info['physical'] and digest(list(w.groups))==info['groups']
    return w
def originals():
    op=read(OUT/'choices.json')
    scales={a:op[a+'.849.32x32']['scale'] for a in BASE[:3]}
    clocks={a:next(float(r['P95'])/1000 for r in rows(OUT/'latency.csv') if r['path']==a+'.32x32') for a in BASE[:3]}
    for a,sub in OLD.items():
        lock=read(E/sub/'results/test_lock.json')
        scales[a+'-A']=lock['scales'][a]
        clocks[a]=lock['clocks'][a]
    assert all(abs(t*1000-HIST_MS[k])<1e-10 for k,t in clocks.items())
    return scales,clocks
SCALES,CLOCKS=originals()
