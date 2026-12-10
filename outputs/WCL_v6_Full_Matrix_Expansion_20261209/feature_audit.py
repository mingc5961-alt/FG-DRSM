"""Check the entire development feature population against causally issued v6 features."""
import os
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from fixed_replay import CAL,HERE,p
from revised_heads import features


def compare(path):
    scene,s,b=path.stem.split('-')
    users,obs,selected,*_=p.panel.sim(scene,int(s),int(b),True)
    where={i:j for j,i in enumerate(selected)}
    tracks=defaultdict(p.ReceiptTrack)
    with np.load(path) as z:
        err=0.
        for i,(u,o) in enumerate(zip(users,obs)):
            track=tracks[u]
            mu,v=track.update_kf(o.t,o.position)
            (plan,_),_,packet=track.paid(o,True,False,True)
            if i in where:
                online=features(packet,plan,o,mu,v)
                err=max(err,float(abs(online-z['x'][where[i]]).max()))
        if err>1e-9:raise ValueError((path.name,err))
        return path.name,list(z['key'].astype(str)),err

def main():
    p.warm()
    with ProcessPoolExecutor(int(os.environ.get('WCL_WORKERS','1'))) as pool:
        rows=list(pool.map(compare,sorted(CAL.glob('*.npz'))))
    n=len({k for _,keys,_ in rows for k in keys})
    assert n==1440
    p.jsonwrite(HERE/'state/feature_alignment.json',dict(unique_prefixes=n,features=635,max_abs=max(r[2] for r in rows),
                development=[dict(file=fn,n=len(ks),max_abs=err) for fn,ks,err in rows]))

if __name__=='__main__':main()
