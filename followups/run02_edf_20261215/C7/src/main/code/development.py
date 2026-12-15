from binding import *
from score180 import _dense
from heads import Head,lifetime,quantile,duration
from revised_heads import features,regression_model
from latency_replay import active_segments
from concurrent.futures import ProcessPoolExecutor
import time,joblib,resource
FIT=D/'fit'
def checks():
    x=np.broadcast_to([100.,0.,10.],(3,21,3)).copy()
    y=_dense(x);y[0,0]=[100,50,10];y[1,4]=[100,50,10]
    np.testing.assert_allclose(lifetime(x,y),[0,.06,10])
    for life,w,expected,fb in [([1],[1],3,True),([1,2],[0,0],3,True),([1,2],[1e-30,1],3,True),
                                ([10,10],[1,1],10,False),([2,2],[1,1],2,False),([0,4],[1,1],0,False)]:
        h,ne,b=quantile(life,w,.015,3)
        assert h==expected and b==fb
    assert duration(3,.333)==.98 and duration(8,2)==10
    for hold in [.5,1.2,1.8]:
        a,b,i,_=active_segments(np.array([0.]),np.array([3.]),np.array([.2,1.2]),np.array([hold,.6]),.2,'old')
        np.testing.assert_allclose(a,[.4,1.4]);np.testing.assert_allclose(b,[min(1.4,.2+hold),1.8])
    assert not len(active_segments(np.array([0.]),np.array([2.]),np.array([.2]),np.array([.1]),.2,'old')[0])
    print('first exit, quantile, activation checks passed')
def row(method,scene,b=849):
    return dict(method=method,panel=scene,variant='BASE',bank='NATIVE',center_sources='EL',
        head_sources='EL' if method in ('F','Q','DQ','CQR') else 'NONE',lap_hint='ON',target_pct='1.5',budget=str(b))
def collect(job):
    scene,seed=job
    fn=FIT/f'{scene}-{seed}.npz'
    if fn.exists():
        with np.load(fn) as z:
            if z['seed']==seed and len(z['y'])==803:return
    t0=time.process_time()
    w=world_for(scene,seed);svc=Head(row('F',scene));X=[];plans=[];actual=[];hold=[]
    for j,start in enumerate(sensing_starts(849)):
        t=start+p.closed.COST
        if t>170:break
        u=j%16;o=w.observe(u,t)
        r=svc.buy(u,o);tr=svc.tracks[u]
        X.append(features(tr.result[2],r.center,o,*tr.kf_result))
        plans.append(r.center);hold.append(r.hold)
        actual.append(p.truth(w,u,t,np.arange(501)*.02))
    y=lifetime(np.stack(plans),np.stack(actual))
    assert len(y)==803
    with fn.with_suffix('.tmp').open('wb') as fp:
        np.savez_compressed(fp,X=np.stack(X),y=y,seed=seed,hold=hold,cpu_s=time.process_time()-t0)
    fn.with_suffix('.tmp').replace(fn)
    print(fn.name,time.process_time()-t0,resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,flush=True)
def train():
    def load(a,b):
        X=[];y=[]
        for seed in range(a,b):
            for scene in ('R16','M8'):
                with np.load(FIT/f'{scene}-{seed}.npz') as z:X.append(z['X']);y.append(z['y'])
        return np.vstack(X),np.concatenate(y)
    x,y=load(9613000,9613024);xc,yc=load(9613024,9613032)
    model=regression_model().fit(x,y)
    scores=np.sort(model.predict(xc)-yc)
    q=float(scores[int(np.ceil(.95*(len(scores)+1)))-1])
    joblib.dump({'DQ':(model,0.),'CQR':(model,q)},FIT/'trees.tmp')
    (FIT/'trees.tmp').replace(FIT/'trees.joblib')
    print('fit',x.shape,'calibration',xc.shape,'CQR correction',q)
if __name__=='__main__':
    checks()
    if 'fit' in sys.argv:
        assert not json.loads((D/'provenance.json').read_bytes())['overlap']
        FIT.mkdir(exist_ok=True);p.warm()
        with ProcessPoolExecutor(8) as pool:
            list(pool.map(collect,[(g,s) for s in range(9613000,9613032) for g in ['R16','M8']]))
        train()
