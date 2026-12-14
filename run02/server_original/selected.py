from pathlib import Path
import sys,os,zipfile,fcntl,json,time,hashlib,shutil
root=Path(os.environ['ROOT']);out=Path(os.environ['OUT']);a=Path(os.environ['A'])
sys.path.insert(0,str(a/'release'))
from restore_release import MANIFEST,fetch,digest,valid
cache=root/'cache/run01';dest=root/'run01_data'
guard=open(root/'selected.lock','w');fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
hashes=json.loads((a/'world_hashes.json').read_bytes())
need=set(range(9613000,9613032))|set(range(9613100,9613164))|set(range(9613200,9613264))|set(range(9614000,9614048))|set(range(821100,821103))
def seed(k):return int(k.split('-')[-2])
def one(v):
 names=[k for k in v['items'] if seed(k) in need]
 if not names:return
 while min(shutil.disk_usage(p).free for p in [cache,dest])<4*2**30:time.sleep(60)
 for n in range(9):
  try:f=fetch(v,cache);break
  except ValueError:
   if n==8:raise
   time.sleep(min(300,20*2**n))
 assert valid(f,v)
 with zipfile.ZipFile(f) as z:
  assert set(z.namelist())==set(v['items'])
  for k in names:
   t=dest/k
   assert t.resolve().is_relative_to(dest)
   t.parent.mkdir(parents=True,exist_ok=True)
   b=z.read(k);h=hashlib.sha256(b).hexdigest()
   assert hashes.get(t.name,h)==h
   src=out/'historic'/k
   if t.exists():assert digest(t)==h
   elif src.exists() and digest(src)==h:os.link(src,t)
   else:
    tmp=t.with_suffix('.tmp');tmp.write_bytes(b);tmp.replace(t)
   t.chmod(0o444)
   print(t.name,h,flush=True)
if __name__=='__main__':
 # First two archives contain the calibration timing tapes and are fetched by the active restore process.
 for v in [e for e in MANIFEST['assets'] if e['role']=='world'][2:]:one(v)
