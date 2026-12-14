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

class Head:
    def __init__(self,row,scale=1.,trees=None):
        self.r=row;self.scale=scale;self.trees=trees;self.hist=defaultdict(list)
        self.name=row['method']
        self.base=Service('L2_calibrated' if self.name=='NM' else 'L0')
        self.tracks=self.base.tracks
        from sources import track_type
        if self.name!="NM":self.tracks=defaultdict(track_type(row))
        self.extra={}
    def buy(self,u,o):
        if self.name=='NM':
            v=self.base.buy(u,o)
            return p.closed.Purchase(o.t,v.center,duration(v.hold,self.scale),'NM')
        tr=self.tracks[u];mu,var=tr.update_kf(o.t,o.position)
        (plan,_),choice,c=tr.paid(o,True,False,True)
        hist=self.hist[u];hist.append((o.t,p.m.m4.direction(o.position)))
        self.extra=dict(source=p.core.group(c),donors=c['donor_count'],local=c['local_count'],span=o.t-hist[-3][0] if len(hist)>=3 else None)
        name=self.name;v=self.r['variant']
        if name=='F':
            c=mask(c,self.r['head_sources'])
            if v=='BASE' or v.startswith('GATE_'):
                (h,_),=p.core.sign(c,plan,o,mu,var,[p.cg.Policy('old',p.PS,.05,1.)])
            else:h=alternative(c,plan,o,mu,var,v)
        elif name=='KS':
            (h,_),=p.core.sign(c,plan,o,mu,var,[p.cg.Policy('old',p.STRAT,.05,1.)])
        elif name=='K':h=physical(plan,mu,var)
        elif name=='Q':
            h,details=simple(c,plan,o,physical(plan,mu,var),float(self.r['target_pct'])/100,(32,32))
            self.extra.update(details)
        elif name=='CM':h=cheng_single(plan,c,self.base.nominal['cheng'])
        elif name=='ZB':
            cold=physical(plan,mu,var) if len(hist)==1 else 0.
            h=zhang_holds(zhang_delta(hist,plan)[None],np.array([len(hist)]),np.array([cold]),self.base.zwidth)[0]
        elif name in ('DQ','CQR'):
            tree,correction=self.trees[name]
            h=tree.predict(features(c,plan,o,mu,var)[None])[0]-correction
        else:raise NotImplementedError(name)
        return p.closed.Purchase(o.t,plan,duration(h,self.scale),choice)
