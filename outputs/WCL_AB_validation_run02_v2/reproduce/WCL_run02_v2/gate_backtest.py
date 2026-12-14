"""Re-evaluate only the search policy using unchanged old records. No new simulation."""
from pathlib import Path
from collections import defaultdict
import csv,gzip,sys
from tune_gate import decide,aggregate,parse,LIMIT,need
def backtest(archive):
    rows=defaultdict(dict)
    with gzip.open(archive/'tune.csv.gz','rt',encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            if float(r['target'])!=1.5 or r['method'] not in ('F','K','KS','DQ','CQR','Q','NM'):continue
            key=(r['method'],int(r['budget']),float(r['scale']),r['mode'],r['panel'])
            s=int(r['seed'])
            need(s not in rows[key],'Duplicate historical record')
            rows[key][s]=parse(r)
    need(all(set(rs)==set(range(9613100,9613164)) for rs in rows.values()),'Historical splits')
    records=[]
    for m,b in sorted({k[:2] for k in rows}):
        op,edf={},{}
        for s in sorted({k[2] for k in rows if k[:2]==(m,b)}):
            (t,r),(u,q)=(aggregate(rows[m,b,s,'OPEN',p]) for p in ('R16','M8'))
            op[s]=((t+u)/2,max(r,q))
            edf[s]=max(aggregate(rows[m,b,s,'EDF',p])[1] for p in ('R16','M8'))
        risk={s:max(op[s][1],edf[s]) for s in op}
        ok=[s for s in op if risk[s]<=LIMIT]
        ref=min(ok,key=lambda s:(-op[s][0],risk[s],s)) if ok else min(op,key=lambda s:(risk[s],s))
        seen={}
        while True:
            d=decide(op,seen)
            if not d['request']:break
            for s in d['request']:seen[s]=edf[s]
        need(ref==d['scale'] and int(bool(ok))==d['tune_ok'],'Mismatch')
        records.append([m,b,len(op),len(seen),ref,d['scale'],d['tune_ok'],len(op)*128,len(seen)*128])
    return records
if __name__=='__main__':
    data=backtest(Path(sys.argv[1]))
    with Path(sys.argv[2]).open('w',encoding='utf-8',newline='') as f:
        w=csv.writer(f)
        w.writerow('method,budget,all_scales,visited_scales,exhaustive_scale,pruned_scale,qualified,all_EDF_tasks,visited_EDF_tasks'.split(','))
        w.writerows(data)
    print(len(data),'selection keys, EDF tasks',sum(r[-2] for r in data),'->',sum(r[-1] for r in data))
