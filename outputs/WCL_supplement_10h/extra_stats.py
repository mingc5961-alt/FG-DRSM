from supplemental import *
import gzip
from functools import lru_cache
import zstandard as zstd
def inspect_task(t):
 assert executor.valid(t),t['id']
 k=t['id'];v=t['v'];a=read(subpaths(v,k)[0])['summary'];e=executor.events(v,k)
 c=t['cell'];full=[q for q in e if q['t']<=170]
 assert a['opportunities']==len(e) and len(full)==a['eligible']==a['issued']
 assert a['centers']==digest([q['center'] for q in e]) and a['prefix_hash']==digest([q['input_sha'] for q in e])
 assert all(('L' in q)==(q['t']<=170) for q in e)
 assert sum(q['d']>q['L']+1e-8 for q in full)==a['events']
 assert abs(sum(min(q['d'],q['L']) for q in full)-a['effective'])<=1e-6
 if 'native' in t:
  assert [(q['t'],q['uid']) for q in e]==[(q['t'],q['uid']) for q in executor.events(primary,t['native'])]
 if c['mode']!='OPEN':
  assert len(a['users'])==16
  assert abs(sum(q['bits'] for q in a['users'])/180e6-a['mbps'])<=1e-6
  assert abs(sum(a[z] for z in 'sensing_s switch_s recovery_data_s no_plan_s empty_s active_s'.split())-180)<=1e-6
  a['min_user']=min(q['bits'] for q in a['users'])/180e6
 return k,{x:a[x] for x in cols if x in a}
cols='issued eligible events effective mbps capacity_mbps min_user centers prefix_hash'.split()
@lru_cache(None)
def W(n):
 g=np.random.default_rng(20261213);i=g.integers(0,n,(10000,n))
 return np.vstack([np.ones(n),[np.bincount(x,minlength=n) for x in i]])
def stats(x,uncertain):
 u=uncertain or np.ptp(x)<1e-14 or not np.isfinite(x).all()
 lo,hi,up=2*x[0]-np.quantile(x[1:],[.975,.025,.05])
 return dict(estimate=x[0],uncertain=int(u),low='' if u else lo,high='' if u else hi,upper='' if u else up)
def main():
 validate_plan();v=version();assert v==read(S/'run_complete.json')['v']
 alljobs=tasks(v)
 with ProcessPoolExecutor(workers()) as pool:
  verified={}
  for i,(k,a) in enumerate(pool.map(inspect_task,alljobs,chunksize=8)):
   verified[k]=a
   if i%1000==999:print(now(),'verified',i+1,flush=True)
 assert len(verified)==62592
 base={r['task_id']:{k:r[k] for k in cols} for r in rows(OUT/'evaluation.csv')}
 cells={c['cell']:c for c in original if c['split']=='TEST'}
 data={i:{seed:base[f'{i}_{seed}'] for seed in keys(c)} for i,c in cells.items()}
 logical=[]
 for c in matrix:
  group={}
  if c['split']=='TAIL144':
   group.update({s:base[f"{c['origin']}_{s}"] for s in DESIGN['seeds']['NEST']})
  for seed in keys(c):
   ref=f"{c['physical']}_{seed}";a=verified[ref];group[seed]=a
   logical.append(dict(task_id=f"{c['cell']}_{seed}",physical=ref,version=v,status='OK',**a))
  assert len(group)==192
  cells[c['cell']]=c;data[c['cell']]=group
 assert len(logical)==len({r['task_id'] for r in logical})==66048
 assert len({r['physical'] for r in logical})==62592
 elig={x['scale_key']:int(x['tune_ok'])*int(x['check_ok']) for x in rows(OUT/'eligibility.csv')}
 raw=[];pairs=[];trees=[];schedule=[]
 def match(group,g,m,mode,**kw):
  options=[k for k,c in cells.items() if c['block']==group and c['panel']==g and c['arm']==m and c['mode']==mode and all(c[a]==b for a,b in kw.items())]
  assert len(options)==1,(group,g,m,mode,kw,options)
  return options[0]
 def same(i,j):
  return all((data[i][s]['centers'],data[i][s]['prefix_hash'])==(data[j][s]['centers'],data[j][s]['prefix_hash']) for s in seeds)
 for sample,seeds in [('NEST48',DESIGN['seeds']['NEST']),('TAIL144',DESIGN['seeds']['TEST'][48:]),('ALL192',DESIGN['seeds']['TEST'])]:
  w=W(len(seeds))
  cache={}
  for i,c in cells.items():
   def col(k):return np.array([float(data[i][s][k]) for s in seeds])
   a=dict(risk_pp=100*(w@col('events'))/(w@col('issued')),T_s=(w@col('effective'))/(w@col('eligible')))
   if c['mode']!='OPEN':
    for k in ['mbps','capacity_mbps','min_user']:a[k]=w@col(k)/len(seeds)
   cache[i]=a
   for metric,x in a.items():
    raw.append(dict(sample=sample,cell=i,block=c['block'],arm=c['arm'],panel=c['panel'],mode=c['mode'],scale_key=c['scale_key'],qualified=elig[c['scale_key']],metric=metric,**stats(x,False)))
  def compare(i,j,label,required=False):
   c=cells[i];isopen=c['mode']=='OPEN';equal=same(i,j) if isopen else ''
   if isopen and required:assert equal,(i,j)
   for k in cache[i]:
    x=cache[i][k];y=cache[j][k]
    pairs.append(dict(sample=sample,reference=i,alternative=j,contrast=label,panel=c['panel'],mode=c['mode'],budget=c['budget'],bank=c['bank'],shift=c['shift'],common_open=equal,metric=k,dev_ok=elig[c['scale_key']]*elig[cells[j]['scale_key']],**stats(x-y,k=='risk_pp' and (np.ptp(x)<1e-14 or np.ptp(y)<1e-14))))
  for i,c in cells.items():
   g=c['panel'];arm=c['arm'];m=c['mode'];b=c['block']
   if b in ('X_BUDGET','X_SHIFT','X_FORK','X_RR','X_TIME'):
    target={'X_BUDGET':'B4_BUDGET','X_SHIFT':'B4_SHIFT','X_FORK':'B4_FORK','X_RR':'B1_MAIN','X_TIME':'B3_TIME'}[b]
    ref=match(target,g,'F',m,budget=c['budget'],shift=c['shift'],bank=c['bank'])
    compare(ref,i,b+' F-'+arm,True)
   if b in ('B2_SOURCE','B2_MASK'):
    compare(match('B1_MAIN',g,'F',m),i,b+' F-'+arm,arm not in ['PL','PE','HINT0'])
   if b in ('B2_FORM','B2_FIXED') and arm=='AS':
    compare(i,match(b,g,'AJ',m,budget=c['budget']),b+' AS-AJ',True)
   if b in ('B3_WIDTH','B3_SWAP','B4_RETUNE','B4_BUDGET','B4_SHIFT','B4_FORK') and arm=='F':
    compare(i,match(b,g,'K',m,budget=c['budget'],bank=c['bank'],shift=c['shift'],aperture=c['aperture']),b+' F-K',True)
  for g in ['R16','M8']:
   for h,m in itertools.product(['DQ','CQR'],['OPEN','EDF']):
    ids=[match('B1_MAIN',g,h,m)]+[match('B2_TREE',g,h+'_'+j,m) for j in ['L','E','0']]
    if m=='OPEN':assert all(same(ids[0],j) for j in ids[1:])
    for k in cache[ids[0]]:
     a=np.array([cache[j][k] for j in ids])
     for label,beta in [('EL-0',[1,0,0,-1]),('EL-L',[1,-1,0,0]),('EL-E',[1,0,-1,0]),('L-0',[0,1,0,-1]),('E-0',[0,0,1,-1]),('EL-L-E+0',[1,-1,-1,1])]:
      use=np.flatnonzero(beta);x=np.array(beta)@a
      trees.append(dict(sample=sample,panel=g,mode=m,head=h,metric=k,contrast=label,dev_ok=int(all(elig[cells[ids[j]]['scale_key']] for j in use)),**stats(x,k=='risk_pp' and any(np.ptp(a[j])<1e-14 for j in use))))
   for alt in ['SL','SE']:
    def rate(block,arm,mode):return cache[match(block,g,arm,mode)]['mbps']
    ff=rate('B1_MAIN','F','EDF');aa=rate('B1_MAIN',alt,'EDF')
    fa=rate('X_CROSS','F','REPLAY_'+alt);af=rate('X_CROSS',alt,'REPLAY_F')
    rr=rate('B1_MAIN','F','RR')-rate('X_RR',alt,'RR')
    for name,x in [('fixed_sF',ff-af),('fixed_sAlt',fa-aa),('fixed_F',ff-fa),('fixed_Alt',af-aa),('native',ff-aa),('RR',rr),('interaction',ff-aa-rr)]:
     schedule.append(dict(sample=sample,panel=g,alternative=alt,term=name,**stats(x,False)))
 table(S/'logical.csv',logical);table(S/'summary.csv',raw);table(S/'pairs.csv',pairs);table(S/'tree.csv',trees);table(S/'schedule.csv',schedule)
 save(S/'accepted.json',dict(version=v,primary=primary,logical=len(logical),physical=len(verified),aliases=3456,utc=now(),missing=0,invalid=0))
if __name__=='__main__':main()
