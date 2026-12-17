"""Seal the reduced study. Publish nothing. ZIP entry lists are checked against source SHA-256."""
from study_config import *
import zipfile,re
out=N/'delivery'
def files():
    for p in N.rglob('*'):
        rel=p.relative_to(N)
        if not p.is_file() or p.is_symlink() or p.name.startswith('.') or p.suffix in ('.pyc','.partial','.pid') or '__pycache__' in rel.parts:continue
        if rel.parts[0] in ('delivery','reference_9624000') or rel.name=='SHA256SUMS':continue
        if rel.parts[0]=='cache' and rel.name not in ['manifest.json','D1.json']:continue
        if rel.parts[0]=='staging' and (rel.parts[1].startswith('mock-') or rel.parts[1]=='readback'):continue
        if any(x.startswith('pipeline-') and x.endswith('.log') for x in rel.parts):continue
        yield p
def summ(flist):
    return ''.join(checks[x]+'  '+str(x.relative_to(N))+'\n' for x in flist).encode()
def zipit(name,items,kit=False):
    temp=out/(name+'.partial');dest=out/(name+'.zip')
    hashes={}
    with zipfile.ZipFile(temp,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=5,allowZip64=True) as z:
        if kit:
            for f in sorted(KIT.rglob('*')):
                if not f.is_file() or f.is_symlink() or '__pycache__' in f.parts:continue
                n=str(f.relative_to(KIT.parent))
                z.write(f,n);hashes[n]=sha(f)
        for f in items:
            n=str(Path('study')/f.relative_to(N))
            hashes[n]=checks[f]
            z.write(f,n,compress_type=zipfile.ZIP_STORED if f.suffix in ['.zst','.png','.pdf'] else zipfile.ZIP_DEFLATED)
        data=summ(items)
        n='study/SHA256SUMS' if kit else 'study/RAW_SHA256SUMS'
        z.writestr(n,data);hashes[n]=hashlib.sha256(data).hexdigest()
    with zipfile.ZipFile(temp,'r') as z:
        assert sorted(z.namelist())==sorted(hashes)
        for n,h in hashes.items():
            with z.open(n) as fp:assert hashlib.file_digest(fp,'sha256').hexdigest()==h,n
    if dest.exists() and sha(temp)!=sha(dest):
        backup=out/'previous'/str(time.time_ns());backup.mkdir(parents=True);dest.rename(backup/dest.name)
    temp.replace(dest)
    print(name,len(items),dest.stat().st_size,sha(dest),flush=True)
    return dest
if __name__=='__main__':
    assert read(R/'verified.json')['test_lock']==sha(N/'test_lock.json') and (N/'REPORT.md').stat().st_size>9000
    assert read(L/'test_complete.json')['n']==len(rows(R/'test_index.csv'))
    out.mkdir(exist_ok=True)
    run_logs=sorted((N/'logs').glob('pipeline-*.log'))
    for p in run_logs:shutil.copyfile(p,N/'logs'/('snapshot-'+p.name))
    items=sorted(files())
    raw=[f for f in items if f.relative_to(N).parts[0] in ('receipts','events','trajectories','audit') or
         f.relative_to(N).parts[0]=='staging' and f.relative_to(N).parts[1] in ('TUNE','CHECK')]
    exclude=set(raw);main=[f for f in items if f not in exclude]
    required=sum(p.stat().st_size for p in items)
    if shutil.disk_usage(N).free<required+4*2**30:raise RuntimeError('Insufficient ZIP space, original records remain available')
    checks={p:sha(p) for p in items}
    write(N/'SHA256SUMS',summ(items))
    mainzip=zipit('WCL_run03_primary',main,True)
    rawzip=zipit('WCL_run03_records',raw)
    write(out/'SHA256SUMS',''.join(sha(p)+'  '+p.name+'\n' for p in (mainzip,rawzip)).encode())
    print(v.now(),'Complete, both ZIP archives read back and verified.',flush=True)
