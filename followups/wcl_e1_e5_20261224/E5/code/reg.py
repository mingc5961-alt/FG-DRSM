from e5base import *
import pandas as pd
out=Path(os.environ['OUT']);repo=Path(os.environ['FG_REPO']);prev=Path(os.environ['RESULT'])
d=pd.read_csv(out/'evaluation.csv',low_memory=False)
s=pd.read_csv(repo/'outputs/WCL_supplement_10h/logical.csv')
z=pd.read_csv(repo/'delivery/deployment.csv')
flight=prev/'e2'
for k,h in read(flight/'verified.json')['files'].items():assert sha(flight/k)==h
f=pd.read_csv(flight/'per_flight.csv')
assert len(f)==1393
rows=[]
for (g,b),targets in zip([('R16',849),('M8',849),('R16',433),('M8',433),('AMOV',0),('IDF',0)],[(599.3754,.5941,635.609,.683),(577.4242,.8322,594.4507,.657),(165.2491,.6212,116.4541,.7584),(162.0345,.4154,106.3314,.4878),(40.043706,.198895,40.158299,3.524862),(40.608223,1.551211,40.621974,5.631109)]):
 for a,(G,R) in zip(['F','CQR'],[targets[:2],targets[2:]]):
  if b:
   block='B1_MAIN' if b==849 else 'B4_RETUNE'
   sub=z.query('block==@block and panel==@g and arm==@a and mode=="EDF" and sample=="ALL192"')
   x=d.query('block==@block and panel==@g and arm==@a and mode=="EDF"')
   if b==433:x=pd.concat([x,s[s.task_id.str.startswith(sub.cell.iloc[0]+'_')]])
   assert len(x)==192 and set(x.task_id.str[-7:].astype(int))==set(range(9624000,9624192)) and x.status.eq('OK').all()
   val=x.mbps.mean()
  else:
   x=f.query('panel==@g and arm==@a');val=x.exclusive.sum()/x.duration.sum()/1e6
   assert x.eligible.sum()==(9050 if g=='AMOV' else 4706)
  risk=100*x.events.sum()/x.eligible.sum()
  if b:np.testing.assert_allclose([val,risk],[sub[sub.metric==k].estimate.iloc[0] for k in ['mbps','risk_pp']],rtol=0,atol=1e-9)
  np.testing.assert_allclose([val,risk],[G,R],rtol=0,atol=5e-5 if b else 5e-7)
  rows.append(dict(panel=g,budget=b,arm=a,G=val,R=risk,records=len(x),verified=True))
pd.DataFrame(rows).to_csv('results/regression_check.csv',index=False)
