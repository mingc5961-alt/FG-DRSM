from pathlib import Path
import sys,os,subprocess,hashlib,json
from types import FunctionType
for k in ['OPENBLAS','OMP','BLIS','MKL','NUMEXPR']:os.environ[k+'_NUM_THREADS']='1'
D=Path(__file__).resolve().parent
ROOT=Path(os.environ.get('FG_ROOT',D.parents[1]/'source')).resolve()
HEAD='7442228dea195529ba0b2984bee2bf831d4e8eca'
if subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()!=HEAD:raise RuntimeError('wrong HEAD')
M=ROOT/'outputs/WCL_v6_Full_Matrix_Expansion_20261209'
T=M/'tables_csv'
sys.path.insert(0,str(M))
from fixed_replay import p,PROTOCOLS,ORIG_LOGS,data_and_bank,SIM_BANK
import engine
from latency_replay import sensing_starts,run_edf
from score180 import _dense
import numpy as np,pandas as pd
world_for=FunctionType(engine.world_for.__wrapped__.__code__,dict(vars(engine),__file__=str(D/'engine.py')))
def sha(path):
    with open(path,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
