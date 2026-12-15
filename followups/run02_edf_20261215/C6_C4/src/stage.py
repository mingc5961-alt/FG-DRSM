import hashlib,os,subprocess,json,shutil
from pathlib import Path
B,O,M,A,F,P=[Path(os.environ[x]) for x in ('B','O','OLD','OUT','FG_ROOT','A')]
R=O/'github_upload/repo'
D=json.loads((B/'WCL_C6_C4_EDF_v1/plan/design.json').read_bytes())
def git(p,*args):return subprocess.check_output(['git','-C',str(p),*args]).strip().decode()
def sha(f):
 with open(f,'rb') as h:return hashlib.file_digest(h,'sha256').hexdigest()
def load(f):return json.loads(f.read_bytes())
def stage(f,t,copy=False):
 assert f.is_file(),f
 t.parent.mkdir(parents=True,exist_ok=True)
 if not t.exists():
  if copy:shutil.copyfile(f,t)
  else:t.symlink_to(f.resolve(strict=True))
 assert (not t.is_symlink() and sha(t)==sha(f)) if copy else t.resolve()==f.resolve()
def dump(k,x):(B/'audit'/k).write_text(json.dumps(x,indent=1))
assert git(R,'rev-parse','HEAD')==D['run02'] and git(O/'v6','rev-parse','HEAD')==D['history']
assert sha(M/'final_lock.json')==load(M/'accepted.json')['version']=='38f04e3a93e7671862476dd16151d6736890b9d58fdb4e56b38ca65c1aed5143'
assert not any(load(M/'accepted.json')[k] for k in ('missing','invalid','duplicates'))
for f,h in D['sha256_source'].items():assert sha(M/'locked_plan'/f)==h
core=load(R/'run02/core.json')
assert sha(R/'run02/core.json')==hashlib.sha256(subprocess.check_output(['git','-C',str(R),'show','HEAD:run02/core.json'])).hexdigest()
locks={}
for k in ('timing','tune','check','final'):
 f=M/(k+'_lock.json');locks[str(f.relative_to(O))]=sha(f)
 for file,h in load(f)['files'].items():
  assert sha(O/file)==h,file
  locks[file]=h
for file in ['accepted.json','historic/comparison.json','evaluation.csv','environment.txt','benchmark/inputs.json','release_inputs.json','history_scan.csv','sources.csv','latency.csv','choices.json','worlds_TEST.json','worlds_TUNE.json','worlds_CHECK.json','locked_plan/matrix.csv','locked_plan/design.json','locked_plan/development.csv','inner.json']:
 f=M/file;key=str(f.relative_to(O));assert sha(f)==core[key],key
 locks[key]=sha(f)
 stage(f,A/file,True)
for f in M.glob('*_lock.json'):stage(f,A/f.name,True)
for f in (M/'code').glob('*.py'):
 assert sha(f)==core[str(f.relative_to(O))]
 stage(f,A/'code'/f.name,True)
for f in (M/'old_raw').glob('*.joblib'):stage(f,A/'old_raw'/f.name,True)
for k in ['day_map.csv','world_hashes.json','fit/trees.joblib']:
 stage(O/'prev/outputs/WCL_AB_validation_run01'/k,P/k,True)
stage(P/'fit/trees.joblib',A/'code/fit/trees.joblib',True)
for f in (M/'code/latency').glob('*.npz'):stage(f,A/'code/latency'/f.name,True)
dump('baseline.json',dict(run02=D['run02'],source=str(R),v6=D['history'],root=str(O),accepted=load(M/'accepted.json'),files=locks))
print('archive lock entries',len(locks))
V=O/'v6'
if not F.exists():subprocess.run(['git','clone','-q','--shared','--no-checkout',str(V),str(F)],check=True)
assert git(F,'rev-parse','HEAD')==D['history']
files=set(git(V,'ls-files').splitlines())
data=load(V/'server-files.json')
code={}
for name in sorted(files|set(data)):
 f=V/name
 if not f.is_file():continue
 copy=f.suffix in ('.py','.toml','.yaml','.ini') or f.name in ('model_manifest.json','calibration.json')
 if copy:
  if name in files:assert git(V,'hash-object',str(f))==git(V,'rev-parse','HEAD:'+name),name
  code[name]=sha(f)
 stage(f,F/name,copy)
dump('v6_sources.json',code)
print('v6',len(code),'copied')
worlds={}
for split,expected in [('TUNE',128),('CHECK',128),('TEST',384),('FIT',64),('timing',6)]:
 if split in D['seeds'] and split!='FIT':rows=load(A/f'worlds_{split}.json')
 else:
  seeds=D['seeds']['FIT'] if split=='FIT' else range(821100,821103)
  rows=[]
  for seed in seeds:
   for scene in ('R16','M8'):
    f=M/'code/world_cache'/f'physical-v1-{seed}-{scene}.npz'
    rows.append(load(f.with_suffix('.json')) if split=='FIT' else dict(name=f.name,sha=load(A/'release_inputs.json')['world_cache/'+f.name]))
 assert len(rows)==expected
 for r in rows:
  k=r['name'];f=M/'code/world_cache'/k
  assert sha(f)==r['sha'],k
  if split!='timing':assert load(f.with_suffix('.json'))==r,k
  stage(f,A/'code/world_cache'/k)
  worlds[k]=dict(r,source=str(f.resolve()),split=split)
 print(split,len(rows))
assert len(worlds)==710
dump('worlds.json',worlds)
for k in ['work/raw180/public_bank/coordinates.npy','work/raw180/public_bank/descriptors.npy',*[s for s in data if '/panels/cal-' in s]]:
 assert sha(F/k)==data[k]['sha256'],k
dump('links.json',{str(f.relative_to(B)):str(f.resolve(strict=True)) for f in (B/'src').rglob('*') if f.is_symlink()})
