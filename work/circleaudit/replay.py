"""Evaluate one change to the paid-history lookup. Does not train or change native centers."""
import argparse
import csv
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[k]='1'
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'twinpilot'))
import pilot as base
from pilot_truth import load_paid,load_truth,position_and_angle,beam_life
ARM=['A','T','R','TR','V','TV']

def visit_extension(hist, rs, deltas, ends):
    """Keep strict route candidates; admit a previous paid visit after leaving its 30 m ball."""
    weights=rs.copy();q=hist[-1]
    if q.motion is None:return weights
    start=hist[-min(len(hist),4)].t
    points=np.array([f.pos for f in hist])
    for i,f in enumerate(hist):
        if i in rs or f.motion is None or f.t+10>=start:continue
        dist=np.linalg.norm(f.pos-q.pos)
        cosine=np.clip(q.heading@f.heading,-1,1)
        if dist>20 or cosine<np.cos(np.pi/6):continue
        if not np.any(np.linalg.norm(points[i+1:-1]-f.pos,axis=1)>30):continue
        if i not in deltas:
            ix=[j for j in range(i+1,len(hist)) if hist[j].t<=f.t+10]
            if not ix:continue
            assert hist[ix[-1]].t<start
            ages=np.array([hist[j].t-f.t for j in ix])
            observed=np.stack([hist[j].pos-f.pos for j in ix])
            original=base.interp3(ages,base.GRID,f.center)-f.center[0]
            knots=np.vstack([np.zeros(3),(observed-original)@f.axes.T])
            deltas[i]=base.interp3(base.GRID,np.r_[0.,ages],knots)@q.axes
            ends[i]=set(ix)
        weights[i]=float(np.exp(-.5*((dist/12)**2+(np.arccos(cosine)/np.deg2rad(20))**2)))
    return weights

def predictions(paid):
    histories=[[] for _ in range(16)];laps=[base.Lap() for _ in histories]
    issued=[]
    for ix,(uid,o,key,c,width) in enumerate(paid):
        h=histories[uid];base.append_fix(h,laps[uid],o,c)
        if len(h) not in base.N_SCORE:continue
        ts,rs,deltas,ends=base.memory(h)
        vs=visit_extension(h,rs,deltas,ends)
        assert rs.keys()<=vs.keys()
        t,r,v=[base.weights(x,ends) for x in (ts,rs,vs)]
        tr=base.both(t,r,ends);tv=base.both(t,v,ends)
        opts=[{},t,r,tr,v,tv]
        centers=np.stack([base.corrected(c,w,deltas) for w in opts])
        assert all(len(x)<=base.K for x in opts)
        if not v:assert np.array_equal(centers[1],centers[5])
        if rs==vs:assert np.array_equal(centers[2:4],centers[4:6])
        issued.append((ix,uid,len(h),o.t,len(t),len(r),len(v),set(r)!=set(v),centers))
    return issued

def run(job):
    split,pair,co=job;tag=f'{split}-{pair:02d}-{co}';out=HERE/'rows';out.mkdir(exist_ok=True)
    stream=load_paid(split,pair,co)
    pred=predictions(stream)
    archive=HERE.parent/'twinpilot/results'/(tag+'.npz')
    if pair<12 or split=='dev':
        with np.load(archive) as past:
            assert np.array_equal(past['event'],[r[0] for r in pred])
            assert np.array_equal(past['centers'][:,:4],np.stack([r[-1][:4] for r in pred]))
    if split=='dev':
        q=max((r for r in pred if r[0]<len(stream)-1),key=lambda v:(v[6]>0,v[7],v[0]))
        assert np.array_equal(q[-1],predictions(stream[:q[0]+1])[-1][-1])
    truth,labels=load_truth(split,pair,co,stream)
    n=0
    with (out/(tag+'.csv')).open('w',newline='',encoding='utf8') as f:
        writer=csv.writer(f);writer.writerow('pair cohort uid n t age stratum group arm meters degrees loss_db life_s tcount rcount vcount changed_donors'.split())
        for ix,uid,nfix,t,tc,rc,vc,change,centers in pred:
            y=labels[ix]
            if y is None or not y[1]:continue
            n+=1
            for a,center in zip(ARM,centers,strict=True):
                m,d,b=position_and_angle(center,truth[ix]);life=beam_life(center,truth[ix])
                if a=='A':assert life==y[0]
                for j,h in enumerate((2,3,5)):
                    writer.writerow((pair,co,uid,nfix,t,h,y[1][h,0],y[2],a,m[j],d[j],b[j],life,tc,rc,vc,int(change)))
    assert n==144
    return tag,n

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('stage',choices=['smoke','first','additional'])
    arg=p.parse_args().stage
    ids=range(1) if arg=='smoke' else range(12) if arg=='first' else range(12,24)
    split='dev' if arg=='smoke' else 'confirm'
    if split=='confirm':
        assert all((HERE/'rows'/f'dev-00-{c}.csv').exists() for c in ('R16','M8'))
    with ProcessPoolExecutor(max_workers=6) as ex:
        for resp in ex.map(run,[(split,i,c) for i in ids for c in ('R16','M8')]):print(*resp,flush=True)
