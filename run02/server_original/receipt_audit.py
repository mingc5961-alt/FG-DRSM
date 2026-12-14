import os,sys,csv,json,hashlib
from pathlib import Path
root=Path(os.environ['ROOT']);a=Path(os.environ['A']);out=Path(os.environ['OUT'])
sys.path.insert(0,str(a/'release'))
from restore_release import MANIFEST,valid,digest
cache=root/'cache/run01'
archive=cache/'WCL_receipts.zip'
assert valid(archive,MANIFEST['files'][archive.name])
version=digest(a/'freeze.json');d=root/'run01_data/shards'/version
world=json.loads((a/'world_hashes.json').read_bytes())
tasks=list(csv.DictReader(open(a/'tasks.csv')))
assert len(tasks)==56222
for i,t in enumerate(tasks,1):
 k=t['task_id'];b=d/t['cell_id'];f=b/(k+'.json');e=b/(k+'.json.gz')
 r=json.loads(f.read_bytes())
 token=world.get(f"physical-v1-{t['cluster_key']}-{t['panel']}.npz",version)
 assert r['id']==hashlib.sha256(json.dumps([version,token,t,r['scale']],sort_keys=True).encode()).hexdigest(),k
 assert r['sha']==digest(e) and r['bytes']==e.stat().st_size,k
 if r['sample']:assert r['sample']==digest(b/(k+'.npz'))
 if i%2000==0:print(i,flush=True)
print('OK',len(tasks),flush=True)
(out/'run01_shards.json').write_text(json.dumps(dict(freeze=version,checked=len(tasks),archive=MANIFEST['files'][archive.name])))
