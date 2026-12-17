"""Independent FP32 experiments. Only trainable tensors are saved for C7."""
import os
initial_gpu=os.environ.get("CUDA_VISIBLE_DEVICES","0")
from study_config import *
os.environ["CUDA_VISIBLE_DEVICES"]=initial_gpu
import torch, argparse
gm=env_model()
from torch import nn
torch.backends.cuda.matmul.allow_tf32=False
torch.backends.cudnn.allow_tf32=False
torch.set_float32_matmul_precision('highest')
torch.backends.cudnn.benchmark=False
class FP32:
    def __getattr__(self,name):return getattr(torch,name)
    @staticmethod
    def autocast(device_type,**kwargs):return torch.autocast(device_type=device_type,enabled=False)
forward=bind(gm.forward,torch=FP32())
device='cuda:0'
assert torch.cuda.is_available()
def load(group):return [np.load(C/(group+'_'+k+'.npy'),mmap_mode='r') for k in dw.SHAPES]
class Samples:
    def __init__(self,arm):
        a,d=arm.split('-')
        self.r=d=='R'
        self.level=1 if d in ('R','G','MATCH') else int(d)
        self.size=16384*(8 if d=='MATCH' else self.level)
        self.sim=load('simulation') if self.r else [np.load(C/'D81'/(k+'.npy'),mmap_mode='r') for k in dw.SHAPES]
        self.dev=load('development') if a=='C4' else None
        self.n=self.size+(1008 if self.dev else 0)
    def batch(self,ix):
        dev=ix>=self.size
        sel=ix[~dev]%(16384*self.level)
        for j,a in enumerate(self.sim):
            s=a[sel] if self.r else dw.take(a,self.level,sel)
            if dev.any():
                out=np.empty((len(ix),*s.shape[1:]),dtype=s.dtype)
                out[~dev]=s;out[dev]=self.dev[j][ix[dev]-self.size];s=out
            yield torch.as_tensor(s,device=device)
def fresh(a):
    torch.manual_seed(SEED)
    m=gm.Light(a).to(device) if a=='C4' else gm.foundation(a,device)
    params={k:list(v.shape) for k,v in m.named_parameters() if v.requires_grad}
    if a=='C7':
        assert params==read(archive(a)/'parameters.json')
        assert sum(np.prod(v) for v in params.values())==36096
    assert all(p.dtype==torch.float32 and p.device.type=='cuda' for p in m.parameters())
    return m
def train(arm,probe=0):
    assert arm in TRAINED+MATCH
    a,d=arm.split('-')
    assert not probe or d=='R'
    if not probe:assert (N/'ETA.md').is_file() and (L/'fit.json').is_file()
    data=Samples(arm)
    n=data.n
    lr,epochs=(.0003,4) if a=='C4' else (.0001,1)
    inputs=[C/'D1.json',N/'train_freeze.txt',P/'train_scaled.py',P/'study_config.py',V6/'gpu_models.py',V6/'deep_training.py']
    if d!='R':inputs.extend([C/'D81/manifest.json',N/'coverage.csv'])
    config=dict(arm=arm,seed=SEED,optim='AdamW',lr=lr,epochs=epochs,batch=32,clip=1,precision='float32',tf32=False,
                train_size=n,external=data.size,development=n-data.size,inputs=signed(inputs),probe_steps=probe,
                torch=torch.__version__,device=torch.cuda.get_device_name(0),cuda=torch.version.cuda,
                base_sha='ddcda3c7508bf2528087723e98a20707cc04b7f370ae275a9fd88078ddba4f42' if a=='C7' else None)
    key=digest(config)
    dst=(N/'staging'/'probe'/key if probe else M/arm)
    dst.mkdir(exist_ok=True,parents=True)
    frozen(dst/'config.json',config)
    record=dst/'training.json';weight=dst/'model.safetensors'
    if record.exists():
        meta=read(record)
        assert key==meta['key'] and (probe or sha(weight)==meta['weight_sha256'])
        return meta
    model=fresh(a)
    model.train()
    params={k:p for k,p in model.named_parameters() if p.requires_grad}
    opt=torch.optim.AdamW(params.values(),lr=lr)
    rng=np.random.default_rng(SEED)
    steps=math.ceil(n/32);target=probe or steps*epochs
    hist=np.zeros((target,4),np.float64)
    ckpt=dst/'resume.pt'
    start=0;elapsed=0.;micro=32
    if ckpt.exists():
        o=torch.load(ckpt,map_location='cpu',weights_only=True)
        assert o['key']==key and o['parameters'].keys()==params.keys()
        model.load_state_dict(o['parameters'],strict=False);opt.load_state_dict(o['optimizer'])
        torch.set_rng_state(o['rng']);torch.cuda.set_rng_state(o['gpu_rng'])
        start=o['step'];hist[:start]=o['hist'].numpy();elapsed=o['elapsed'];micro=o['micro']
    torch.cuda.reset_peak_memory_stats()
    torch.cuda.synchronize();t0=time.monotonic()
    def checkpoint(step):
        state=dict(key=key,step=step,parameters={k:p.detach().cpu().clone() for k,p in params.items()},
                   optimizer=opt.state_dict(),rng=torch.get_rng_state(),gpu_rng=torch.cuda.get_rng_state(),
                   elapsed=time.monotonic()-t0+elapsed,hist=torch.from_numpy(hist[:step].copy()),micro=micro)
        tmp=ckpt.with_suffix('.partial')
        torch.save(state,tmp);os.replace(tmp,ckpt)
    for ep in range(epochs):
        order=rng.permutation(n)
        for i in range(steps):
            k=ep*steps+i
            if k>=target:break
            if k<start:continue
            ix=order[i*32:i*32+32]
            while True:
                opt.zero_grad(set_to_none=True)
                try:
                    val=0.
                    for j in range(0,len(ix),micro):
                        part=ix[j:j+micro]
                        s,r,y=data.batch(part)
                        loss=forward(model,a,s,r,device,y)*(len(part)/len(ix))
                        if not torch.isfinite(loss):raise FloatingPointError('nonfinite loss')
                        loss.backward();val+=float(loss.detach())
                    gn=nn.utils.clip_grad_norm_(params.values(),1,error_if_nonfinite=True)
                    break
                except torch.OutOfMemoryError:
                    if micro==1:raise
                    micro//=2
                    opt.zero_grad(set_to_none=True);torch.cuda.empty_cache()
                    print('OOM retry same batch',k,micro,flush=True)
            opt.step()
            hist[k]=(ep+1,len(ix),val,float(gn))
            if k==0 or (k+1)%1000==0 or i==steps-1 or k+1==target:
                torch.cuda.synchronize()
                print(v.now(),arm,k+1,target,'loss',val,'grad',float(gn),'elapsed',elapsed+time.monotonic()-t0,flush=True)
            if not probe and ((k+1)%2500==0 or i==steps-1):checkpoint(k+1)
        if (ep+1)*steps>=target:break
    torch.cuda.synchronize()
    seconds=elapsed+time.monotonic()-t0
    assert np.isfinite(hist).all() and (hist[:,1]>0).all()
    np.save(dst/'steps_epoch_n_loss_grad.npy',hist)
    per=[]
    for epoch in np.unique(hist[:,0]):
        z=hist[hist[:,0]==epoch]
        if not probe:assert z[:,1].sum()==n and len(z)==steps
        per.append(dict(epoch=int(epoch),steps=len(z),loss=np.average(z[:,2],weights=z[:,1]),gradient_mean=z[:,3].mean(),gradient_max=z[:,3].max()))
    assert all(torch.isfinite(p).all() for p in params.values())
    record_data=dict(config,key=key,steps=target,seconds=seconds,step_s=seconds/target,micro=micro,epochs_log=per,
                     peak_mib=torch.cuda.max_memory_allocated()/2**20,peak_reserved_mib=torch.cuda.max_memory_reserved()/2**20,
                     peak_rss_mib=rss(),utc=v.now(),tensor_count=len(params),trainable=sum(p.numel() for p in params.values()))
    if not probe:
        gm.save_weights(model,a,weight)
        record_data['weight_sha256']=sha(weight)
        test=tuple(data.batch(np.arange(8)))
        def forecast(net):
            with torch.no_grad():val=forward(net.eval(),a,*test[:2],device)
            assert torch.isfinite(val).all()
            return val
        pred=forecast(model)
        other=gm.restore(fresh(a),weight)
        assert torch.equal(pred,forecast(other))
        if a=='C7':
            with other.disable_adapter():zero=forecast(other)
            base=forecast(gm.foundation('C6',device))
            assert torch.equal(base,zero) and not torch.equal(zero,pred)
            record_data['adapter_max_change']=float((pred-zero).abs().max())
        record_data['reload_sha']=rawsha(pred.cpu().numpy())
    save(record,record_data)
    if ckpt.is_file():ckpt.unlink()
    print('complete',arm,seconds,target,record_data['peak_mib'])
    return record_data
if __name__=='__main__':
    arg=argparse.ArgumentParser()
    arg.add_argument('--probe',action='store_true')
    arg.add_argument('arms',nargs='*')
    args=arg.parse_args()
    for arm in args.arms or (['C4-R','C7-R'] if args.probe else TRAINED+MATCH):
        train(arm,128 if args.probe else 0)
        torch.cuda.empty_cache()
