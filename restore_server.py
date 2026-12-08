"""Restore checksummed release data for the locked WCL v6 workspace (Python 3.11+)."""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ORIGIN = 'https://github.com/mingc5961-alt/FG-DRSM/releases/download/'
def digest(path):
    with path.open('rb') as source:
        return hashlib.file_digest(source,'sha256').hexdigest()

def matches(path, info):
    return path.is_file() and path.stat().st_size==info['size'] and digest(path)==info['sha256']

def fetch(cache, tag, part):
    name=part['name']
    dst=cache/name
    if matches(dst,part):return dst
    tmp=dst.with_name(dst.name+'.partial')
    url=ORIGIN+tag+'/'+name
    curl=shutil.which('curl')
    if curl:
        subprocess.run([curl,'--fail','--silent','--show-error','--location','--retry','3',
                        '--connect-timeout','20','--output',str(tmp),url],check=True)
    else:
        req=urllib.request.Request(url,headers={'User-Agent':'FG-DRSM-server-restore'})
        with urllib.request.urlopen(req,timeout=120) as source,tmp.open('wb') as target:
            shutil.copyfileobj(source,target,length=1024*1024)
    if not matches(tmp,part):raise RuntimeError(f'Part checksum mismatch: {name}')
    tmp.replace(dst)
    return dst

def restore(group, info, expected, cache, tag):
    if all(matches(ROOT/name, meta) for name,meta in expected.items()):return
    archive=cache/info['archive']
    with archive.open('wb') as joined:
        for part in info['parts']:
            path=fetch(cache,tag,part)
            with path.open('rb') as src:shutil.copyfileobj(src,joined,1024*1024)
    seen=set()
    with tarfile.open(archive,'r|*') as stream:
        for member in stream:
            name=member.name
            if name not in expected or name in seen or not member.isfile():
                raise ValueError(f'Unexpected archive member: {name}')
            out=(ROOT/name).resolve()
            if not out.is_relative_to(ROOT) or member.size!=expected[name]['size']:
                raise ValueError(name)
            out.parent.mkdir(parents=True,exist_ok=True)
            tmp=out.with_name(out.name+'.restore-partial')
            with stream.extractfile(member) as src,tmp.open('wb') as dst:
                shutil.copyfileobj(src,dst,1024*1024)
            if not matches(tmp,expected[name]):raise ValueError(f'File checksum mismatch: {name}')
            tmp.replace(out);seen.add(name)
    if seen!=set(expected):raise ValueError(f'{group}: incomplete archive')
    archive.unlink()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache-dir',type=Path,default=ROOT/'.server-cache')
    args=parser.parse_args()
    inventory=json.loads((ROOT/'server-files.json').read_bytes())
    release=json.loads((ROOT/'server-assets.json').read_bytes())
    cache=args.cache_dir.resolve()
    cache.mkdir(parents=True,exist_ok=True)
    for name,entry in inventory.items():
        if entry['source']=='git' and not matches(ROOT/name,entry):
            raise RuntimeError(f'Git checkout checksum mismatch: {name}')
    for group,bundle in release['bundles'].items():
        expected={p:m for p,m in inventory.items() if m['source']==group}
        print(f'Restoring {group} ({len(expected)} files)',flush=True)
        restore(group,bundle,expected,cache,release['release'])
    subprocess.run([sys.executable,'-B',str(ROOT/'outputs/WCL_v6_Freeze_20261208/verify_freeze.py')],check=True)
    print(f'Verified {len(inventory)} transfer files.')
if __name__=='__main__':main()

