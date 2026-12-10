from functools import lru_cache
import numpy as np
from fixed_replay import HERE,p

@lru_cache(maxsize=1)
def service():
    import torch
    from foundation_service import DeepService
    torch.set_num_threads(1)
    return DeepService('C6','cpu')

def issue(sequences,precision='bf16'):
    from gpu_models import encode
    import torch
    s=service();s.reset()
    flat=[o for seq in sequences for o in seq]
    ts=[];positions=[];contexts=[]
    for obs in flat:
        ts.append(obs.t);positions.append(obs.position);contexts.append(encode(ts,positions))
    plans=[]
    with torch.inference_mode(),torch.autocast('cpu',dtype=torch.bfloat16,enabled=precision=='bf16'):
        for j in range(0,len(flat),64):
            _,reg,origin=map(np.stack,zip(*contexts[j:j+64]))
            ctx=torch.from_numpy(reg[:,:,:3]).transpose(1,2).reshape(-1,reg.shape[1])
            result=s.model(context=ctx,num_output_patches=2,group_ids=torch.arange(len(ctx)))
            out=result.quantile_preds
            delta=out[:,out.shape[1]//2,:20].reshape(-1,3,20).transpose(1,2).float().numpy()
            plans.extend(np.concatenate((origin[:,None],origin[:,None]+delta),axis=1))
    issued=s.issue([0]*len(flat),flat,np.stack(plans))
    groups=[];offset=0
    for seq in sequences:
        groups.append(issued[offset:offset+len(seq)]);offset+=len(seq)
    return groups

if __name__=='__main__':
    from common_patch import *
    from real_link import traces,measure
    scene='AMOVFLY';unit='UavG_P0A10VarS4_1';cadence=3.4
    parts,times,obs=traces(scene,unit,cadence)
    old=json.loads((HERE/'wireless_real'/scene/unit/'L7/3.4.json').read_bytes())
    rows={}
    for prec in ['bf16','fp32']:
        actual=measure(unit,parts,times,issue(obs,prec))
        rows[prec]={k:actual[k]-old[k] for k in actual if actual[k] is not None}
    p.jsonwrite(ROOT/'l7_cpu_reconstruction_probe.json',dict(scene=scene,unit=unit,cadence_s=cadence,differences=rows))
