"""Manifest + synthetic statistics tests. No real results produced or stored."""
import sys,csv,json,gzip,subprocess,tempfile,random
from fractions import Fraction as Q
from tune_gate import decide,LIMIT,evaluate
from gate_backtest import backtest
from tree_sources import packet_for,correction
from tree_effects import run
import numpy as np
from pathlib import Path
p=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as td:
    t=Path(td)
    def execute(*args,ok=True):
        r=subprocess.run([sys.executable,*map(str,args)],capture_output=True,text=True)
        if ok and r.returncode:raise RuntimeError(r.stderr)
        if not ok and not r.returncode:raise ValueError('Expected to reject malformed input')
    if len(sys.argv)>1:
        pts=json.loads((p/'archive_inputs.json').read_text(encoding='utf-8'))['points']
        historical=backtest(Path(sys.argv[1]))
        assert len(historical)==11 and sum(r[-1] for r in historical)==1536
        for z,expected in [('none',0),('default',7560),('all',10056)]:
            new={k:(.4 if v!=.4 else .55) if z=='all' or (z=='default' and k.endswith('1.5:DEFAULT:DEFAULT')) else v for k,v in pts.items()}
            (t/'points.json').write_text(json.dumps(new))
            execute(p/'plan.py','--out',t/z,'--archive',sys.argv[1],'--corrected',t/'points.json','--expand')
            q=json.loads((t/z/'conditional.json').read_text(encoding='utf-8'))
            assert q['n_extra']==expected
            for name in ['matrix.csv','tree_matrix.csv','development.csv','design.json']:
                assert (p/name).read_text(encoding='utf-8')==(t/z/name).read_text(encoding='utf-8')
            for name in ['jobs.csv.gz','edf_pool.csv.gz']:
                with gzip.open(p/name) as f,gzip.open(t/z/name) as g:assert f.read()==g.read()
            print('Synthetic change case',z,expected,'OK')
    with gzip.open(p/'jobs.csv.gz','rt') as f:
        ids=[r['task_id'] for r in csv.DictReader(f)]
    with gzip.open(p/'edf_pool.csv.gz','rt') as f:
        pool=[r['task_id'] for r in csv.DictReader(f)]
    assert len(ids)==45060 and len(pool)==43776 and len(set(ids+pool))==88836
    d=json.loads((p/'design.json').read_text(encoding='utf-8'))
    with (t/'toycheck.csv').open('w',newline='') as f:
        w=csv.writer(f)
        w.writerow(['version','scale_key','tune_ok','check_ok'])
        for m in d['calibration_points']:w.writerow(['TEST_ONLY',m,1,1])
    with (t/'toy.csv').open('w',newline='') as f,(p/'matrix.csv').open() as source:
        w=csv.writer(f)
        w.writerow(['version','task_id','status','issued','eligible','events','effective','mbps','prefix_hash','centers'])
        for cell in csv.DictReader(source):
            for i,u in enumerate(d['seeds'][cell['split']]):
                b=cell['arm']=='F'
                w.writerow(['TEST_ONLY',cell['cell']+'_'+str(u),'OK',803,803,
                    i%4+1 if b else (0 if cell['arm']=='SL' else i%7+5),1200+i%4 if b else 1020+i%3,
                    600+i%9 if b else 500+i%4,'A','B'])
    cmd=[p/'claims.py',p,t/'toy.csv',t/'toycheck.csv','--out',t]
    execute(*cmd)
    with (t/'joint.csv').open() as f:rows=list(csv.DictReader(f))
    assert len(rows)==12 and all((r['confirmed']=='0')==('SL' in r['test']) for r in rows)
    assert run(p,t/'toy.csv',t/'toycheck.csv',t/'effects.csv')==120
    with (t/'toy.csv').open() as f:lines=f.readlines()
    (t/'toy.csv').write_text(''.join(lines[:-1]))
    execute(*cmd,ok=False)
    execute(p/'plan.py','--out',t/'collision','--offset','-10000',ok=False)
    c=dict(native=np.ones((21,3)),local_weights=np.ones(4),local_paths=np.ones((4,21,3)),local_count=4,
           donor_paths=np.ones((2,21,3))*3,donor_paths_bias=np.ones((2,21,3))*5,external=np.ones((21,3)),
           donor_weights=np.ones(2),donor_costs=np.ones(2),donor_count=2)
    for kind in ['0','L','E','EL']:
        q=packet_for(c,kind)
        assert q['local_count']==4*('L' in kind) and q['donor_count']==2*('E' in kind)
        if kind=='E':assert np.all(q['donor_paths_bias']==3)
    assert np.all(c['donor_paths_bias']==5) and correction(np.arange(12848),np.zeros(12848))==12206
    rng=random.Random(1137)
    for n in (9,16):
        for i in range(1200):
            op={s:(Q(rng.randrange(5)),Q(rng.randrange(25),1000)) for s in range(n)}
            ed={s:Q(rng.randrange(25),1000) for s in range(n)}
            risk={s:max(op[s][1],ed[s]) for s in op}
            ok=[s for s in op if risk[s]<=LIMIT]
            ref=min(ok,key=lambda s:(-op[s][0],risk[s],s)) if ok else min(op,key=lambda s:(risk[s],s))
            used={}
            while True:
                r=decide(op,used)
                if not r['request']:break
                for s in r['request']:used[s]=ed[s]
            assert r['scale']==ref and r['tune_ok']==int(bool(ok)) and (ok or len(used)==n)
    execute(p/'plan.py','--out',t/'fine','--fine16','--expand')
    for folder in (p,t/'fine'):
        a=json.loads((folder/'design.json').read_text(encoding='utf-8'))
        source=t/'synthetic_tune.csv'
        with source.open('w',newline='') as f:
            w=csv.writer(f)
            w.writerow('version,status,scale_key,scale,panel,seed,mode,events,issued,eligible,effective'.split(','))
            for k in a['calibration_points']:
                for scale in a['Q_grid' if k.startswith('Q.') else 'grid']:
                    for g in ('R16','M8'):
                        for i in a['seeds']['TUNE']:
                            den=803 if '.849.' in k else 410
                            w.writerow(['test','OK',k,scale,g,i,'OPEN',1,den,den,scale*200])
        z=evaluate(folder,source,t/'round')
        assert z['requested']==4864 and not z['ready']
        with (t/'round'/'next_edf.csv').open() as f,source.open('a',newline='') as dst:
            w=csv.writer(dst)
            for r in csv.DictReader(f):
                den=803 if '.849.' in r['scale_key'] else 410
                w.writerow(['test','OK',r['scale_key'],r['scale'],r['panel'],r['seed'],'EDF',1,den,den,150])
        z=evaluate(folder,source,t/'round')
        assert z['ready'] and z['executed_edf']==4864 and z['pruned_edf']+4864==a['candidate_keys']
    print('v2 OK: 45060 required, 43776 conditional EDF, 2400 selection checks, 120 exploratory rows, two profiles, masks and Holm.')
