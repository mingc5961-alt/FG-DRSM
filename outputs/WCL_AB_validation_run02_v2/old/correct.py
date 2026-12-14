from prefixes import *
from wcl_inference import weights,estimate,test
import calibration
assert duration(1.035,.7)==.72 and duration(12,.7)==8.4 and duration(-1,1)==0 and duration(.02,1)==.02
plan=Path(os.environ['PLAN'])
base=json.loads((plan/'archive_inputs.json').read_bytes())['points']
def score(s,g,b,m,f,t='1.5'):
 key=guard/f'{s}-{g}-{b}.npz'
 with np.load(key) as data:y=data['y'];h=data[m]
 d=np.minimum(10,np.floor(np.maximum(h,0)*f*50+1e-8)/50)
 return dict(**summary(y,d,len(y)),method=m,budget=b,panel=g,target=t,seed=s,mode='OPEN',scale=f)
old=pd.read_csv(A/'tune.csv.gz',dtype={'target':str},float_precision='round_trip')
rows=[score(s,g,b,m,f) for s in range(9613100,9613164) for g in ('R16','M8') for m,b in [('DQ',849),('CQR',849),('CQR',433)] for f in GRIDS[m]]
assert len(rows)==3456
new=pd.DataFrame(rows);new.to_csv(guard/'corrected_tune.csv',index=False)
combined=pd.concat([old[~((old['mode']=='OPEN')&old.method.isin(['DQ','CQR']))],new],ignore_index=True)
old_choices=pd.read_csv(A/'calibration_choices.csv',dtype={'target':str})
for tbl,tag in [(old,'reproduced'),(combined,'corrected')]:
 calibration.select(tbl)
 f=D/'calibration_choices.csv';df=pd.read_csv(f,dtype={'target':str});f.replace(guard/(tag+'_choices.csv'))
 if tag=='reproduced':np.testing.assert_array_equal(df.scale,old_choices.scale)
points={};cal=[];audit=[]
check=pd.read_csv(A/'calcheck.csv.gz',dtype={'target':str},float_precision='round_trip')
for k,v in base.items():
 m,t,domain,b=k.split(':')
 rec=df[(df.method==m)&(df.target==t)&(df.domain==domain)&(df.budget==int('849' if b=='DEFAULT' else b))].iloc[0]
 points[k]=float(rec.scale);entry=dict(key=k,old=v,new=points[k],changed=points[k]!=v,qualified=bool(rec.qualified),independent_check=domain=='DEFAULT')
 audit.append(entry)
 if domain!='DEFAULT':continue
 for g in ('R16','M8'):
  for s in range(9613200,9613264):
   cal.append(score(s,g,849,m,points[k],t))
   if points[k]==v:
    a=check[(check.method==m)&(check.panel==g)&(check.seed==s)&(check.target==t)&(check['mode']=='EDF')]
    assert len(a)==1 and a.iloc[0].scale==v
    cal.extend(a.to_dict('records'))
   else:
    path=guard/f'newedf-{s}-{g}-{m}-{t}-{points[k]}.json'
    if not path.exists():
     a,_,_=run(settings(m,849,g,t,'EDF'),s,points[k])
     store(path,dict(method=m,budget=849,panel=g,target=t,seed=s,mode='EDF',scale=points[k],**{z:a[z] for z in ('events','issued','eligible','effective','mbps')}))
    cal.append(json.loads(path.read_bytes()))
assert len(cal)==1280
pd.DataFrame(cal).to_csv(guard/'corrected_check.csv',index=False)
w=weights(64);res=[]
for k,z in pd.DataFrame(cal).groupby(['method','panel','mode','target']):
 z=z.sort_values('seed');assert len(z)==z.seed.nunique()==64
 stat=test(estimate(w,z.events,z.issued),float(k[-1])/100,False)
 res.append(dict(zip(['method','panel','mode','target'],k),**stat,passed=not stat['uncertain'] and stat['upper95']<=stat['margin']))
pd.DataFrame(res).to_csv(guard/'check_risk.csv',index=False)
pd.DataFrame(audit).to_csv(guard/'changes.csv',index=False)
store(OUT/'corrected_points.json',points)
subprocess.run([sys.executable,'-B',str(plan/'plan.py'),'--archive',str(A),'--corrected',str(OUT/'corrected_points.json'),'--out',str(OUT/'locked_plan'),'--expand'],check=True)
training()
