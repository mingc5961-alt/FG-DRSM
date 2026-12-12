import zipfile,os,json,hashlib,csv
from pathlib import Path
D=Path(__file__).resolve().parents[1];os.chdir(D)
m=json.load(open('run_manifest.json'))
assert m['completed']==56222 and m['failed']==0
root=Path('shards')/m['version']
target=Path('/mnt/data/WCL_receipts.zip')
entries=0
with zipfile.ZipFile(target,'w',allowZip64=True) as z:
    for f in sorted(root.glob('*/*')):
        if f.name.endswith('.tmp'):continue
        if f.name.endswith('.json'):entries+=1
        z.write(f,compress_type=zipfile.ZIP_DEFLATED if f.suffix=='.json' else zipfile.ZIP_STORED,compresslevel=1)
    for f in ['tasks.csv','freeze.json','world_hashes.json','protocol.md','run_manifest.json']:z.write(f,compress_type=zipfile.ZIP_DEFLATED)
assert entries==56222
with zipfile.ZipFile(target) as z:assert z.testzip() is None
with open(target,'rb') as f:print(hashlib.file_digest(f,'sha256').hexdigest(),target.name,target.stat().st_size)
