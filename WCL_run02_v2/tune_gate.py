"""Deterministic lazy EDF selection. Python 3.11+. TUNE data ONLY.
Usage: python tune_gate.py LOCKED_DIR tune_scores.csv --out ROUND_DIR
Input is cumulative, one row per (scale_key,scale,panel,seed,mode). See LIGHT.md.
"""
from pathlib import Path
from collections import defaultdict
import csv, json, argparse, hashlib, math
from fractions import Fraction as Q

PANELS=('R16','M8')
LIMIT=Q(12,1000)
def need(ok,msg):
    if not ok:raise ValueError(msg)
def decide(op,edf):
    """op[scale]=(mean OPEN T, worst OPEN risk). edf[scale]=worst closed risk.
    Returns a tuple of outstanding scales, or a certified decision. Scale IDs are numeric."""
    viable=[s for s,(t,r) in op.items() if r<=LIMIT]
    for score in sorted({op[s][0] for s in viable},reverse=True):
        tied=[s for s in viable if op[s][0]==score]
        missing=sorted(s for s in tied if s not in edf)
        if missing:return {'request':missing}
        ok=[s for s in tied if edf[s]<=LIMIT]
        if ok:
            winner=min(ok,key=lambda s:(max(op[s][1],edf[s]),s))
            return {'request':[],'scale':winner,'tune_ok':1,'worst':float(max(op[winner][1],edf[winner])),'T':float(score)}
    missing=sorted(s for s in op if s not in edf)
    if missing:return {'request':missing}
    winner=min(op,key=lambda s:(max(op[s][1],edf[s]),s))
    return {'request':[],'scale':winner,'tune_ok':0,'worst':float(max(op[winner][1],edf[winner])),'T':float(op[winner][0])}

def aggregate(by_seed):
    vals=[by_seed[s] for s in sorted(by_seed)]
    ticks=sum(v[2] for v in vals)
    return Q(ticks,50*sum(v[3] for v in vals)),Q(sum(v[0] for v in vals),sum(v[1] for v in vals))
def parse(r):
    e,i,den=[int(r[k]) for k in ('events','issued','eligible')]
    z=float(r['effective'])*50
    need(i==den and 0<=e<=i and i>0 and math.isfinite(z) and 0<=round(z)<=500*den and abs(z-round(z))<1e-5,'Invalid count or non-grid effective duration')
    return e,i,round(z),den

def evaluate(folder,source,out):
    design=json.loads((folder/'design.json').read_text(encoding='utf-8'))
    seeds=set(design['seeds']['TUNE'])
    need(len(seeds)==64 and design['development_limit']==.012,'Unexpected design')
    with (folder/'development.csv').open(encoding='utf-8-sig') as f:
        cells={(r['scale_key'],float(r['factor']),r['panel']):r['cell'] for r in csv.DictReader(f) if r['dispatch']=='DEMAND'}
    scores=defaultdict(dict)
    versions=set()
    with source.open(encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            k,s,p,seed,m=r['scale_key'],float(r['scale']),r['panel'],int(r['seed']),r['mode']
            need((k,s,p) in cells and seed in seeds and m in ('OPEN','EDF'),'Foreign grid, seed or mode')
            need(r['version'].strip() and r['status']=='OK','Missing lock or invalid receipt')
            versions.add(r['version'])
            rows=scores[k,s,p,m]
            need(seed not in rows,'Duplicate score')
            rows[seed]=parse(r)
            need(not k.split('.')[1]=='849' or rows[seed][1]==803,'849 denominator')
    need(len(versions)==1,'Expected one valid TUNE lock')
    requests,decisions,states=[],{},[]
    for k in sorted(design['calibration_points']):
        isq=k.startswith('Q.')
        grid=design['Q_grid' if isq else 'grid']
        old=design['coarse_Q_grid' if isq else 'coarse_grid']
        op,edf={},{}
        for s in grid:
            vals=[scores[k,s,p,'OPEN'] for p in PANELS]
            need(all(set(x)==seeds for x in vals),'Complete OPEN for all candidates before dispatch: '+k)
            (t1,r1),(t2,r2)=map(aggregate,vals)
            op[s]=((t1+t2)/2,max(r1,r2))
            vals=[scores[k,s,p,'EDF'] for p in PANELS]
            if all(set(x)==seeds for x in vals):edf[s]=max(aggregate(x)[1] for x in vals)
        result=decide(op,edf)
        coarse=decide({s:op[s] for s in old},edf)
        ask=set(result['request'])|set(coarse['request'])
        decisions[k]={'selected':result,'coarse':coarse}
        for s in grid:
            use=sum(len(scores[k,s,p,'EDF']) for p in PANELS)
            if use and use<128:ask.add(s)
            if s in ask:
                for p in PANELS:
                    for seed in sorted(seeds-set(scores[k,s,p,'EDF'])):
                        requests.append([cells[k,s,p]+'_'+str(seed),k,s,p,seed])
            state='DONE' if use==128 else 'REQUESTED' if s in ask else 'PENDING' if ask else 'PRUNED'
            states.append([k,s,state,use,float(op[s][0]),float(op[s][1]),float(edf[s]) if s in edf else ''])
    ready=not requests
    if ready:need(all(x[2] in ('DONE','PRUNED') for x in states),'Missing stages')
    out.mkdir(parents=True,exist_ok=True)
    for name,header,body in [('next_edf.csv','task_id,scale_key,scale,panel,seed',requests),
        ('tune_audit.csv','scale_key,scale,state,executed_rows,open_T,worst_open,worst_edf',states)]:
        with (out/name).open('w',encoding='utf-8',newline='') as f:
            w=csv.writer(f)
            w.writerow(header.split(','))
            w.writerows(body)
    receipt=dict(version=next(iter(versions)),ready=ready,source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
        requested=len(requests),executed_edf=sum(x[3] for x in states),pruned_edf=sum(128 for x in states if x[2]=='PRUNED'),choices=decisions)
    (out/'selection.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
    return receipt
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('folder',type=Path)
    p.add_argument('source',type=Path)
    p.add_argument('--out',type=Path,required=True)
    args=p.parse_args()
    a=evaluate(args.folder,args.source,args.out)
    print('ready',a['ready'],'dispatch',a['requested'],'completed EDF',a['executed_edf'],'pruned EDF',a['pruned_edf'])
