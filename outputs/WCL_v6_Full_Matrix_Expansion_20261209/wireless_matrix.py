"""CPU simulation matrix, fine M8 points and E5-measured delay sensitivity jobs."""
from concurrent.futures import ProcessPoolExecutor,as_completed
import json
import os
from pathlib import Path
import numpy as np
from revised_closed_loop import simulate
from fixed_replay import HERE,p
from fine_grid import ALPHA,SCALES,frontier_at_one,prepare
from stage_e1 import update,digest

FULL=('L2_natural','L2_calibrated','L3_shared','L3_native','L4_shared','L4_native',
      'L5_Direct','L5_CQR','L6_native','L6_full','L9','L10')
REP=('L0','L2_calibrated','L3_native','L5_Direct','L6_native')
DELAY=('L0','L1','L2_natural','L2_calibrated','L3_native','L5_CQR')
FACTORS=(.5,.65,.8,1.,1.25,1.5,2.25,3.5)


def cases(stage):
    seeds=range(821100,821124 if stage=='E4' else 821148)
    for seed in seeds:
        for scene in ('R16','M8'):
            if stage=='fine':
                if scene=='M8':
                    for k in SCALES:yield scene,seed,849,'L0',ALPHA,k,0.,'old'
                continue
            if stage=='E4':
                for budget in (433,640,849,1440,2880,5760):
                    for method in REP:
                        for k in FACTORS:yield scene,seed,budget,method,.05,k,0.,'old'
                continue
            if stage=='delay':
                stats=json.loads((HERE/'E5/service_latency.json').read_bytes())
                for method in DELAY:
                    yield scene,seed,849,method,.05,1.,0.,'old'
                    for key in ('P50','P95'):
                        yield scene,seed,849,method,.05,1.,stats[method][key]/1000,'old'
                continue
            yield scene,seed,849,'L8',.05,1.,0.,'old'
            for budget in (433,849):
                for method in FULL+(('L8',) if budget==433 else ()):
                    for a in (.03,.05):
                        factors=FACTORS if a==.05 else (1.,)
                        for k in factors:yield scene,seed,budget,method,a,k,0.,'old'


def work(item):
    stage,case=item
    scene,seed,budget,method,alpha,scale,delay,transition=case
    path=HERE/'wireless'/scene/str(seed)/str(budget)/f'{method}_{alpha}_{scale}_{delay}_{transition}.json'
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():
        row=json.loads(path.read_bytes())
        if row.get('purchases')==budget and row.get('seed')==seed and 'load_650_mbps' in row:
            return row
    result=simulate(*case)
    p.jsonwrite(path,result)
    return result


def run(stage):
    prepare()
    jobs=list(cases(stage))
    rows=[];workers=int(os.environ['WCL_WORKERS'])
    p.warm()
    with ProcessPoolExecutor(workers) as pool:
        for i,row in enumerate(pool.map(work,((stage,c) for c in jobs),chunksize=1),1):
            rows.append(row)
            if i%8==0:update(f'{stage} 无线工作点 {i}/{len(jobs)}')
    tab=p.pd.DataFrame(rows)
    tables=HERE/'tables_csv';tables.mkdir(exist_ok=True)
    p.csvwrite(tables/f'{stage}_wireless.csv.gz',tab)
    if stage=='fine':
        means=tab.groupby(['method','alpha','scale'],as_index=False).agg(risk_pct=('risk_pct','mean'),net_mbps=('load_650_mbps','mean'))
        base=p.pd.read_csv(p.D/'module1_closed_loop/world_metrics.csv.gz')
        base=base[(base.scene=='M8')&(base.budget==849)&(base.group=='all')&(base.arm==p.PS)&(base.calibration=='mixed')]
        fixed=base.groupby(['alpha','scale'],as_index=False).agg(risk_pct=('risk_pct','mean'),net_mbps=('load_650_mbps','mean')).assign(method='L0')
        p.jsonwrite(tables/'M8_849_one_percent.json',frontier_at_one(p.pd.concat([fixed,means],ignore_index=True)))


if __name__=='__main__':
    import sys
    run(sys.argv[1])
