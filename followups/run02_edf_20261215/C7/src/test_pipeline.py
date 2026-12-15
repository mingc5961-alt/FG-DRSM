"""Synthetic-only test of staged selection, 192-pair inference and accounting."""
from tempfile import TemporaryDirectory
from pathlib import Path
import protocol as p,runner as r,supplement_report as rep
import v2_common as v
import sys
def fake(j):
 scales=p.design['grid'] if j['factor']=='RAW_ONCE' else [j['factor']]
 rows=[dict(scale_key=j['arm']+'.849.32x32',scale=s,panel=j['panel'],seed=j['seed'],mode=j['mode'],events=1+j['seed']%2,eligible=803,issued=803,effective=100*s,status='OK',version=j['version']) for s in scales]
 a=dict(mbps=1.,effective=801.,events=2,issued=803,eligible=803,delay_s=j['seconds'],min_user=0.,intervals=848,over_next_start=0,overlap=0,overlap_s=0.,min_gap_s=.1,users=[dict(uid=i,bits=0.,fixes=1) for i in range(16)])
 return dict(scores=rows,summary=a,checksum='synthetic',cpu_s=0,pss=1,event_sha='synthetic',wall_s=0)
def fakefile(j):
 return [Path(__file__)]
def dispatch(name,jobs,tiers):
 print('test',name,len(jobs))
with TemporaryDirectory(dir=r.B/'tmp') as d:
 p.RES=r.RES=rep.RES=Path(d)
 p.AUD=rep.AUD=Path(d)
 p.receipt=rep.receipt=fake
 rep.files=fakefile
 rep.replay_audit=lambda *a:None
 p.dispatch=dispatch
 p.prelock=lambda:'synthetic'
 p.choose=lambda:None
 sys.argv=['test','finish']
 v.table(p.RES/'latency.csv',[dict(arm=x,P95_ms=10,n=15282) for x in ['C7',]])
 v.table(p.AUD/'references.csv',[dict(arm=arm,panel=g,seed=s,world=r.worlds[v.worldfile(g,s).name]['sha'],intervals=848,over_next_start=0,overlap=0,overlap_s=0.,delay_s=.01,events=1+s%2,effective=803.,mbps=2,issued=803,eligible=803,pss=1,scale=.55,min_user=0.,task_id=f'{arm}{g}{s}') for arm in ['F','K','NM','DQ','CQR','C6','C4'] for g in ['R16','M8'] for s in p.design['seeds']['TEST']])
 p.main()
 assert v.read(p.RES/'accepted.json')['actual']==896
 assert all(float(x['effect'])==(-1 if x['comparison']=='C7 - C6' else 1) for x in v.rows(p.RES/'paired_effects.csv') if x['metric']=='G_Mbps')
 print('full synthetic pipeline passed')
