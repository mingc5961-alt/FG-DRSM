"""Restore selected public GitHub Release bundles with SHA-256 verification."""
import argparse,hashlib,json,shutil,subprocess,tempfile,zipfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
D=Path(__file__).resolve().parents[1]
MANIFEST=json.loads((D/'release-assets.json').read_bytes())
BASE='https://github.com/mingc5961-alt/FG-DRSM/releases/download/'+MANIFEST['tag']+'/'
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def valid(path,entry):
    return path.is_file() and path.stat().st_size==entry['size'] and digest(path)==entry['sha256']
def fetch(entry,cache):
    f=cache/entry['name']
    if valid(f,entry):return f
    tmp=f.with_name(f.name+'.partial')
    for i in range(3):
        subprocess.run(['curl','-fsSL','--connect-timeout','30','--max-time','900','-o',str(tmp),BASE+f.name],check=False)
        if valid(tmp,entry):
            tmp.replace(f)
            print('verified',f.name,flush=True)
            return f
    raise ValueError(f'Failed SHA-256 or download: {f.name}')
def extract(path,dest):
    with zipfile.ZipFile(path) as z:
        for name in z.namelist():
            out=(dest/name).resolve()
            if not out.is_relative_to(dest):raise ValueError(name)
            if name.endswith('/'):continue
            out.parent.mkdir(exist_ok=True,parents=True)
            with z.open(name) as src,tempfile.NamedTemporaryFile(dir=out.parent,delete=False) as dst:
                shutil.copyfileobj(src,dst,1024*1024)
            tmp=Path(dst.name)
            if out.exists():
                same=digest(tmp)==digest(out);tmp.unlink()
                if not same:raise FileExistsError(f'Different existing file: {out}')
            else:tmp.replace(out)
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bundles',nargs='+',choices=['receipts','run','fit','development','world','all'])
    parser.add_argument('--dest',type=Path,default=D)
    parser.add_argument('--cache',type=Path,default=D/'.release-cache')
    parser.add_argument('--jobs',type=int,default=4)
    parser.add_argument('--verify-only',action='store_true')
    args=parser.parse_args()
    dest=args.dest.resolve();cache=args.cache.resolve();cache.mkdir(parents=True,exist_ok=True)
    if not args.verify_only and (dest/'dashboard/observed.py').is_file():
        for folder in ['active','errors']:
            (dest/'dashboard'/folder).mkdir(exist_ok=True)
    for name in dict.fromkeys(args.bundles if 'all' not in args.bundles else ['receipts','fit','development','world','run']):
        archive={'receipts':'WCL_receipts.zip','run':'WCL_run01.zip'}.get(name)
        entries=[e for e in MANIFEST['assets'] if e['role']==name or (archive and e.get('file')==archive)]
        if not entries:raise ValueError(name)
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            paths=list(pool.map(lambda e:fetch(e,cache),entries))
        if archive:
            f=cache/archive;meta=MANIFEST['files'][archive]
            if not valid(f,meta):
                tmp=f.with_name(f.name+'.partial')
                with tmp.open('wb') as dst:
                    for part in paths:
                        with part.open('rb') as src:shutil.copyfileobj(src,dst,1024*1024)
                if not valid(tmp,meta):raise ValueError(archive)
                tmp.replace(f)
            paths=[f]
        if not args.verify_only:
            for path in paths:extract(path,cache/'original_delivery' if name=='run' else dest)
        print(name,'OK')
if __name__=='__main__':main()
