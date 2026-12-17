"""Compare actual M0 events with archived events. No forecast or control functions."""
import hashlib, json, csv, os, sys, zipfile, subprocess, argparse, gzip, math
from pathlib import Path
import zstandard
h=Path(os.environ['FG_HOME'])
kit=Path(os.environ['KIT'])
e=h/'src-edf/followups/run02_edf_20261215'
sys.path[:0]=[str(kit/'tools'),str(h/'src-run02/run02')]
import check_run02 as ck
import restore
ref,history=ck.ref_files(e)
out=h/'restored/outputs/WCL_AB_validation_run02_v2'
cache=h/'new/study/reference_9624000'
cache.mkdir(exist_ok=True)
def fetch_file(name):
    p=cache/name
    if name.startswith('R00'):
        if name.startswith(('R0065','R0066')):
            return e/'C7/audit/anchor'/name
        m=restore.read(restore.HERE/'assets.json')
        members=restore.HERE/'members.json.gz'
        assert ck.sha(members)==m['members']
        with gzip.open(members) as stream:
            (part,member,sz,sha),=[(key,path,size,digest) for key,ls in json.load(stream).items() for path,size,digest in ls if Path(path).name==name]
        meta=m['assets'][part]
        z=restore.download(cache,restore.REPO+'/releases/download/'+m['tag'],part,meta['sha256'],meta['size'])
    else:
        row,=[r for r in history if r['task_id']+'.zst'==name]
        assert int(row['seed'])==ck.SEED and row['arm'] in ('C4','C7')
        meta,=[x for x in restore.read(e/'archives.json') if x['arm']==row['arm'] and x['stage']=='TEST']
        sha=row['event_sha']
        z=restore.download(cache,restore.REPO+'/releases/download/wcl-run02-chronos-gru-edf-20261215',meta['name'],meta['sha256'],meta['bytes'])
        with zipfile.ZipFile(z) as a:
            member,=[i for i in a.namelist() if Path(i).name==name]
    with zipfile.ZipFile(z) as a:
        raw=a.read(member)
        assert hashlib.sha256(raw).hexdigest()==sha
        if not p.exists():p.write_bytes(raw)
        assert ck.sha(p)==sha
    return p
def load(path):
    with zstandard.ZstdDecompressor().stream_reader(path.open('rb')) as f:
        data=json.load(f)
    assert len(data)==849
    return data
def digest(vals):
    return hashlib.sha256(json.dumps(vals,sort_keys=True,allow_nan=False,separators=(',',':')).encode()).hexdigest()
def view(seq,j):
    a=seq[j]
    return dict(uid=a['uid'],t=a['t'],input_sha=a['input_sha'],center=a['center'],raw=a.get('raw'),d=a['d'],delay=a['delay'],
                ready=a['t']+a['delay'],expiration=a['t']+a['d'],L=a.get('L'),next_uid=seq[j+1]['uid'] if j<848 else None)
def compare(actual,task,arch):
    old=load(fetch_file(task+'.zst')); new=load(actual)
    assert all(digest([x[k] for x in old])==arch[a] for k,a in [('input_sha','prefix_hash'),('center','centers')])
    diff={}
    for key in ['uid','t','input_sha','center','raw','d','delay','L']:
        bad=[i for i,(x,y) in enumerate(zip(old,new,strict=True)) if x.get(key)!=y.get(key)]
        if bad:
            diff[key]=dict(count=len(bad),first_1based=bad[0]+1)
            if key in ('t','raw','d','delay','L') and all(isinstance(s[i].get(key),(int,float)) for i in bad for s in (old,new)):
                diff[key]['max_abs']=max(abs(old[i][key]-new[i][key]) for i in bad)
    j=min((item['first_1based']-1 for item in diff.values()),default=None)
    result=dict(task=task,path=str(actual),n=len(new),different=diff,first=None if j is None else
        dict(index_1based=j+1,archive=view(old,j),fresh=view(new,j)),archive_center_coordinates=False)
    return result
if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('folder',type=Path)
    a.add_argument('dest',type=Path)
    opt=a.parse_args()
    rows=[]
    for item in ck.rows(out/'evaluation.csv'):
        k=item['task_id']
        if k in [f'R{i:04}_9624000' for i in (65,66,81,82)]:
            f=opt.folder/(k+'.zst')
            if f.exists():rows.append(compare(f,k,item))
    for item in history:
        if int(item['seed'])!=ck.SEED or item['arm'] not in ('C4','C7'):continue
        f=opt.folder/(item['arm']+'_'+item['panel']+'.zst')
        if f.exists():
            if ck.sha(f)==item['event_sha']:
                rows.append(dict(task=item['task_id'],path=str(f),n=len(load(f)),different={},first=None,
                                 match_by='compressed_event_sha256',sha256=item['event_sha']))
            else:rows.append(compare(f,item['task_id'],item))
    assert rows
    opt.dest.write_text(json.dumps(rows,indent=2,allow_nan=False)+'\n')
    for r in rows:print(r['task'],r['n'],r['different'])
