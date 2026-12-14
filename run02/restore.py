#!/usr/bin/env python3
"""Portable, non-destructive WCL run02 v2 bootstrap for Linux/Python 3.12."""
import argparse, csv, fcntl, gzip, hashlib, json, os, re, shlex, shutil, subprocess, sys, tempfile, time, zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
HERE=Path(__file__).resolve().parent
SRC=HERE.parent
P='outputs/WCL_AB_validation_run02_v2'
S='outputs/WCL_supplement_10h'
A='outputs/WCL_AB_validation_run01'
REPO='https://github.com/mingc5961-alt/FG-DRSM'
BASE='7442228dea195529ba0b2984bee2bf831d4e8eca'
PREV='c2b314035d20925541c88fa5a8d82be5b858ef05'
MAIN='38f04e3a93e7671862476dd16151d6736890b9d58fdb4e56b38ca65c1aed5143'
EXTRA='6681a9d4e086b04ede397b6b318871619dab168662e2aeb3076cbb91fe61b75e'
OLD_INDEX='026225dba0206b523b44527c406b23cbee79aa79c4b6385d54ae0ce77e106c4d'
GIB=2**30
def require(ok,msg):
 if not ok:raise RuntimeError(msg)
def read(p):return json.loads(p.read_bytes())
def sha(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def matches(p,h,size=None):
 return p.is_file() and (size is None or p.stat().st_size==size) and sha(p)==h
def inside(root,name):
 p=root/name
 require(not Path(name).is_absolute() and p.resolve().is_relative_to(root.resolve()),'unsafe path '+name)
 return p
def check_space(path,need=0):
 if shutil.disk_usage(path).free<need+3*GIB:raise RuntimeError('Need more space, including 3 GiB reserve. Free space and resume: '+str(path))
def put(root,name,src,h,mode=0o644):
 p=inside(root,name)
 if p.exists():
  require(matches(p,h),'Different file already exists: '+str(p));return
 p.parent.mkdir(exist_ok=True,parents=True)
 with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as fp:
  t=Path(fp.name)
  try:shutil.copyfileobj(src,fp,1024*1024)
  except BaseException:t.unlink(missing_ok=True);raise
 try:
  require(sha(t)==h,'checksum failed for '+str(p));t.chmod(mode)
  os.link(t,p)
 finally:t.unlink(missing_ok=True)
def clone(root,name,branch,commit):
 path=root/name
 if not path.exists():
  with tempfile.TemporaryDirectory(dir=root) as tmp:
   folder=Path(tmp)/name
   for attempt in range(3):
    result=subprocess.run(['git','-c','http.version=HTTP/1.1','clone','--depth=1','--single-branch','--branch',branch,REPO+'.git',str(folder)])
    if not result.returncode:break
    time.sleep(5*(attempt+1))
   result.check_returncode()
   if subprocess.check_output(['git','-C',folder,'rev-parse','HEAD'],text=True).strip()!=commit:
    subprocess.run(['git','-C',folder,'fetch','--depth=1','origin',commit],check=True)
    subprocess.run(['git','-C',folder,'checkout','--detach',commit],check=True)
   folder.rename(path)
 require(subprocess.check_output(['git','-C',path,'rev-parse','HEAD'],text=True).strip()==commit,'Wrong Git HEAD in '+str(path))
def link(target,path):
 path.parent.mkdir(parents=True,exist_ok=True)
 if path.is_symlink() or path.exists():
  require(path.resolve()==target.resolve() or (path.is_file() and matches(path,sha(target))),'Path conflict: '+str(path))
 else:path.symlink_to(os.path.relpath(target,path.parent))
def setup(root,exe,cache):
 clone(root,'v6','results/wcl-v6-full-matrix-20261209',BASE)
 clone(root,'prev','results/wcl-ab-validation-20261212',PREV)
 subprocess.run(['sha256sum','-c','--quiet','SHA256SUMS'],cwd=root/'prev'/A,check=True)
 if not exe:
  exe=root/'venv/bin/python'
  if not exe.exists():subprocess.run([sys.executable,'-m','venv',str(root/'venv')],check=True)
  subprocess.run([exe,'-m','pip','install','--no-cache-dir','-r',root/P/'environment.txt'],check=True)
 exe=Path(exe).absolute()
 subprocess.run([exe,'-B','-c',"""import sys,importlib.metadata as m
assert sys.version_info[:2]==(3,12)
for line in open(sys.argv[1]):
 k,v=line.strip().split('==')
 if m.version(k)!=v:raise ValueError(k+' must be '+v)""",root/P/'environment.txt'],check=True)
 env={'ROOT':str(root),'FG_ROOT':str(root/'v6'),'A':str(root/'prev'/A),'PLAN':str(root/'WCL_run02_v2'),'OUT':str(root/P),'PY':str(exe),
      'AMOVFLY_LOCAL_DIR':str(root/'v6/datasets/multilap_audit'),'PYTHONDONTWRITEBYTECODE':'1'}
 env.update({k+'_NUM_THREADS':'1' for k in ['OPENBLAS','OMP','MKL','NUMEXPR','BLIS']})
 os.environ.update(env)
 vcache=cache/'v6'
 subprocess.run([exe,'-B','restore_server.py','--cache-dir',vcache],cwd=root/'v6',check=True)
 for b in read(root/'v6/server-assets.json')['bundles'].values():
  for f in b['parts']:(vcache/f['name']).unlink(missing_ok=True)
 for d in ['code','old']:
  for name in ['latency','fit']:link(root/'prev'/A/name,root/P/d/name)
 (root/P/'code/world_cache').mkdir(exist_ok=True)
 (root/'run01_data/world_cache').mkdir(exist_ok=True,parents=True)
 link(root/'run01_data/world_cache',root/P/'old/world_cache')
 for k in ('freeze.json','protocol.md','world_hashes.json','tasks.csv','run_manifest.json'):
  link(root/'prev'/A/k,root/'run01_data'/k)
 text=''.join('export '+k+'='+shlex.quote(v)+'\n' for k,v in env.items())
 e=root/'env'
 if e.exists():require(e.read_text()==text,'Existing env differs. Use a new destination or the original interpreter.')
 else:e.write_text(text)
 return exe
def download(cache,url,name,h,size):
 require(re.fullmatch(r'[A-Za-z0-9_.-]+',name) is not None and not name.startswith('.'),name)
 f=cache/name
 if matches(f,h,size):return f
 require(not f.exists(),'Unrecognized cached file: '+str(f))
 tmp=cache/(name+'.partial')
 for delay in (0,3,10,30,60):
  time.sleep(delay)
  check_space(cache,size)
  if tmp.exists() and tmp.stat().st_size>=size:tmp.unlink()
  args=['curl','-q','-fLsS','--proto','=https','--proto-redir','=https','--connect-timeout','30','--max-time','1800','--retry','2']
  if tmp.exists():args+=['-C','-']
  rc=subprocess.run(args+['-o',str(tmp),url+'/'+name]).returncode
  if matches(tmp,h,size):tmp.rename(f);return f
  if rc==33 or (tmp.exists() and tmp.stat().st_size>=size):tmp.unlink(missing_ok=True)
 raise RuntimeError('Failed download or SHA256: '+name)
def extract(root,f,items,subset=False):
 with zipfile.ZipFile(f) as z:
  names=[k for k in z.namelist() if not k.endswith('/')]
  require(len(set(names))==len(names) and set(items)<=set(names) and (subset or set(names)==set(items)),'ZIP members mismatch: '+str(f))
  for k,h in items.items():
   with z.open(k) as src:put(root,k,src,h)
def restore_parts(root,cache,profile,groups,jobs,mirror=None,check_only=False):
 manifest=read(HERE/'assets.json')
 require(sha(HERE/'members.json.gz')==manifest['members'],'bad index')
 with gzip.open(HERE/'members.json.gz') as f:parts=json.load(f)
 use=set(groups)
 if profile in ('ready','full'):use.update(['fit','tune','check','test','training'])
 if profile=='full':use.update(['development','evaluation','extra'])
 if profile=='quick':use.add('fixture')
 require(use<=set(x['group'] for x in manifest['assets'].values() if x['group']!='delivery')|{'fixture'},'Unknown group')
 names=[n for n in parts if manifest['assets'][n]['group'] in use or (n=='run02_test_001.zip' and 'fixture' in use)]
 url=REPO+'/releases/download/'+manifest['tag']
 def one(n):
  rows=parts[n];info=manifest['assets'][n]
  missing=False
  for k,size,h in rows:
   dest=inside(root,k)
   if not dest.exists():missing=True;break
   require(matches(dest,h,size),'Mismatch: '+k)
  if not missing:return
  require(not check_only,'Missing data in '+n)
  check_space(root,info['unpacked']+info['size'])
  if mirror:
   f=mirror/n
   require(matches(f,info['sha256'],info['size']),'Local mirror mismatch '+n)
  else:f=download(cache,url,n,info['sha256'],info['size'])
  extract(root,f,{k:h for k,sz,h in rows})
  if not mirror:f.unlink()
 with ThreadPoolExecutor(jobs) as pool:
  for i,_ in enumerate(pool.map(one,names),1):
   if i%10==0 or i==len(names):print('Verified run02 bundles',i,'/',len(names),flush=True)
 return names
def old_index(key):
 idx=HERE/'old_index.json.gz'
 require(sha(idx)==OLD_INDEX,'Bad run01 index')
 with gzip.open(idx) as fp:return json.load(fp)[key]
def history(root,cache,jobs,check_only=False):
 prev=root/'prev'/A;manifest=read(prev/'release-assets.json');targets=read(root/P/'release_inputs.json')
 dest=root/'run01_data'
 url=REPO+'/releases/download/'+manifest['tag']
 index=old_index('history')
 require(set(targets)=={k for keys in index.values() for k in keys},'Run01 inventory')
 def restore(e):
  use={k:targets[k] for k in index[e['name']]}
  if all(matches(inside(dest,k),h) for k,h in use.items()):return
  require(not check_only,'Missing or invalid historical inputs for '+e['name'])
  f=download(cache,url,e['name'],e['sha256'],e['size'])
  extract(dest,f,use,True);f.unlink()
 selected=[e for e in manifest['assets'] if e['name'] in index]
 require(len(selected)==len(index),'Incomplete run01 index')
 with ThreadPoolExecutor(jobs) as pool:list(pool.map(restore,selected))
 for k in targets:
  if k.startswith('world_cache/') and (k.split('-')[-2].startswith(('9614','8211')) or k.endswith('9613000-R16.npz')):
   if check_only:require(matches(root/P/'code'/k,targets[k]),k)
   else:link(dest/k,root/P/'code'/k)
 print('Verified historical inputs',len(targets),flush=True)
def receipts(root,cache,check_only=False):
 prev=root/'prev'/A;manifest=read(prev/'release-assets.json');dest=root/'run01_data'
 url=REPO+'/releases/download/'+manifest['tag']
 name='WCL_receipts.zip';f=cache/name;meta=manifest['files'][name]
 items=old_index('receipts')
 require(len(items)==113219,'Incomplete receipt inventory')
 if all(matches(inside(dest,k),h) for k,h in items.items()):
  print('Verified run01 files',len(items),flush=True);return
 require(not check_only,'Missing or invalid run01 receipts')
 if not matches(f,meta['sha256'],meta['size']):
  require(not f.exists(),'Unrecognized old archive')
  tmp=f.with_suffix('.joining')
  parts=sorted([e for e in manifest['assets'] if e.get('file')==name],key=lambda e:e['offset'])
  with tmp.open('a+b') as out:
   for e in parts:
    pos=e['offset'];out.seek(pos)
    if hashlib.sha256(out.read(e['size'])).hexdigest()==e['sha256']:continue
    out.truncate(pos)
    check_space(cache,meta['size']-pos+e['size'])
    part=download(cache,url,e['name'],e['sha256'],e['size'])
    with part.open('rb') as fp:shutil.copyfileobj(fp,out)
    out.flush();part.unlink()
   out.truncate(meta['size'])
  require(matches(tmp,meta['sha256'],meta['size']),'Invalid old archive');tmp.replace(f)
 check_space(dest,5*GIB)
 extract(dest,f,items)
 f.unlink()
 print('Verified old receipts archive',len(items),flush=True)
def verify(root,full):
 require(sha(root/P/'final_lock.json')==MAIN and sha(root/S/'run_lock.json')==EXTRA,'Lock mismatch')
 for key in ('timing','tune','check','final'):
  for name,h in read(root/P/(key+'_lock.json'))['files'].items():require(matches(inside(root,name),h),name)
 for name,h in read(root/S/'registration.json')['files'].items():
  rel=Path(name).relative_to('/root/rivermind-data/run02')
  require(matches(inside(root,str(rel)),h),name)
 for name,h in read(root/S/'run_lock.json')['lock']['inputs'].items():require(matches(inside(root,name),h),name)
 for f in [root/'WCL_run02_v2']+([root/P,root/S] if full else []):
  subprocess.run(['sha256sum','-c','--quiet','SHA256SUMS'],cwd=f,check=True)
 print('Frozen inputs and registration OK',flush=True)
def main():
 ap=argparse.ArgumentParser(description=__doc__)
 ap.add_argument('--dest',required=True,type=Path)
 ap.add_argument('--profile',choices=['quick','ready','full','custom'],default='ready')
 ap.add_argument('--group',action='append',default=[])
 ap.add_argument('--jobs',type=int,default=3,choices=range(1,9))
 ap.add_argument('--history',action='store_true',help='Add the exact run01 FIT/development/world subset used here.')
 ap.add_argument('--old-receipts',action='store_true',help='Add 56,222 original run01 receipts.')
 ap.add_argument('--python',type=Path,help='Use a preinstalled matching Python 3.12 environment.')
 ap.add_argument('--mirror',type=Path,help='Local directory of run02 ZIP parts.')
 ap.add_argument('--check-only',action='store_true')
 ap.add_argument('--no-smoke',action='store_true')
 args=ap.parse_args()
 require(sys.version_info[:2]==(3,12),'Please run with Python 3.12')
 root=args.dest.expanduser().resolve()
 require(not root.is_relative_to(SRC) and not SRC.is_relative_to(root),'Use a destination outside this checkout.')
 if args.profile=='custom' and not args.group:ap.error('Supply --group for custom mode')
 if args.check_only:require((root/'env').exists(),'No restored environment')
 root.mkdir(parents=True,exist_ok=True);guard=open(root/'.restore-run02.lock','a')
 fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
 cache=root/'.run02-downloads';cache.mkdir(exist_ok=True)
 core=read(HERE/'core.json')
 for k,h in core.items():
  source=inside(SRC,k)
  if args.check_only:require(matches(inside(root,k),h),k);continue
  with source.open('rb') as fp:put(root,k,fp,h,0o755 if os.access(source,os.X_OK) else 0o644)
 print('Core verified',len(core),flush=True)
 if not args.check_only:
  check_space(root,7*GIB if not (root/'v6').is_dir() else 0)
  exe=setup(root,args.python,cache)
 else:
  for d,h in [('prev',PREV),('v6',BASE)]:
   require(subprocess.check_output(['git','-C',root/d,'rev-parse','HEAD'],text=True).strip()==h,'Wrong Git HEAD in '+d)
  subprocess.run(['sha256sum','-c','--quiet','SHA256SUMS'],cwd=root/'prev'/A,check=True)
  for name,info in read(root/'v6/server-files.json').items():
   require(matches(root/'v6'/name,info['sha256'],info['size']),'v6 mismatch '+name)
 if args.old_receipts:receipts(root,cache,args.check_only)
 if args.history:history(root,cache,args.jobs,args.check_only)
 restore_parts(root,cache,args.profile,args.group,args.jobs,args.mirror,args.check_only)
 verify(root,args.profile=='full')
 if not args.no_smoke and not args.check_only and args.profile!='custom':
  subprocess.run([exe,'-B',HERE/'experiment.py','--smoke'],check=True,env=os.environ)
 print('Ready:',root,'  env:',root/'env')
if __name__=='__main__':main()
