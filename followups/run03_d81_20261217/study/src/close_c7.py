"""Postflight for a fully trained LoRA checkpoint. Never takes an optimizer step or changes a tensor on disk."""
from train_scaled import *
from safetensors.torch import load_file
def main():
    arm='C7-81';dst=mdl(arm)
    weight=dst/'model.safetensors';ckpt=dst/'resume.pt'
    config=read(dst/'config.json')
    assert not (dst/'training.json').exists() and config['arm']==arm
    key=digest(config)
    for path,h in config['inputs'].items():assert sha(path)==h
    o=torch.load(ckpt,map_location='cpu',weights_only=True)
    assert o['key']==key and o['step']==41472 and o['micro']==32
    hist=np.load(dst/'steps_epoch_n_loss_grad.npy')
    assert np.array_equal(hist,o['hist'].numpy()) and np.isfinite(hist).all() and np.all(hist[:,0]==1) and np.all(hist[:,1]==32)
    assert hist[:,1].sum()==1327104 and len(hist)==41472
    state=load_file(str(weight))
    assert state.keys()==o['parameters'].keys() and len(state)==4
    assert all(torch.equal(p,o['parameters'][k]) and torch.isfinite(p).all() for k,p in state.items())
    assert all(int(x['step'])==41472 for x in o['optimizer']['state'].values())
    cpu=read(N/'logs/adapter-cpu.json')
    assert cpu['adapter_sha']==sha(weight) and cpu['disabled_exact'] and cpu['reload_exact'] and cpu['original_eight_exact']
    def load():return gm.restore(fresh('C7'),weight).eval().requires_grad_(False)
    net=load()
    base=gm.foundation('C6',device).eval().requires_grad_(False)
    inputs=tuple(Samples(arm).batch(np.arange(8)))
    def forecast(m):
        with torch.no_grad():y=forward(m.eval(),'C7',*inputs[:2],device)
        assert torch.isfinite(y).all()
        return y
    pred=forecast(net)
    with net.disable_adapter():zero=forecast(net)
    raw=forecast(base)
    assert torch.equal(raw,zero) and not torch.equal(pred,zero)
    assert torch.equal(pred,forecast(net.requires_grad_(False))) and torch.equal(pred,forecast(load()))
    print('GPU frozen base exact, reload exact, enabled change',float((pred-zero).abs().max()),flush=True)
    elapsed=o['elapsed']
    fields=dict(config,key=key,steps=len(hist),seconds=elapsed,step_s=elapsed/len(hist),micro=o['micro'],
        epochs_log=[dict(epoch=1,steps=len(hist),loss=np.average(hist[:,2],weights=hist[:,1]),gradient_mean=hist[:,3].mean(),gradient_max=hist[:,3].max())],
        peak_mib=None,peak_reserved_mib=None,peak_rss_mib=None,utc=v.now(),tensor_count=len(state),trainable=sum(p.numel() for p in state.values()),
        adapter_max_change=float((pred-zero).abs().max()),reload_sha=rawsha(pred.cpu().numpy()),weight_sha256=sha(weight),
        postflight=dict(code=sha(Path(__file__)),cpu=sha(N/'logs/adapter-cpu.json'),step_state=sha(ckpt),frozen_match=True,
               note='Recovered final metadata from exact terminal checkpoint. Original allocator peak not persisted. No updates.'))
    assert fields['trainable']==36096
    frozen(dst/'training.json',fields)
if __name__=='__main__':main()
