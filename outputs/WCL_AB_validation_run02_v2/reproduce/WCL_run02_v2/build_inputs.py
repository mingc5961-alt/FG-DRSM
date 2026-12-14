"""Extract costs, repair mapping and old selection keys. No model execution."""
import csv,gzip,hashlib,json,statistics
from pathlib import Path
from collections import defaultdict
import sys
a=Path(sys.argv[1])
out=Path(sys.argv[2])
out.mkdir(exist_ok=True, parents=True)
allowed=set("F K DQ CQR KS NM Q".split())
cost=defaultdict(list)
fix={}
routes=[]
counts=defaultdict(int)
cells=defaultdict(list)
checksums={}
for name in ('per_world.csv.gz','per_day.csv.gz','plan/matrix.csv','subgroups.csv.gz','tasks.csv','calibration_choices.csv','day_map.csv','freeze.json'):
    checksums[name]=hashlib.sha256((a/name).read_bytes()).hexdigest()
for kind in ("world","day"):
    with gzip.open(a/("per_"+kind+".csv.gz"),"rt",encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            m=r['method']
            if m not in allowed: continue
            x=r['cell_id']
            dirty=r['bank'] in ('FAMILY_HOLD','WRONG_FAMILY')
            tree=m in ("CQR","DQ")
            if dirty or tree:
                key=':'.join(r[k] for k in ('method','target_pct','op_dev_panel','op_dev_budget')) if tree else '-'
                cells[x].append((key,dirty,float(r['cpu_s'])))
            if dirty and x not in fix:
                fix[x]={k:r[k] for k in ('panel','method','mode','bank')}
            if kind=='day':
                cost['/'.join(['day',r['panel']])].append(float(r['cpu_s']))
            elif r['target_pct']=='1.5' and r['block'] in ('DEPLOY','BUDGET','OPEN') and r['schedule']!='RR':
                cost['/'.join([m,r['budget'],r['mode']])].append(float(r['cpu_s']))
            if dirty: cost['repair'].append(float(r['cpu_s']))
with (a/'day_map.csv').open(encoding="utf-8-sig") as f:
    days={r['panel']+'-'+r['slot']:r['day'] for r in csv.DictReader(f)}
with (a/'calibration_choices.csv').open(encoding="utf-8-sig") as f:
    points={':'.join([r['method'],r['target'],r['domain'],r['budget'] if r['domain']!='DEFAULT' else 'DEFAULT']):float(r['scale']) for r in csv.DictReader(f) if r['method'] in ('DQ','CQR')}
for x,c in sorted(cells.items()):
    assert len(set((t,b) for t,b,_ in c))==1
    key,dirty,_=c[0]
    if key!='-': assert key in points
    routes.append(dict(cell_id=x,selection=key,already_repaired=int(dirty),n=len(c),old_cpu_s=round(sum(z[-1] for z in c),3)))
assert len(fix)==32 and len(points)==9 and len(days)==25 and len(cost['repair'])==1536
assert sum(x['n'] for x in routes)==11592
with (out/'repair_dependencies.csv').open('w',encoding='utf-8',newline='') as f:
    w=csv.DictWriter(f,fieldnames=routes[0])
    w.writeheader()
    w.writerows(routes)
data=dict(sha256=checksums,days=days,repairs=fix,points=points,
          mean_cpu_s={k:round(statistics.mean(v),6) for k,v in sorted(cost.items())})
(out/'archive_inputs.json').write_text(json.dumps(data,indent=2),encoding='utf-8')
print('archive index OK',len(routes),len(fix),len(cost))
