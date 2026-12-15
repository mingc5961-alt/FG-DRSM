"""Deadline heads. No future position supplied to this module."""
from binding import *
from collections import defaultdict
from revised_closed_loop import Service,cheng_single
from revised_heads import features,zhang_delta,zhang_holds
from fixed_replay import LocalOnly
from score180 import _lifetimes,_dense
from engine import angles,array_gain

def quantile(life,weights,alpha,physical):
    w=np.asarray(weights,float)
    if np.any(w<0) or not np.isfinite(w).all() or len(w)!=len(life):raise ValueError('invalid weights')
    w=w/w.max() if w.size and w.max()>0 else w
    if not w.sum():return physical,0.,True
    w=w/w.sum()
    ne=1/(w@w)
    if ne<2:return physical,ne,True
    j=np.argsort(life,kind='stable')
    return float(np.asarray(life)[j[np.searchsorted(w[j].cumsum(),alpha)]]),float(ne),False

def lifetime(centers,truth,pair=(32,32)):
    if pair==(32,32):return p.geometry(centers,truth)['life_s']
    gain=array_gain(angles(_dense(centers)),angles(truth),pair)
    return _lifetimes(10*np.log10(np.prod(pair)/gain))

def simple(c,plan,obs,k,alpha,pair):
    m=p.m.m4
    z=m.build(c,plan,'dual',obs.covariance)
    paths=[];weights=[]
    for key,mass in [('donor',z['ne'][0]*np.exp(-z['cost'][0]/p.m.reference().tau)),('local',z['nl'][0])]:
        w=np.maximum(np.nan_to_num(c[key+'_weights']),0.)
        if mass>0 and w.sum()>0:
            weights.extend(mass*w[w>0]/w.sum())
            paths.extend(c['donor_paths_bias' if key=='donor' else 'local_paths'][w>0])
    life=lifetime(np.repeat(plan[None],len(paths),axis=0),_dense(np.stack(paths)),pair) if paths else []
    h,ne,back=quantile(life,weights,alpha,k)
    return h,dict(ne=ne,fallback=back,capped=int(np.sum(np.array(life)==10)),minimum=bool(not back and h==min(life)),
                  weights=list(map(float,weights)),candidate_L=list(map(float,life)))

def duration(h,scale):return min(10.,np.floor(max(h,0)*scale*50+1e-8)/50)
def mask(c,s):
    out=c.copy()
    for key,tag in [('local','L'),('donor','E')]:
        if s=='NONE' or tag not in s:out[key+'_weights']=np.zeros_like(c[key+'_weights'])
    return out

def physical(plan,mu,var):
    return p.core.natural.holds(p.core.limit(plan[None],mu[None],var[None]),[p.core.config()['default_width']])[0,0]

def alternative(c,plan,obs,mu,var,variant):
    m=p.m.m4
    z=m.build(c,plan,'dual',obs.covariance)
    z.update(mu0=(m.direction(mu)-m.direction(plan))[None],base=p.core.dynamic(mu,var)[None])
    if variant=='COV_FULL_IMM':
        z=m.build(c,plan,'dual',obs.covariance)
    elif variant=='COV_FULL_CV':
        J=m.jac(mu)
        z['base']=((J@J.swapaxes(-1,-2))*np.maximum(0,var-var[0])[:,None,None])[None]
    elif variant not in ['NO_CROSS_FACTOR','ANCHOR_ZERO','ANCHOR_JOINTCAL']:raise NotImplementedError(variant)
    def centered(tok):
        u,_,s=m.components(tok,np.ones(len(plan)),p.m.reference().tau)
        return (s+m.outprod(u))[0]
    P=centered(dict(z,ne=np.zeros(1),nl=np.zeros(1)))
    S=centered(z)
    if variant!='NO_CROSS_FACTOR':
        delta=m.direction(c['donor_paths_bias'])-m.direction(plan)[None]
        S*=((1+c['donor_weights']@np.maximum.accumulate(m.power(delta)<m.GAIN,axis=-1))**2)[:,None,None]
    A=z['anchor'][0]
    if variant=='ANCHOR_ZERO':A=np.zeros_like(A)
    q0,q1,w=p.core.config()['coeff']['mixed'][p.PS]['0.05'][p.core.group(c)]
    if w and q1 is None:return 0.
    mat=(1-w)*q0*q0*P
    if w:mat+=w*q1*q1*S
    if variant=='ANCHOR_JOINTCAL':
        q=json.loads((D/'formula.json').read_bytes())[variant]
        mat=(A+S)*q*q;A=np.zeros_like(A)
    return m.issue_values(np.zeros((1,len(plan),2)),A[None],mat[None],1.)[0]

from tree_sources import packet_for,vector
from functools import lru_cache
import joblib
@lru_cache(None)
def weights_for(k):
 if k=='EL':return joblib.load(D/'fit/trees.joblib')
 return joblib.load(D.parent/'old_raw'/(k+'.joblib'))
@lru_cache(None)
def inner():
 return json.loads((D.parent/'inner.json').read_bytes())
def restricted(c,arm):
 if arm in ('SL','PL'):return packet_for(c,'L')
 if arm in ('SE','PE'):return packet_for(c,'E')
 if arm in ('HL','HE','H0'):return mask(c,{'HL':'L','HE':'E','H0':'NONE'}[arm])
 if arm=='BIAS0':return dict(c,donor_paths_bias=c['donor_paths'],external_with_bias=c['external'])
 return c
class Head:
 def __init__(self,row,scale=1.,trees=None):
  self.r=row;self.scale=scale;self.name=row['method'];self.arm=row.get('arm',self.name)
  self.extra={};self.j=0;self.memo=row.get('memo');self.diagnostics=row.get('diagnostics',True)
  self.base=Service('L2_calibrated' if self.name=='NM' else 'L0')
  from sources import track_type
  self.tracks=self.base.tracks if self.name=='NM' else defaultdict(track_type(row))
  if self.name in ('DQ','CQR'):
   self.src=self.arm.split('_')[1] if '_' in self.arm else 'EL'
   self.tree,self.correction=weights_for(self.src)[self.arm]
 def buy(self,u,o):
  name=self.name;arm=self.arm
  if name=='NM':
   v=self.base.buy(u,o);self.raw=v.hold
   self.extra=dict(branch='native',source=0,donors=0,local=0,bias=0.,raw=v.hold)
   return p.closed.Purchase(o.t,v.center,duration(v.hold,self.scale),'NM')
  j=self.j;self.j+=1
  tr=self.tracks[u]
  if self.memo is not None and j<len(self.memo):
   uid,t,pos,plan,choice,c,mu,var,diag,preds=self.memo[j]
   assert uid==u and t==o.t and np.array_equal(pos,o.position)
   tr.kf_result=(mu,var)
  else:
   mu,var=tr.update_kf(o.t,o.position)
   (plan,_),choice,c=tr.paid(o,True,False,True)
   preds={};diag={}
   if self.diagnostics:
    diag=dict(branch=str(choice),prefix=tr.key.hex(),span=o.t-tr.hist[-3].t if len(tr.hist)>=3 else None,
              cg=tr.cg,hg=tr.hg,bias=tr.bias,reason=tr.old_gate.reason,local_ids=[int(x) for x in tr.loc_ids],
              paired=tr.old_gate.pair_count,single=tr.old_gate.single_count)
   if self.memo is not None:self.memo.append((u,o.t,o.position,plan,choice,c,mu,var,diag,preds))
  orig=c
  if name=='F':
   c=restricted(c,arm)
   if arm in ('AS','AJ'):
    a,_,s=p.core.matrices(c,plan,o.covariance,mu,var,True)
    q=inner()[arm][p.core.group(c)]
    if arm=='AJ':s=a+s;a=np.zeros_like(a)
    h=p.m.m4.issue_values(np.zeros((1,len(plan),2)),a[None],s[None],q)[0]
   elif arm in ('A0','NC'):h=alternative(c,plan,o,mu,var,{'A0':'ANCHOR_ZERO','NC':'NO_CROSS_FACTOR'}[arm])
   else:(h,_),=p.core.sign(c,plan,o,mu,var,[p.cg.Policy('old',p.PS,.05,1.)])
  elif name=='KS':(h,_),=p.core.sign(c,plan,o,mu,var,[p.cg.Policy('old',p.STRAT,.05,1.)])
  elif name=='K':h=physical(plan,mu,var)
  elif name=='Q':h,details=simple(c,plan,o,physical(plan,mu,var),.015,(32,32))
  elif name in ('DQ','CQR'):
   c=packet_for(c,self.src)
   if self.src not in preds:preds[self.src]=self.tree.predict(features(c,plan,o,mu,var)[None])[0]
   h=preds[self.src]-self.correction
  else:raise ValueError(name)
  self.raw=h
  if self.diagnostics:
   self.extra=dict(diag,raw=h,source=p.core.group(c),donors=int(c['donor_count']),local=int(c['local_count']),
     ids=c['donor_ids'].tolist(),dw=c['donor_weights'].tolist(),lw=c['local_weights'].tolist(),
     bias_used=0 if arm in ('BIAS0','PL','PE','SL','SE') or arm.endswith(('_E','_0','_L')) else diag['bias'])
   if name=='Q':self.extra.update(details)
   if self.r.get('sample'):
    self.extra['paths']=[np.nan_to_num(x).tolist() for x in (plan,c['local_paths'],c['donor_paths_bias'])]
  return p.closed.Purchase(o.t,plan,duration(h,self.scale),choice)
