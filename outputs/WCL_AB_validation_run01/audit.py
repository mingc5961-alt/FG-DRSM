from pathlib import Path
import re,os,hashlib,subprocess,csv,json,gzip,sys,platform,shutil
D=Path(__file__).resolve().parent
R=Path(os.environ.get('FG_ROOT',D.parents[1]/'source'))
def git(*args):return subprocess.check_output(['git',*args],cwd=R).decode().strip()
def digest(f):
    with f.open('rb') as s:return hashlib.file_digest(s,'sha256').hexdigest()
head=git('rev-parse','HEAD')
assert head=='7442228dea195529ba0b2984bee2bf831d4e8eca'
cfg=json.loads((D/'plan/preregister.json').read_bytes())
seeds={i:k for k,v in cfg['开发与盲测']['新种子'].items() if k!='nested_diagnostics' for i in range(v['首'],v['末']+1)}
assert len(seeds)==352
historical=set(range(819970,819979))|set(range(821100,821148))
files=[];hits=[]
pat=re.compile(rb'(?<![\d.])961[34]\d{3}(?!\d)')
def check(path,data):
    for m in pat.finditer(data):
        if int(m[0]) in seeds:hits.append((path,m[0].decode(),repr(data[max(0,m.start()-28):m.end()+25])))
for f in (R/'outputs').rglob('*'):
    if not f.is_file() or not f.name.endswith(('.csv.gz','.csv','.json','.py','.md','.jsonl','.txt','.yaml')):continue
    path=str(f.relative_to(R));check(path,path.encode())
    with (gzip.open if f.suffix=='.gz' else open)(f,'rb') as s:
        data=s.read()
    check(path,data)
    files.append((path,len(data),digest(f)))
    if '.csv' in f.name:
        cols=data.split(b'\n',1)[0].strip().lower().split(b',')
        for col in [b'seed',b'world_seed',b'mother_seed']:
            if col in cols:
                j=cols.index(col)
                for line in data.splitlines()[1:]:
                    fields=line.split(b',',j+1)
                    if len(fields)>j and fields[j].isdigit():historical.add(int(fields[j]))
with (D/'history_scan.csv').open('w') as fp:
    w=csv.writer(fp);w.writerow(['path','uncompressed_bytes','sha256']);w.writerows(sorted(files))
with (D/'possible_collisions.csv').open('w') as fp:csv.writer(fp).writerows(hits)
with (D/'split_manifest.csv').open('w') as fp:
    w=csv.writer(fp);w.writerow(['seed','role','nested','historical_collision'])
    for i,k in seeds.items():w.writerow([i,k,9614000<=i<=9614047,i in historical])
meta=dict(head=head,refs=git('branch','-a'),history=git('log','--all','--oneline')[:5000],
 files=len(files),possible_hits=len(hits),historical_seeds=sorted(historical),overlap=sorted(set(seeds)&historical),
 input_sha256={f.name:digest(f) for f in list((D/'plan').glob('*.*'))+[R/'server-files.json',R/'server-assets.json']},
 affinity=sorted(os.sched_getaffinity(0)),cpu_max=Path('/sys/fs/cgroup/cpu.max').read_text(),free=shutil.disk_usage(D).free,
 platform=platform.platform(),python=sys.version)
(D/'provenance.json').write_text(json.dumps(meta,indent=2))
print(len(files),len(hits),meta['overlap'])
if hits or meta['overlap']:raise SystemExit('Review possible collisions before fit')
