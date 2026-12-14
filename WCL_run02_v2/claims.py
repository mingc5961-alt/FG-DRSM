"""Run the 12 prespecified paired tests, only on a COMPLETE frozen run02.
CSV inputs are defined in SERVER.md. This utility never runs simulations."""
import argparse,csv,json
from pathlib import Path
import numpy as np
def need(b,label):
    if not b: raise ValueError(label)
def read(p):
    with p.open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def parseflag(x):
    need(x in ('0','1'),'Expected 0/1 flags')
    return x=='1'
def main():
    p=argparse.ArgumentParser()
    p.add_argument('folder',type=Path,help='Locked plan directory with matrix.csv and design.json')
    p.add_argument('results',type=Path,help='All evaluation tasks as CSV')
    p.add_argument('checks',type=Path,help='One row per tuning key with four checks aggregated')
    p.add_argument('--out',type=Path,required=True)
    args=p.parse_args()
    d=json.loads((args.folder/'design.json').read_text(encoding='utf-8'))
    cells=read(args.folder/'matrix.csv')
    expected={r['cell']+'_'+str(i) for r in cells for i in d['seeds'][r['split']]}
    data=read(args.results)
    need(len(data)==len(expected) and set(r['task_id'] for r in data)==expected,'Missing or duplicate evaluation keys')
    need(all(r['status']=='OK' for r in data),'Unresolved evaluation status')
    locks={r['version'] for r in data}
    need(len(locks)==1 and all(locks),'Mixed/missing freeze identifiers')
    results={r['task_id']:r for r in data}
    chk=read(args.checks)
    need(len(chk)==len(d['calibration_points']) and all(r['version'] in locks for r in chk),'check rows/version')
    passed={r['scale_key']:all((parseflag(r['tune_ok']),parseflag(r['check_ok']))) for r in chk}
    need(set(passed)==set(d['calibration_points']),'check keys')
    seeds=sorted(d['seeds']['TEST'])
    need(len(set(seeds))==len(seeds)==192,'TEST seeds')
    n=d['bootstrap_draws']
    draws=np.random.Generator(np.random.PCG64(d['bootstrap_seed'])).integers(0,len(seeds),(n,len(seeds)))
    w=np.vstack([np.ones(len(seeds)),[np.bincount(t,minlength=len(seeds)) for t in draws]])
    def mean(v,den=None):return (w@v)/(len(seeds) if den is None else w@den)
    def bad(x):return not np.all(np.isfinite(x)) or np.ptp(x)<1e-14
    atoms=[]
    tests=[]
    def atom(label,x,margin,sign,arms=()):
        err=x[1:]-x[0]
        lo,hi,up=x[0]-np.quantile(err,[.975,.025,.05],method='linear')
        uncertain=any(bad(y) for y in (x,*arms))
        c=np.count_nonzero(err>=x[0]-margin if sign=='>' else err<=x[0]-margin)
        pv=1. if uncertain else (1+c)/(n+1)
        atoms.append(dict(scene=scene,test=test,label=label,estimate=x[0],lo95=lo,hi95=hi,upper95=up,
                          direction=sign,margin=margin,p=pv,uncertain=int(uncertain)))
        return pv
    for scene in ('R16','M8'):
        m={}
        centers=set()
        for c in cells:
            if c['block']!='B1_MAIN' or c['panel']!=scene or c['arm'] not in ('F','K','SL','SE') or c['mode'] not in ('OPEN','EDF'):continue
            z=[results[c['cell']+'_'+str(i)] for i in seeds]
            def col(k):return np.array([float(x[k]) for x in z])
            issued,eligible,events,t=[col(k) for k in ['issued','eligible','events','effective']]
            need(np.all((issued==803)&(eligible==803)&(events>=0)&(events<=issued)&(events%1==0)&(t>=0)&(t<=10*eligible)),'Invalid main denominators')
            if c['mode']=='OPEN':
                centers.add(tuple((x['prefix_hash'],x['centers']) for x in z))
                need(all(x['centers'] and x['prefix_hash'] for x in z),'Missing hashes')
                g=None
            else:
                need(np.all(np.isfinite(col('mbps')) & (col('mbps')>=0)),'Bad goodput')
                g=mean(col('mbps'))
            m[c['arm'],c['mode']]=(mean(events,issued),mean(t,eligible),g)
        need(len(m)==8 and len(centers)==1,'B1 common histories/centers')
        for test in d['primary_test_family']:
            label,contrast=test.split('.')
            x,y=contrast.split('-')
            parts=[]
            for mode in (['OPEN','EDF'] if label=='A' else ['OPEN']):
                rx,tx,gx=m[x,mode]
                ry,ty,gy=m[y,mode]
                parts.append(atom(mode+'.risk',rx,d['risk_limit'],'<'))
                parts.append(atom(mode+'.risk_diff',rx-ry,0 if label=='R' else d['risk_NI'],'<',(rx,ry)))
                if mode=='OPEN':
                    parts.append(atom('T_diff',tx-ty,-d['T_NI_s'] if label=='R' else 0,'>'))
                else:parts.append(atom('G_diff',gx-gy,0,'>'))
            gate=passed[x+'.849.32x32'] and passed[y+'.849.32x32']
            tests.append(dict(scene=scene,test=test,dev_ok=int(gate),p_components=max(parts),p=max(parts) if gate else 1.))
    need(len(tests)==d['holm_family_size']==12,'family size')
    padj=0.
    for j,r in enumerate(sorted(tests,key=lambda r:r['p'])):
        padj=min(1.,max(padj,r['p']*(len(tests)-j)))
        r.update(holm=padj,confirmed=int(padj<=.05))
    args.out.mkdir(exist_ok=True,parents=True)
    for name,rows in [('atomic',atoms),('joint',tests)]:
        with (args.out/(name+'.csv')).open('w',encoding='utf-8',newline='') as f:
            wri=csv.DictWriter(f,fieldnames=list(rows[0])+['version'])
            wri.writeheader()
            wri.writerows(dict(v,version=next(iter(locks))) for v in rows)
if __name__=='__main__':main()
