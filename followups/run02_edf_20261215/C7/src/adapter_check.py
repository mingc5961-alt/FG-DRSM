"""Small FIT-only test of the PEFT path. Restore twice and verify match to disabled and enabled predictions."""
from service import *
import limits
import peft
from safetensors.torch import load_file
def main():
 assert limits.threads()
 j=world('R16',9623000)
 ts=v.sensing_starts(849)[:257:16]+v.p.closed.COST
 x=[j.observe(0,t).position for t in ts]
 items=[gm.encode(ts[max(i-16,0):i],x[max(i-16,0):i]) for i in (2,8,16,17)]
 def pred(m,arm):return np.vstack([gm.infer(m,arm,[it],'cpu') for it in items])
 raw=pred(load('C6'),'C6')
 model=load('C7')
 one=pred(model,'C7')
 assert not any(p.requires_grad for p in model.parameters())
 with model.disable_adapter():disabled=pred(model,'C7')
 assert np.array_equal(raw,disabled)
 trainable_after_switch=[k for k,p in model.named_parameters() if p.requires_grad]
 switch_delta=float(np.abs(pred(model,'C7')-one).max())
 model.eval().requires_grad_(False)
 assert np.array_equal(one,pred(model,'C7'))
 assert not np.array_equal(one,raw) and np.isfinite(one).all()
 two=pred(load('C7'),'C7')
 assert np.array_equal(one,two)
 state=load_file(str(paths['C7']))
 count=sum(p.numel() for p in state.values())
 assert all(torch.isfinite(p).all() and p.abs().max()>0 for p in state.values()) and count==36096
 result=dict(adapter=v.sha(paths['C7']),base=v.sha(paths['C6']),parameter_count=count,disabled_matches_base=True,reload_identical=True,after_refreeze_identical=True,trainable_after_switch=trainable_after_switch,switch_delta_m=switch_delta,peft=peft.__version__,fit='9623000 R16 uid 0',max_center_change_m=float(np.abs(raw-one).max()),before=array_sha(raw),after=array_sha(one))
 print(result);v.save(AUD/'adapter_check.json',result)
if __name__=='__main__':main()
