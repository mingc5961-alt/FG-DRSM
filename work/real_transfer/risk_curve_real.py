"""Frozen simulated R16 policies and separate descriptive two-risk matching on AMOVFLY.

Every branch shares a fixed FULL center within each backbone. For the matched
comparison, a mixture draws one scalar per flight, not per issue or after seeing
the flight. Each component is a previously enumerated simulation-grid policy.
Mixture coefficients are retrospective estimates from this evaluation cohort.
"""
import argparse
import csv
import json
import os
from pathlib import Path
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
FACTORIAL=HERE.parent/'life_factorial'
sys.path.insert(0,str(FACTORIAL))
import compare as previous
OUT=HERE.parents[1]/'outputs'/'实飞规律航迹迁移'/'实飞等风险曲线.csv'
ARMS=previous.ARMS


def dataset(folder,manifest,pilot):
    known={r['flight_id']:r['route'] for r in json.loads(manifest.read_bytes())['records']}
    files={f.stem:f for f in folder.glob('*.npz') if not f.stem.endswith('.partial')}
    if not files or not set(files)<=known.keys():
        raise ValueError('No flight receipts, or unknown flight IDs')
    if not pilot and set(files)!=known.keys():
        raise ValueError(f'Incomplete frozen cohort, got {len(files)}/{len(known)}')
    arrays={}
    for flight,f in sorted(files.items()):
        with np.load(f,allow_pickle=False) as rec:
            for b in ('raw','tuned'):
                true=rec[b+'_full_life']
                if true.shape!=(49,) or not np.isfinite(true).all() or np.any((true<0)|(true>10)):
                    raise ValueError(f'Invalid {flight}/{b} beam life')
                mask=np.ones(len(true),dtype=bool)
                for a in ARMS:
                    q=rec[b+'_full_q_'+a]
                    if q.shape!=true.shape or not np.isfinite(q).all() or np.any(q<0):
                        raise ValueError(f'Invalid {flight}/{b}/{a} duration')
                    metrics=previous.metrics(q,true,mask)
                    hold=np.minimum(10.,np.floor(previous.GRID[:,None]*q[None,:]*50+1e-10)/50)
                    positive=(hold>0).mean(axis=1)
                    physical=np.full(len(previous.GRID),true.mean())
                    arrays[flight,b,a]=np.column_stack((metrics,positive,physical))
    return {f:known[f] for f in files},arrays


def frozen_policy(b):
    plans=json.loads((FACTORIAL/'policies'/f'{b}-R16.json').read_bytes())['frozen']
    weights={}
    for a in ARMS:
        w=np.zeros(len(previous.GRID))
        for scale,prob in plans[a]:
            k=np.flatnonzero(np.isclose(previous.GRID,scale,atol=1.e-12,rtol=0))
            if len(k)!=1:
                raise ValueError('Frozen multiplier is outside the archived policy grid')
            w[k[0]]+=prob
        np.testing.assert_allclose(w.sum(),1.)
        weights[a]=w
    return weights


def match(mean_curves):
    limits={}
    unsupported=[]
    for a,v in mean_curves.items():
        bounds=v[:,0].min(),v[:,0].max()
        if bounds[0]>previous.RISK+1e-10 or bounds[1]<previous.RISK-1e-10:
            unsupported.append(a)
        else:
            limits[a]=(previous.solve(v[:,1],v)@v[:,1], previous.solve(-v[:,1],v)@v[:,1])
    if unsupported:
        return {},limits,'1% outside achievable incidence range for '+','.join(unsupported)
    target=max(v[0] for v in limits.values())
    ceiling=min(previous.CAP,min(v[1] for v in limits.values()))
    if target>ceiling+1e-10:
        return {},limits,f'No overlap at <=0.02 s: intersection lower {target:.12g}, upper {ceiling:.12g}'
    result={a:previous.solve(v[:,2],v,target) for a,v in mean_curves.items()}
    for a,w in result.items():
        np.testing.assert_allclose(w@mean_curves[a][:,:2],[previous.RISK,target],rtol=0,atol=1.e-8)
    return result,limits,''


def summarize(sets,curves):
    groups={'all':sorted(sets)}
    for route in sorted(set(sets.values())):
        groups[route]=sorted(f for f,v in sets.items() if v==route)
    rows=[]
    for name,flights in groups.items():
        for b in ('raw','tuned'):
            panel={a:np.stack([curves[f,b,a] for f in flights]) for a in ARMS}
            avg={a:v.mean(0) for a,v in panel.items()}
            paired,limits,reason=match(avg)
            for comparison,policy in [('frozen_sim_R16',frozen_policy(b)),('matched_on_real',paired)]:
                per={a:(panel[a].transpose(0,2,1)@w) for a,w in policy.items()}
                for a in ARMS:
                    status=reason if not policy else ''
                    row=dict(subset=name,backbone=b,center='full',comparison=comparison,head=a,
                             flights=len(flights),issues=49*len(flights),status=status or 'evaluated',
                             grid_min_incidence_pct=100*min(avg[a][:,0]),grid_max_incidence_pct=100*max(avg[a][:,0]),
                             attainable_min_overrun_at_1pct_s=limits.get(a,('',''))[0],
                             attainable_max_overrun_at_1pct_s=limits.get(a,('',''))[1],
                             over_pct='',over_s='',miss_s='',issued_s='',saved_s='',saved_pct='',
                             positive_issuance_pct='',zero_scale_flight_pct='',physical_life_s='',
                             issued_divided_by_physical_pct='',
                             flights_better='',flights_worse='',mix='')
                    if policy:
                        p,o,m,h,positive,life=per[a].mean(0)
                        g=per['G'][:,2]
                        d=g-per[a][:,2]
                        row.update(over_pct=100*p,over_s=o,miss_s=m,issued_s=h,saved_s=d.mean(),
                                   saved_pct=100*d.mean()/g.mean() if g.mean()>0 else '',
                                   positive_issuance_pct=100*positive,zero_scale_flight_pct=100*policy[a][0],
                                   physical_life_s=life,issued_divided_by_physical_pct=100*h/life if life>0 else '',
                                   flights_better=int((d>1.e-9).sum()),flights_worse=int((d< -1.e-9).sum()),
                                   mix=json.dumps([[round(float(x),2),float(w)] for x,w in zip(previous.GRID,policy[a])
                                                   if w>1.e-10],separators=(',',':')))
                    rows.append(row)
    return rows


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pilot',action='store_true',help='permit subset only, stored outside release folder')
    args=parser.parse_args()
    sets,data=dataset(HERE/'events',HERE/'amov_windows.json',args.pilot)
    rows=summarize(sets,data)
    out=HERE/'risk_curve_pilot.csv' if args.pilot else OUT
    out.parent.mkdir(parents=True,exist_ok=True)
    temp=out.with_suffix('.tmp')
    with temp.open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    os.replace(temp,out)
    for r in rows:
        if r['subset']=='all':
            print(r['backbone'],r['comparison'],r['head'],r['status'],r['over_pct'],r['over_s'],r['miss_s'],r['saved_s'])


if __name__=='__main__':
    main()
