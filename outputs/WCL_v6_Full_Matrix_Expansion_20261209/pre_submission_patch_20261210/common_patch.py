from functools import lru_cache
from pathlib import Path
from types import FunctionType
from concurrent.futures import ProcessPoolExecutor
import multiprocessing as mp
import hashlib
import json
import os
import numpy as np
from fixed_replay import HERE,p
from resources import workers

ROOT=Path(__file__).resolve().parent
CACHE=ROOT/'cache'
CACHE.mkdir(exist_ok=True)
PROTOCOL=json.loads((ROOT/'protocol.json').read_bytes())
original_world=p.world_for
make_world=FunctionType(original_world.__code__,dict(original_world.__globals__,__file__=str(CACHE/'engine.py')))
@lru_cache(maxsize=2)
def world(scene,seed):
    path=p.D/'module1_closed_loop/world_cache'/f'physical-v1-{seed}-{scene}.npz'
    return (original_world if path.is_file() else make_world)(scene,seed)
p.world_for=world

def pool_map(fn,jobs):
    p.warm()
    with ProcessPoolExecutor(workers(8),mp_context=mp.get_context('fork')) as pool:
        return list(pool.map(fn,jobs,chunksize=1))

def cached(stage,key,fn):
    folder=CACHE/stage
    folder.mkdir(exist_ok=True)
    path=folder/(hashlib.sha256(json.dumps(key).encode()).hexdigest()+'.json')
    if not path.exists():p.jsonwrite(path,fn())
    return json.loads(path.read_bytes())

def verify(label):
    import subprocess,sys
    result=subprocess.run([sys.executable,'-B',HERE.parent/'WCL_v6_Freeze_20261208/verify_freeze.py'],capture_output=True,text=True)
    log=ROOT/'hashes'/f'{label}.log'
    log.parent.mkdir(exist_ok=True)
    tmp=log.with_suffix('.tmp');tmp.write_text(result.stdout+result.stderr);os.replace(tmp,log)
    result.check_returncode()
    assert result.stdout.splitlines()==['formal_freeze.sha256: ok=49, bad=0, missing=0','formal_freeze_v6.sha256: ok=128, bad=0, missing=0']
