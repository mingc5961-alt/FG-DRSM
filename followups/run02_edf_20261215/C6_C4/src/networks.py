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
orig={'C4':next(x for x in manifest if x['id']=='FG-DSRM/C4' and not x['training']['donors']),'C6':next(x for x in manifest if x['id']=='amazon/chronos-2')}
assert [orig[k]['sha256'] for k in ('C4','C6')]==['c066a5673fbfb6911ed786a3f07b5a4ff3a8c7894e10dc14fd546dd8e9aabfb8','ddcda3c7508bf2528087723e98a20707cc04b7f370ae275a9fd88078ddba4f42']
C6=M/orig['C6']['id']/orig['C6']['revision']
C4=M/'FG-DSRM/C4/cpu-retrain-001'
paths={'C4':C4/'model.safetensors','C6':C6/'model.safetensors'}
def verify_c6():
 assert v.sha(paths['C6'])==orig['C6']['sha256']
 assert v.sha(C6/'config.json')=='ef1143bfdc9c0376d9a056eefca46cb4b1ec3d0ffacd541ff56feb40fb708031'
 assert list(C6.parent.glob('*/model.safetensors'))==[paths['C6']]
def load(arm):
 if arm=='C6':
  verify_c6()
  gm.CACHE=M
  model=dt.model_for(arm,'cpu')
 else:
  assert arm=='C4'
  assert v.sha(paths[arm])==v.read(C4/'training.json')['weight_sha256']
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
 C4.mkdir(parents=True,exist_ok=True)
 rec=C4/'training.json';pre=C4/'training_inputs.json'
 if rec.exists():
  assert v.sha(paths['C4'])==v.read(rec)['weight_sha256']
  return
 if not paths['C4'].exists():
  t=time.monotonic()
  sim,dev=dt.simulation_samples(),dt.development_samples()
  assert (len(sim[0]),len(dev[0]))==(16384,1008)
  assert orig['C4']['training']['examples']==17392
  args=dict(original=orig['C4'],revision=C4.name,calibration=info,simulation=[array_sha(x) for x in sim],development=[array_sha(x) for x in dev],device='cpu',dtype='float32',threads=1,python=sys.version,torch=torch.__version__,machine=platform.platform(),env=v.sha(AUD/'packages.txt'),training_code=v.sha(Path(dt.__file__)),model_code=v.sha(Path(gm.__file__)),start=v.now())
  v.save(pre,args)
  print('training',args['start'],args['simulation'])
  samples=tuple(np.concatenate((x,y)) for x,y in zip(sim,dev))
  torch.manual_seed(12072026)
  model=dt.model_for('C4','cpu')
  gm.fit(model,'C4',samples,4,3e-4,'cpu',batch=32)
  gm.save_weights(model,'C4',paths['C4'])
  print('training seconds',time.monotonic()-t)
 v.save(rec,dict(v.read(pre),weight_sha256=v.sha(paths['C4']),finished=v.now(),pss=v.pss()))
def prepare():
 start=time.monotonic()
 info=inputs()
 train(info)
 for arm in ('C4','C6'):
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
