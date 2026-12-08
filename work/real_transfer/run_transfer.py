"""Frozen synthetic models and deployment workpoints, replayed on AMOVFLY."""
import argparse
import csv
import json
import os
import sys
from functools import lru_cache
from pathlib import Path
from time import perf_counter

for name in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS'):
    os.environ[name]='1'
from centers_real import predict
from flights_real import load_flight,windows
import numpy as np
HERE=Path(__file__).resolve().parent
LIFE=HERE.parent/'life_factorial'
sys.path.insert(0,str(LIFE))
import compare
import ext_features
import local_features
import score180


@lru_cache(maxsize=2)
def source(b):
    policies=json.loads((LIFE/'policies'/f'{b}-R16.json').read_bytes())['frozen']
    assert all(len(settings)==1 and settings[0][1]==1 for settings in policies.values())
    return compare.train(b), {a:settings[0][0] for a,settings in policies.items()}


def geometric_inputs(paid,center,width):
    tube_life=score180.issued(center,width,2**2.5)
    features=[]
    prev=None
    for (uid,obs,*rest),g in zip(paid,tube_life):
        assert uid==0
        p=obs.position
        v=(p-prev.position)/(obs.t-prev.t) if prev is not None else np.zeros(3)
        r=np.linalg.norm(p)
        omega=np.linalg.norm(np.cross(v,p))/r**2
        features.append([np.log1p(len(features)+1),np.log(r),np.log1p(100*omega),np.log1p(g)])
        prev=obs
    return np.asarray(features)


def process(win):
    flight=win['flight_id']
    result=HERE/'results'/f'{flight}.csv'
    evidence=HERE/'events'/f'{flight}.npz'
    if result.is_file() and evidence.is_file():
        return
    start=perf_counter()
    m,paid,truth=load_flight(win)
    p=predict(paid)
    rows=[]
    archived=dict(t=np.array([r[1].t for r in paid]),truth=truth,prefix=np.array([r[2] for r in paid]))
    n=len(paid)
    for b in ('raw','tuned'):
        tr,factors=source(b)
        width=p[b+'_tube']
        for center_name,center_key in [('native',b+'0'),('external',b+'_E'),('local',b+'_L'),('full',b+'_FULL')]:
            c=p[center_key]
            arch=b+'_'+center_name
            archived[arch+'_center']=c
            geom=geometric_inputs(paid,c,width)
            if center_name=='full':
                e=ext_features.extract(c,p['library'],np.arange(n))
                l=local_features.extract(paid,c,np.arange(n))
                quantiles,support=compare.predict(tr,dict(g=geom,e=e,l=l))
                archived[arch+'_has_l']=l[:,0]
                archived[arch+'_has_e']=e[:,0]
            else:
                d=compare.distances(tr['g'],geom)
                quantiles={'G':compare.base_quantile(d,tr['life'])}
            g=score180.geometry(c,truth)
            archived[arch+'_life']=g['life_s']
            for arm,q in quantiles.items():
                archived[arch+'_q_'+arm]=q
                hold=np.minimum(10.,np.floor(q*factors[arm]*50+1e-10)/50)
                decision=score180._decision(g['life_s'],hold)
                metrics=score180.world_metrics(dict(**g,**decision))
                rows.append(dict(flight_id=flight,route=m['route'],date=m['session'].split()[0],backbone=b,
                                 center=center_name,head=arm,issues=n,**metrics))
    tmp=evidence.with_suffix('.partial.npz')
    np.savez_compressed(tmp,**archived)
    tmp.replace(evidence)
    temp=result.with_suffix('.partial')
    with temp.open('w',encoding='utf-8-sig',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    temp.replace(result)
    print('flight',flight,len(rows),'arms',round(perf_counter()-start,2),'s',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--limit',type=int)
    args=parser.parse_args()
    for folder in ('results','events'):
        (HERE/folder).mkdir(exist_ok=True)
    for win in windows()[:args.limit]:
        process(win)
