from dispatch import *
from sanity import sanity
def probe(job):
 c,s=job;g=c['panel'];r=config(c,clocks);arm=c['arm']
 if g in ('AMOV','IDF'):
  a,e,_=simulate(c,s,r,1.)
  assert a['opportunities']>0 and a['duration']>0
  return dict(key=c['cell'],unit=s,n=len(e),day=a['day'])
 w=world('R16' if g=='FORK' else g,s);r['world']=w
 if c['block'].startswith('R0'):
  r['families']=stress.families(g,s)
 r['diagonal']=c['mode']=='EDF' and arm in ('F','K') and c['block']=='B1_MAIN'
 a,e,slots=simulate(c,s,r,1.,r['diagonal'])
 if r['diagonal']:
  b,again,_=simulate(c,s,dict(r,sequence=[(x['uid'],x['t']) for x in e],schedule='REPLAY'),1.)
  assert digest(e)==digest(again) and digest(a)==digest(b)
 if c['mode']=='OPEN':
  assert all(0<=q['d']<=10 and abs(50*q['d']-round(50*q['d']))<1e-7 for q in e)
 if c['budget']=='FIXED':
  assert all(q['uid']==i%16 for i,q in enumerate(e))
 if c['aperture']!='ADAPT':assert all(x['pair']==tuple(map(int,c['aperture'].split('x'))) for x in e)
 return dict(key=c['cell'],unit=s,n=len(e),centers=a['centers'],prefix=a['prefix_hash'],pss=pss(),size=len(zstd.ZstdCompressor().compress(encode(e))))
def main():
 global clocks
 sanity()
 clocks={k:.008 for k in DESIGN['benchmark_arms']}
 cells=rows(LOCK/'matrix.csv');jobs=[];seen=set();check=set()
 for c in cells:
  config(c,clocks)
  arm=c['arm'];g=c['panel'];b=c['block'];mode=c['mode']
  if mode=='TRACE_BOTH':
   if (g,c['bank']) in seen:continue
   seen.add((g,c['bank']));jobs.append((c,DESIGN['seeds'][g][-1]));continue
  if b=='B1_MAIN' or b=='B2_TREE':
   if mode=='OPEN':check.add(c['cell'])
   for s in DESIGN['seeds']['FIT'][:2]:jobs.append((c,s))
  elif mode.startswith('REPLAY'):continue
  elif (arm,c['aperture']) not in seen or (c['bank'],c['shift'],c['cadence'],c['budget']) not in seen:
   seen.update([(arm,c['aperture']),(c['bank'],c['shift'],c['cadence'],c['budget'])]);jobs.append((c,DESIGN['seeds']['FIT'][0]))
 for c in rows(LOCK/'development.csv'):config(c,clocks)
 p.warm();reset_bank()
 with ProcessPoolExecutor(workers()) as pool:
  data=[]
  for i,z in enumerate(pool.map(probe,jobs)):
   data.append(z);print('smoke',i+1,len(jobs),z['key'],flush=True)
 for g in ('R16','M8'):
  for s in DESIGN['seeds']['FIT'][:2]:
   keys={c['cell'] for c in cells if c['panel']==g and c['cell'] in check}
   same=[(x['centers'],x['prefix']) for x in data if x['key'] in keys and x['unit']==s]
   assert len(same)==len(keys) and len(set(same))==1
 save(OUT/'smoke.json',dict(utc=now(),version=codehash(),results=data))
if __name__=='__main__':main()
