"""Check the public run02 EDF supplements, without training or any network requests."""
import argparse, csv, hashlib, json, math, subprocess, sys, tempfile, zipfile
from pathlib import Path
from collections import Counter
ROOT = Path(__file__).resolve().parent
def check(ok, label):
    if not ok:
        raise ValueError(str(label))
def sha(b):
    return hashlib.sha256(b).hexdigest()
def digest(obj):
    return sha(json.dumps(obj, sort_keys=True, allow_nan=False, separators=(',', ':')).encode())
def read(p):
    return json.loads(p.read_bytes())
def rows(p):
    with p.open(encoding='utf-8-sig', newline='') as fp:
        return list(csv.DictReader(fp))
def validate_hashes(root, sums):
    for file,h in sums.items():
        f=root/file
        check(f.is_file() and not f.is_symlink() and f.resolve().is_relative_to(root) and sha(f.read_bytes())==h, f)
def gates(base,plan):
    source=base/'results/rounds'
    with tempfile.TemporaryDirectory() as tmp:
        for phase in sorted(source.iterdir()):
            cmd=[sys.executable, '-B', 'tune_gate.py', 'plan', str(phase/'tune_scores.csv'), '--out', tmp]
            subprocess.run(cmd, cwd=plan, check=True, stdout=subprocess.DEVNULL)
            for name in ['selection.json','next_edf.csv','tune_audit.csv']:
                check((Path(tmp)/name).read_bytes()==(phase/name).read_bytes(),phase/name)
def statistics(base):
    import numpy as np
    r=base/'results'
    for row in rows(r/'latency.csv'):
        a=np.concatenate([np.load(r/'benchmark'/f"{i}-{row['arm']}.npy",allow_pickle=False) for i in range(3)])
        check(len(a)==15282 and (a>0).all(),row['arm'])
        np.testing.assert_allclose(np.percentile(a*1.e-6,[50,95,99]),[float(row[k]) for k in ('P50_ms','P95_ms','P99_ms')],atol=1e-9,rtol=1e-10)
    def draws(n):
        return np.random.default_rng(20261213).integers(0,n,(10000,n))
    def near(a,b):
        np.testing.assert_allclose(np.asarray(a,float), np.asarray(b,float),atol=1e-11,rtol=1e-10)
    sel=draws(64)
    checks=rows(r/'check.csv')
    for row in rows(r/'check_groups.csv'):
        t=sorted((x for x in checks if all(x[k]==row[k] for k in ('panel','scale_key','mode'))),key=lambda x:x['seed'])
        check([int(z['seed']) for z in t]==list(range(9623200,9623264)),row)
        y=np.array([int(z['events'])/int(z['issued']) for z in t])
        boot=y[sel].mean(1)
        upper=2*y.mean()-np.percentile(boot,5)
        near([y.mean(),upper],[row['risk'],row['upper95']])
        check(int(row['passed'])==int(np.ptp(boot)>=1.e-14 and upper<=.015),row)
    sel=draws(192)
    tests=rows(r/'test_by_seed.csv')
    data={}
    for row in rows(r/'test_summary.csv'):
        g,m=row['panel'],row['arm']
        t=sorted((x for x in tests if x['panel']==g and x['arm']==m),key=lambda x:x['seed'])
        check([int(z['seed']) for z in t]==list(range(9624000,9624192)),(g,m))
        def col(k):
            return np.array([float(z[k]) for z in t])
        check(all(z['mode']=='EDF' and z['clock']=='NEW_P95' and z['budget']=='849' for z in t),(g,m))
        vals=dict(T_s=col('effective')/col('eligible'),risk_pp=100*col('events')/col('issued'),G_Mbps=col('mbps'),min_user_Mbps=col('min_user'))
        for k,y in vals.items():
            near(y.mean(),row['risk_pct' if k=='risk_pp' else k])
            data[g,m,k]=y
        y=vals['risk_pp']
        near(2*y.mean()-np.percentile(y[sel].mean(1),5),row['upper95_pct'])
    for row in rows(r/'paired_effects.csv'):
        g,k=row['panel'],row['metric']
        x,y=row['comparison'].split(' - ')
        d=data[g,x,k]-data[g,y,k]
        lo,hi=np.percentile(d[sel].mean(1),[2.5,97.5])
        near([d.mean(),2*d.mean()-hi,2*d.mean()-lo],[row['effect'],row['lo95'],row['hi95']])
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--archives',type=Path,help='Directory with the nine per-arm stage ZIPs')
    ap.add_argument('--stats',action='store_true',help='Recompute timing, CHECK, TEST and paired intervals using NumPy')
    args=ap.parse_args()
    validate_hashes(ROOT,{f:h for h,f in (s.split('  ',1) for s in (ROOT/'SHA256SUMS').read_text().splitlines())})
    seen=set()
    for folder,n,arms,plan in [('C6_C4',2048,2,'WCL_C6_C4_EDF_v1'),('C7',896,1,'WCL_C7_EDF_v1')]:
        base=ROOT/folder
        r=base/'results'
        accepted=read(r/'accepted.json')
        validate_hashes(base,accepted['report_hashes'])
        check(read(base/'audit/independent_verification.json')['accepted']==sha((r/'accepted.json').read_bytes()),folder)
        check(accepted['actual']==n==768*arms+128*accepted['k'],folder)
        check(accepted['pruned']+128*accepted['k']==1152*arms,folder)
        rec={x['task_id']:x for x in rows(r/'acceptance.csv')}
        check(len(rec)==n and len(rows(r/'acceptance.csv'))==n,folder)
        check(not seen.intersection(rec),folder)
        seen.update(rec)
        jobs={x['task_id']:x for x in rows(r/'jobs.csv')}
        check(jobs.keys()==rec.keys(),folder)
        check(Counter(x['split']+'_'+x['mode'] for x in rec.values())==accepted['counts'],folder)
        for k,x in rec.items():
            name={'TEST':'test_lock','CHECK':'choice_lock','TUNE':'prelock' if x['mode']=='OPEN' else 'development_lock'}[x['split']]
            check(x['version']==sha((r/(name+'.json')).read_bytes()),k)
        gates(base,base/plan)
        if args.stats:
            statistics(base)
        if args.archives:
            checked=set()
            for info in read(ROOT/'archives.json'):
                if info['experiment']!=folder:continue
                f=args.archives/info['name']
                check(f.stat().st_size==info['bytes'] and sha(f.read_bytes())==info['sha256'],f)
                ids={k for k,v in rec.items() if (v['arm'],v['split'])==(info['arm'],info['stage'])}
                check(len(ids)==info['jobs'] and not ids.intersection(checked),f)
                with zipfile.ZipFile(f) as z:
                    check(len(z.namelist())==2*len(ids),f)
                    for k in ids:
                        expected=rec[k]
                        p='/'.join([folder,'results','tasks',expected['split'],k.split('_')[0],k])
                        raw=z.read(p+'.json')
                        check(sha(raw)==expected['receipt_sha'] and sha(z.read(p+'.zst'))==expected['event_sha'],k)
                        x=json.loads(raw)
                        check(x.pop('checksum')==digest(x) and x['event_sha']==expected['event_sha'],k)
                        j=x['job']
                        check(x['signature']==digest(j) and j['task_id']==k and j['seed']==int(jobs[k]['seed']),k)
                        check(all(j[u]==expected[u] for u in ['version','world','arm','split','mode']),k)
                checked.update(ids)
            check(checked==set(rec),folder)
        print(folder,n,'OK')
    check(len(seen)==2944,'count')
    print('Verified 2944 unique task IDs, original report hashes and all gate rounds.')
    if args.stats:print('Timing and bootstrap reanalysis passed.')
    if args.archives:print('All 2944 receipts and 2944 compressed event streams matched.')
if __name__=='__main__':
    main()
