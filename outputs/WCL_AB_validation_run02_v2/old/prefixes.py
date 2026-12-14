from calibration import *
from revised_heads import features,regression_model
from tree_sources import vector,packet_for,fit_pair
from pathlib import Path
import csv
OUT=D.parent;A=Path(os.environ['A']);R=Path(os.environ['ROOT'])/'run01_data'
guard=OUT/'old_raw';guard.mkdir(exist_ok=True)
impl=hashlib.sha256(''.join(sha(x) for x in sorted(D.glob('*.py')) if x.name!='correct.py').encode()+bytes.fromhex(sha(A/'SHA256SUMS'))).hexdigest()
def job(args):
 s,g,b,fit=args
 key=f'{s}-{g}-{b}';f=guard/(key+'.npz');rec=guard/(key+'.json')
 wf=R/f'world_cache/physical-v1-{s}-{g}.npz'
 orig=R/f'fit/{g}-{s}.npz'
 signature=[impl,key,sha(wf),sha(orig) if fit else None]
 if rec.exists() and f.exists() and json.loads(rec.read_bytes())==[signature,sha(f)]:return
 w=world_for(g,s);svc=Head(row('F',g))
 xs={k:[] for k in ('EL','0','L','E') if fit or k=='EL'}
 plans=[];truth=[];holds=[];tokens=[]
 for j,start in enumerate(sensing_starts(b)):
  t=start+p.closed.COST
  if t>170:break
  u=j%16;o=w.observe(u,t);q=svc.buy(u,o);tr=svc.tracks[u];c=tr.result[2]
  for k in xs:xs[k].append(vector(features,c,q.center,o,*tr.kf_result,k))
  plans.append(q.center);truth.append(p.truth(w,u,t,np.arange(501)*.02));holds.append(q.hold);tokens.append(tr.key.hex())
  if fit and j%53==0:
   for k in '0LE':
    other=c.copy()
    for name,val in c.items():
     if ('L' not in k and name.startswith('local')) or ('E' not in k and name.startswith(('donor','external'))) or (k=='E' and name in ('donor_paths_bias','external_with_bias')):
      other[name]=np.full_like(val,777)
    np.testing.assert_array_equal(vector(features,other,q.center,o,*tr.kf_result,k),xs[k][-1])
 x=np.stack(xs.pop('EL'));y=lifetime(np.stack(plans),np.stack(truth));assert len(y)==(803 if b==849 else 410)
 if fit:
  with np.load(orig) as z:
   for v,k in [(x,'X'),(y,'y'),(holds,'hold')]:np.testing.assert_array_equal(v,z[k])
  payload={k:np.stack(v) for k,v in xs.items()}
 else:
  model,cor=trees()['CQR'];pred=model.predict(x)
  np.testing.assert_array_equal(pred,trees()['DQ'][0].predict(x))
  payload=dict(CQR=pred-cor,DQ=pred)
 tmp=f.with_suffix('.tmp')
 with tmp.open('wb') as fp:np.savez_compressed(fp,**payload,y=y,prefix=np.array(tokens,dtype='S64'),centers=hashlib.sha256(np.stack(plans).tobytes()).hexdigest())
 tmp.replace(f);store(rec,[signature,sha(f)])
 print(key,'OK',flush=True)
def training():
 for k in '0LE':
  files=[guard/f'{s}-{g}-849.npz' for s in range(9613000,9613032) for g in ('R16','M8')]
  lock=[impl,*map(sha,files)];f=guard/(k+'.joblib');meta=guard/(k+'.json')
  if meta.exists() and f.exists():
   v=json.loads(meta.read_bytes())
   if v['lock']==lock and v['model']==sha(f):continue
  xx=[];yy=[]
  for item in files:
   with np.load(item) as z:xx.append(z[k]);yy.append(z['y'])
  X=np.vstack(xx);Y=np.concatenate(yy)
  pair=fit_pair(regression_model,k,X[:38544],Y[:38544],X[38544:],Y[38544:])
  temp=f.with_suffix('.partial');joblib.dump(pair,temp);temp.replace(f)
  store(meta,dict(lock=lock,model=sha(f),correction=pair['CQR_'+k][1],n=len(Y),rank=12207))
  print('trained',k,flush=True)
if __name__=='__main__':
 assert json.loads((OUT/'historic/comparison.json').read_bytes())['matched']==64 and not any(json.loads((OUT/'historic/eventcheck.json').read_bytes()).values())
 p.warm()
 jobs=[(s,g,b,s<9613100) for s in [*range(9613000,9613032),*range(9613100,9613164),*range(9613200,9613264)] for g in ('R16','M8') for b in ([849,433] if 9613100<=s<9613200 else [849])]
 with ProcessPoolExecutor(8) as pool:
  while jobs:
   batch=[j for j in jobs if (R/f'world_cache/physical-v1-{j[0]}-{j[1]}.npz').is_file()][:16]
   if not batch:time.sleep(10);continue
   list(pool.map(job,batch));jobs=[j for j in jobs if j not in batch]
 print('all old prefixes OK')
