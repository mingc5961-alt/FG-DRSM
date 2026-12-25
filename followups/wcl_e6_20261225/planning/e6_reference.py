"""Read-only baseline timing for the E6 sizing plan. No new TEST access or selection."""
import os, sys, types, time, json, resource, hashlib, math, fcntl
from pathlib import Path
base = Path("/data/E6_reuse_cpu")
here = base/"planning"
assert Path.cwd()==base and base.resolve()==base and __debug__
lock = (base/"run.lock").open('a')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
assert os.environ['CUDA_VISIBLE_DEVICES']=='' and all(os.environ[k+'_NUM_THREADS']=='1' for k in ['OMP','OPENBLAS','MKL','NUMEXPR'])
def allow(name):
    if isinstance(name,(str,bytes,os.PathLike)) and not Path(os.fsdecode(name)).resolve().is_relative_to(base):
        raise PermissionError(name)
def audit(event, args):
    if event=='open' and (args[2] or 0)&(os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND):
        allow(args[0])
    if event in {'os.mkdir','os.remove','os.rmdir','os.chmod','os.utime'}:allow(args[0])
    if event in {'os.link','os.rename','os.symlink'}:allow(args[1])
    if event=='os.rename':allow(args[0])
sys.addaudithook(audit)
O=Path(os.environ['OUT'])
R=Path('/data/E13_recal')
E=Path('/data/E5_risk_throughput/cache')
sys.path[:0]=[str(O/'code'),str(R/'code')]
import v2_common as v, geometry, numpy as np
assert Path(geometry.__file__)==R/'code/geometry.py'
assert v.sha(O/'final_lock.json')=='38f04e3a93e7671862476dd16151d6736890b9d58fdb4e56b38ca65c1aed5143'
assert v.sha(O/'tune_scores.csv')=='75f37ee64eae86fe18582bfc38d2acf473f229fe1bdaabbe713ee3ef098e9ad1'
assert v.sha(R/'code/geometry.py')==v.read(R/'results/design.json')['signature']['code']['geometry.py']
geometry.install()
C={r['path']:float(r['P95'])/1000 for r in v.rows(O/'latency.csv')}
ref={(r['panel'],int(r['seed']),r['mode']):r for r in v.rows(O/'tune_scores.csv') if r['scale_key']=='F.849.32x32' and float(r['scale'])==.80 and r['status']=='OK'}
# Only load existing snapshots. The upstream world_for also has a write branch.
def load(panel,seed):
    f=v.worldfile(panel,seed)
    meta=v.read(f.with_suffix('.json'))
    assert meta['sha']==v.sha(f)
    eng=v.engine
    scene={'R16':'all_regular','M8':'mixed_balanced'}[panel]
    rows=eng.assign(seed,eng.block_index(seed),scene)
    w=eng.World.__new__(eng.World)
    w.cfg=eng.config();w.n=16;w.dt=w.cfg['simulation']['truth_step_s']
    w.groups=[eng.GROUPS[r['motion_type']] for r in rows]
    with np.load(f,allow_pickle=False) as data:
        for k in ('positions','velocities','noise','shadows','times'):setattr(w,k,data[k])
    assert w.groups==meta['groups'] and v.stress.physical_hash(w)==meta['world']
    return w,meta
def run(w,p,s,mode,geom):
    c=dict(panel=p,arm='F',mode=mode,budget='849',aperture='32x32',bank='NATIVE',block='B1_MAIN',shift='NONE')
    r=v.config(c,C);r.update(world=w,diagnostics=True)
    if geom:r['geom']='F'
    if mode=='OPEN':r.update(memo=[],lifetimes={})
    t=time.monotonic();cpu=time.process_time()
    a,e,_=v.simulate(c,str(s),r,.8,False)
    perf=dict(wall_s=time.monotonic()-t,cpu_s=time.process_time()-cpu,peak_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024)
    assert a['issued']==a['eligible']==803 and len(e)==849 and all(('L' in z)==(i<803) for i,z in enumerate(e))
    if mode=='OPEN':
        mem=r['memo']
        assert len(mem)==849
        perf['path_mib']=sum(z[5][k].nbytes for z in mem for k in ['donor_paths_bias','local_paths'])/2**20
        perf['slots']=list(mem[0][5]['donor_paths_bias'].shape)+list(mem[0][5]['local_paths'].shape)
        assert all(m[0]==z['uid'] and m[1]==z['t'] for m,z in zip(mem,e))
    return a,e,perf
def job(p,s,m,w,meta):
    f=here/'receipts'/f'{p}-{s}-{m}.json'
    side=E/('open' if m=='OPEN' else 'edf')/f"{p}-{s}-849-{m}-{'all' if m=='OPEN' else 'F10'}.json"
    assert v.sha(side)==v.read(Path(str(side)+'.sha'))
    tag=v.digest([v.sha(Path(__file__)),meta,v.sha(side),v.sha(O/'tune_scores.csv'),v.sha(R/'code/geometry.py'),v.codehash(),v.sha(O/'latency.csv')])
    if f.exists():
        data=v.read(f)
        assert data['version']==tag and data['digest']==v.digest(data['row'])
        print('verified cache',f.name);return
    print('begin',p,s,m,flush=True)
    a,e,perf=run(w,p,s,m,True)
    old,ee,plain=run(w,p,s,m,False)
    for k in ['events','issued','eligible','prefix_hash','centers','effective']:assert a[k]==old[k],k
    for z,y in zip(e,ee):
        for k in ['t','uid','input_sha','center','raw','d','L','prefix','branch','dw','lw']:
            assert z.get(k)==y.get(k),k
    L=np.array([z['L'] for z in e[:803]]);d=np.array([z['d'] for z in e[:803]])
    rr=ref[p,s,m]
    assert int(rr['eligible'])==int(rr['issued'])==803 and int(rr['events'])==a['events']==int((d>L+1e-8).sum())
    assert abs(a['effective']-float(rr['effective']))<1e-6
    q,=[z for z in v.read(side) if z['arm']=='F' and z['alpha']==.8]
    for k,x in [('D',d.sum()),('L',L.sum()),('N',803),('events',a['events']),('zero',(d==0).sum()),('T',np.minimum(d,L).sum())]:
        assert abs(q[k]-x)<1e-6,(k,q[k],x)
    row=dict(panel=p,seed=s,mode=m,alpha=.80,world=meta['world'],source=str(side),geometry=perf,original=plain,
             **{k:a[k] for k in ['eligible','events','effective','zero','prefix_hash','centers']},L_sum=float(L.sum()),d_sum=float(d.sum()),
             LD_sha=hashlib.sha256(np.stack([L,d]).tobytes()).hexdigest(),
             groups=np.bincount([int(z['rejected_e'])+2*int(z['rejected_l']) for z in e[:803]],minlength=4).tolist())
    v.save(f,dict(version=tag,digest=v.digest(row),row=row))
    print('pass',p,s,m,perf,plain,row['groups'],flush=True)
for seed in [9623100,9623101]:
    for panel in ['R16','M8']:
        w,meta=load(panel,seed)
        for mode in ['OPEN','EDF']:job(panel,seed,mode,w,meta)
print('BASELINE PILOT COMPLETE')
