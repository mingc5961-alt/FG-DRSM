"""Independent integrity pass and numpy resampling of complete per-seed tables."""
from pathlib import Path
import numpy as np,os,csv,json,hashlib,time,datetime,sys
from collections import Counter
B=Path(os.environ['B'])
R=B/'results'
P=B/'WCL_C6_C4_EDF_v1/plan'
def rows(path):
 with path.open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def read(f):return json.loads(f.read_bytes())
def sha(f):
 with f.open('rb') as h:return hashlib.file_digest(h,'sha256').hexdigest()
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,allow_nan=False,separators=(',',':')).encode()).hexdigest()
def verify_hashes(files):
 for f,h in files.items():assert sha(B/f)==h,f
def verify_clock():
 verify_hashes(read(R/'prelock.json')['files'])
 verify_hashes(read(R/'development_lock.json')['timing'])
 verify_hashes(read(R/'benchmark/public_verification.json')['files'])
 print('Prelock, source, weights and recorded clocks verified.')
def verify():
 verify_clock()
 a=read(R/'accepted.json')
 verify_hashes(a['report_hashes'])
 base=read(R/'prelock.json')
 ids={x['task_id']:x for x in rows(P/'dev_fixed.csv')+rows(P/'test_jobs.csv')}
 demand={x['task_id']:x for x in rows(P/'edf_pool.csv')}
 for f in sorted((R/'rounds').glob('*/next_edf.csv')):
  for x in rows(f):
   k=x['task_id']
   assert k not in ids
   ids[k]=demand[k]
 assert len(ids)==a['actual']==1536+128*a['k']
 verify_hashes(read(R/'benchmark/public_verification.json')['files'])
 worlds=read(B/'audit/worlds.json')
 for f in (R/'tasks').glob('*/*/*.json'):assert f.stem in ids
 assert len(list((R/'tasks').glob('*/*/*.zst')))==len(ids)
 recs=rows(R/'acceptance.csv')
 assert set(ids)=={x['task_id'] for x in recs} and len(ids)==len(recs)
 for x in recs:
  k=x['task_id'];z=ids[k];f=R/'tasks'/z['split']/z['cell']/(k+'.json')
  assert sha(f)==x['receipt_sha'] and sha(f.with_suffix('.zst'))==x['event_sha']
  c=read(f);j=c['job'];assert c.pop('checksum')==digest(c) and c['signature']==digest(j)
  for key in ['cell','seed','panel','arm','split','mode','task_id']:assert z[key]==str(j[key])
  assert j['world']==worlds[f"physical-v1-{z['seed']}-{z['panel']}.npz"]['sha']
  version={'TEST':'test_lock','CHECK':'choice_lock','TUNE':'prelock' if j['mode']=='OPEN' else 'development_lock'}[j['split']]
  assert x['version']==j['version']==sha(R/(version+'.json'))
  assert c['event_sha']==x['event_sha']
 score=rows(R/'tune_scores.csv')
 assert len(score)==2304+128*a['k']==len(set(tuple(x[k] for k in ['scale_key','scale','panel','seed','mode']) for x in score))
 assert all(x['version']==sha(R/'development_lock.json') and x['status']=='OK' and int(x['issued'])==int(x['eligible'])==803 for x in score)
 assert set(int(x['seed']) for x in score)==set(range(9623100,9623164))
 print('Unique jobs and hashes verified',len(recs))
 checks=rows(R/'check.csv');groups=rows(R/'check_groups.csv');tests=rows(R/'test_by_seed.csv')
 assert len(groups)==8 and len(checks)==512 and len(tests)==2688
 def draw(n):return np.random.default_rng(20261213).integers(0,n,size=(10000,n))
 def near(x,y):np.testing.assert_allclose(np.array(x,float),np.array(y,float),rtol=1e-10,atol=1e-11)
 ix=draw(64)
 for g in groups:
  xx=sorted((x for x in checks if all(g[k]==x[k] for k in ('mode','scale_key','panel'))),key=lambda x:x['seed'])
  assert [int(x['seed']) for x in xx]==list(range(9623200,9623264))
  y=np.array([int(x['events'])/int(x['issued']) for x in xx])
  b=y[ix].mean(axis=1)
  near([g['risk'],g['upper95']],[y.mean(),2*y.mean()-np.percentile(b,5)])
  assert int(g['uncertain'])==int(np.ptp(b)<1e-14)
 ix=draw(192);data={}
 for g in rows(R/'test_summary.csv'):
  panel,arm=g['panel'],g['arm']
  xx=sorted((x for x in tests if x['panel']==panel and x['arm']==arm),key=lambda x:x['seed'])
  assert [int(x['seed']) for x in xx]==list(range(9624000,9624192))
  assert all(x['mode']=='EDF' and x['clock']=='NEW_P95' and int(x['budget'])==849 for x in xx)
  assert all(worlds[f"physical-v1-{x['seed']}-{panel}.npz"]['sha']==x['world'] for x in xx)
  def col(k):return np.array([float(x[k]) for x in xx])
  vals=dict(T_s=col('effective')/col('eligible'),risk_pp=col('events')/col('issued')*100,G_Mbps=col('mbps'),min_user_Mbps=col('min_user'))
  for k,y in vals.items():
   near(g['risk_pct' if k=='risk_pp' else k],y.mean())
   data[panel,arm,k]=y
  y=vals['risk_pp'];near(g['upper95_pct'],2*y.mean()-np.percentile(y[ix].mean(1),5))
 effects=rows(R/'paired_effects.csv')
 assert len(effects)==16
 for u in effects:
  x,y=u['comparison'].split(' - ');key=u['metric']
  d=data[u['panel'],x,key]-data[u['panel'],y,key]
  boot=d[ix].mean(1)
  near([u['effect'],u['lo95'],u['hi95']],[d.mean(),2*d.mean()-np.percentile(boot,97.5),2*d.mean()-np.percentile(boot,2.5)])
  assert int(u['degenerate'])==int(np.ptp(boot)<1e-14)
 assert len(data)==56
 print('Recomputed all 8 CHECK cells, 14 TEST groups, 16 paired estimates and confidence bounds')
 result=dict(actual=len(ids),accepted=sha(R/'accepted.json'),check_cells=8,test_groups=14,paired_effects=16,clock_n=30564,verifier=sha(Path(__file__)),date=datetime.datetime.now(datetime.timezone.utc).isoformat())
 f=B/'audit/independent_verification.json'
 if not f.exists():
  t=f.with_suffix('.tmp');t.write_text(json.dumps(result,indent=2));t.replace(f)
 else:assert read(f)['accepted']==result['accepted']
if __name__=='__main__':
 if 'clocks' in sys.argv:verify_clock()
 else:verify()
