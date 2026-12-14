import json,csv,os,collections,itertools
from pathlib import Path
s=Path(__file__).parent.resolve();d=Path(os.environ['OUT'])
base=list(csv.DictReader(open(d/'locked_plan/matrix.csv')))
v=json.load(open(d/'choices.json'))
z=[dict(c,origin=c['cell'],split='TAIL144',n='144') for c in base if c['split']=='NEST']
def add(name,arm,panel,mode,budget=849,shift='NONE',clock=None,bank='NATIVE'):
 x=next(c for c in base if c['block']=='B1_MAIN' and c['arm']==arm and c['panel']==panel and c['mode']=='OPEN')
 z.append(dict(x,block=name,mode=mode,budget=str(budget),shift=shift,clock=clock or ('NA' if mode=='OPEN' else 'NEW_P95'),origin='-',proxy_cpu_h='-',bank=bank))
for panel,arm in itertools.product(['R16','M8'],['SL','SE']):
 for mode in ['OPEN','EDF']:
  for b in (433,640,1440):add('X_BUDGET',arm,panel,mode,b)
  for q in ('NOISE_X2','TURN_SHIFT'):add('X_SHIFT',arm,panel,mode,shift=q)
 add('X_TIME',arm,panel,'EDF',clock='COMMON_8MS')
 add('X_RR',arm,panel,'RR')
 add('X_CROSS',arm,panel,'REPLAY_F')
 add('X_CROSS','F',panel,'REPLAY_'+arm)
for arm,mode,bank in itertools.product(["SL","SE"],["OPEN","EDF"],["FORK_OK96","FORK_BAD96","NO_BANK"]):
 add("X_FORK",arm,"R16",mode,shift="FORK",bank=bank);z[-1]["panel"]="FORK"
def key(c):return tuple(c[n] for n in ['panel','bank','shift','cadence','budget','mode','aperture','arm','clock'])+(v[c['scale_key']]['scale'],)
prev={key(x):x['cell'] for x in base if x['split']=='TEST'}
for i,x in enumerate(z):
 x['cell']=f'X{i+1:04d}';x['physical']=prev.setdefault(key(x),x['cell'])
def estimate():
 times=collections.Counter();n=collections.Counter();reuse=collections.Counter();seen=set()
 for x in z:
  b=x['block'];a=x['arm'];m=x['mode'];count=int(x['n']);n[b]+=count
  if x['physical']!=x['cell']:reuse[b]+=count;continue
  size=580 if x['budget']=='FIXED' else int(x['budget'])
  k=tuple(x[j] for j in ('panel','bank','shift','cadence','budget','split'))+(a if a in ('GC','GH','G14','GA','PL','PE','HINT0') else 'dual',)
  tree=a.startswith(('DQ','CQR'))
  cost=11.9 if tree else 8.6 if a=='K' else 10.4
  if x['aperture']=='ADAPT':cost+=1.8
  if m=='OPEN':
   if k in seen:cost=3.8 if tree else 0.8 if a=='K' else 2.4
   seen.add(k)
  times[b]+=count*cost*size/849*(.71 if size==433 else 1)/3600
 for b in n:print(b,n[b],reuse[b],round(times[b],2))
 print(sum(n.values()),sum(reuse.values()),sum(times.values()),sum(times.values())/15.4)
if __name__=='__main__':estimate()
