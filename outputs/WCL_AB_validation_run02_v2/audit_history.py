from pathlib import Path
import gzip,csv,json,re,os,subprocess,hashlib
root=Path(os.environ['ROOT'])
d=json.loads((Path(os.environ['PLAN'])/'design.json').read_bytes())
new=set(sum([d['seeds'][k] for k in ['FIT','TUNE','CHECK','TEST']],[]))
assert len(new)==352
rx=re.compile(rb'(?<![\w.])962[34]\d{3}(?!\w)')
seen=set();hits=[];files=[]
def check(name,buf):
 for m in rx.finditer(buf):
  if int(m[0]) in new:hits.append([name,m[0].decode(),repr(buf[max(0,m.start()-60):m.end()+50])])
def scan(name,buf):
 check(name,name.encode())
 if name.endswith('.gz'):buf=gzip.decompress(buf)
 if b'\x00' not in buf[:1024]:check(name,buf)
 files.append((name,len(buf),hashlib.sha256(buf).hexdigest()))
for row in (root/'refs').read_text().splitlines():
 rev,ref=row.split()
 path=root/('prev' if rev==d['archive'] else 'v6')
 def git(*args):return subprocess.check_output(['git','-C',path,*args])
 branch=git('ls-tree','-rz',rev).split(b'\0')
 proc=subprocess.Popen(['git','-C',path,'cat-file','--batch'],stdin=-1,stdout=-1)
 for entry in branch:
  if not entry:continue
  meta,name=entry.split(b'\t',1);oid=meta.split()[-1]
  check(ref,name)
  if oid in seen:continue
  seen.add(oid)
  proc.stdin.write(oid+b'\n');proc.stdin.flush()
  header=proc.stdout.readline().split();buf=proc.stdout.read(int(header[-1]))
  assert proc.stdout.read(1)==b'\n'
  scan(rev[:8]+'/'+name.decode(),buf)
 proc.stdin.close();assert proc.wait()==0
 print(ref,len(seen),len(hits),flush=True)
for sub in ('fit','calcheck','tune'):
 for f in (root/'run01_data'/sub).rglob('*'):
  if f.is_file():scan(str(f.relative_to(root)),f.read_bytes())
for name,ls in [('history_scan',files),('seed_review',hits)]:
 with open(name+'.csv','w') as f:csv.writer(f).writerows(ls)
print(len(files),len(hits))
