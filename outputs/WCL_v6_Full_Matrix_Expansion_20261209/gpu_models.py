"""Causal sequence backbones shared by GPU evaluation and single-item CPU timing."""
from pathlib import Path
import json
import numpy as np
import torch
from torch import nn
from safetensors.torch import load_file,save_file
from hashlib import sha256
from functools import lru_cache

HERE=Path(__file__).resolve().parent
CACHE=HERE.parents[1]/'.model-cache'
GRID=np.arange(-31,1)*.5


def encode(times,positions):
    t=np.asarray(times[-16:],float)
    pos=np.asarray(positions[-16:],float)
    t=t-t[-1]
    origin=pos[-1].copy()
    pos=pos-origin
    dt=np.diff(t)
    if len(dt) and np.any(dt<=0):raise ValueError('nonmonotone paid history')
    seq=np.zeros((16,7),np.float32)
    delta=np.diff(pos,axis=0)
    seq[-len(t):]=np.column_stack((pos,np.vstack((np.zeros(3),delta/dt[:,None])),np.r_[0.,dt]))
    grid=np.column_stack([np.interp(GRID,t,pos[:,i]) for i in range(3)])
    idx=np.searchsorted(t,GRID,side='right')-1
    age=np.where(idx>=0,GRID-t[np.maximum(idx,0)],0)
    mask=(idx>=0)&(age<.5)
    reg=np.column_stack((grid,mask,age)).astype(np.float32)
    return seq,reg,origin


class Light(nn.Module):
    def __init__(self,arm):
        super().__init__()
        self.arm=arm
        if arm=='C4':
            self.encoder=nn.GRU(7,64,num_layers=2,batch_first=True)
            self.decoder=nn.GRU(1,64,num_layers=2,batch_first=True)
        else:
            self.embed=nn.Linear(5,64)
            self.pos=nn.Parameter(torch.zeros(1,32,64))
            layer=nn.TransformerEncoderLayer(64,4,128,batch_first=True)
            self.encoder=nn.TransformerEncoder(layer,2)
        self.output=nn.Linear(64,3 if arm=='C4' else 60)
    def forward(self,seq,reg):
        if self.arm=='C4':
            _,h=self.encoder(seq)
            horizons=torch.arange(1,21,device=seq.device,dtype=seq.dtype)[None,:,None]/20
            out,_=self.decoder(horizons.expand(len(seq),-1,-1),h)
            return self.output(out)
        h=self.encoder(self.embed(reg)+self.pos)
        return self.output(h[:,-1]).reshape(-1,20,3)


def foundation(arm,device):
    from chronos import Chronos2Pipeline
    path=next((CACHE/'amazon/chronos-2').glob('*/model.safetensors')).parent
    model=Chronos2Pipeline.from_pretrained(str(path),device_map=device,dtype=torch.float32).model
    if arm=='C7':
        from peft import LoraConfig,get_peft_model
        model=get_peft_model(model,LoraConfig(r=8,lora_alpha=16,target_modules=['output_patch_embedding.output_layer','output_patch_embedding.residual_layer'],lora_dropout=0.))
    return model


def forward(model,arm,seq,reg,device,target=None):
    seq=torch.as_tensor(seq,device=device);reg=torch.as_tensor(reg,device=device)
    with torch.autocast(device_type=device.split(':')[0],enabled=device.startswith('cuda'),dtype=torch.bfloat16):
        if arm in ('C4','C5'):
            out=model(seq,reg)
            return nn.functional.smooth_l1_loss(out.float(),target.float()) if target is not None else out
        # Each coordinate is a separate univariate series. No attention across test units.
        ctx=reg[:,:,:3].transpose(1,2).reshape(-1,reg.shape[1])
        kwargs=dict(context=ctx,num_output_patches=2,group_ids=torch.arange(len(ctx),device=device))
        if target is not None:kwargs['future_target']=target.transpose(1,2).reshape(-1,20)
        result=model(**kwargs)
        if target is not None:return result.loss
        mid=result.quantile_preds.shape[1]//2
        return result.quantile_preds[:,mid,:20].reshape(-1,3,20).transpose(1,2)


def infer(model,arm,examples,device,batch=64):
    model.eval();all_plans=[];i=0
    with torch.inference_mode():
        while i<len(examples):
            block=examples[i:i+batch]
            seq,reg,org=map(np.stack,zip(*block))
            try:
                pred=forward(model,arm,seq,reg,device).float().cpu().numpy()
            except torch.OutOfMemoryError:
                if batch==1:raise
                batch=max(1,batch//2);torch.cuda.empty_cache();continue
            plans=np.concatenate((org[:,None],org[:,None]+pred),axis=1)
            if not np.isfinite(plans).all():raise ValueError('Non-finite sequence forecast')
            all_plans.append(plans);i+=len(block)
    return np.concatenate(all_plans)


def fit(model,arm,samples,epochs,lr,device='cuda:0',batch=32):
    opt=torch.optim.AdamW((v for v in model.parameters() if v.requires_grad),lr=lr)
    model.train()
    rng=np.random.default_rng(12072026)
    for _ in range(epochs):
        order=rng.permutation(len(samples[0]));i=0
        while i<len(order):
            ix=order[i:i+batch]
            s,r,y=[a[ix] for a in samples]
            try:
                opt.zero_grad(set_to_none=True)
                loss=forward(model,arm,s,r,device,torch.as_tensor(y,device=device))
                if not torch.isfinite(loss):raise ValueError('nonfinite training loss')
                loss.backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(),1)
                opt.step()
            except torch.OutOfMemoryError:
                opt.zero_grad(set_to_none=True)
                if batch==1:raise
                batch=max(1,batch//2);torch.cuda.empty_cache();continue
            i+=len(ix)
    return model.eval()


def save_weights(model,arm,path):
    import os
    path.parent.mkdir(exist_ok=True,parents=True)
    params={k:v.detach().cpu().contiguous() for k,v in model.named_parameters() if v.requires_grad}
    tmp=path.with_suffix('.tmp')
    save_file(params,str(tmp))
    os.replace(tmp,path)


def restore(model,path):
    state=load_file(str(path))
    required={k for k,v in model.named_parameters() if v.requires_grad}
    if state.keys()!=required:raise ValueError('Checkpoint parameter schema mismatch')
    model.load_state_dict(state,strict=False)
    return model.eval()


def tabpfn_center(times,positions,device,model=None):
    from tabpfn import TabPFNRegressor
    t=np.asarray(times[-16:],dtype='f4');pos=np.asarray(positions[-16:])
    if len(t)==1:return np.repeat(pos[-1:],21,axis=0)
    ctx=(t-t[-1])[:,None]
    horizon=(np.arange(1,21,dtype='f4')*.5)[:,None]
    path=next((CACHE/'Prior-Labs/TabPFN-v2-reg').glob('*/*.ckpt'))
    model=model or TabPFNRegressor(model_path=str(path),device=device,n_estimators=1,random_state=17)
    pred=[]
    for y in (pos-pos[-1]).T:
        if np.ptp(y)<1e-9:pred.append(np.zeros(20));continue
        model.fit(ctx,y)
        pred.append(model.predict(horizon))
    return np.vstack((pos[-1],pos[-1]+np.stack(pred,axis=1)))
