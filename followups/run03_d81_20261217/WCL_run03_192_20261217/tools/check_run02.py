"""Validate run02 reference metadata, optional physical caches, or a fresh one-seed replay.
No simulation or model loading is performed here. CPython 3.12, standard library.
"""
import argparse, csv, hashlib, json, math, sys
from collections import Counter
from pathlib import Path

SEED = 9624000
PANELS = ('R16','M8')
ARMS = ('F','C4','C7')
REFERENCE = '48d7d5f5f58f397266d577f42c159556a62bf0d3fe29829e1d177883c33a89d5'
WORLDS = '9a9929ea84a3071adfbadeb27841bd732fe11daf3918e0cd173501bb6a807afe'
BANK = '36998ba652a1a5eb38dd9d8ee68b6bf2b3a77001449c61004485f38d33ae4eba'
SPLITS = dict(FIT=(9623000,32), TUNE=(9623100,64), CHECK=(9623200,64), TEST=(SEED,192))

def require(ok, message):
    if not ok: raise ValueError(message)

def sha(p):
    with Path(p).open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

def rows(p):
    with Path(p).open(encoding='utf-8-sig',newline='') as f: return list(csv.DictReader(f))

def ref_files(edf):
    ref=edf/'C7/results/test_by_seed.csv'
    meta=edf/'C7/metadata/worlds.json'
    require(sha(ref)==REFERENCE and sha(meta)==WORLDS,'Wrong archive commit or changed reference bytes')
    records=rows(ref)
    meta=json.loads(meta.read_bytes())
    expect={f'physical-v1-{s}-{g}.npz':k for k,(start,n) in SPLITS.items() for s in range(start,start+n) for g in PANELS}
    require({k:v['split'] for k,v in meta.items() if v['split']!='timing'}==expect, '704-world index mismatch')
    require(len({meta[k]['sha'] for k in expect})==704,'Nonunique file hashes')
    keys={(r['arm'],r['panel'],int(r['seed'])) for r in records}
    require(len(records)==len(keys)==3072 and keys=={(a,g,s) for a in ('F','K','NM','C4','C6','C7','DQ','CQR')
         for g in PANELS for s in range(SEED,SEED+192)},'Historical row keys')
    for r in records:
        name="physical-v1-{}-{}.npz".format(r['seed'],r['panel'])
        require(r['world']==meta[name]['sha'] and r['budget']=='849' and r['mode']=='EDF'
                and r['issued']==r['eligible']=='803' and r['clock']=='NEW_P95',r['task_id'])
    return meta,records

def test_values(got,ref,keys):
    exact=('arm','panel','seed','mode','budget','events','eligible','issued','centers','prefix_hash','world')
    errs=[]
    for k in exact:
        if str(got.get(k))!=str(ref[k]): errs.append(k)
    for k,tol in [('effective',1e-6),('mbps',1e-6),('scale',1e-14),('delay_s',1e-12),('min_user',1e-6)]:
        if k not in keys: continue
        if not math.isclose(float(got[k]),float(ref[k]),rel_tol=0,abs_tol=tol): errs.append(k)
    return errs

def compare(actual, expected):
    keyed=lambda r:(r['arm'],r['panel'])
    exp={keyed(r):r for r in expected if r['arm'] in ARMS and int(r['seed'])==SEED}
    new={keyed(r):r for r in actual}
    require(len(exp)==len(new)==len(actual)==6 and new.keys()==exp.keys(),'Need exactly 6 unique EDF measurements')
    return {a+'_'+p:bad for (a,p),r in new.items() if (bad:=test_values(r,exp[a,p],exp[a,p].keys()))}

def regress(path,meta,records):
    aliases={'F':'F','K':'K','NM':'NM','C4-A':'C4','C7-A':'C7'}
    expected={(r['arm'],r['panel'],r['seed']):r for r in records if r['arm'] in aliases.values()}
    seen=set(); bad=[]
    for r in rows(path):
        name="physical-v1-{}-{}.npz".format(r['seed'],r['panel'])
        require(r['world']==meta[name]['sha'] and meta[name]['split']=='TEST','Wrong TEST world '+name)
        if r['clock']!='HIST' or r['arm'] not in aliases:continue
        k=(aliases[r['arm']],r['panel'],r['seed'])
        require(k not in seen,'Duplicate HIST row '+str(k))
        seen.add(k)
        row=dict(r,arm=k[0],budget=849,delay_s=float(r['delay_ms'])/1000)
        errors=test_values(row,expected[k],expected[k].keys())
        if errors:bad.append((k,errors))
    require(seen==expected.keys() and len(seen)==1920,'Need 1920 HIST controls')
    return bad

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('edf',type=Path,help='.../followups/run02_edf_20261215')
    ap.add_argument('--cache',type=Path,help='Restored $OUT/code/world_cache, 704 NPZ files')
    ap.add_argument('--bank',type=Path)
    ap.add_argument('--actual',type=Path,help='Six fresh EDF rows produced by replay_anchor.py')
    ap.add_argument('--full-index',type=Path,help='Use with matrix.py --verify to check HIST controls')
    args=ap.parse_args()
    meta,records=ref_files(args.edf)
    report=dict(index=Counter(m['split'] for m in meta.values()),historical_rows=len(records),files_checked=0,
                bank_checked=False,fresh_EDF='NOT_RUN')
    if args.cache:
        for name,x in meta.items():
            if x['split']=='timing':continue
            require(sha(args.cache/name)==x['sha'],'Invalid NPZ '+name)
            report['files_checked']+=1
    if args.bank:
        require(sha(args.bank)==BANK,'Wrong external bank')
        report['bank_checked']=True
    if args.actual:
        bad=compare(rows(args.actual),records)
        require(not bad,'Replay differs from run02 '+str(bad))
        report['fresh_EDF']='6/6 matched'
    if args.full_index:
        bad=regress(args.full_index,meta,records)
        report['HIST_1920_mismatch']=bad
        if bad:
            print(json.dumps(report,indent=2))
            raise SystemExit('HIST controls differ, see mismatch list')
    print(json.dumps(report,indent=2))

if __name__=='__main__':main()
