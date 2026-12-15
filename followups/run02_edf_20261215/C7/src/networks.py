import os,sys,hashlib,platform,time
from pathlib import Path
import v2_common as v
import torch
torch.set_num_threads(1)
torch.set_num_interop_threads(1)
import gpu_models as gm, deep_training as dt, deep_replay as dr, cqr_development as cqr
from foundation_service import DeepService
import numpy as np
B=v.R
M=B/'models'
AUD=B/'audit'
RES=B/'results'
manifest=v.read(dt.MANIFEST)
orig={'C7':next(x for x in manifest if x['id']=='FG-DSRM/C7' and not x['training']['donors']),'C6':next(x for x in manifest if x['id']=='amazon/chronos-2')}
assert [orig[k]['sha256'] for k in ('C7','C6')]==['a8be50bb6bd41b6841e7f645857e4c169283d1e5ebb3a5f0d51f0a426ae6c431','ddcda3c7508bf2528087723e98a20707cc04b7f370ae275a9fd88078ddba4f42']
C6=M/orig['C6']['id']/orig['C6']['revision']
C7=M/'FG-DSRM/C7/cpu-retrain-001'
paths={'C7':C7/'model.safetensors','C6':C6/'model.safetensors'}
def verify_c6():
 assert v.sha(paths['C6'])==orig['C6']['sha256']
 assert v.sha(C6/'config.json')=='ef1143bfdc9c0376d9a056eefca46cb4b1ec3d0ffacd541ff56feb40fb708031'
 assert list(C6.parent.glob('*/model.safetensors'))==[paths['C6']]
def load(arm):
 verify_c6(); gm.CACHE=M
 if arm=='C6':
  verify_c6()
  gm.CACHE=M
  model=dt.model_for(arm,'cpu')
 else:
  assert arm=='C7'
  assert v.sha(paths[arm])==v.read(C7/'training.json')['weight_sha256']
  model=gm.restore(dt.model_for(arm,'cpu'),paths[arm])
 assert all(p.dtype==torch.float32 and p.device.type=='cpu' for p in model.parameters())
 return model.eval().requires_grad_(False)
def array_sha(a):
 return hashlib.sha256(np.ascontiguousarray(a).tobytes()).hexdigest()
def inputs():
 keys,groups,_,_=cqr.calibration_data()
 cal=cqr.calibration_mask(groups)
 assert len(keys)==1440 and cal.sum()==432 and set(keys[cal])==dr.calibration_inputs()[0]
 assert set(map(tuple,groups[cal])).isdisjoint(set(map(tuple,groups[~cal])))
 v.table(AUD/'prefixes.csv',[dict(key=str(key),seed=g[0],uid=g[1],part='calibration' if t else 'development') for key,g,t in zip(keys,groups,cal)])
 data=v.read(v.ROOT/'server-files.json')
 files={}
 for k,x in data.items():
  if ('/panels/cal-' in k or k.endswith('raw180/public_bank/coordinates.npy') or any(str(i) in k for i in range(819970,819974)) and ('/cal/' in k or 'world_cache/physical' in k)):
   assert v.sha(v.ROOT/k)==x['sha256'],k
   files[k]=x['sha256']
 assert len(files)>=25,len(files)
 details=dict(prefix_sha256=array_sha(keys),calibration_keys=array_sha(keys[cal]),train_keys=array_sha(keys[~cal]),groups_sha256=array_sha(groups),mask=array_sha(cal),n=1440,calibration=432,development=1008,inputs=files)
 v.save(AUD/'development_inputs.json',details)
 print('prefixes verified',details['prefix_sha256'],details['calibration_keys'],len(files))
 return details
def train(info):
 C7.mkdir(parents=True,exist_ok=True)
 rec=C7/'training.json';pre=C7/'training_inputs.json'
 if rec.exists():
  assert v.sha(paths['C7'])==v.read(rec)['weight_sha256']
  return
 if not paths['C7'].exists():
  t=time.monotonic()
  sim=dt.simulation_samples()
  assert len(sim[0])==orig['C7']['training']['examples']==16384
  previous=Path(os.environ['PRIOR'])/'models/FG-DSRM/C4/cpu-retrain-001/training.json'
  assert [array_sha(x) for x in sim]==v.read(previous)['simulation']
  verify_c6()
  gm.CACHE=M
  args=dict(original=orig['C7'],revision=C7.name,calibration=info,simulation=[array_sha(x) for x in sim],development_used=0,base=orig["C6"],prereg=v.sha(AUD/"preregister.md"),device='cpu',dtype='float32',threads=1,python=sys.version,torch=torch.__version__,machine=platform.platform(),env=v.sha(AUD/'packages.txt'),training_code=v.sha(Path(dt.__file__)),model_code=v.sha(Path(gm.__file__)),start=v.now())
  v.save(pre,args)
  print('training',args['start'],args['simulation'])
  torch.manual_seed(12072026)
  model=dt.model_for('C7','cpu')
  trainable={k:list(p.shape) for k,p in model.named_parameters() if p.requires_grad}
  assert len(trainable)==4 and all('lora_' in k and any(t in k for t in orig['C7']['training']['targets']) for k in trainable)
  v.save(C7/'parameters.json',trainable)
  print('LoRA',trainable)
  n=0
  def step(opt,args,kwargs):
   nonlocal n
   n+=1
   if n%16==0 or n==1:print('AdamW',n,'/512',v.now(),v.pss())
  from torch.optim.optimizer import register_optimizer_step_post_hook
  h=register_optimizer_step_post_hook(step)
  try:gm.fit(model,'C7',sim,1,1e-4,'cpu',batch=32)
  finally:h.remove()
  assert n==512 and all(torch.isfinite(p).all() and p.abs().max()>0 for k,p in model.named_parameters() if k in trainable)
  gm.save_weights(model,'C7',paths['C7'])
  print('training seconds',time.monotonic()-t)
 v.save(rec,dict(v.read(pre),weight_sha256=v.sha(paths['C7']),finished=v.now(),pss=v.pss()))
def prepare():
 start=time.monotonic()
 import limits
 assert limits.allowed() and limits.threads()
 info=inputs()
 assert info==v.read(Path(os.environ["PRIOR"])/"audit/development_inputs.json")
 train(info)
 for arm in ('C7',):
  f=paths[arm].parent/'inner.json'
  old=v.read(dr.DEEP/arm/orig[arm]['revision']/'calibration.json')
  assert old['weight_sha256']==orig[arm]['sha256'] and old['calibration_key_sha256']==info['calibration_keys']
  if f.exists():
   assert v.read(f)['weight_sha256']==v.sha(paths[arm])
   continue
  model=load(arm)
  head=dr.calibrate_head(arm,model,'cpu')
  assert head['calibration_key_sha256']==info['calibration_keys']
  print(arm,v.sha(paths[arm]),head,'previous q',old['levels']['0.05'])
  v.save(f,dict(**head,weight_sha256=v.sha(paths[arm]),fp='float32',protocol='v6 deep_replay.calibrate_head CPU',source=orig[arm],archived_head=old,utc=v.now()))
  del model
 print('ready',round(time.monotonic()-start,3),'s',v.pss())
if __name__=='__main__':prepare()
