"""Pure post-issuance metrics, no service inputs."""
from study_config import *
import heads
HZ=np.array([1,2,3,5,7,10])
def truth_at(w,u,t,delta):
    return np.stack([v.p.truth(w,i,s,delta) for i,s in zip(u,t,strict=True)])
def turns(w,u,t):
    xyz=truth_at(w,u,t,np.arange(151)*.02)
    vel=np.diff(xyz,axis=1)/.02
    speed=np.linalg.norm(vel,axis=-1)
    active=(speed[:,1:]>=.5)&(speed[:,:-1]>=.5)
    normed=vel/np.maximum(speed[:,:,None],1e-12)
    angle=np.rad2deg(np.arccos(np.clip((normed[:,1:]*normed[:,:-1]).sum(2),-1,1)))
    return (active*angle).sum(1)
def freeze_turns():
    t=np.asarray(v.sensing_starts(849))[:803]+.0031
    u=np.arange(803)%16
    stats=[]
    for seed in range(9623000,9623032):
        for g in PANELS:stats.extend(turns(world(g,seed,'FIT'),u,t))
    vals=np.quantile(stats,[1/3,2/3],method='linear')
    rec=dict(source='FIT ONLY, OPEN',n=len(stats),min_speed=.5,metric='3D degrees; sum at 20 ms for next 3s; omit pairs with either speed <0.5 m/s',
             cuts=vals.tolist(),counts=np.bincount(np.searchsorted(vals,stats,side='right'),minlength=3).tolist(),sha256=rawsha(stats))
    frozen(L/'turn.json',rec)
    print(rec)
def errors(centers,truth):
    pred=centers[:,2*HZ,:]
    assert pred.shape==truth.shape
    sq=np.sum((pred-truth)**2,axis=-1)
    co=(pred*truth).sum(-1)/(np.linalg.norm(pred,axis=2)*np.linalg.norm(truth,axis=2))
    angle=np.degrees(np.arccos(np.clip(co,-1.,1.)))
    loss=10*np.log10(1024/heads.array_gain(heads.angles(pred),heads.angles(truth),(32,32)))
    radial=np.abs(np.linalg.norm(pred,axis=-1)-np.linalg.norm(truth,axis=-1))
    out=np.stack([sq,angle,(loss<=3).astype(float),radial],axis=2)
    assert np.isfinite(out).all()
    return out
def issued(raw,scale):
    return np.minimum(10.,np.floor(np.maximum(0.,np.asarray(raw))*np.asarray(scale)*50+1e-8)/50)
def score(raw,life,scale):
    d=issued(raw,scale)
    return dict(events=int(np.count_nonzero(d>life+1e-8)),issued=len(life),eligible=len(life),
                effective=float(np.minimum(d,life).sum()))
if __name__=='__main__':freeze_turns()
