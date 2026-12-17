"""Isolated CPU services. The unmodified run02 kernel retains all scheduling and radio decisions."""
from study_config import *
import simulation,heads,copy,zstandard
sys.path.append(str(N))
from check_worlds import arrival_sha
from ledger import arrivals
from functools import partial
class Guard:
    deep=None
    hits=0
    @staticmethod
    def deny(*args,**kwargs):
        Guard.hits+=1
        raise RuntimeError('Retrieval or lap hint forbidden for neural network')
def setup(deep):
    if Guard.deep is not None:
        assert Guard.deep==deep
        return
    v.p.warm()
    Guard.deep=deep
    if not deep:
        simulation.reset_bank()
        return
    global gm,torch,DeepService
    import torch
    gm=env_model()
    from foundation_service import DeepService
    assert torch.get_num_threads()==torch.get_num_interop_threads()==1
    assert torch.backends.cpu.get_cpu_capability()=='AVX2'
    m=v.p.m
    for mod,names in [(m.legacy,['old_bank']),(m.legacy.source,['query']),(v.p.rc,['public_bank','external_packet','local_packet']),
                      (m,['old_external']),(m.settled,['lookup']),(m.phase,['locate']),
                      (m.legacy.base,['memory','corrected','append_fix']),(m.Track,['paid'])]:
        for name in names:
            assert hasattr(mod,name),name
            setattr(mod,name,Guard.deny)
@lru_cache(2)
def neural(arm):
    assert Guard.deep
    a=arm[:2]
    p=mdl(arm); weight=p/'model.safetensors'
    q=read(p/'inner.json')
    assert q['weight_sha256']==sha(weight)==read(p/'training.json')['weight_sha256']
    assert q['n']==432 and q['calibration_key_sha256']==QKEY
    net=gm.Light(a) if a=='C4' else gm.foundation(a,'cpu')
    net=gm.restore(net,weight).requires_grad_(False).eval()
    assert all(t.dtype==torch.float32 and t.device.type=='cpu' for t in net.parameters())
    return net,q['levels']['0.05']
def factory(arm):
    setup(arm.startswith('C'))
    if not Guard.deep:
        simulation.reset_bank()
        return heads.Head
    model,q=neural(arm)
    class Neural(DeepService):
        def __init__(self,row,scale,trees=None):
            self.arm=arm[:2];self.model=model;self.q=q
            self.scale=scale;self.device='cpu'
            self.heads=defaultdict(v.p.core.OnlineTrack)
            self.hist=defaultdict(lambda:([],[]))
            self.extra={}
        def buy(self,u,o):
            pred=super().buy(u,o)
            self.extra=dict(raw=pred.hold)
            pred.hold=heads.duration(pred.hold,self.scale)
            return pred
    return Neural
def config(arm,panel,stage,mode,seconds,w):
    assert arm in ALL+MATCH and stage in SPLITS and panel in PANELS and mode in ('OPEN','EDF')
    assert np.isfinite(seconds) and seconds>=0 and (mode!='OPEN' or seconds==0.)
    assert arm not in MATCH or stage=='FIT'
    a=arm.split('-')[0]
    return dict(arm=a,method=a,bank='NATIVE',variant='BASE',block='B1_MAIN' if stage=='TEST' else stage,
                panel=panel,budget='849',mode='OPEN' if mode=='OPEN' else 'CLOSED',schedule=mode,
                delay='NA' if mode=='OPEN' else 'NEW_P95',seconds=seconds,aperture='32x32',
                amc='ARCHIVE',pilot='ARCHIVE',shift='NONE',load_mbps='650',world=w)
def future_test(arm,w,panel,scale):
    cls=factory(arm)
    def prefix(obj):
        h=cls(config(arm,panel,'FIT','OPEN',0.,obj),scale)
        y=[]
        for j,start in enumerate(v.sensing_starts(849)[:20]):
            u=j%16
            p=h.buy(u,obj.observe(u,start+.0031))
            y.append((rawsha(p.center),float(p.hold)))
        return y
    alt=copy.copy(w);alt.positions=w.positions.copy()
    alt.positions[:,w.times>5,:]+=19.
    assert v.sensing_starts(849)[19]+.0231<5
    assert prefix(w)==prefix(alt)
    assert not Guard.hits
def simulate(arm,panel,seed,stage,mode,seconds,scale,check_future=False):
    assert scale in GRID
    w=world(panel,seed,stage)
    m=WORLDS[v.worldfile(panel,seed).name]
    assert arrival_sha(seed)==m['arrivals']
    service=factory(arm)
    if check_future:
        assert stage=='FIT'
        future_test(arm,w,panel,scale)
    centers=[]
    class Capture(service):
        def buy(self,uid,obs):
            q=super().buy(uid,obs)
            centers.append(q.center.copy())
            return q
    opts={'Head':Capture}
    if Guard.deep:opts['reset_bank']=lambda:None
    run=bind(simulation.run,**opts)
    send=bind(v.simulate,run=run)
    r=config(arm,panel,stage,mode,seconds,w)
    a,events,_=send(dict(panel=panel,budget='849',mode=mode),seed,r,scale)
    centers=np.stack(centers)
    assert centers.shape==(849,21,3) and np.isfinite(centers).all()
    assert not Guard.hits and all(v.p.closed.signature(c)==x['center'] for x,c in zip(events,centers,strict=True))
    assert a['returned']==849 and len(events)==849 and sum('L' in x for x in events)==803
    assert all(x['d']==heads.duration(x['raw'],scale) and x['t']<=180 and x['delay']==seconds and (('L' in x)==(x['t']<=170)) for x in events)
    if mode=='EDF':
        assert abs(a['sensing_s']-2.6319)<1e-6 and len(a['users'])==16
        a['min_user']=min(u['bits'] for u in a['users'])/180e6
        a['permitted_s']=sum(x['permitted_s'] for x in a['users'])
        gaps=np.diff([x['t'] for x in events])
        a['over_next_start']=np.mean(seconds+.0031>gaps+1e-12)
        a['overlap']=np.mean(seconds>gaps+1e-12)
    else:a['mbps']=None
    a.update(arm=arm,mode=mode,panel=panel,scale=scale,stage=stage,world=m['world'],physical=m['physical'],
             arrivals=m['arrivals'],retrieval_violations=Guard.hits,life_hash=rawsha(np.array([e['L'] for e in events[:803]],'<f8')))
    return a,events,centers
def packed(ev,centers):
    cp=zstandard.ZstdCompressor(3)
    b=io.BytesIO();np.save(b,centers,allow_pickle=False)
    keys='uid t raw d delay input_sha center L random'.split()
    return cp.compress(v.encode([{k:x[k] for k in keys if k in x} for x in ev])),cp.compress(b.getvalue())
def unpacked(ev,centers):
    dp=zstandard.ZstdDecompressor()
    return json.loads(dp.decompress(ev)),np.load(io.BytesIO(dp.decompress(centers)),allow_pickle=False)
