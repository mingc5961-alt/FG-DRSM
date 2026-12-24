import json,hashlib,os,time,resource
from pathlib import Path
import numpy as np
from concurrent.futures import ProcessPoolExecutor
def sha(p):return hashlib.file_digest(open(p,'rb'),'sha256').hexdigest()
def write(p,x,lock=False):
 p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
 data=json.dumps(x,sort_keys=True,allow_nan=False,default=lambda z:z.item()).encode()
 if lock and p.exists():assert p.read_bytes()==data,p
 else:
  t=p.with_suffix('.tmp');t.write_bytes(data);t.replace(p)
def read(p):return json.loads(Path(p).read_bytes())
grid=[i/100 for i in range(10,181,5)]
def issue(raw,a):return np.minimum(10.,np.floor(np.maximum(raw,0)*a*50+1e-8)/50)
def measures(d,l):
 return dict(N=len(l),events=int((d>l+1e-8).sum()),T=np.minimum(d,l).sum(),D=d.sum(),L=l.sum(),O=np.maximum(d-l,0).sum(),U=np.maximum(l-d,0).sum(),zero=int((d==0).sum()))
def receipt(p,rows=None):
 p=Path(p)
 if rows is not None:write(p,rows)
 h=sha(p);q=str(p)+'.sha'
 if rows is not None:write(q,h)
 else:assert read(q)==h,p
 return read(p)
def work(fn,jobs,n):
 start=time.time();hits=0
 with ProcessPoolExecutor(n) as pool:
  for i,hit in enumerate(pool.map(fn,jobs),1):
   hits+=hit
   if i%10==0 or i==len(jobs):
    dt=time.time()-start
    print(time.strftime('%F %T'),i,'/',len(jobs),'cached',hits,'elapsed',int(dt),'ETA_s',int(dt*(len(jobs)-i)/i),'memory_GB',round(int(Path('/sys/fs/cgroup/memory.current').read_text())/1e9,2))
