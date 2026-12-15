from pathlib import Path
import csv,json,tempfile,sys,hashlib
HERE=Path(__file__).resolve().parent
P=HERE/'plan'
def rows(n):
    with (P/n).open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))
def check():
    for line in (HERE/'SHA256SUMS').read_text(encoding='utf8').splitlines():
        h,p=line.split('  ',1)
        assert h==hashlib.sha256((HERE/p).read_bytes()).hexdigest(),p
    import tune_gate as gate
    d=json.loads((P/'design.json').read_text(encoding='utf8'))
    assert len(d['grid'])==9 and d['grid']==d['coarse_grid']
    assert d['seeds']['NEST']==d['seeds']['TEST'][:48]
    seeds=[x for k in ['FIT','TUNE','CHECK','TEST'] for x in d['seeds'][k]]
    assert len(set(seeds))==len(seeds)==352
    dev=rows('dev_fixed.csv')
    pool=rows('edf_pool.csv')
    test=rows('test_jobs.csv')
    assert len(dev)==768 and len(pool)==2304 and len(test)==768
    assert sum(r['split']=='TUNE' for r in dev)==256
    assert sum(r['batch']=='first48' for r in test)==192
    assert len({r['task_id'] for r in dev+pool+test})==3840
    assert {r['arm'] for r in rows('references.csv')}=={'F','K','DQ','CQR','NM'}
    for n in (48,192):
        assert {r['cell'] for r in rows('test_'+str(n)+'.csv')}=={r['cell'] for r in test}
        for a in ['C4','C6']:
            for panel in ['R16','M8']:
                assert sorted(int(r['seed']) for r in test if r['arm']==a and r['panel']==panel and (n==192 or r['batch']=='first48'))==d['seeds']['TEST'][:n]
    # Only fabricated scores in a temporary directory. No project data or simulator needed.
    keys={r['task_id'] for r in pool}
    with tempfile.TemporaryDirectory() as t:
        root=Path(t)
        for scenario,expected in [('one',256),('two',512),('tie',512),('failure',2304)]:
            scores=[]
            def score(r,f,events):
                scale=float(f)
                effective=800*(1.15 if scenario=='tie' and scale>=1.15 else scale)
                scores.append([r['arm']+'.849.32x32',f,r['panel'],r['seed'],r['mode'],events,803,803,effective,'SYNTHETIC','OK'])
            for r in dev:
                if r['split']=='TUNE':
                    for s in d['grid']:
                        score(r,s,15 if scenario=='failure' else 1)
            assert len(scores)==2304
            done=set()
            for i in range(10):
                with (root/'dummy.csv').open('w',encoding='utf-8',newline='') as f:
                    w=csv.writer(f)
                    w.writerow('scale_key scale panel seed mode events issued eligible effective version status'.split())
                    w.writerows(scores)
                result=gate.evaluate(P,root/'dummy.csv',root)
                if result['ready']:break
                with (root/'next_edf.csv').open(encoding='utf-8') as f:
                    req=[r['task_id'] for r in csv.DictReader(f)]
                assert req and len(set(req))==len(req) and set(req)<=keys-done
                todo=set(req)
                for r in pool:
                    if r['task_id'] in todo:
                        score(r,r['factor'],15 if scenario=='failure' or (scenario=='two' and float(r['factor'])==1.4) else 1)
                done.update(todo)
            assert result['ready'] and result['executed_edf']==len(done)==expected
            assert result['executed_edf']+result['pruned_edf']==2304
            for x in result['choices'].values():
                assert x['selected']['tune_ok']==int(scenario!='failure')
                assert x['selected']['scale']==dict(one=1.4,two=1.15,tie=1.15,failure=.25)[scenario]
            print('Synthetic gate',scenario,'passed, dispatched',expected)
    print('Manifest and gate tests passed. No experiment was run.')
if __name__=='__main__':
    if not __debug__:sys.exit('Do not run selfcheck with -O')
    check()

