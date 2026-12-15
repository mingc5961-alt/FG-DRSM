"""Independent diagnostic environments. No future trace is passed to the predictor."""
from binding import *
from functools import lru_cache
from scipy.spatial import cKDTree
from engine import angles
def old_family(w,seed,u):
    rng=engine.rng_for('vtc_dec02_paired_v1',seed,u+1,w.cfg['seeds']['data_root'])
    pars=w.cfg['data']['route_parameters']
    for k in ['initial_azimuth_deg','initial_horizontal_range_m','initial_altitude_m','ellipse_semiaxes_m']:
        rng.uniform(*pars[k])
    return int(rng.choice([0,1,2]))
def fork_path(t,side):
    # Independent 40 s cycles. Early history straight, then opposite semicircles.
    dt=t[1]-t[0];s=t%40
    turn=np.clip((s-10)/10,0,1)+np.clip((s-30)/10,0,1)
    theta=np.pi*side*turn
    v=8*np.column_stack([np.cos(theta),np.sin(theta),np.zeros(len(t))])
    xyz=np.vstack([np.zeros(3),np.cumsum((v[1:]+v[:-1])*dt/2,axis=0)])
    return xyz,v
def shift_world(w,shift):
    if shift=='NOISE_X2':w.noise=w.noise*2
    elif shift=='COHERENT_WRONG':
        x,v=fork_path(w.times,1)
        w.positions=w.positions[:,:1]+x;w.velocities=np.broadcast_to(v,w.positions.shape)
    elif shift=='TURN_SHIFT':
        v=w.velocities.copy();speed=np.linalg.norm(v[:,:,:2],axis=2)
        heading=np.unwrap(np.arctan2(v[:,:,1],v[:,:,0]),axis=1)
        delta=np.diff(heading,axis=1)
        limit=w.dt*w.cfg['data']['max_acceleration_m_s2']/np.maximum(speed[:,1:],.01)
        heading[:,1:]=heading[:,:1]+np.cumsum(np.clip(delta*1.5,-limit,limit),axis=1)
        v[:,:,0]=speed*np.cos(heading);v[:,:,1]=speed*np.sin(heading)
        w.positions[:,1:]=w.positions[:,:1]+np.cumsum((v[:,1:]+v[:,:-1])*w.dt/2,axis=1)
        w.velocities=v
    elif shift!='NONE':raise ValueError(shift)
@lru_cache(14)
def diagnostic_bank(mode,fam):
    t=np.arange(9001)*.02
    traces=[]
    # The release bank lacks family IDs. Use an independent, size-matched
    # diagnostic library of 96 prespecified routes in each stress arm.
    for j in range(96):
        rng=np.random.default_rng([20261211,71,j])
        typ=(fam+1+(j%2 if mode=='FAMILY_HOLD' else 0))%3
        if mode=='SAME96':typ=fam
        elif mode=='BALANCED96':typ=j%3
        elif mode not in ('FAMILY_HOLD','WRONG_FAMILY','FORK_OK96','FORK_BAD96'):raise ValueError(mode)
        if mode in ('FAMILY_HOLD','WRONG_FAMILY'):assert typ!=fam
        phase=t*2*np.pi/rng.uniform(40,75)+rng.uniform(0,2*np.pi)
        a,b=rng.uniform(35,75,2)
        if mode in ('FORK_OK96','FORK_BAD96'):xyz=fork_path(t,1 if mode=='FORK_OK96' else -1)[0]*(1+rng.normal(0,.015))
        elif typ==0:xyz=np.c_[a*np.cos(phase),b*np.sin(phase),4*np.sin(2*phase)]
        elif typ==1:xyz=np.c_[a*np.sin(phase),b*np.sin(2*phase)/2,5*np.sin(phase)]
        else:
            u=np.linspace(0,2*np.pi,9)
            xyz=np.c_[a*np.interp(phase%(2*np.pi),u,[-1,1,1,-1,-1,1,1,-1,-1]),
              b*np.interp(phase%(2*np.pi),u,[-1,-1,-.33,-.33,.33,.33,1,1,-1]),np.zeros(len(t))]
        traces.append(xyz+[300,100,100])
    traces=np.stack(traces).astype('f4')
    ix=np.rint((np.arange(10,171,2)[:,None]+[-6,-4,-2,0])/.02).astype(int)
    v=np.diff(traces[:,ix],axis=2)/2
    desc=p.rc.lookup._motion_descriptor(v[:,:,0],v[:,:,-1]).reshape(-1,5)
    arc=np.zeros((len(traces),901),'f4');arc[:,1:]=np.cumsum(np.linalg.norm(np.diff(traces[:,::10,:2].astype(float),axis=1),axis=2),axis=1)
    return (traces,cKDTree(desc),p.m.legacy.source.phase.TurnIndex(traces)),(traces,cKDTree(p.rc.descriptor(desc)),arc)
def install(mode,fam):
    old,new=diagnostic_bank(mode,fam)
    p.m.legacy.old_bank=lambda:old;p.rc.public_bank=lambda:new
def quality(w,u,t,q,radio):
    # Reference pilots only at paid sounding starts. A missing/expired
    # beam uses the independent reacquisition reference.
    if q is None or q.end+q.hold<=t:return True
    h=np.clip(2*(t-q.end),0,20);k=int(h)
    pred=q.center[k]+(h-k)*(q.center[min(20,k+1)]-q.center[k])
    xyz=w.truth(u,t)[0];shadow=np.interp(t,w.times,w.shadows[u])
    snr=radio.snr(xyz,angles(pred),(32,32),shadow)
    return bool(snr>=radio.threshold[0])
from functools import lru_cache
import inspect,textwrap
def physical_hash(w):
 h=hashlib.sha256()
 for k in ('positions','velocities','noise','shadows','times'):h.update(np.ascontiguousarray(getattr(w,k)).tobytes())
 return h.hexdigest()
@lru_cache(4)
def families(scene,seed):
 w=world_for(scene,seed)
 src=textwrap.dedent(inspect.getsource(engine.World._generate))
 point="kind=shape or r.choice(['ellipse','figure8','scan'])"
 assert src.count(point)==1
 ids=[];env=dict(engine.World._generate.__globals__,record=ids.append)
 exec(src.replace(point,point+";record(['ellipse','figure8','scan'].index(kind))"),env)
 original=engine.World._generate
 engine.World._generate=env['_generate']
 try:
  # Invoke the original generator in memory, including its independent shadow/noise streams.
  import tempfile
  with tempfile.TemporaryDirectory(dir=D) as td:
   fn=FunctionType(world_for.__code__,dict(world_for.__globals__,__file__=td+'/engine.py'))
   tagged=fn(scene,seed)
 finally:engine.World._generate=original
 before,after=physical_hash(w),physical_hash(tagged)
 assert len(ids)==16 and before==after
 return dict(labels=ids,old=[old_family(w,seed,u) for u in range(16)],random=[g==engine.GROUPS[5] for g in w.groups],before=before,after=after)
