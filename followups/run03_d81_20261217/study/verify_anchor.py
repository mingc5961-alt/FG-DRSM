"""Require a complete, fresh official gate and independently verify the eight event streams."""
import sys,os,hashlib,json,csv,math,shutil
from pathlib import Path
from collections import deque
import zstandard
h=Path(os.environ['FG_HOME'])
kit=Path(os.environ['KIT'])
e=Path(os.environ['E'])
sys.path[:0]=[str(kit/'tools'),str(Path(os.environ['OUT'])/'code')]
import check_run02 as ck
import v2_common as v
import heads
import numpy as np
assert sys.flags.optimize==0
attempt=Path(sys.argv[1]).resolve()
assert attempt.parent==h/'new' and attempt.name.startswith('attempt.')
gate=attempt/'anchor'
d=h/'new/study'
verdict=v.read(gate/'verdict.json')
assert verdict['pass_gate'] and verdict['seed']==9624000 and verdict['F_open']==2 and verdict['edf']==6
assert verdict['adapter_sha']==ck.sha(kit/'tools/replay_anchor.py')
assert v.read(attempt/'check.json')['fresh_EDF']=='6/6 matched'
for path in [h/'log/freeze_before.txt',attempt/'freeze_after.txt']:
    log=path.read_text()
    assert all(('ok=%d, bad=0, missing=0'%n) in log for n in (49,128))
inputs=v.read(h/'log/inputs.json')
assert inputs['files_checked']==704 and inputs['historical_rows']==3072 and inputs['bank_checked']
meta,hist=ck.ref_files(e)
actual=ck.rows(gate/'anchor_actual.csv')
assert ck.compare(actual,hist)=={}
edf={(r['arm'],r['panel']):r for r in actual}
base=v.R/'followups/run03_F9624000'
rows=[]
for panel,cells in [('R16',(65,66)),('M8',(81,82))]:
    f=v.worldfile(panel,9624000)
    m=meta[f.name]
    assert v.sha(f)==m['sha']
    w=v.world_for(panel,9624000)
    assert v.stress.physical_hash(w)==m['world'] and list(w.groups)==m['groups']
    for arm,mode in [('F','OPEN'),('F','EDF'),('C4','EDF'),('C7','EDF')]:
        if arm=='F':
            k='R%04d_9624000'%cells[int(mode=='EDF')]
            p=base/k
            receipt=v.read(p.with_suffix('.json'))
            assert v.digest({a:b for a,b in receipt.items() if a!='checksum'})==receipt['checksum']
            assert v.sha(p.with_suffix('.zst'))==receipt['event_sha']
            a=receipt['summary']
            r=next(x for x in v.rows(v.OUT/'evaluation.csv') if x['task_id']==k)
            assert (r['mode'],r['panel'],r['arm'])==(mode,panel,arm)
        else:
            p=gate/(arm+'_'+panel)
            a=v.read(p.with_suffix('.json'))
            r=edf[arm,panel]
            refrow=next(z for z in hist if z['arm']==arm and z['panel']==panel and z['seed']=='9624000')
            assert v.sha(p.with_suffix('.zst'))==refrow['event_sha']
        ev=json.loads(zstandard.ZstdDecompressor().decompress(p.with_suffix('.zst').read_bytes()))
        assert len(ev)==a['returned']==a['opportunities']==849
        assert a['censored']==46
        assert v.digest([x['input_sha'] for x in ev])==a['prefix_hash']==r['prefix_hash']
        assert v.digest([x['center'] for x in ev])==a['centers']==r['centers']
        ends=[0.]*16;origins=[0.]*16;pending=deque()
        for j,(event,start) in enumerate(zip(ev,v.sensing_starts(849),strict=True)):
            while pending and pending[0][0]<=start+1e-12:
                _,u,end,t=pending.popleft();ends[u]=end;origins[u]=t
            uid=j%16 if mode=='OPEN' or j<16 else min(range(16),key=lambda i:(ends[i],origins[i],i))
            t=start+.0031
            assert uid==event['uid'] and t==event['t']
            o=w.observe(uid,t)
            assert hashlib.sha256(np.asarray([uid,t,*o.position,*o.covariance.ravel()],dtype='<f8').tobytes()).hexdigest()==event['input_sha']
            assert event['d']==heads.duration(event['raw'],float(r['scale']))
            assert abs(event['delay']-float(r['delay_s']))<=1e-12
            assert ('L' in event)==(t<=170)
            pending.append((t+event['delay'],uid,t+event['d'],t))
        scored=[x for x in ev if 'L' in x]
        assert len(scored)==a['issued']==a['eligible']==803
        hit=sum(x['d']>x['L']+1e-8 for x in scored)
        total=math.fsum(min(x['d'],x['L']) for x in scored)
        assert hit==a['events']==int(r['events']) and abs(total-float(r['effective']))<=1e-6
        net=low=''
        if mode=='EDF':
            net=sum(u['bits'] for u in a['users'])/180e6
            low=min(u['bits'] for u in a['users'])/180e6
            assert abs(net-a['mbps'])<=1e-6 and abs(net-float(edf[arm,panel]['mbps']))<=1e-6
            assert abs(low-float(edf[arm,panel]['min_user']))<=1e-6
            assert abs(sum(a[x] for x in 'sensing_s switch_s recovery_data_s no_plan_s empty_s active_s'.split())-180)<=1e-6
        rows.append(dict(arm=arm,panel=panel,mode=mode,seed=9624000,fixes=len(ev),eligible=len(scored),events=hit,
                         effective=total,T=total/len(scored),mbps=net,min_user=low,world=m['sha'],physical=m['world'],
                         prefix_hash=a['prefix_hash'],centers=a['centers'],event_sha=v.sha(p.with_suffix('.zst'))))
assert len(rows)==8
v.table(d/'anchor_audit.csv',rows)
for file in [gate/'verdict.json',gate/'anchor_actual.csv',h/'log/inputs.json',attempt/'check.json',h/'log/freeze_before.txt',attempt/'freeze_after.txt']:
    shutil.copy2(file,d/file.name)
print('Complete 8/8 gate and event audit',attempt,flush=True)
