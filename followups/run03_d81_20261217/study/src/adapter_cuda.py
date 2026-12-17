"""Identify the effect of GPU numerical kernels on the disabled LoRA probe without changing weights."""
from train_scaled import *
def check():
    f=M/'C7-81/model.safetensors'
    t=tuple(Samples('C7-81').batch(np.arange(8)))
    model=gm.restore(fresh('C7'),f)
    base=gm.foundation('C6',device).eval()
    def pred(m):return forward(m.eval(),'C7',*t[:2],device)
    records=[]
    def compare(tag):
        for freeze in (False,True):
            if freeze:
                model.eval().requires_grad_(False)
                base.eval().requires_grad_(False)
            with torch.no_grad():
                y=pred(model)
                with model.disable_adapter():z=pred(model)
                b=pred(base)
            print(tag,freeze,'base vs zero',torch.equal(z,b),(b-z).abs().max().item(),'zero vs enabled',torch.equal(y,z),(y-z).abs().max().item(),flush=True)
            records.append(dict(tag=tag,frozen=freeze,disabled_exact=torch.equal(z,b),max_abs=float((b-z).abs().max()),enabled_delta=float((y-z).abs().max()),enabled_sha=rawsha(y.cpu().numpy())))
    compare('native')
    torch.use_deterministic_algorithms(True)
    compare('deterministic')
    from torch.nn.attention import sdpa_kernel,SDPBackend
    with sdpa_kernel(SDPBackend.MATH):compare('deterministic_math')
    with sdpa_kernel(SDPBackend.MATH):
        torch.backends.cuda.preferred_blas_library('cublas')
        compare('deterministic_math_cublas')
    save(N/'logs/adapter-gpu.json',dict(weights=sha(f),checks=records,utc=v.now()))
if __name__=='__main__':check()
