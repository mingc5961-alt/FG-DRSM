"""How often a frozen correction points toward the measured future or overshoots it."""
import csv
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

HERE=Path(__file__).resolve().parent
OUT=HERE.parents[1]/'outputs'/'实飞规律航迹迁移'


def main():
    wins=json.loads((HERE/'amov_windows.json').read_bytes())['records']
    cases=defaultdict(list)
    h=np.array([2,3,5])
    for r in wins:
        with np.load(HERE/'events'/f"{r['flight_id']}.npz") as z:
            target=z['truth'][:,h*50,:]
            for b in ('raw','tuned'):
                for source,arm in [('native','external'),('native','local'),('external','full'),('native','full')]:
                    origin=z[f'{b}_{source}_center'][:,h*2,:]
                    dest=z[f'{b}_{arm}_center'][:,h*2,:]
                    needed=target-origin
                    change=dest-origin
                    step2=np.sum(change**2,axis=-1)
                    dot=np.sum(needed*change,axis=-1)
                    delta_sqerr=step2-2*dot
                    np.testing.assert_allclose(delta_sqerr,np.sum((target-dest)**2,axis=-1)-np.sum(needed**2,axis=-1),atol=1e-9)
                    # Classify only non-negligible corrections. Categories exhaust this set.
                    active=step2>1e-6
                    wrong=active&(dot<=0)
                    too_far=active&(dot>0)&(2*dot<=step2)
                    improved=active&(2*dot>step2)
                    assert (wrong|too_far|improved).sum()==active.sum()
                    measures=dict(points=active.size,active=int(active.sum()),wrong=int(wrong.sum()),
                                  too_far=int(too_far.sum()),improved=int(improved.sum()),
                                  sum_step=float(np.sqrt(step2[active]).sum()),sum_dmse=float(delta_sqerr.sum()))
                    for subset in ('ALL',r['route']):
                        cases[subset,b,source,arm].append(measures)
    rows=[]
    for (subset,b,src,arm),worlds in sorted(cases.items()):
        totals={k:sum(x[k] for x in worlds) for k in worlds[0]}
        n=totals['active']
        rows.append(dict(subset=subset,backbone=b,reference=src,center=arm,flights=len(worlds),
                         points=totals['points'],active_at_1mm=n,active_pct=100*n/totals['points'],
                         away_pct=100*totals['wrong']/n,positive_projection_but_worse_pct=100*totals['too_far']/n,
                         improved_pct=100*totals['improved']/n,mean_active_shift_m=totals['sum_step']/n,
                         delta_mean_squared_3d_error_m2=totals['sum_dmse']/totals['points']))
    OUT.mkdir(exist_ok=True,parents=True)
    with (OUT/'位置修正方向诊断.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)


if __name__=='__main__':
    main()
