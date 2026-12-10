"""Provenance-locked simulation and date/aircraft-filtered training for E2."""
import hashlib
import json
import os
from pathlib import Path
import numpy as np
from gpu_models import HERE,CACHE,Light,foundation,fit,encode,save_weights,restore,torch
from fixed_replay import ORIG_WINS,ORIG_LOGS,PROTOCOLS,p,CAL
from cqr_development import calibration_mask

VERSION='v6-sparse-20261209'
MANIFEST=HERE/'model_manifest.json'


def fingerprint(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def training_example(track,rng):
    # All draws come from a single authorized donor. Anchor and target do not
    # cross the end of the trajectory or use padding from another flight.
    end=int(rng.integers(1500,len(track)-501))
    gaps=rng.integers(50,351,size=int(rng.integers(0,16)))
    indices=np.r_[end-np.cumsum(gaps)[::-1],end]
    indices=indices[indices>=0]
    measured=track[indices].astype(float)+rng.normal(0,.7,size=(len(indices),3))
    seq,reg,org=encode(indices*.02,measured)
    return seq,reg,(track[end+25*np.arange(1,21)]-org).astype('f4')


def stack(examples):return tuple(map(np.stack,zip(*examples)))


def simulation_samples():
    bank=np.load(HERE.parents[1]/'work/raw180/public_bank/coordinates.npy',mmap_mode='r')
    assert bank.shape==(16384,9001,3)
    rng=np.random.default_rng(12072026)
    return stack([training_example(track,rng) for track in bank])


def development_samples():
    blocks={};groups={}
    for budget,seeds in p.m.CAL.items():
        for seed in seeds:
            for scene in p.m.SCENES:
                users,obs,ix,truth,*_=p.panel.sim(scene,seed,budget,True)
                with np.load(p.wp.DIR/f'cal-{scene}-{seed}-{budget}.npz') as z:keys=z['key']
                histories={u:([],[]) for u in set(users)}
                selected=dict(zip(ix,range(len(ix))))
                for i,(u,o) in enumerate(zip(users,obs)):
                    ts,x=histories[u];ts.append(o.t);x.append(o.position)
                    if i in selected:
                        j=selected[i];k=keys[j]
                        if k not in blocks:
                            s,r,org=encode(ts,x)
                            blocks[k]=(s,r,(truth[j,25::25]-org).astype('f4'))
                            groups[k]=(seed,u)
    keys=sorted(blocks)
    assert len(keys)==1440 and hashlib.sha256(np.asarray(keys).tobytes()).hexdigest()==p.LOCK['calibration_inputs']['prefix_keys_sha256']
    cal=calibration_mask(np.array([groups[k] for k in keys]))
    return stack([blocks[k] for i,k in enumerate(keys) if not cal[i]])


def real_samples(scene,donors):
    rng=np.random.default_rng(12072026)
    examples=[]
    p.panel.wins=ORIG_WINS;p.panel.logs=ORIG_LOGS
    for unit in sorted(donors):
        dense=p.panel.dense_donor(scene,unit)
        for _ in range(16):examples.append(training_example(dense,rng))
    return stack(examples)


def checkpoint(arm,scene='sim',donors=()):
    domain=scene if donors else 'sim'
    tag=hashlib.sha256(json.dumps([VERSION,arm,domain,sorted(donors)],separators=(',',':')).encode()).hexdigest()
    return CACHE/'FG-DSRM'/arm/tag/'model.safetensors'


def model_for(arm,device):
    return Light(arm).to(device) if arm in ('C4','C5') else foundation(arm,device)


def register(arm,path,donors,epochs,lr,n,base=None):
    models=json.loads(MANIFEST.read_bytes())
    id='FG-DSRM/'+arm
    row=dict(id=id,revision=path.parent.name,weight=path.name,sha256=fingerprint(path),
             training=dict(optimizer='AdamW',epochs=epochs,learning_rate=lr,initial_batch=32,random_seed=12072026,
                           examples=n,donors=sorted(donors),base=base,protocol=VERSION))
    if arm=='C7':row['training'].update(lora_rank=8,lora_alpha=16,targets=['output_patch_embedding.output_layer','output_patch_embedding.residual_layer'])
    models=[m for m in models if (m['id'],m['revision'])!=(id,row['revision'])]
    p.jsonwrite(MANIFEST,models+[row])


def train_or_load(arm,sim_samples,dev_samples,scene='sim',donors=(),device='cuda:0'):
    path=checkpoint(arm,scene,donors)
    torch.manual_seed(12072026)
    model=model_for(arm,device)
    manifests=json.loads(MANIFEST.read_bytes())
    existing=next((m for m in manifests if m['id']=='FG-DSRM/'+arm and m['revision']==path.parent.name),None)
    if existing and path.exists() and fingerprint(path)==existing['sha256']:return restore(model,path)
    if donors:
        base=checkpoint(arm)
        restore(model,base)
        samples=real_samples(scene,donors);epochs=1
    else:
        base=None
        samples=sim_samples if arm=='C7' else tuple(np.concatenate([a,b]) for a,b in zip(sim_samples,dev_samples))
        epochs=1 if arm=='C7' else 4
    lr=(1e-4 if arm=='C7' else 3e-4)*(0.5 if donors else 1.)
    fit(model,arm,samples,epochs,lr,device)
    save_weights(model,arm,path)
    register(arm,path,donors,epochs,lr,len(samples[0]),base.parent.name if base else None)
    return model
