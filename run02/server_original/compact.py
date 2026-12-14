from pathlib import Path
import os,sys,json,hashlib
a=Path(os.environ['A']);sys.path.insert(0,str(a/'release'))
from restore_release import MANIFEST,valid
d=Path(os.environ['ROOT'])/'cache/run01';f=d/'WCL_receipts.zip'
assert json.loads((Path(os.environ['OUT'])/'run01_shards.json').read_bytes())['checked']==56222
assert valid(f,MANIFEST['files'][f.name])
with f.open('rb') as fp:
 for r in MANIFEST['assets']:
  if r.get('file')!=f.name:continue
  path=d/r['name']
  fp.seek(r['offset']);b=fp.read(r['size'])
  assert hashlib.sha256(b).hexdigest()==r['sha256']
  if path.exists() and path.read_bytes()==b:path.unlink()
print('Only duplicate receipt segments reclaimed. Combined archive retained.')
