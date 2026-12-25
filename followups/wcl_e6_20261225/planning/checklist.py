"""Write and verify proposed FIT tasks. Does not execute any of these tasks."""
import csv, io, json, os, fcntl, hashlib
from pathlib import Path
from collections import Counter
base=Path('/data/E6_reuse_cpu')
assert base.resolve()==base==Path.cwd() and __debug__
lock=(base/'run.lock').open('a')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
p=base/'planning';o=Path(os.environ['OUT'])
assign=json.loads((o/'locked_plan/design.json').read_bytes())['seeds']
fit=assign['FIT'];assert fit==list(range(9623000,9623032))
assert not set(fit).intersection(set(assign['TUNE']+assign['CHECK']+assign['TEST']+assign['OLD']))
tasks=[];physical=set();manifest=[]
for s in fit:
    for panel in ['R16','M8']:
        f=o/'code/world_cache'/f'physical-v1-{s}-{panel}.npz'
        record=json.loads(f.with_suffix('.json').read_bytes())
        with f.open('rb') as h:assert record['sha']==hashlib.file_digest(h,'sha256').hexdigest()
        assert record['name']==f.name and record['world'] not in physical
        physical.add(record['world'])
        role='donor' if s in fit[8:] else 'validation'
        manifest.append(dict(seed=s,panel=panel,role=role,path=str(f),sha=record['sha'],physical_receipt=record['world']))
        def add(stage,mode,rule,alpha):
            tasks.append(dict(stage=stage,split='FIT',panel=panel,seed=s,budget=849,mode=mode,rule=rule,alpha=alpha,
                              eligible_windows=803,role=role,status='planned_only'))
        if role=='donor':
            add('1_pool','OPEN','F_prefix_only','NA')
        else:
            add('2_shared','OPEN','shared_all_rules_5_SHUF_streams','diagnostic')
            for arm in ['F','SEL','NOE','SHUF','MIN','WQ','DISP']:
                for alpha in (['0.70','0.80','0.90'] if s in fit[:2] else ['0.80']):
                    add('3_closed','EDF',arm,alpha)
assert Counter(x['stage'] for x in tasks)=={'1_pool':48,'2_shared':16,'3_closed':168}
assert len(set(tuple(r.values()) for r in tasks))==len(tasks)==232
assert len(physical)==64
for name,rs in [('fit_manifest',manifest),('validation_tasks',sorted(tasks,key=lambda r:r['stage']))]:
    q=io.StringIO();w=csv.DictWriter(q,fieldnames=list(rs[0]));w.writeheader();w.writerows(rs)
    t=p/(name+'.part');t.write_text(q.getvalue());t.replace(p/(name+'.csv'))
print('Checked all 64 FIT snapshots. Proposed tasks:',Counter(x['stage'] for x in tasks))
