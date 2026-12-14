from pathlib import Path
import os,json,sys,zipfile,hashlib
a=Path(os.environ['A']);root=Path(os.environ['ROOT']);out=Path(os.environ['OUT'])
sys.path.insert(0,str(a/'release'))
from restore_release import MANIFEST,valid,digest
d=root/'run01_data';cache=root/'cache/run01'
hashes=json.loads((a/'world_hashes.json').read_bytes());records={}
for e in MANIFEST['assets']:
 if e['role'] not in ['fit','world','development']:continue
 f=cache/e['name']
 if not f.exists():continue
 assert valid(f,e)
 with zipfile.ZipFile(f) as z:
  for name in z.namelist():
   p=d/name
   if name.endswith('/') or not p.exists():continue
   h=digest(p)
   assert h==hashlib.sha256(z.read(name)).hexdigest()==hashes.get(p.name,h)
   records[name]=h;p.chmod(0o444)
assert len([k for k in records if k.startswith('world_cache/')])==422
(out/'release_inputs.json').write_text(json.dumps(records,indent=1,sort_keys=True))
print(len(records),'matches',flush=True)
