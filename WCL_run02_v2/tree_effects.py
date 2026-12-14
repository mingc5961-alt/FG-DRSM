"""Exploratory within-head contrasts, 48 paired world seeds. Run after claims.py and receipt validation."""
from pathlib import Path
import argparse,csv,json
import numpy as np
from claims import read,need,parseflag

def run(folder,evaluation,eligibility,out):
    d=json.loads((folder/'design.json').read_text(encoding='utf-8'))
    ids=sorted(d['seeds']['NEST'])
    need(len(set(ids))==48 and ids==sorted(d['seeds']['TEST'])[:48],'NEST')
    cells=read(folder/'matrix.csv')
    study={(r['panel'],r['arm'],r['mode']):r for r in cells if r['block'] in ('B1_MAIN','B2_TREE')}
    ev=read(evaluation)
    checks=read(eligibility)
    need(len(ev)==d['evaluation']['tasks'] and all(r['status']=='OK' for r in ev),'not ready')
    need(len({r['version'] for r in ev+checks})==1 and ev[0]['version'],'version mismatch')
    data={r['task_id']:r for r in ev}
    need(len(data)==len(ev),'duplicate task')
    ok={r['scale_key']:all([parseflag(r['tune_ok']),parseflag(r['check_ok'])]) for r in checks}
    need(len(checks)==len(ok)==38,'eligibility')
    draw=np.random.Generator(np.random.PCG64(d['bootstrap_seed'])).integers(0,48,(10000,48))
    contrasts={'EL-0':[1,0,0,-1],'EL-L':[1,-1,0,0],'EL-E':[1,0,-1,0],
               'L-0':[0,1,0,-1],'E-0':[0,0,1,-1],'EL-L-E+0':[1,-1,-1,1]}
    rows=[]
    for panel in ['R16','M8']:
        hashes=set()
        for head in ['DQ','CQR']:
            for mode in ['OPEN','EDF']:
                arms=[head,head+'_L',head+'_E',head+'_0']
                a=[]; passed=[]
                for arm in arms:
                    c=study[panel,arm,mode]
                    passed.append(ok[c['scale_key']])
                    z=[data[c['cell']+'_'+str(i)] for i in ids]
                    need(all(int(float(r['issued']))==int(float(r['eligible']))==803 for r in z),'denominator')
                    if mode=='OPEN':
                        need(all(r['prefix_hash'] and r['centers'] for r in z),'missing hashes')
                        hashes.add(tuple((r['prefix_hash'],r['centers']) for r in z))
                    metrics={'risk_pp':[100*float(r['events'])/803 for r in z],
                             'T_s':[float(r['effective'])/803 for r in z]}
                    if mode=='EDF':metrics['G_Mbps']=[float(r['mbps']) for r in z]
                    a.append(metrics)
                for metric in a[0]:
                    arr=np.asarray([m[metric] for m in a])
                    need(np.all(np.isfinite(arr)),'bad metric')
                    if metric=='risk_pp':need(np.min(arr)>=0 and np.max(arr)<=100,'risk')
                    for name,coef in contrasts.items():
                        selected=np.flatnonzero(coef)
                        v=np.array(coef)@arr
                        effect=v.mean()
                        uncertain=np.ptp(v)<1e-14 or (metric=='risk_pp' and any(np.ptp(arr[i])<1e-14 for i in selected))
                        lo,hi=2*effect-np.quantile(v[draw].mean(axis=1),[.975,.025]) if not uncertain else ('','')
                        rows.append(dict(version=ev[0]['version'],panel=panel,head=head,mode=mode,metric=metric,
                            contrast=name,n=48,EL=arr[0].mean(),L=arr[1].mean(),E=arr[2].mean(),no_memory=arr[3].mean(),
                            delta=effect,lo95=lo,hi95=hi,uncertain=int(uncertain),dev_ok=int(all(passed[i] for i in selected)),
                            analysis='exploratory_paired_unadjusted'))
        need(len(hashes)==1,'OPEN hashes differ')
    with out.open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)
    return len(rows)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('folder','evaluation','eligibility','out'):p.add_argument(k,type=Path)
    a=p.parse_args()
    print(run(a.folder,a.evaluation,a.eligibility,a.out),'secondary rows')
