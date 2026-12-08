"""Online KF state and the four stage-2 policies. No trajectory truth in issuance."""
import os,sys,json,hashlib
from pathlib import Path
from functools import lru_cache
from types import FunctionType
D=Path(__file__).resolve().parent
F=D.parent/'WCL_v5_Fix123'
B=D.parent/'WCL_v5_PathB_KFBase_20261208'
PRE=D.parent/'WCL_v5_PreUnseal_Check_20261208'
os.environ['MPLCONFIGDIR']=str(D/'.mplconfig')
sys.path.insert(0,str(F))
import closed_grid as cg
from model import np,m4,Track,closed,H,CAL,SETTINGS,TEST,SCENES,group,reference
assert tuple(TEST)==tuple(range(819974,819979))
sys.path.insert(0,str(PRE.parents[1]/'work/wcl_baseline_pilot/tube'))
import kf_natural as natural
import pandas as pd
PS='KF-PS-Centered'
BLIND='KF-Base-Blind'
STRAT='KF-Base-Strat'
NAT='KF_plan_width_natural'
OLD='Old-PS'
FIT=json.loads((B/'fit.json').read_bytes())
Q=FIT['kf_q']
WIDTH=np.r_[0.,np.geomspace(.0625,16.,49),np.inf]
def sha(path):
    with open(path,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

# Cache the invariant UPA table, retaining the original directional_limit arithmetic.
az=np.arange(32)*2*np.pi/32
radius=natural.power_radius(az)
def cached_radius(theta):
    np.testing.assert_array_equal(theta,az)
    return radius
limit=FunctionType(natural.directional_limit.__code__,dict(natural.directional_limit.__globals__,power_radius=cached_radius))
class OnlineTrack(Track):
    cv=None
    def update_kf(self,t,xyz):
        if self.cv is None:
            x=np.stack([xyz,np.zeros(3)]);p=np.diag([1.,100.])
        else:
            prev,x,p=self.cv;dt=t-prev
            assert dt>0
            transition=np.array([[1.,dt],[0,1.]])
            x=transition@x
            p=transition@p@transition.T+Q*np.array([[dt**3/3,dt**2/2],[dt**2/2,dt]])
            gain=p[:,0]/(p[0,0]+1)
            x+=gain[:,None]*(xyz-x[0]);p-=np.outer(gain,p[0].copy())
        self.cv=(t,x,p)
        return xyz+H[:,None]*x[1],1+2*H*abs(p[0,1])+H**2*p[1,1]+Q*H**3/3
def dynamic(mu,var):
    uv=m4.direction(mu)
    return (np.eye(2)-m4.outprod(uv))*(np.maximum(var-var[0],0)/np.linalg.norm(mu,axis=-1)**2)[:,None,None]
def matrices(c,plan,R,mu,var,route):
    z=m4.build(c,plan,'dual' if route else 'physical',R)
    z.update(mu0=(m4.direction(mu)-m4.direction(plan))[None],base=dynamic(mu,var)[None])
    def centered(tok):
        u,_,s=m4.components(tok,np.ones(len(H)),reference().tau)
        return (s+m4.outprod(u))[0]
    P=centered(dict(z,ne=np.zeros(1),nl=np.zeros(1)))
    S=None
    if route:
        delta=m4.direction(c['donor_paths_bias'])-m4.direction(plan)[None]
        frac=c['donor_weights']@np.maximum.accumulate(m4.power(delta)<m4.GAIN,axis=-1)
        S=centered(z)*((1+frac)**2)[:,None,None]
    return z['anchor'][0],P,S
@lru_cache(None)
def config():return json.loads((D/'calibration.json').read_bytes())
def policies(budget):
    pol=cg.Policy
    if budget==433:
        return [pol('old',arm,a,1) for arm in (PS,BLIND) for a in (.03,.05)]+[pol('old',PS,.05,1,'strict_dense'),pol('old',NAT,.05,config()['default_width'])]
    assert budget==849
    return [pol('old',arm,a,k) for arm in (PS,BLIND,STRAT) for a,k in SETTINGS]+[pol('old',NAT,a,k) for a,k in config()['width_grid']]
def sign(c,plan,obs,mu,var,labels):
    src=group(c);by={};wmap={}
    tubes=[p for p in labels if p.arm!=NAT]
    if tubes:
        A,P,S=matrices(c,plan,obs.covariance,mu,var,any(p.arm==PS for p in tubes))
        ms=[];keys=[]
        for p in tubes:
            k=(p.arm,p.alpha,p.calibration)
            if k in wmap:continue
            q0,q1,w=config()['coeff'][p.calibration][p.arm][str(p.alpha)][src]
            wmap[k]=w
            if q1 is None and w:
                by[k]=0.;continue
            mat=(1-w)*q0*q0*P
            if w:mat=mat+w*q1*q1*(S if p.arm==PS else P)
            ms.append(mat);keys.append(k)
        if ms:
            ds=m4.issue_values(np.zeros((len(ms),len(H),2)),np.broadcast_to(A,(len(ms),*A.shape)),np.stack(ms),1.)
            by.update(zip(keys,ds))
    natural_p=sorted((p for p in labels if p.arm==NAT),key=lambda p:p.scale)
    if natural_p:
        ds=natural.holds(limit(plan[None],mu[None],var[None]),[p.scale for p in natural_p])[:,0]
        nd=dict(zip(natural_p,ds))
    return [(nd[p],0.) if p.arm==NAT else (min(10,np.floor(by[p.arm,p.alpha,p.calibration]*p.scale*50+1e-8)/50),wmap[p.arm,p.alpha,p.calibration]) for p in labels]

