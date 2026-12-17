"""Frozen 432-key head calibration, run in separate processes from inference."""
from run03_service import *
import deep_replay as dr
def neural_q(arm):
    assert arm in TRAINED+MATCH
    setup(True)
    import gpu_models as gm
    a=arm[:2];path=mdl(arm)
    weight=path/'model.safetensors'
    assert sha(weight)==read(path/'training.json')['weight_sha256']
    model=gm.restore(gm.Light(a) if a=='C4' else gm.foundation(a,'cpu'),weight).eval().requires_grad_(False)
    def locked_keys():
        # Original calibrate_head restores bank references before requesting keys.
        v.p.m.legacy.old_bank=v.p.rc.public_bank=v.p.m.legacy.source.query=v.p.rc.external_packet=Guard.deny
        return dr.calibration_inputs()
    cal=bind(dr.calibrate_head,calibration_inputs=locked_keys)
    head=cal(a,model,'cpu')
    assert Guard.hits==0
    return dict(head,weight_sha256=sha(weight))
def physical_q():
    setup(False)
    keep,sources=dr.calibration_inputs()
    scores=[];used=[]
    for (scene,seed,b),names in sources.items():
        assert seed in range(819970,819974)
        take=[]
        for i,key in enumerate(names):
            if key in keep:keep.remove(key);take.append(i)
        if not take:continue
        users,obs,ix,truth,*_=v.p.panel.sim(scene,seed,b,True)
        selected=ix[take]
        positions={k:j for j,k in enumerate(selected)}
        simulation.reset_bank()
        srv=heads.Head(dict(arm='F',method='F'),1.)
        c=np.empty((len(take),21,3));mu=np.empty_like(c);var=np.empty(c.shape[:2])
        for i,(uid,o) in enumerate(zip(users,obs,strict=True)):
            if i>selected.max():break
            q=srv.buy(uid,o)
            if i in positions:
                j=positions[i]
                c[j]=q.center
                mu[j],var[j]=srv.tracks[uid].kf_result
        assert len(positions)==len(take) and np.isfinite(c).all()
        a,phys=dr.physical_matrices(c,mu,var,np.stack([obs[j].covariance for j in selected]))
        err=v.p.m.m4.direction(truth[take,::25])-v.p.m.m4.direction(c)
        scores.extend(v.p.m.m4.knot_scores(err,np.zeros_like(err),a,phys).max(1))
        used.extend(names[take])
    assert not keep and len(scores)==432 and len(set(used))==432
    np.save(M/'F-Phys432'/'calibration_scores.npy',scores)
    return dict(n=len(scores),calibration_key_sha256=rawsha(np.sort(used)),levels={str(r):float(v.p.m.finite_rank(np.sort(scores),r)) for r in (.01,.015,.02,.03,.05)})
def main(arm):
    assert (L/'fit.json').exists()
    d=M/arm
    d.mkdir(exist_ok=True)
    t=time.monotonic()
    q=physical_q() if arm=='F-Phys432' else neural_q(arm)
    assert q['n']==432 and q['calibration_key_sha256']==QKEY and np.isfinite(list(q['levels'].values())).all()
    frozen(d/'inner.json',dict(q,arm=arm,source=signed([P/'calibrate.py',V6/'deep_replay.py']),training_sha=sha(d/'training.json') if arm!='F-Phys432' else None))
    print(arm,q['levels']['0.05'],time.monotonic()-t,flush=True)
if __name__=='__main__':
    for arm in sys.argv[1:]:main(arm)
