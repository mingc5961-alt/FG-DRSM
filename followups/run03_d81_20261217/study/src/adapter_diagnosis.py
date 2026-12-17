from train_scaled import *
def run():
    data=Samples('C7-81');f=M/'C7-81/model.safetensors'
    model=gm.restore(fresh('C7'),f)
    base=gm.foundation('C6',device).eval()
    print('state',[(k,v.norm().item()) for k,v in model.named_parameters() if v.requires_grad])
    other={k.removeprefix('base_model.model.').replace('.base_layer.','.'):v for k,v in model.named_parameters() if not v.requires_grad}
    print('keys',list(other)[:3],list(base.state_dict())[:3])
    print('base mismatch',[(k,torch.max(torch.abs(p-other[k])).item()) for k,p in base.named_parameters() if k not in other or not torch.equal(p,other[k])])
    with torch.no_grad():
        for size in [8,1,32]:
            ix=np.arange(size)
            if size==32:ix*=81
            t=tuple(data.batch(ix))
            print('samples',size,'reg',t[1][:,:,:3].std().item())
            def pred(m):return forward(m.eval(),'C7',*t[:2],device)
            y=pred(model);b=pred(base)
            with model.disable_adapter():z=pred(model)
            print('base vs zero',torch.equal(z,b),(b-z).abs().max().item(),'zero vs enabled',torch.equal(y,z),(y-z).abs().max().item())
            print('std',y.std().item(),z.std().item(),b.std().item(),y[0,:2,:],b[0,:2,:],z[0,:2,:])
    print('sha',sha(f))
if __name__=='__main__':run()
