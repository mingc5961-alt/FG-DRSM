"""Read only the existing transfer's manifests and receipts. No network or lock acquisition."""
import os,json,hashlib,time,gzip,datetime as dt,subprocess
from pathlib import Path
B=Path(os.environ['B'])
G=Path(os.environ['O'])/'github_upload'
D=G/'repo/run02'
def read(f):return json.loads(f.read_bytes())
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def locks():
 held={s.split()[5].split(':')[-1] for s in Path('/proc/locks').read_text().splitlines() if len(s.split())>5}
 return [k for k in ['transfer','finish'] if str((G/(k+'.lock')).stat().st_ino) in held]
def snapshot(full=False):
 assets=read(D/'assets.json')['assets'];good=set(read(G/'verified_remote.json'))
 assert len(assets)==656 and sum(x['size'] for x in assets.values())==30061401729 and good<=set(assets)
 parts={}
 if full:
  files=['assets.json','members.json.gz','RELEASE_SHA256SUMS']
  for name in files:
   git=subprocess.check_output(['git','-C',str(D),'show','ff5b008b57d71e64a7dc3bbb12767b09c749d8ca:run02/'+name])
   assert sha(D/name)==hashlib.sha256(git).hexdigest()
  assert sha(D/files[1])==read(D/files[0])['members']
  parts=json.loads(gzip.decompress((D/files[1]).read_bytes()))
  assert parts==read(G/'parts.json')
  assert len(parts)==654
  for k,x in assets.items():
   if x['group']=='delivery':assert sha(G.parent/'delivery'/k)==x['sha256']
   else:assert all(not Path(s).is_absolute() and '..' not in Path(s).parts for s,_,_ in parts[k])
  assert len([k for k in list(parts)[:249] if assets[k]['group'] in ('training','fit','tune','check','test')])==249
 for f in (G/'receipts').glob('*.json'):
  x=read(f);k=x['name']
  assert f.name==k+'.json' and all(x[key]==assets[k][key] for key in ('size','sha256'))
  if parts:assert x['stamp']==hashlib.sha256(json.dumps(parts[k],separators=(',',':')).encode()).hexdigest()
  good.add(k)
 ready={k for k,x in assets.items() if x['group'] in ('training','fit','tune','check','test')}
 delivery={k for k,x in assets.items() if x['group']=='delivery'}
 fullset=set(assets)-ready-delivery
 stamp=G/'published.ok';published=stamp.is_file()
 if published:
  r=read(stamp)
  assert r['commit']=='ff5b008b57d71e64a7dc3bbb12767b09c749d8ca' and r['count']==len(good)==656 and r['bytes']==30061401729
  assert set(read(G/'verified_remote.json'))==set(assets)
 active=locks()
 return dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(),matched=len(good),bytes=sum(assets[k]['size'] for k in good),delivery=len(delivery&good),ready=len(ready&good),extra=len(fullset&good),locks=active,retries=(G/'transfer.log').read_text().count(' retry '),published=published,done=published and not active)
def save(s):
 f=B/'audit/upload.json';t=f.with_suffix('.tmp')
 t.write_text(json.dumps(s,indent=2));t.replace(f)
if __name__=='__main__':
 import sys
 s=snapshot(True);save(s);print(s)
 if 'wait' in sys.argv:
  while not s['done']:
   time.sleep(60)
   s=snapshot();save(s);print(s)
  save(snapshot(True))
