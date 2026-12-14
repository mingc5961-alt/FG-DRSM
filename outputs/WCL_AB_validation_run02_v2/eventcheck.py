import hashlib,gzip,struct,zlib,json,os,io
from pathlib import Path
root=Path(os.environ['ROOT']); d=Path(__file__).resolve().parent/'historic'
spec=json.loads((d/'spec.json').read_bytes())
tasks={r['task_id'] for r in spec['tasks']}
assert len(tasks)==64
assets=json.loads((Path(os.environ['A'])/'release-assets.json').read_bytes())['assets']
parts=sorted((r for r in assets if r.get('file')=='WCL_receipts.zip'),key=lambda r:r['offset'])
def digest(x):return hashlib.sha256(x).hexdigest()
def chunks():
 for r in parts:
  part=root/'cache/run01'/r['name']
  if part.exists():b=part.read_bytes()
  else:
   with (part.parent/'WCL_receipts.zip').open('rb') as src:src.seek(r['offset']);b=src.read(r['size'])
  assert len(b)==r['size'] and digest(b)==r['sha256']
  yield b
it=chunks();buf=b'';i=0
def take(n):
 global i,buf
 while i+n>len(buf):
  buf=buf[i:]+next(it);i=0
 i+=n
 return buf[i-n:i]
meta={};checks={}
while len(checks)<64:
 h=take(30);assert h[:4]==b'PK\x03\x04'
 s,raw,n,l=struct.unpack('<IIHH',h[18:30])
 name=Path(take(n).decode()).name;k=name.split('.')[0]
 take(l);b=take(s)
 if k not in tasks or name.endswith('.npz'):continue
 if h[8]==8:b=zlib.decompress(b,-15)
 assert len(b)==raw and zlib.crc32(b)==int.from_bytes(h[14:18],'little')
 if name.endswith('.json'):meta[k]=json.loads(b);continue
 assert digest(b)==meta[k]['sha']
 expected=list(map(json.loads,gzip.decompress(b).splitlines()))
 actual=list(map(json.loads,gzip.open(d/spec['version']/(k+'.gz'))))
 assert len(actual)==len(expected)==849
 errors={}
 for a,c in zip(actual,expected):
  for key in set(a)|set(c):
   if key not in a or key not in c or a[key]!=c[key]:errors[key]=errors.get(key,0)+1
 checks[k]=errors
print(len(checks),sum(map(bool,checks.values())),'different')
(d/'eventcheck.json').write_text(json.dumps(checks,indent=1))
assert not any(checks.values())
