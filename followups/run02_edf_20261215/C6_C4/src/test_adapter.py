"""Separate scratch tests. Exercise the frozen gate on synthetic scores and single FIT receipts only."""
import os,sys
from pathlib import Path
import protocol as p,runner as r,supplement_report as rep
from service import *
from fit import fitjob
from tempfile import TemporaryDirectory
def fake(j):
 scales=design['grid'] if j['factor']=='RAW_ONCE' else [j['factor']]
 rows=[dict(scale_key=j['arm']+'.849.32x32',scale=s,panel=j['panel'],seed=j['seed'],mode=j['mode'],events=1+j['seed']%2,eligible=803,issued=803,effective=100*s,status='OK',version=j['version']) for s in scales]
 return dict(scores=rows,summary=dict(mbps=0))
with TemporaryDirectory(dir=B/'tmp') as d:
 p.RES=r.RES=rep.RES=Path(d)
 op=[p.job(x,'synthetic') for x in p.release('TUNE')]
 p.receipt=rep.receipt=fake
 p.dispatch=lambda *a:None
 clocks={'C6':.201,'C4':.004}
 tune,ch,ver=p.run_gate(op,'synthetic',clocks,{})
 assert len(tune)==256
 assert (p.RES/'tune_scores.csv').read_text().splitlines()[0]=='scale_key,scale,panel,seed,mode,events,issued,eligible,effective,version,status'
 chk=[p.job(x,ver,clocks,{k:y['scale'] for k,y in ch.items()}) for x in p.release('CHECK')]
 assert rep.check_results(chk)==dict(C6=1,C4=1)
 print('synthetic gate and CHECK passed')
 jobs=[dict(fitjob('C4',i,'OPEN' if i==0 else 'EDF'),cell='FIT') for i in [0,1]]
 r.dispatch('FIT_recovery',jobs,dict(C4={'n':2}))
 for j in jobs:
  a=r.receipt(j);rep.replay_audit(j,a)
  assert r.valid(j)
  f,e=r.files(j);backup=e.read_bytes();e.write_bytes(b'damaged')
  assert not r.valid(j)
  v.write(e,backup);v.save(f,a)
  assert r.valid(j)
 r.dispatch('FIT_resume',jobs,dict(C4={'n':2}))
 print('FIT recovery checks passed')
