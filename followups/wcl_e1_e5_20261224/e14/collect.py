"""Collect aggregate tables only, after the jobs have stopped. No external imports."""
import hashlib,json,csv,sys,zipfile,time
from pathlib import Path
root=Path(sys.argv[1]).resolve()
s=root/'sim'
f=root/'e2'
files=[]
def read(p):return json.loads(p.read_bytes())
def sha(p):
    with p.open('rb') as r:return hashlib.file_digest(r,'sha256').hexdigest()
def require(ok,tag):
    if not ok:raise RuntimeError(str(tag))
def add(p,h=None):
    require(p.is_file() and not p.is_symlink(),p)
    if h:require(sha(p)==h,p)
    files.append(p)
def rows(p):
    with p.open(encoding='utf-8-sig') as fp:return sum(1 for _ in csv.DictReader(fp))
stages=[]
if (s/'design.json').is_file():
    add(s/'design.json')
    n=read(s/'design.json')['n']
    for item in ['smoke.ok','geom.lock.json','trees.lock.json','choices.lock.json']:
        if (s/item).exists():add(s/item)
    if (s/'choices.lock.json').exists():
        c=read(s/'choices.lock.json')
        for k,h in c['parents'].items():require(sha(s/k)==h,k)
        for k in ['grid-audit.csv','tune-path.csv']:add(s/k)
        stages.append('tune')
    for stage in ('fixed','check','test'):
        receipt=s/(stage+'.lock.json')
        if stage=='fixed':
            if not (s/'fixed-summary.csv').exists():continue
            require(rows(s/'fixed.csv')==192*2*5*5+48*2*5*4,'fixed row count')
        else:
            if not receipt.exists():continue
            add(receipt)
            rec=read(receipt)
            require(sha(s/(stage+'.csv'))==rec['data'],stage)
            parent='choices' if stage=='check' else 'check'
            require(sha(s/(parent+'.lock.json'))==rec['chosen' if stage=='check' else 'checked'],parent)
            require(rows(s/(stage+'.csv'))==4*(64 if stage=='check' else n)*sum(map(len,c['selected'].values())),stage)
        add(s/(stage+'-summary.csv'))
        pair=s/(stage+'-pairs.csv')
        if pair.exists():add(pair)
        if stage=='test':
            add(s/'test-joint.csv')
            require(rows(s/'test-joint.csv')==4,'joint')
        stages.append(stage)
if (f/'verified.json').exists():
    add(f/'verified.json')
    rec=read(f/'verified.json')
    for k in ['per_flight.csv','per_day.csv','summary.csv','paired_F_minus_other.csv']:
        require(sha(f/k)==rec['files'][k],k)
    require(rows(f/'per_day.csv')==175 and rows(f/'per_flight.csv')==1393,'E2 row count')
    for k in ['summary.csv','paired_F_minus_other.csv']:add(f/k)
    stages.append('E2')
require(stages,'No completed tables')
out=root/('tables-'+time.strftime('%Y%m%d-%H%M%S',time.gmtime())+'.zip')
content={str(k.relative_to(root)):sha(k) for k in files}
with zipfile.ZipFile(out,'x',compression=zipfile.ZIP_DEFLATED) as z:
    for k in files:z.write(k,str(k.relative_to(root)))
    z.writestr('included.json',json.dumps(dict(completed_tables=stages,sha256=content),indent=2))
print('Included',stages,'in',out,'sha256',sha(out))
print('Read included.json. Collection is not a statistical acceptance decision.')

