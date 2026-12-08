"""The published spatial external-bank query, without its downstream lifetime head.

candidates_for returns paths, costs, sortie IDs, donor anchors, stretches and counts
for every paid event, in precisely the order of the supplied, verified archive.
Only current/past fixes on the same aircraft enter retrieval. Every trajectory in
the independent 16,384-sortie bank is eligible, regardless of the native model.
"""
from functools import lru_cache
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

import numpy as np

HERE=Path(__file__).resolve().parent
BANK=HERE/'public_bank'
CACHE=HERE/'external_cache'
ANCHORS=np.arange(10.,171.,2.)
GRID=np.arange(0,501,25)*.02
DT=.02
K=8


def unit(x):
    return x/np.maximum(np.linalg.norm(x,axis=-1,keepdims=True),1e-12)


def bases(v):
    norm=unit(v[:,:2])
    zero=np.zeros(len(v))
    return np.stack([np.column_stack([norm,zero]),np.column_stack([-norm[:,1],norm[:,0],zero]),
                     np.column_stack([zero,zero,np.ones(len(v))])],axis=1)


@lru_cache(maxsize=1)
def bank():
    from scipy.spatial import cKDTree
    audit=json.loads((BANK/'verified.json').read_bytes())
    assert audit['flights']==audit['per_sortie_hashes_verified']==16384 and audit['dt']==DT
    coords=np.load(BANK/'coordinates.npy',mmap_mode='r')
    desc=np.load(BANK/'descriptors.npy',mmap_mode='r').reshape(-1,5)
    return coords,cKDTree(desc)


def query(history,traces,tree):
    if len(history)<3:return None
    tail=history[-4:]
    ts=np.array([o.t for o in tail])-tail[-1].t
    pos=np.stack([o.position for o in tail])
    if len(tail)==4 and ts[0]<-10:ts,pos=ts[1:],pos[1:]
    if ts[0]<-10 or np.min(np.diff(ts))<=0:return None
    gaps=np.diff(ts)
    vel=np.diff(pos,axis=0)/gaps[:,None]
    if np.linalg.norm(vel[-1,:2])<.5:return None
    axes=bases(vel[-1:])[0]
    descriptor=[np.linalg.norm(vel[-1,:2]),vel[-1,2],np.linalg.norm(vel[0,:2]),vel[0,2],
                (unit(vel[-1])-unit(vel[0]))@axes[1]*3]
    _,pool=tree.query(descriptor,k=min(64,tree.n))
    ids,ia=np.divmod(np.atleast_1d(pool),len(ANCHORS))
    anchors=ANCHORS[ia]
    def sample(flight_ids,times):
        fractions=times/DT
        low=np.floor(fractions).astype(int)
        high=np.minimum(low+1,traces.shape[1]-1)
        p=traces[flight_ids[:,None],low]
        return p+(fractions-low)[...,None]*(traces[flight_ids[:,None],high]-p)
    old=sample(ids,anchors[:,None]+ts)
    velocity=np.diff(old,axis=1)/gaps[:,None]
    speed=np.linalg.norm(velocity[:,-1,:2],axis=1)
    stretch=np.clip(np.linalg.norm(vel[-1,:2])/np.maximum(speed,1e-16),.7,1.3)
    good=(speed>=.5)&(anchors+10*stretch<=180)&(anchors+ts[0]*stretch>=0)
    if not good.any():return None
    ids,anchors,stretch=ids[good],anchors[good],stretch[good]
    ref=sample(ids,anchors[:,None]+ts*stretch[:,None])
    rb=bases(ref[:,-1]-ref[:,-2])
    shape=(ref-ref[:,-1:])@rb.swapaxes(1,2)
    diff=(pos-pos[-1])@axes.T-shape
    speed_err=np.linalg.norm(np.linalg.norm(vel,axis=1)-np.linalg.norm(np.diff(ref,axis=1)/gaps[:,None],axis=2),axis=1)
    cost=speed_err/5+np.sqrt(np.mean(diff**2,axis=(1,2)))/8
    order=np.lexsort((anchors,ids,cost))
    selected=[]; seen=set()
    for ix in order:
        if ids[ix] not in seen:
            seen.add(ids[ix]); selected.append(ix)
            if len(selected)==K:break
    sel=np.array(selected,dtype=int)
    future=sample(ids[sel],anchors[sel,None]+GRID*stretch[sel,None])
    paths=(future-future[:,:1])@rb[sel].swapaxes(1,2)@axes+pos[-1]
    return paths,cost[sel],ids[sel],anchors[sel],stretch[sel]


def fingerprint(paid):
    d=hashlib.sha256()
    for uid,o,key,*_ in paid:
        d.update(int(uid).to_bytes(2,'little'))
        d.update(np.asarray([o.t,*o.position],dtype='<f8').tobytes())
        d.update(bytes.fromhex(key))
    return d.hexdigest()


def candidates_for(split,pair,cohort,paid):
    if split not in ('fit','cal','dev','confirm') or cohort not in ('M8','R16') or not 0<=pair<100:
        raise ValueError((split,pair,cohort))
    tag=f'{split}-{pair:02d}-{cohort}'
    CACHE.mkdir(exist_ok=True)
    file=CACHE/(tag+'.npz'); sig=fingerprint(paid)
    version=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    if file.exists():
        with np.load(file,allow_pickle=False) as z:
            if z['fingerprint'].item()==sig and z['version'].item()==version:
                return {k:z[k] for k in ('paths','costs','flight_ids','anchors','stretches','count')}
    traces,tree=bank()
    n=len(paid)
    paths=np.full((n,K,21,3),np.nan);costs=np.full((n,K),np.nan)
    ids=np.full((n,K),-1,dtype=np.int32);anchors=np.full((n,K),np.nan);stretches=anchors.copy()
    count=np.zeros(n,dtype=np.uint8)
    histories=[[] for _ in range(16)]
    for i,(uid,o,*_) in enumerate(paid):
        h=histories[uid]
        if h and o.t<=h[-1].t:raise ValueError('Non-causal or unordered paid inputs')
        h.append(o)
        cand=query(h,traces,tree)
        if cand is None:continue
        q=len(cand[1]); count[i]=q
        paths[i,:q],costs[i,:q],ids[i,:q],anchors[i,:q],stretches[i,:q]=cand
        assert np.isfinite(paths[i,:q]).all()
        assert np.array_equal(paths[i,:q,0,:],np.broadcast_to(o.position,(q,3)))
    data=dict(paths=paths,costs=costs,flight_ids=ids,anchors=anchors,stretches=stretches,count=count)
    with tempfile.NamedTemporaryFile(dir=CACHE,delete=False) as t:
        np.savez_compressed(t,**data,fingerprint=sig,version=version)
    os.replace(t.name,file)
    return data


def main():
    sys.path.insert(0,str(HERE.parent/'twinpilot_geo'))
    from pilot_truth import load_paid
    p=argparse.ArgumentParser()
    p.add_argument('jobs',nargs='*',help='SPLIT:PAIR[:COHORT] e.g. dev:0, or all frozen split pairs')
    opts=p.parse_args()
    defaults=[f'{s}:{i}' for s,ids in [('fit',range(4)),('dev',[0]),('cal',[0]),('confirm',range(24,28))] for i in ids]
    for item in opts.jobs or defaults:
        split,x,*cohort=item.split(':')
        for co in cohort or ['R16','M8']:
            pair=int(x)
            paid=load_paid(split,pair,co)
            res=candidates_for(split,pair,co,paid)
            print(split,pair,co,'paid',len(paid),'supported',sum(res['count']>0),flush=True)

if __name__=='__main__':main()
