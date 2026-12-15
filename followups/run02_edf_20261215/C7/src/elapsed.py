from pathlib import Path
from datetime import datetime
import csv,json,os
d=Path(os.environ['B']);old=Path(os.environ['PRIOR'])
def dt(s):return datetime.fromisoformat(s)
def read(f):return json.loads(f.read_bytes())
output=[]
for folder,arm in [(old,'C6'),(d,'C7')]:
 t=[x.split() for x in (folder/'logs/driver.log').read_text().splitlines() if x.startswith('2026-') and 'T' in x[:12]]
 def diff(stage,n):
  s=next(dt(x[0]) for x in t if len(x)>5 and x[1:3]==[stage,'jobs'] and int(x[5])>0)
  e=next(dt(x[0]) for x in t if len(x)>5 and x[1:5]==[stage,arm,str(n),'/'])
  return (e-s).total_seconds()
 ks=3 if arm=='C6' else 1
 ms=[read(folder/f'results/benchmark/{n}-{arm}.json') for n in range(3)]
 lat=sum((dt(x['end'])-dt(x['start'])).total_seconds() for x in ms)
 stats=[diff('TUNE_OPEN',128),sum(diff(f'TUNE_EDF_{k}',128) for k in range(1,ks+1)),diff('CHECK',256),diff('TEST_first48',96)+diff('TEST_remaining144',288),lat]
 tr=read(d/'models/FG-DSRM/C7/cpu-retrain-001/training.json')
 z=dict(arm=arm,actual=768+128*ks,k=ks,core=ms[0]['cpu_binding'][0],train_s=(dt(tr['finished'])-dt(tr['start'])).total_seconds() if arm=='C7' else 0,**dict(zip(['TUNE_OPEN_s','TUNE_EDF_s','CHECK_s','TEST_s','benchmark_s'],stats)),matched_time_s=sum(stats))
 print(z);output.append(z)
with (d/'audit/elapsed.csv').open('w') as f:
 w=csv.DictWriter(f,fieldnames=list(z));w.writeheader();w.writerows(output)
