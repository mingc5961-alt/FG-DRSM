"""Closed-loop services for the revised geometry, tree and activation-delay comparisons."""
import json
from collections import defaultdict
from functools import lru_cache
from types import SimpleNamespace
import numpy as np
from revised_heads import HERE,p,features,zhang_delta,zhang_holds
from fixed_replay import CAL,LocalOnly,cheng_grid,models,memory_mask
from fine_grid import signer,ALPHA,SCALES
from latency_replay import run_edf


class Service:
    def __init__(self,method,alpha=.05,scale=1.,foundation=None):
        self.method,self.alpha,self.scale=method,alpha,scale
        cls=LocalOnly if method=='L9' else p.NoLocal if method=='L10' else p.ReceiptTrack
        self.tracks=defaultdict(cls)
        self.history=defaultdict(list)
        self.sign=signer() if alpha==ALPHA else p.core.sign
        self.foundation=foundation
        self.nominal=json.loads((CAL/'nominal_points.json').read_bytes())[str(.03 if alpha==.03 else .05)]
        self.zwidth=self.nominal['zhang']

    def buy(self,u,obs):
        tr=self.tracks[u]
        mu,var=tr.update_kf(obs.t,obs.position)
        method=self.method
        native=method.startswith(('L2','L3_native','L4_native','L6_native'))
        if native:
            x,cov,w=p.rc.update_posterior(tr.post,obs.t,obs.position);tr.post=(obs.t,x,cov,w)
            plan,pcov=p.m.forecast(x,cov,w,obs.position)
            c=dict(native=plan,cov=pcov,local_count=0,donor_count=0)
        else:
            (plan,_),_,c=tr.paid(obs,True,False,True)
        hist=self.history[u]
        hist.append(obs)
        if method=='L7':
            if self.foundation is None:raise ValueError('L7 requires a fitted foundation center and calibrated head')
            plan,h=self.foundation(hist)
        elif method.startswith('L3'):
            width=self.nominal['cheng']
            # Scale operates on the calibrated geometric radius before testing the UPA limit.
            h=cheng_single(plan,c,width*self.scale)
        elif method.startswith('L4'):
            delta=zhang_delta([(o.t,p.m.m4.direction(o.position)) for o in hist[-3:]],plan)
            cold=0.
            if len(hist)==1:
                cold=p.core.natural.holds(p.core.limit(plan[None],mu[None],var[None]),[p.core.config()['default_width']])[0,0]
            h=zhang_holds(delta[None],np.array([len(hist)]),np.array([cold]),self.zwidth*self.scale)[0]
        elif method.startswith('L5'):
            m=models();key='cqr' if 'CQR' in method else 'direct'
            x=features(c,plan,obs,mu,var)[None]
            y=m[key].predict(x)[0]
            if key=='cqr':y-=self.nominal['cqr_subtract_s'][str(p.core.group(c))]
            else:y*=self.nominal['direct_scale']
            h=min(10.,np.floor(np.clip(y,0,10)*self.scale*50+1e-8)/50)
        elif method in ('L1','L2_natural'):
            width=p.core.config()['width3' if self.alpha==.03 else 'default_width']*self.scale
            h=p.core.natural.holds(p.core.limit(plan[None],mu[None],var[None]),[width])[0,0]
        else:
            head=p.BLIND if native else p.STRAT if method=='L8' else p.PS
            if method in ('L9','L10'):c=memory_mask(c,method=='L9')
            pol=p.cg.Policy('old',head,self.alpha,self.scale)
            (h,_),=self.sign(c,plan,obs,mu,var,[pol])
        return p.closed.Purchase(obs.t,plan,float(h),method)


def cheng_single(plan,c,width):
    # Exactly the same width test as the batched evaluation, with an arbitrary scalar.
    from fixed_replay import cheng_quant
    from routeclock.radio import Radio
    widths=p.m.legacy.angular_widths(c['native'][None],c['cov'][None])[0]
    azel=p.angles(plan)
    theta=np.hypot(widths[:,0]*np.cos(azel[:,1]),widths[:,1])
    sigma=np.maximum(.1,np.linalg.norm(plan,axis=1)*np.tan(np.clip(theta,0,np.pi/3)))
    lo=np.zeros(len(plan));hi=np.full(len(plan),.4)
    for _ in range(15):
        mid=(lo+hi)/2
        da=np.arcsin(np.clip(np.sin(mid)/np.maximum(np.cos(azel[:,1]),1e-9),0,1))
        da=np.where(mid>=np.pi/2-np.abs(azel[:,1]),np.pi,da)
        ok=Radio.worst_losses(None,azel,np.column_stack([da,mid]),(32,32))<=3
        lo=np.where(ok,mid,lo);hi=np.where(ok,hi,mid)
    h=np.arange(501)/25;k=np.minimum(h.astype(int),19);f=h-k
    def interp(v):return v[k]*(1-f)+v[k+1]*f
    failed=interp(np.linalg.norm(plan,axis=1)*np.tan(lo))/np.maximum(interp(sigma*cheng_quant()),1e-9)<width
    return max(0,failed.argmax()-1)/50 if failed.any() else 10.


def simulate(scene,seed,budget,method,alpha,scale,delay_s=0.,transition='old',foundation=None):
    svc=Service(method,alpha,scale,foundation)
    world=p.world_for(scene,seed)
    records,rates=run_edf(world,seed,budget,svc.buy,delay_s,transition,round_robin=method.startswith('L6'))
    scored=[(u,t,r) for u,t,r,_ in records if t+10<=180.]
    life=p.geometry(np.array([r.center for _,_,r in scored]),np.stack([p.truth(world,u,t,np.arange(501)*.02) for u,t,_ in scored]))['life_s']
    holds=np.array([r.hold for _,_,r in scored])
    breakdown={}
    if method.startswith('L4'):
        order=defaultdict(int);orders=[]
        for u,_,_ in scored:
            order[u]+=1
            orders.append(order[u])
        for label,mask in [('order1',np.array(orders)==1),('order2',np.array(orders)==2),('order3plus',np.array(orders)>=3)]:
            breakdown[label+'_n']=int(mask.sum())
            if mask.any():
                breakdown[label+'_risk_pct']=100*(holds[mask]>life[mask]+1e-8).mean()
                breakdown[label+'_effective_s']=np.minimum(holds[mask],life[mask]).mean()
    return dict(scene=scene,seed=seed,budget=budget,method=method,alpha=alpha,scale=scale,**breakdown,
                purchases=len(records),scored=len(holds),risk_pct=100*(holds>life+1e-8).mean(),
                effective_s=np.minimum(holds,life).mean(),**rates)
