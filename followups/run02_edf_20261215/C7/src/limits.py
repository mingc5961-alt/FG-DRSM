import os,shutil,time,sys
from pathlib import Path
B=Path(os.environ['B'])
CG=Path('/sys/fs/cgroup')
def resource():
 stat={k:int(x) for k,x in (line.split() for line in (CG/'memory.stat').read_text().splitlines())}
 quota,period=(CG/'cpu.max').read_text().split()
 return dict(free=shutil.disk_usage(B).free,quota=float(quota)/int(period) if quota!='max' else len(os.sched_getaffinity(0)),cap=int((CG/'memory.max').read_text()),current=int((CG/'memory.current').read_text()),anon=stat['anon'],cache=stat['file'],inactive=stat['inactive_file'],shmem=stat['shmem'],load=os.getloadavg())
def allowed():
 r=resource()
 if r['free']<6*2**30 or r['current']-r['inactive']>=.75*r['cap'] or (B/'locks/PAUSE').exists():return 0
 return min(8,max(1,int(r['quota']*8/18)))
def cpu():
 out={}
 for line in Path('/proc/stat').read_text().splitlines():
  k,*data=line.split()
  if k.startswith('cpu') and k[3:].isdigit():
   z=list(map(int,data[:8]))
   out[int(k[3:])]=(sum(z),z[3]+z[4])
 return out
def load_since(t):
 b=cpu()
 return {k:1-(b[k][1]-x[1])/max(1,b[k][0]-x[0]) for k,x in t.items()}
def siblings(i):
 return list(map(int,Path(f'/sys/devices/system/cpu/cpu{i}/topology/thread_siblings_list').read_text().strip().split(',')))
def ranks(s):
 t=cpu();time.sleep(s);load=load_since(t);seen=set();scores=[]
 for i in sorted(os.sched_getaffinity(0)):
  if i in seen:continue
  sib=siblings(i);seen.update(sib)
  scores.append((max(load[j] for j in sib),i))
 return sorted(scores),load
def cores(n):
 scores,_=ranks(1)
 return [i for _,i in scores if 38 not in siblings(i)][:n]
def threads():
 import torch,threadpoolctl
 pools=threadpoolctl.threadpool_info()
 assert all(x['num_threads']==1 for x in pools),pools
 assert torch.get_num_threads()==torch.get_num_interop_threads()==1
 return dict(intra=1,inter=1,pools=pools)
