"""Trace only R16 F under the frozen engine to measure dispatch-related numerical differences."""
from pathlib import Path
import os, sys, json, hashlib
sys.path.insert(0,str(Path(os.environ['KIT'])/'tools'))
sys.path.insert(0,str(Path(os.environ['OUT'])/'code'))
import v2_common as v
import simulation
from replay_anchor import bind
import zstandard
import numpy as np
source,dest=map(Path,sys.argv[1:])
dest.mkdir(exist_ok=True,parents=True)
seed=9624000
g='R16'
f=v.worldfile(g,seed)
assert f.is_file() and v.sha(f)==v.read(f.with_suffix('.json'))['sha']
m=v.read(Path(os.environ['E'])/'C7/metadata/worlds.json')[f.name]
assert v.sha(f)==m['sha']
w=v.world_for(g,seed)
assert v.stress.physical_hash(w)==m['world'] and list(w.groups)==m['groups']
v.p.warm()
for c in v.rows(v.OUT/'locked_plan/matrix.csv'):
    if c['cell'] not in ('R0065','R0066'):continue
    k=c['cell']+'_9624000'
    c=dict(c,budget='849')
    ev=json.loads(zstandard.ZstdDecompressor().decompress((source/(k+'.zst')).read_bytes()))
    r=v.config(c,{x['path']:float(x['P95'])/1000 for x in v.rows(v.OUT/'latency.csv')})
    r['world']=w
    vdata=[]; coords=[]
    class Capture(simulation.Head):
        def buy(self,u,o):
            q=super().buy(u,o)
            vdata.append(np.array([u,o.t,*o.position,*o.covariance.ravel()],dtype='<f8'))
            coords.append(q.center.copy())
            return q
    sim=bind(v.simulate,run=bind(simulation.run,Head=Capture))
    a,actual,_=sim(c,str(seed),r,float(v.read(v.OUT/'choices.json')[c['scale_key']]['scale']))
    assert len(actual)==len(coords)==len(ev)==849
    assert all(x['center']==y['center']==v.p.closed.signature(z) and x['input_sha']==y['input_sha']==hashlib.sha256(t.tobytes()).hexdigest() for x,y,z,t in zip(actual,ev,coords,vdata))
    np.savez_compressed(dest/(k+'.npz'),input=vdata,center=coords)
    print(k,a['centers'],a['prefix_hash'],flush=True)
