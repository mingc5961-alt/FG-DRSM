"""Native deep center and its development-calibrated KF head, online or batched."""
from collections import defaultdict
from pathlib import Path
from time import perf_counter_ns
import json
import numpy as np
from gpu_models import CACHE,encode,infer,restore
from tabpfn_runtime import center as tabpfn_center
from deep_training import checkpoint,model_for
from deep_replay import DEEP,p,physical_matrices


class DeepService:
    def __init__(self,arm,device):
        self.arm,self.device=arm,device
        self.heads=defaultdict(p.core.OnlineTrack)
        self.hist=defaultdict(lambda:([],[]))
        self.model=None
        if arm in ('C4','C5','C7'):
            weight=checkpoint(arm)
            self.model=restore(model_for(arm,device),weight)
            tag=weight.parent.name
        elif arm=='C6':
            self.model=model_for(arm,device)
            tag=next((CACHE/'amazon/chronos-2').glob('*/model.safetensors')).parent.name
        elif arm=='C8':
            tag=next((CACHE/'Prior-Labs/TabPFN-v2-reg').glob('*/*.ckpt')).parent.name
        else:raise ValueError(arm)
        self.q=json.loads((DEEP/arm/tag/'calibration.json').read_bytes())['levels']['0.05']

    def reset(self):
        self.heads.clear();self.hist.clear()

    def buy_many(self,uids,obs):
        examples=[];raw=[]
        for uid,o in zip(uids,obs):
            ts,pos=self.hist[uid];ts.append(o.t);pos.append(o.position)
            raw.append((ts[-16:],pos[-16:]))
            examples.append(encode(*raw[-1]))
        if self.arm=='C8':
            plans=np.stack([tabpfn_center(t,pos,self.device) for t,pos in raw])
        else:plans=infer(self.model,self.arm,examples,self.device)
        return self.issue(uids,obs,plans)

    def issue(self,uids,obs,plans):
        kfs=[self.heads[u].update_kf(o.t,o.position) for u,o in zip(uids,obs)]
        mus,vs=map(np.stack,zip(*kfs))
        a,phys=physical_matrices(plans,mus,vs,np.stack([o.covariance for o in obs]))
        h=p.m.m4.issue_values(np.zeros_like(plans[:,:,:2]),a,self.q**2*phys,1.)
        return [p.closed.Purchase(o.t,plan,float(hold),self.arm) for o,plan,hold in zip(obs,plans,h)]

    def buy(self,uid,obs):
        return self.buy_many([uid],[obs])[0]
