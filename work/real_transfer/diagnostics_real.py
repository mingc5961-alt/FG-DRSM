"""Causal-prefix maturity strata and branch engagement on the 59-sortie fixed panel."""
import argparse
import csv
import json
from pathlib import Path
from collections import defaultdict
import numpy as np

HERE=Path(__file__).resolve().parent
CENTERS=('native','external','local','full')
H=np.array([2,3,5])


def records(sets,events):
    for flight,route in sorted(sets.items()):
        with np.load(events/f'{flight}.npz',allow_pickle=False) as src:
            t=src['t']
            truth=src['truth'][:,H*50]
            assert len(t)==49
            for b in ('raw','tuned'):
                paths={arm:src[b+'_'+arm+'_center'] for arm in CENTERS}
                has_e=src[b+'_full_has_e']>0
                has_l=src[b+'_full_has_l']>0
                def moved(a,c):
                    return np.max(np.abs(paths[a]-paths[c]),axis=(1,2))>1e-7
                for period,mask in [('all',np.ones(len(t),bool)),('before_60s',t<60),('from_60s',t>=60)]:
                    norm=lambda v:np.linalg.norm(v,axis=-1)
                    measures={}
                    for arm,path in paths.items():
                        xyz=path[:,H*2]
                        pos=norm(xyz-truth)
                        ang=np.rad2deg(np.arctan2(norm(np.cross(xyz,truth)),(xyz*truth).sum(-1)))
                        measures[arm]=dict(pos=pos[mask].mean(),angle=ang[mask].mean(),
                                           life=src[b+'_'+arm+'_life'][mask].mean())
                    for arm,v in measures.items():
                        yield dict(flight=flight,route=route,b=b,period=period,arm=arm,issues=int(mask.sum()),
                                   external_duration_support=int(has_e[mask].sum()),local_duration_support=int(has_l[mask].sum()),
                                   both_duration_support=int((has_e&has_l&mask).sum()),
                                   changed_vs_native=int(moved(arm,'native')[mask].sum()),
                                   full_changed_vs_external=int(moved('full','external')[mask].sum()),
                                   position_m=v['pos'],angle_deg=v['angle'],physical_life_s=v['life'],
                                   saved_position_m=measures['native']['pos']-v['pos'],
                                   saved_angle_deg=measures['native']['angle']-v['angle'],
                                   added_physical_life_s=v['life']-measures['native']['life'])


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--pilot',action='store_true')
    args=parser.parse_args()
    known={r['flight_id']:r['route'] for r in json.loads((HERE/'amov_windows.json').read_bytes())['records']}
    events=HERE/'events'
    ids={f.stem for f in events.glob('*.npz') if not f.stem.endswith('.partial')}
    assert ids and ids<=known.keys() and (args.pilot or ids==known.keys())
    data=defaultdict(list)
    for r in records({f:known[f] for f in ids},events):
        data['all',r['b'],r['period'],r['arm']].append(r)
        data[r['route'],r['b'],r['period'],r['arm']].append(r)
    summary=[]
    for (co,b,per,a),rows in sorted(data.items()):
        total=sum(r['issues'] for r in rows)
        summary_row=dict(subset=co,backbone=b,phase=per,center=a,flights=len(rows),issues=total)
        for name in ('external_duration_support','local_duration_support','both_duration_support',
                     'changed_vs_native','full_changed_vs_external'):
            count=sum(r[name] for r in rows)
            summary_row[name]=count
            summary_row[name+'_pct']=100*count/total
        for name in ('position_m','angle_deg','physical_life_s','saved_position_m','saved_angle_deg','added_physical_life_s'):
            summary_row[name]=np.mean([r[name] for r in rows])
        summary_row['flights_position_better']=sum(r['saved_position_m']>1e-9 for r in rows)
        summary_row['flights_position_worse']=sum(r['saved_position_m']< -1e-9 for r in rows)
        summary.append(summary_row)
    file=HERE/('support_maturity_pilot.csv' if args.pilot else 'support_maturity.csv')
    with file.open('w',encoding='utf-8-sig',newline='') as out:
        writer=csv.DictWriter(out,fieldnames=summary[0].keys())
        writer.writeheader()
        writer.writerows(summary)
    for r in summary:
        if r['subset']=='all' and r['center']=='full':
            print(r['backbone'],r['phase'],r['issues'],r['external_duration_support'],r['local_duration_support'],
                  r['changed_vs_native'],r['saved_position_m'],r['saved_angle_deg'],r['added_physical_life_s'])


if __name__=='__main__':
    main()
