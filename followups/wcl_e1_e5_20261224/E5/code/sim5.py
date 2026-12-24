from e5base import *
import sys,inspect,csv,itertools,functools
stage=sys.argv[1]
sys.argv=['sim','cache/engine','smoke']
sys.path.insert(0,'/data/e14')
import sim as m
import ledger
v=m.v;cfg=read('config/design.json')
assert m.TEST==list(range(9760000,9760192))
v.p.warm()
# Keep original queue and scheduler. Add time-weighted BLER and permitted misalignment.
src=inspect.getsource(ledger.account).replace('stats.update(bits=', 'stats.update(lost=dt[bad].sum(),bl=(bler*tx).sum(),bf=(bler*dt).sum(),bits=')
exec(src,vars(ledger));m.sim.account=ledger.account
@functools.lru_cache(1)
def world(g,s):return m.world(g,s)
def run(g,s,b,a,mode,k,w,mem=None,life=None):
 c=dict(panel=g,arm=a,mode=mode,budget=str(b),aperture='32x32',bank='NATIVE',block='B1_MAIN',shift='NONE')
 r=v.config(c,m.CLOCK);r.update(world=w,diagnostics=True)
 if mode=='OPEN':r.update(memo=mem,lifetimes=life)
 t,e,_=v.simulate(c,str(s),r,k,False)
 n=t['issued'];assert n==t['eligible']==(803 if b==849 else 410)
 raw=np.array([x['raw'] for x in e]);l=np.array([x['L'] for x in e[:n]])
 assert np.isfinite(raw).all() and np.isfinite(l).all()
 np.testing.assert_array_equal(issue(raw,k),[x['d'] for x in e])
 extra=dict(panel=g,seed=s,budget=b,arm=a,mode=mode,delay_ms=t['delay_s']*1000,split=phase)
 if mode=='EDF':
  users=t['users'];u=np.array([x['bits'] for x in users])/180e6
  total=lambda key:sum(x.get(key,0) for x in users)
  extra.update(duration=180,loaded=t['mbps']*180e6,full=t['capacity_mbps']*180e6,active=t['active_s'],missed=t['bad_s'],permitted=total('permitted_s'),bad=total('lost'),bl1=total('bl'),bf1=total('bf'),minimum=u.min(),p5=np.percentile(u,5),jain=u.sum()**2/(16*u.dot(u)) if u.sum() else None)
  assert extra['full']+1e-3>=extra['loaded']
 return t,raw[:n],l,extra
def job(j):
 g,s,b,mode,arm,ks=j
 path=f'cache/{stage}/{g}-{s}-{b}-{mode}-{arm}.json'
 if Path(path+'.sha').exists():receipt(path);return 1
 w=world(g,s);mem=[];life={};rows=[];ref=None
 for a,alphas in ks.items():
  for k in ([1.] if mode=='OPEN' else alphas):
   t,raw,l,extra=run(g,s,b,a,mode,k,w,mem,life)
   if mode=='OPEN':
    if ref is None:ref=t
    m.align(t,ref)
   if stage=='reg':
    m.compare_ref(t,hist[g,b,a])
   values=alphas if mode=='OPEN' else [k]
   for alpha,d in zip(values,issue(raw,np.array(values)[:,None])):
    x=measures(d,l)
    if alpha==k:assert x['events']==t['events'] and abs(x['T']-t['effective'])<1e-7
    old=archive.get((g,s,b,mode,a,alpha))
    if old:
     assert x['events']==int(old['events']) and abs(x['T']-float(old['effective']))<1e-7
     if mode=='EDF' and old.get('mbps'):assert abs(extra['loaded']/180e6-float(old['mbps']))<1e-6
    rows.append(dict(extra,alpha=alpha,**x,anchor=bool(old)))
 receipt(path,rows);return 0
archive={};jobs=[]
if stage=='reg':
 phase='historical';hist={}
 for r in v.rows(m.ARCH/'evaluation.csv'):
  if r['unit']=='9624000' and r['block'] in ('B1_MAIN','B4_RETUNE') and r['arm'] in ('F','CQR') and r['mode']=='EDF':
   g,b,a=r['panel'],int(r['budget']),r['arm'];hist[g,b,a]=r
   jobs.append((g,9624000,b,'EDF',a,{a:[float(r['scale'])]}))
 assert len(jobs)==8
else:
 phase='TUNE' if stage in ['open','edf'] else stage
 if phase!='TEST':
  for r in v.rows(m.ARCH/('check.csv' if phase=='CHECK' else 'tune_scores.csv')):
   a,b,ap=r['scale_key'].split('.')[:3]
   if ap=='32x32' and a in cfg['arms'] and r['status']=='OK':archive[r['panel'],int(r['seed']),int(b),r['mode'],a,float(r['scale'])]=r
 start,n=cfg['seeds'][phase]
 for g,s,b in itertools.product(m.G,range(start,start+n),m.B):
  ks={a:grid for a in cfg['arms']} if phase=='TUNE' else read('config/'+('choices' if phase=='CHECK' else 'check')+'_lock.json')['points'][str(b)]
  if stage!='edf':jobs.append((g,s,b,'OPEN','all',ks))
  if stage!='open':
   for a,values in ks.items():
    for i in range(0,len(values),5):jobs.append((g,s,b,'EDF',a+str(i),{a:values[i:i+5]}))
print(stage,len(jobs))
work(job,jobs,min(20,len(jobs)))
