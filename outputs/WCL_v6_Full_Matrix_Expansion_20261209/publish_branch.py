"""Stage only the expansion deliverables and verify the remote branch by commit ID."""
import json
import os
import subprocess
from pathlib import Path
from stage_e1 import update
from fixed_replay import HERE,p
from stage_wireless import verify

ROOT=HERE.parents[1]
SCOPE=str(HERE.relative_to(ROOT))
TARGET='results/wcl-v6-full-matrix-20261209'
BASE='origin/results/wcl-v6-formal-confirm-20261208'

def git(*args,binary=False):
    run=subprocess.run(['git','-C',str(ROOT),*map(str,args)],stdout=subprocess.PIPE,check=True)
    return run.stdout if binary else run.stdout.decode().strip()

def main():
    ledger=json.loads((HERE/'state/progress.json').read_bytes())
    if 'E6' not in ledger['completed_stages']:raise RuntimeError('最终验收尚未完成')
    if git('branch','--show-current')!=TARGET:raise RuntimeError('工作分支不符')
    git('merge-base','--is-ancestor',BASE,'HEAD')
    head=git('rev-parse','HEAD')
    receipt=HERE/'state/published.json'
    if receipt.exists() and json.loads(receipt.read_bytes())['commit']==head and git('ls-remote','origin','refs/heads/'+TARGET).split()[0]==head:return
    verify('hash_after_E6.txt')
    if not (HERE/'REPORT.md').exists():raise RuntimeError('缺少报告')
    if git('ls-files','--','.model-cache'):raise RuntimeError('发现已跟踪的大权重')
    git('check-ignore','.model-cache/test.safetensors')
    table=HERE/'tables_csv'
    for path in table.glob('*.csv'):
        if path.stat().st_size>=45_000_000:
            import gzip,shutil
            dst=path.with_suffix('.csv.gz');tmp=dst.with_suffix('.tmp')
            with path.open('rb') as src,tmp.open('wb') as raw,gzip.GzipFile(filename='',fileobj=raw,mode='wb',mtime=0) as out:shutil.copyfileobj(src,out)
            os.replace(tmp,dst)
            if dst.stat().st_size>=45_000_000:raise RuntimeError(f'压缩后仍需拆分 {dst.name}')
            report=HERE/'REPORT.md'
            r=report.read_text().replace('tables_csv/'+path.name+')','tables_csv/'+dst.name+')')
            temp=report.with_suffix('.tmp');temp.write_text(r);os.replace(temp,report)
            # Keep the original table locally alongside the portable compressed archive.
            ignore=HERE/'.gitignore';entry='/tables_csv/'+path.name
            if entry not in ignore.read_text().splitlines():
                with ignore.open('a') as f:f.write(entry+'\n')
    git('add','--',SCOPE)
    tree=git('ls-files','--stage','-z',binary=True).split(b'\0')
    for r in filter(None,tree):
        hdr,name=r.split(b'\t',1);f=os.fsdecode(name)
        if f.startswith('.model-cache/') or (f.startswith(SCOPE+'/') and f.endswith(('.safetensors','.ckpt','.bin','.pt','.pth'))):raise RuntimeError(f)
    entries=git('ls-files','--stage','-z',binary=True).split(b'\0')
    shas={r.split(b' ')[1] for r in entries if r}
    result=subprocess.run(['git','-C',str(ROOT),'cat-file','--batch-check=%(objectname) %(objectsize)'],input=b'\n'.join(shas)+b'\n',stdout=subprocess.PIPE,check=True)
    if any(int(line.split()[1])>=45_000_000 for line in result.stdout.splitlines()):raise RuntimeError('存在达到 45 MB 的跟踪对象')
    changed=git('diff','--cached','--name-only','--',SCOPE)
    if changed:git('commit','--only','-m','Report the audited WCL v6 full matrix expansion','--',SCOPE)
    commit=git('rev-parse','HEAD')
    git('push','origin',f'HEAD:refs/heads/{TARGET}')
    remote=git('ls-remote','--heads','origin',TARGET).split()
    if not remote or remote[0]!=commit:raise RuntimeError('远端回读不符')
    p.jsonwrite(receipt,dict(branch=TARGET,commit=commit,remote_commit=remote[0]))
    print(f'远端提交已核验 {commit}',flush=True)

if __name__=='__main__':main()
