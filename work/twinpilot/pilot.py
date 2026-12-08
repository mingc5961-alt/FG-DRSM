"""CPU pilot. All methods receive only paid records until all centers are saved."""
import argparse
import ast
import csv
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

for key in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[key]='1'
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'twinpilot_geo'))
from pilot_truth import GRID, HORIZONS, load_paid, load_truth, beam_life, position_and_angle

# Load the exact upstream paid-observation lap counter without the optional KD-tree package.
def lap_class():
    path=HERE.parent/'credit-src/src/signals.py'
    source=ast.parse(path.read_text(encoding='utf8'))
    node=next(n for n in source.body if isinstance(n,ast.ClassDef) and n.name=='Lap')
    env={'np':np}
    exec(compile(ast.Module(body=[node],type_ignores=[]),str(path),'exec'),env)
    return env['Lap']

Lap=lap_class()
ARMS=['A','T','R','TR','CV']
N_SCORE={1,2,3,4,6,8,12,24,40}
K=4

@dataclass
class Fix:
    t:float
    pos:np.ndarray
    center:np.ndarray
    heading:np.ndarray
    axes:np.ndarray
    motion:np.ndarray
    lap:int

def append_fix(hist,lap,obs,center):
    t=obs.t
    point=np.asarray(obs.position)
    heading=np.zeros(3);axes=None;motion=None
    if hist:
        dt=t-hist[-1].t
        v=(point-hist[-1].pos)/dt
        if np.linalg.norm(v)>=.5:heading=v/np.linalg.norm(v)
        if np.linalg.norm(v[:2])>=.5:
            ex=v[:2]/np.linalg.norm(v[:2])
            axes=np.array([[ex[0],ex[1],0],[-ex[1],ex[0],0],[0,0,1]])
            if len(hist)>=2:
                dt0=hist[-1].t-hist[-2].t
                old=(hist[-1].pos-hist[-2].pos)/dt0
                if np.linalg.norm(old[:2])>=.5:
                    dtmid=(dt+dt0)/2.
                    turn=np.arctan2(old[0]*v[1]-old[1]*v[0],old[:2]@v[:2])/dtmid
                    speed=np.linalg.norm(v[:2])
                    motion=np.array([speed/4,(speed-np.linalg.norm(old[:2]))/dtmid/1.5,turn/.2,v[2]/2])
    lap.arrive(point,heading)
    hist.append(Fix(t,point,center,heading,axes,motion,lap.count))

def interp3(x,t,v):
    return np.stack([np.interp(x,t,col) for col in np.asarray(v).T],axis=-1)

def memory(hist):
    query=hist[-1]
    if query.motion is None:return {},{},{},{}
    start=hist[-min(4,len(hist))].t
    t_scores={};r_scores={};deltas={};endpoints={}
    for i,old in enumerate(hist):
        if old.motion is None or old.t+10>=start: continue
        dt=old.motion-query.motion
        d2=float(dt@dt)
        t_weight=np.exp(-d2/2) if d2<=4 else 0.
        r_weight=0.
        dist=np.linalg.norm(query.pos-old.pos)
        cosine=np.clip(old.heading@query.heading,-1,1)
        if old.lap<query.lap and dist<=20 and cosine>=np.cos(np.pi/6):
            r_weight=np.exp(-.5*((dist/12)**2+(np.arccos(cosine)/np.deg2rad(20))**2))
        if t_weight==0 and r_weight==0:continue
        ix=[j for j in range(i+1,len(hist)) if hist[j].t<=old.t+10]
        if not ix:continue
        assert hist[ix[-1]].t<start
        ages=np.array([hist[j].t-old.t for j in ix])
        observed=np.stack([hist[j].pos-old.pos for j in ix])
        original=interp3(ages,GRID,old.center)-old.center[0]
        # Displacement residuals use only settled paid endpoints in the old flight frame.
        knots=np.vstack([np.zeros(3),(observed-original)@old.axes.T])
        deltas[i]=interp3(GRID,np.r_[0.,ages],knots)@query.axes
        endpoints[i]=set(ix)
        if t_weight:t_scores[i]=float(t_weight)
        if r_weight:r_scores[i]=float(r_weight)
    return t_scores,r_scores,deltas,endpoints

def select(scores,endpoints):
    used=set();out={}
    for i in sorted(scores,key=lambda j:(-scores[j],j)):
        if used.isdisjoint(endpoints[i]):
            out[i]=scores[i];used.update(endpoints[i])
            if len(out)==K:break
    return out

def weights(scores,endpoints):
    top=select(scores,endpoints)
    total=1+sum(top.values())   # shrink weak or single-donor corrections toward native
    return {i:v/total for i,v in top.items()}

def both(t,r,endpoints):
    if not t:return r
    if not r:return t
    merged={i:.5*t.get(i,0)+.5*r.get(i,0) for i in (t.keys()|r.keys())}
    chosen=select(merged,endpoints)
    rescale=sum(merged.values())/sum(chosen.values())
    return {i:s*rescale for i,s in chosen.items()}

def corrected(center,w,delta):
    if not w:return center.copy()
    correction=.5*sum(weight*delta[i] for i,weight in w.items())
    limit=2*GRID
    correction*=np.minimum(1.,limit/np.maximum(np.linalg.norm(correction,axis=1),1e-10))[:,None]
    return center+correction

def constant_velocity(hist):
    recent=hist[-3:];ts=np.array([f.t for f in recent]);x=np.stack([f.pos for f in recent])
    if len(ts)<2:return np.tile(x[-1],(len(GRID),1))
    offsets=ts-ts.mean(); velocity=offsets@x/(offsets@offsets)
    return x[-1]+GRID[:,None]*velocity

def predict(paid):
    users=[[] for _ in range(16)];laps=[Lap() for _ in users];entries=[]
    for event,(uid,obs,key,c,width) in enumerate(paid):
        hist=users[uid]
        append_fix(hist,laps[uid],obs,c)
        n=len(hist)
        if n not in N_SCORE:continue
        ts,rs,delta,endpoints=memory(hist)
        tw=weights(ts,endpoints);rw=weights(rs,endpoints)
        tr=both(tw,rw,endpoints)
        paths=np.stack([c,corrected(c,tw,delta),corrected(c,rw,delta),corrected(c,tr,delta),constant_velocity(hist)])
        assert all(len(q)<=K for q in [tw,rw,tr]) and np.array_equal(paths[:4,0],np.broadcast_to(c[0],(4,3)))
        if not rw:assert np.array_equal(paths[1],paths[3])
        if not tw:assert np.array_equal(paths[2],paths[3])
        entries.append((event,uid,n,obs.t,len(tw),len(rw),len(tr),paths))
    return entries

def run_world(job):
    split,pair,co=job;tag=f'{split}-{pair:02d}-{co}'
    dest=HERE/'results';dest.mkdir(exist_ok=True)
    paid=load_paid(split,pair,co)
    pred=predict(paid)
    arrays=np.stack([v[-1] for v in pred])
    np.savez_compressed(dest/(tag+'.npz'),event=np.array([e[0] for e in pred]),centers=arrays)
    if split=='dev':
        # Repeat truncated online history, including a query with old records when possible.
        chosen=max((e for e in pred if e[0]<len(paid)-1),key=lambda x:(x[5]>0,x[4]>0,x[0]))
        short=predict(paid[:chosen[0]+1])[-1]
        if not np.array_equal(short[-1],chosen[-1]):raise ValueError('future changed an issued center')
    truth,labels=load_truth(split,pair,co,paid)
    rows=[];n_ok=0
    for event,uid,n,t,ts,rs,count,centers in pred:
        label=labels[event]
        if label is None or not label[1]:continue
        for name,forecast in zip(ARMS,centers):
            meters,deg,loss=position_and_angle(forecast,truth[event])
            life=beam_life(forecast,truth[event])
            if name=='A':
                assert life==label[0];n_ok+=1
            for j,h in enumerate(HORIZONS):
                rows.append([split,pair,co,uid,n,t,int(h),label[1][int(h),0],name,meters[j],deg[j],loss[j],life,ts,rs,count])
    with (dest/(tag+'.csv')).open('w',encoding='utf-8',newline='') as f:
        writer=csv.writer(f);writer.writerow('split pair cohort uid n t age stratum arm meters degrees loss_db life_s time_support route_support total_tr_donors'.split());writer.writerows(rows)
    assert n_ok==144
    return tag,n_ok

def main():
    p=argparse.ArgumentParser()
    p.add_argument('stage',choices=['smoke','confirm','collect'])
    args=p.parse_args()
    if args.stage=='collect':
        import pandas as pd
        f=pd.concat([pd.read_csv(path) for path in sorted((HERE/'results').glob('*.csv'))],ignore_index=True)
        assert len(f)==26*144*3*5 and f.arm.nunique()==5
        f[f.arm!='CV'].to_csv(HERE/'eval_rows.csv',index=False)
        f.to_csv(HERE/'all_rows.csv.gz',index=False)
        return
    if args.stage=='confirm':
        assert all((HERE/'results'/f'dev-00-{c}.csv').is_file() for c in ('M8','R16'))
    pairs=range(1 if args.stage=='smoke' else 12)
    split='dev' if args.stage=='smoke' else 'confirm'
    jobs=[(split,i,c) for i in pairs for c in ('R16','M8')]
    with ProcessPoolExecutor(min(6,len(jobs))) as ex:
        for res in ex.map(run_world,jobs):print(res,flush=True)

if __name__=='__main__':main()
