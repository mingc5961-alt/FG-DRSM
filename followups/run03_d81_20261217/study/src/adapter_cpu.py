"""Exact official four FIT histories on the target CPU and original 8-example post-training probe."""
from run03_service import *
def check():
    setup(True)
    import gpu_models as gm,torch
    from safetensors.torch import load_file
    f=M/'C7-81/model.safetensors'
    w=world('R16',9623000,'FIT')
    ts=v.sensing_starts(849)[:257:16]+v.p.closed.COST
    x=[w.observe(0,t).position for t in ts]
    items=[gm.encode(ts[max(i-16,0):i],x[max(i-16,0):i]) for i in (2,8,16,17)]
    def pred(m,arm):return np.vstack([gm.infer(m,arm,[it],'cpu') for it in items])
    def load():return gm.restore(gm.foundation('C7','cpu'),f).eval().requires_grad_(False)
    base=gm.foundation('C6','cpu').eval().requires_grad_(False)
    model=load()
    raw=pred(base,'C6');one=pred(model,'C7')
    with model.disable_adapter():off=pred(model,'C7')
    print('FIT max abs disabled',abs(raw-off).max(),'enabled',abs(raw-one).max(),flush=True)
    assert np.array_equal(raw,off)
    model.eval().requires_grad_(False)
    assert np.array_equal(one,pred(model,'C7')) and not np.array_equal(one,raw) and np.isfinite(one).all()
    assert np.array_equal(one,pred(load(),'C7'))
    state=load_file(str(f))
    assert len(state)==4 and sum(p.numel() for p in state.values())==36096
    assert all(torch.isfinite(p).all() and p.abs().max()>0 for p in state.values())
    other={k.removeprefix('base_model.model.').replace('.base_layer.','.'):v for k,v in model.named_parameters() if 'lora_' not in k}
    assert set(other)==set(dict(base.named_parameters()))
    assert all(torch.equal(p,other[k]) for k,p in base.named_parameters())
    ix=np.arange(8)
    s,r=[dw.take(np.load(C/'D81'/(k+'.npy'),mmap_mode='r'),81,ix) for k in ('seq','reg')]
    with torch.no_grad():
        via=lambda net:gm.forward(net.eval(),'C7',s,r,'cpu')
        y=via(model);b=via(base)
        with model.disable_adapter():z=via(model)
        print('same eight max abs disabled',float((b-z).abs().max()),'enabled',float((b-y).abs().max()))
        assert torch.equal(b,z) and not torch.equal(z,y) and torch.isfinite(y).all()
    assert Guard.hits==0
    record=dict(fit='R16 9623000 uid0 histories 2/8/16/17',individual=4,adapter_sha=sha(f),reference_code=sha(E/'C7/src/adapter_check.py'),
        frozen_parameters=len(other),disabled_exact=True,refreeze_exact=True,reload_exact=True,original_eight_exact=True,delta_m=float(abs(raw-one).max()),
        enabled=rawsha(one),disabled=rawsha(off),base=rawsha(raw),utc=v.now())
    save(N/'logs/adapter-cpu.json',record)
if __name__=='__main__':check()
