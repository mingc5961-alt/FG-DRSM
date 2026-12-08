"""Infrastructure shared by formal shards. One numerical thread per worker."""
import os
for name in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','NUMEXPR_NUM_THREADS','BLIS_NUM_THREADS'):
    os.environ[name]='1'
import hashlib,json,sys
from pathlib import Path
D=Path(__file__).resolve().parent
ROOT=D.parents[1]
os.environ['AMOVFLY_LOCAL_DIR']=str(ROOT/'datasets/multilap_audit')
sys.dont_write_bytecode=True
sys.path[:0]=[str(D.parent),str(D.parent/'WCL_v6_Freeze_20261208')]
from formal_service import load_service
from service_v6 import core
from model import truth,geometry,legacy,rc
from pathb_edf_service import np,pd,closed,cg,PS,NAT,BLIND,STRAT,OLD
LOCK=json.loads((D.parent/'WCL_v6_Freeze_20261208/formal_lock_v6.json').read_bytes())
SEEDS=range(821100,821148)
def policies(b):
    P=cg.Policy
    if b==433:
        return [P('old',PS,.05,1),P('old',PS,.05,1,'strict_dense'),P('old',BLIND,.05,1),P('old',NAT,.05,LOCK['849']['natural_width_nominal_5'])]
    return [P('old',a,r,s) for a in [PS,BLIND,STRAT,OLD] for r,s in LOCK['849']['grid_alpha_scale']]+[P('old',NAT,r,s) for r,s in core.config()['width_grid']]
class ReceiptTrack(core.OnlineTrack):
    """Expose intermediate values already computed by buy to the offline auditor."""
    def update_kf(self,t,xyz):
        self.kf_result=super().update_kf(t,xyz)
        return self.kf_result
    def paid(self,*args,**kwargs):
        self.result=super().paid(*args,**kwargs)
        return self.result
def warm():
    rc.public_bank()
    legacy.old_bank()
    cg.settings()
def jsonwrite(path,obj):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj,indent=2,allow_nan=False,ensure_ascii=False)+'\n')
    tmp.replace(path)
def csvwrite(path,frame):
    tmp=path.with_suffix('.tmp')
    frame.to_csv(tmp,index=False,compression={'method':'gzip','mtime':0} if path.suffix=='.gz' else None)
    tmp.replace(path)

class PaidSnapshot:
    def __init__(self,track,obs):
        self.track=track
        self.obs=obs
    def update_kf(self,t,xyz):
        assert t==self.obs.t and xyz is self.obs.position
        return self.track.kf_result
    def paid(self,obs,need_old,need_smooth,need_sources):
        assert obs is self.obs and need_old and not need_smooth and need_sources
        return self.track.result
