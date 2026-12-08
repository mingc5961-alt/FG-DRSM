"""Causal RC-Tube Plan A. Offline fit and online issuance share this module."""
import json
from functools import lru_cache
from pathlib import Path
import numpy as np
from scipy.optimize import minimize_scalar

AGES=np.arange(21)*.5
ARMS=('physical','external','local','dual','physical_blind')
ANCHOR_C2=-2*np.log(.001)  # fixed 99.9% 2D Gaussian measurement ellipse, independent of q
GAIN=10**(-.3)

def direction(p):
    return p[...,1:]/np.maximum(np.linalg.norm(p,axis=-1,keepdims=True),1e-9)

def jac(p):
    r=np.linalg.norm(p,axis=-1)
    u=p/r[...,None]
    return (np.eye(3)[1:]-u[...,1:,None]*u[...,None,:])/r[...,None,None]

def sensor_covariance(p):
    """Reconstruct repository World.observe Cartesian covariance using paid coordinates alone."""
    p=np.asarray(p)
    r=np.linalg.norm(p,axis=-1)
    az=np.arctan2(p[...,1],p[...,0]);el=np.arctan2(p[...,2],np.linalg.norm(p[...,:2],axis=-1))
    s,c=np.sin(az),np.cos(az);v,w=np.sin(el),np.cos(el)
    j=np.stack([np.stack([w*c,-r*w*s,-r*v*c],axis=-1),np.stack([w*s,r*w*c,-r*v*s],axis=-1),
                np.stack([v,np.zeros_like(r),r*w],axis=-1)],axis=-2)
    return (j*np.array([1.,np.deg2rad(.1)**2,np.deg2rad(.1)**2]))@j.swapaxes(-1,-2)

def matrix_fn(a,func):
    val,vec=np.linalg.eigh((a+a.swapaxes(-1,-2))/2)
    return (vec*func(val)[...,None,:])@vec.swapaxes(-1,-2)

def outprod(a):
    return a[...,None]*a[...,None,:]

def moments(paths,weights,center):
    delta=direction(np.nan_to_num(paths))-direction(center)[:,None]
    w=np.maximum(np.nan_to_num(weights),0.)
    weight=w/np.maximum(w.sum(1,keepdims=True),1e-15)
    return (np.einsum('nk,nkhi->nhi',weight,delta),
            np.einsum('nk,nkhij->nhij',weight,outprod(delta)),
            np.divide(1.,(weight**2).sum(1),out=np.zeros(len(w)),where=w.sum(1)>0))

def build(candidate,center,mode='dual',observation_covariance=None,station=None):
    """Build source moments; accepts a single packet or batched packets, returns a homogeneous token."""
    if mode not in ARMS:raise ValueError(mode)
    c=np.asarray(center,float)
    single=c.ndim==2
    if single:c=c[None]
    def get(k):
        a=np.asarray(candidate[k]);return a[None] if single else a
    origin=np.zeros(3) if station is None else np.asarray(station)
    c=c-origin; n=get('native')-origin
    p=get('cov')
    j=jac(n)
    R=sensor_covariance(n[:,0]) if observation_covariance is None else np.asarray(observation_covariance,float)
    if R.ndim==2:R=np.broadcast_to(R,(len(c),3,3))
    a=ANCHOR_C2*(j@R[:,None]@j.swapaxes(-1,-2))
    base=matrix_fn(j@(p-p[:,:1])@j.swapaxes(-1,-2),lambda v:np.maximum(v,0))
    m=direction(n)-direction(c)
    counts=(np.zeros(len(c),int) if mode=='physical_blind' else
            (get('donor_count')>0).astype(int)+(get('local_count')>0).astype(int))
    e=mode in ('external','dual');l=mode in ('local','dual')
    if e:
        em,e2,ne=moments(get('donor_paths_bias')-origin,get('donor_weights'),c)
        costs=np.where(get('donor_weights')>0,get('donor_costs'),np.inf).min(axis=1)
    else:
        em=e2=0.;ne=np.zeros(len(c));costs=np.full(len(c),np.inf)
    if l:lm,l2,nl=moments(get('local_paths')-origin,get('local_weights'),c)
    else:lm=l2=0.;nl=np.zeros(len(c))
    return dict(mode=mode,mask=counts,single=single,anchor=a,mu0=m,base=base,mu_e=em,e2=e2,
                ne=ne,cost=costs,mu_l=lm,l2=l2,nl=nl)

def components(z,profile,tau):
    # One physical prior strength = eight well-matched, equally weighted donor flights.
    e=z['ne']*np.exp(-z['cost']/tau)/8
    l=z['nl']/8
    denom=1+e+l
    e=e[:,None,None];l=l[:,None,None]
    mu=(z['mu0']+e*z['mu_e']+l*z['mu_l'])/denom[:,None,None]
    s=(z['base']+outprod(z['mu0'])+e[...,None]*z['e2']+l[...,None]*z['l2'])/denom[:,None,None,None]-outprod(mu)
    s=matrix_fn(s,lambda v:np.maximum(v,1e-12))*(np.asarray(profile)**2)[None,:,None,None]
    s[:,0]=0
    mu[:,0]=0
    return mu,z['anchor'],s

def knot_scores(error,mu,a,s):
    """Smallest nonnegative q such that (e-mu)(e-mu)' <= A + q² S, per knot."""
    d=outprod(error-mu)-a
    inv=matrix_fn(s[:,1:],lambda v:1/np.sqrt(np.maximum(v,1e-16)))
    q=np.zeros(error.shape[:2])
    q[:,1:]=np.sqrt(np.maximum(0,np.linalg.eigvalsh(inv@d[:,1:]@inv)[...,-1]))
    q[:,0]=np.where(np.linalg.eigvalsh(d[:,0])[...,-1]>1e-13,np.inf,0.)
    return q

class Calibration:
    def __init__(self,profile,tau,scores):
        self.profile=np.asarray(profile);self.tau=float(tau)
        self.scores={arm:{int(k):np.sort(np.asarray(v,float)) for k,v in by.items()} for arm,by in scores.items()}
        self.cache={}
    @classmethod
    def load(cls,path):
        data=json.loads(Path(path).read_text(encoding='utf8'))
        return cls(data['profile'],data['tau'],data['scores'])
    def save(self,path):
        # Store infinite un-coverable prefix scores as the string "inf", valid standard JSON.
        scores={a:{k:[float(v) if np.isfinite(v) else 'inf' for v in s] for k,s in d.items()}
                for a,d in self.scores.items()}
        Path(path).write_text(json.dumps(dict(profile=self.profile.tolist(),tau=self.tau,scores=scores),
                                       allow_nan=False,indent=1),encoding='utf8')
    def threshold(self,method,support,alpha=.05):
        if not 0<alpha<1:raise ValueError('alpha must lie in (0,1)')
        key=(method,int(support),float(alpha))
        if key in self.cache:return self.cache[key]
        bank=self.scores[method]; strata=[[0],[1],[2]]
        def size(group):return sum(len(bank[k]) for k in group)
        def rank(n):return int(np.ceil((n+1)*(1-alpha)-1e-12))
        if method=='physical_blind':strata=[[0,1,2]]
        # Deterministic adjacent-layer coarsening based only on counts. Preserve the no-source
        # stratum if all strata have enough rank support; never interpolate an unobserved tail.
        while len(strata)>1 and any(rank(size(g))>size(g) for g in strata):
            i=min((i for i,g in enumerate(strata) if rank(size(g))>size(g)),key=lambda i:(size(strata[i]),i))
            j=min((j for j in (i-1,i+1) if 0<=j<len(strata)),key=lambda j:(size(strata[j]),j))
            lo,hi=sorted((i,j));strata[lo:hi+1]=[strata[lo]+strata[hi]]
        group=next(g for g in strata if int(support) in g)
        vals=np.sort(np.concatenate([bank[k] for k in group]))
        k=rank(len(vals));q=float(vals[k-1]) if 0<k<=len(vals) else np.inf
        ans=(q,tuple(group),len(vals),k)
        self.cache[key]=ans
        return ans

def power(p):
    return np.prod((np.sinc(16*p)/np.sinc(p/2))**2,axis=-1)

@lru_cache(None)
def hull(k):
    angles=np.arange(k)*(2*np.pi/k)
    rays=np.stack((np.cos(angles),np.sin(angles)),axis=1)
    lo=np.zeros(k);hi=np.full(k,.04)
    for _ in range(44):
        mid=(lo+hi)/2;inside=power(mid[:,None]*rays)>=GAIN
        lo=np.where(inside,mid,lo);hi=np.where(inside,hi,mid)
    vertex=((hi+lo)/2)[:,None]*rays
    edge=np.roll(vertex,-1,axis=0)-vertex
    inner=np.stack((edge[:,1],-edge[:,0]),axis=1);inner/=np.linalg.norm(inner,axis=1,keepdims=True)
    # Analytic gradient of the log array response. Poles at the axis have zero derivative.
    x=vertex; grad=np.zeros_like(x); active=np.abs(x)>1e-10
    grad[active]=2*(16*np.pi/np.tan(16*np.pi*x[active])-.5*np.pi/np.tan(.5*np.pi*x[active]))
    tang=-grad/np.linalg.norm(grad,axis=1,keepdims=True)
    return inner,(vertex*inner).sum(1),tang,(vertex*tang).sum(1)

def _outside(mu,root,polygon_only=False):
    shp=mu.shape[:-1];mu=mu.reshape(-1,2);root=root.reshape(-1,2,2)
    def margin(m,r,n,b):
        return (m@n.T+np.linalg.norm(r.swapaxes(-1,-2)@n.T,axis=1)-b).max(1)
    inner,b,outer,bo=hull(64)
    far=margin(mu,root,inner,b)>0
    if polygon_only:return far.reshape(shp)
    result=far.copy()
    ids=np.flatnonzero(far)
    if len(ids):
        possible=ids[margin(mu[ids],root[ids],outer,bo)<=1e-13]
        for count in (256,1024):
            if not len(possible):break
            i,b,o,bo=hull(count)
            inner_fail=margin(mu[possible],root[possible],i,b)>0
            result[possible[~inner_fail]]=False
            possible=possible[inner_fail]
            possible=possible[margin(mu[possible],root[possible],o,bo)<=1e-13]
        # Residual ambiguity is at the numerical contour; minimize exact UPA power over
        # each sampled local minimum of the ellipse boundary. This is triggered rarely.
        for ix in possible:
            angles=np.arange(96)*2*np.pi/96
            def gain(t):
                x=np.stack((np.cos(t),np.sin(t)),axis=-1)@root[ix].T+mu[ix]
                return power(x)
            g=gain(angles)
            candidates=np.flatnonzero((g<=np.roll(g,1))&(g<=np.roll(g,-1)))
            best=min(minimize_scalar(gain,bounds=(angles[j]-2*np.pi/96,angles[j]+2*np.pi/96),
                                     method='bounded',options={'xatol':1e-12}).fun for j in candidates)
            result[ix]=best<GAIN
    return result.reshape(shp)

def issue_values(mu,a,s,q,polygon_only=False):
    """First exact 3 dB boundary contact, conservatively signed to the previous 20 ms probe."""
    q=np.broadcast_to(np.asarray(q,float),(len(mu),))
    d=np.zeros(len(mu));ids=np.flatnonzero(np.isfinite(q))
    for start in range(0,len(ids),128):
        ii=ids[start:start+128];m=mu[ii]
        root=matrix_fn(a[ii]+q[ii,None,None,None]**2*s[ii],lambda v:np.sqrt(np.maximum(v,0)))
        bad=_outside(m,root,polygon_only); k=bad.argmax(1)
        d[ii[~bad.any(1)]]=10.
        js=np.flatnonzero(bad.any(1)&(k>0))
        if not len(js):continue
        h=k[js]-1; lo=np.zeros(len(js),int);hi=np.full(len(js),25)
        # The exact UPA main-lobe superlevel set is convex. Under affine (mu,root)
        # interpolation any interval with both endpoint ellipses inside stays inside.
        # Within the first unsafe interval, safety ends at one boundary.
        while (hi-lo>1).any():
            mid=(lo+hi)//2;f=mid[:,None]/25
            m0=m[js,h]*(1-f)+m[js,h+1]*f
            r0=root[js,h]*(1-f[...,None])+root[js,h+1]*f[...,None]
            fail=_outside(m0,r0,polygon_only);hi=np.where(fail,mid,hi);lo=np.where(fail,lo,mid)
        d[ii[js]]=(25*h+lo)/50
    return d

def issue_one(token,calibration,alpha=.05):
    mu,a,s=components(token,calibration.profile,calibration.tau)
    q=[calibration.threshold(token['mode'],g,alpha)[0] for g in token['mask']]
    d=issue_values(mu,a,s,q)
    return float(d[0]) if token['single'] else d

class GeoState:
    def __init__(self,calibration):self.calibration=calibration
    def prepare(self,t,xyz,uid,candidate,center,mode='dual',observation_covariance=None):
        np.testing.assert_allclose(candidate['native'][0],xyz,atol=1e-7)
        return build(candidate,center,mode,observation_covariance)
    def issue(self,token,alpha=.05):return issue_one(token,self.calibration,alpha)
    def deadline(self,t,xyz,uid,candidate,center,mode='dual',alpha=.05,observation_covariance=None):
        return self.issue(self.prepare(t,xyz,uid,candidate,center,mode,observation_covariance),alpha)
