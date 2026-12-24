"""E1/E3/E4. Extension for the verified Linux run02 tree, never an upstream replacement."""
from __future__ import annotations
from pathlib import Path
import sys, os, csv, json, hashlib, math, fcntl, time, types, platform, shutil
import multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from itertools import product

PKG=Path(__file__).resolve().parent
DEST=Path(sys.argv[1]).resolve()
STAGE=sys.argv[2]
ARCH=Path(os.environ['OUT']).resolve()
assert sys.version_info[:2]==(3,12) and __debug__
assert not DEST.is_relative_to(ARCH) and not DEST.is_relative_to(Path(os.environ['FG_ROOT']).resolve())
DEST.mkdir(parents=True,exist_ok=True)
lock=(DEST/'run.lock').open('a')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
sys.path.insert(0,str(ARCH/'code'))
import v2_common as v
import simulation as sim, heads, joblib, numpy as np
from revised_heads import features,regression_model
sys.path.insert(0,str(PKG))
import geometry
import tables14 as stats
assert Path(geometry.__file__).resolve()==PKG/'geometry.py'
assert Path(sim.__file__).resolve()==ARCH/'code/simulation.py'
BASE='38f04e3a93e7671862476dd16151d6736890b9d58fdb4e56b38ca65c1aed5143'
assert v.sha(ARCH/'final_lock.json')==BASE
assert v.sha(ARCH/'tune_scores.csv')=='75f37ee64eae86fe18582bfc38d2acf473f229fe1bdaabbe713ee3ef098e9ad1'
assert v.sha(ARCH/'evaluation.csv')=='3938211eebd66e0775a19826589a573ddf4ac8c437a5358bb00b8462d5f1f933'
for phase in ['timing','tune','check','final']:
    for f,h in v.read(ARCH/(phase+'_lock.json'))['files'].items():
        if v.sha(v.R/f)!=h:raise RuntimeError('Changed upstream file: '+f)
for f in ('choices.json','latency.csv','locked_plan/design.json','code/fit/trees.joblib','evaluation.csv'):
    assert (ARCH/f).is_file(),f
G=('R16','M8')
B=(849,433)
AB=('COV','MEAN','SEL','NOE')
STD=('F','SE','SL','K','CQR')
PAIR=('DENSE','MIX')
CLOCK={r['path']:float(r['P95'])/1000 for r in v.rows(ARCH/'latency.csv')}
SRC={a:('F' if a in AB else 'CQR' if a in PAIR else a) for a in STD+AB+PAIR}
GRID=[i/100 for i in range(10,181,5)]
NPROC=int(os.getenv('E14_WORKERS','4'))
assert 1<=NPROC<=16
def seal(file,data):
    if file.is_file():
        if v.digest(v.read(file))!=v.digest(data):raise RuntimeError('Lock mismatch: '+str(file))
    else:v.save(file,data)
def sha_files(paths):
    return {str(x.name):v.sha(x) for x in paths}
def signature():
    return dict(baseline=BASE,code=sha_files([PKG/f for f in ('sim.py','geometry.py','tables14.py','run_sim.sh')]),
                inputs=sha_files([ARCH/f for f in ('latency.csv','choices.json','locked_plan/design.json','code/fit/trees.joblib','evaluation.csv')]),
                versions=[platform.python_version(),np.__version__,joblib.__version__,__import__('sklearn').__version__],
                cpu={k:os.environ.get(k) for k in ['NPY_DISABLE_CPU_FEATURES','OPENBLAS_CORETYPE','MKL_ENABLE_INSTRUCTIONS']},
                grid=GRID,scope='secondary paired analysis',root=str(ARCH))
if (DEST/'design.json').exists():
    design=v.read(DEST/'design.json')
    assert design['signature']==signature(),'Upstream or runner changed. Use a new output root.'
    for key,field in [('E14_N','n'),('E14_FIRST','first'),('E14_MIX','mixed')]:
        if key in os.environ:assert int(os.environ[key])==design[field],key
else:
    if STAGE!='smoke':raise SystemExit('Run smoke first.')
    design=dict(signature=signature(),n=int(os.getenv('E14_N','192')),first=int(os.getenv('E14_FIRST','9760000')),
                mixed=int(os.getenv('E14_MIX','1')))
    assert design['n'] in (48,96,192) and design['mixed'] in (0,1)
    assert 9624191<design['first']<2**31-design['n']
    seal(DEST/'design.json',design)
V=v.digest(design)
SCOPE=V
seeds=v.DESIGN['seeds']
FIT=list(range(9623000,9623032))
TUNE=list(range(9623100,9623164))
CHECK=list(range(9623200,9623264))
REPLAY=list(range(9624000,9624192))
TEST=list(range(design['first'],design['first']+design['n']))
for name,seq in zip(('FIT','TUNE','CHECK','TEST'),(FIT,TUNE,CHECK,REPLAY)):
    assert seeds[name]==seq,(name,seeds[name][:2])
for seq in seeds.values():
    if isinstance(seq,list) and all(isinstance(n,int) for n in seq):assert not set(TEST).intersection(seq)
original_weights=heads.weights_for
def pools(fn,jobs):
    jobs=list(jobs)
    if not jobs:return []
    tic=time.monotonic()
    out=[]
    with ProcessPoolExecutor(min(NPROC,len(jobs)),mp_context=mp.get_context('fork')) as pool:
        for i,r in enumerate(pool.map(fn,jobs),1):
            out.append(r)
            if i%32==0 or i==len(jobs):
                print(STAGE,fn.__name__,i,'/',len(jobs),'elapsed_s',round(time.monotonic()-tic,1),flush=True)
    return out
def checkpoint(key,fn):
    """One atomic receipt per world/task. Reuse only after checksum and plan validation."""
    path=DEST/'units'/(key+'.json')
    if path.is_file():
        meta=v.read(path)
        if meta['v']!=SCOPE or v.digest(meta['data'])!=meta['digest']:raise ValueError(str(path))
        return meta['data']
    if shutil.disk_usage(DEST).free<2*2**30:raise OSError('Low output space')
    a=fn()
    v.save(path,dict(v=SCOPE,digest=v.digest(a),data=a))
    return a
def world(panel,s):
    if s not in TEST:
        f=v.worldfile(panel,s)
        if not f.is_file() or v.sha(f)!=v.read(f.with_suffix('.json'))['sha']:
            raise ValueError('Invalid archived world '+str(f))
        return v.world(panel,s)
    path=DEST/'world_cache'
    path.mkdir(exist_ok=True)
    file=path/f'physical-v1-{s}-{panel}.npz'
    rec=file.with_suffix('.json')
    make=types.FunctionType(v.world_for.__code__,dict(v.world_for.__globals__,__file__=str(DEST/'engine.py')))
    with file.with_suffix('.lock').open('a') as fh:
        fcntl.flock(fh,fcntl.LOCK_EX)
        if rec.exists() or file.exists():
            if not rec.exists() or not file.exists() or v.sha(file)!=v.read(rec)['sha']:
                raise RuntimeError('Interrupted or mismatched new world. Inspect '+str(file))
        w=make(panel,s)
        if not rec.exists():
            v.save(rec,dict(seed=s,panel=panel,sha=v.sha(file),physical=v.stress.physical_hash(w)))
        return w
@lru_cache(maxsize=2)
def load_tree(a):
    f=DEST/'trees'/(a+'.joblib')
    assert v.sha(f)==v.read(DEST/'trees.lock.json')['hashes'][f.name]
    return joblib.load(f)
def evaluate(w,p,s,b,arm,mode,alpha,*,q=None,mem=None,life=None,bank='NATIVE',plain=False):
    # Keep upstream clocks (COV/MEAN/SEL/NOE all receive F's P95).
    src=SRC[arm]
    c=dict(panel=p,arm=src,mode=mode,budget=str(b),aperture='32x32',bank=bank,block='B1_MAIN',
           shift='NONE' if bank=='NATIVE' else 'FORK')
    r=v.config(c,CLOCK)
    r.update(world=w,diagnostics=True)
    if mode=='OPEN':
        r.update(memo=mem if mem is not None else [],lifetimes=life if life is not None else {})
        # Predictions in the archive memo are keyed only by input type EL, not by fitted tree.
        if mem:
            for z in mem:z[-1].clear()
    if not plain and arm in AB+('F',):
        r.update(geom=arm,geom_q=q)
    try:
        if arm in PAIR:
            bundle=load_tree(arm)
            heads.weights_for=lambda source:bundle if source=='EL' else original_weights(source)
        a,e,_=v.simulate(c,str(s),r,float(alpha),False)
    finally:
        heads.weights_for=original_weights
    assert a['eligible']==a['issued']==(803 if b==849 else 410)
    assert len(e)==b and all(('L' in z)==(i<a['eligible']) for i,z in enumerate(e))
    t=dict(panel=p,seed=s,budget=b,arm=arm,mode=mode,alpha=alpha,bank=bank,
           **{k:a[k] for k in ('events','effective','issued','eligible','prefix_hash','centers','delay_s')})
    if mode=='EDF':
        t.update(mbps=a['mbps'],capacity=a['capacity_mbps'],min_user=min(u['bits'] for u in a['users'])/180e6,
                 active=a['active_s'],bad=a['bad_s'])
    return t,e[:a['issued']]
def align(x,y):
    assert x['prefix_hash']==y['prefix_hash'] and x['centers']==y['centers'],(x,y)
def lengths(e):
    return np.array([z['L'] for z in e]),np.array([z['d'] for z in e])
def compare_ref(x,ref):
    for col in ('centers','prefix_hash','events','issued','eligible'):
        assert str(x[col])==str(ref[col]),(col,x[col],ref[col])
    for col in ('effective','mbps'):
        if col in x:assert math.isclose(x[col],float(ref[col]),rel_tol=0,abs_tol=1e-6),(col,x[col],ref[col])
@lru_cache(1)
def archived_f_edf():
    lookup={}
    with (ARCH/'evaluation.csv').open('r',encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            if (r['block'],r['arm'],r['mode'])!=('B1_MAIN','F','EDF'):continue
            assert r['status']=='OK' and r['version']==BASE and r['clock']=='NEW_P95'
            assert r['aperture']=='32x32' and r['bank']=='NATIVE' and float(r['scale'])==.8
            assert r['budget']=='849' and int(r['issued'])==int(r['eligible'])==803
            k=r['panel'],int(r['unit'])
            assert k not in lookup and int(r['seed'])==k[1]
            lookup[k]=dict(panel=k[0],seed=k[1],budget=849,arm='F',mode='EDF',alpha=.8,bank='NATIVE',
                events=int(r['events']),effective=float(r['effective']),issued=803,eligible=803,
                prefix_hash=r['prefix_hash'],centers=r['centers'],delay_s=float(r['delay_s']),
                mbps=float(r['mbps']),capacity=float(r['capacity_mbps']),min_user=float(r['min_user']),
                active=float(r['active_s']),bad=float(r['bad_s']))
    assert set(lookup)==set(product(G,REPLAY))
    return lookup
def smoke():
    if (DEST/'smoke.ok').exists():
        assert v.read(DEST/'smoke.ok')['v']==V
        return
    s=REPLAY[0]
    w=world('R16',s)
    ref={}
    with (ARCH/'evaluation.csv').open('r',encoding='utf-8-sig') as f:
        for z in csv.DictReader(f):
            if z['block']=='B1_MAIN' and z['panel']=='R16' and z['arm'] in STD and z['unit']==str(s) and z['mode'] in ('OPEN','EDF'):
                assert z['status']=='OK' and z['version']==BASE and (z['arm'],z['mode']) not in ref
                ref[z['arm'],z['mode']]=z
    for mode in ('OPEN','EDF'):
        for arm in STD:
            z=ref[arm,mode]
            t,e=evaluate(w,'R16',s,849,arm,mode,float(z['scale']))
            compare_ref(t,z)
            if arm=='F':
                if mode=='EDF':
                    hist=archived_f_edf()['R16',s]
                    for k in ('capacity','min_user','active','bad','delay_s'):
                        assert math.isclose(t[k],hist[k],abs_tol=1e-6,rel_tol=0),k
                orig,old=evaluate(w,'R16',s,849,arm,mode,float(z['scale']),plain=True)
                compare_ref(orig,z)
                np.testing.assert_array_equal(lengths(old)[1],lengths(e)[1])
    for b in B:
        mem=[];life={}
        t,e=evaluate(w,'R16',s,b,'F','OPEN',.8,mem=mem,life=life)
        y,h=lengths(e)
        for a in AB:
            x,ee=evaluate(w,'R16',s,b,a,'OPEN',.8,mem=mem,life=life)
            align(t,x)
            z,d=lengths(ee)
            np.testing.assert_array_equal(y,z)
            if a=='NOE':
                idx=[i for i,r in enumerate(e) if not r['rejected_e']]
                np.testing.assert_array_equal(h[idx],d[idx])
        # Shared OPEN memo must preserve the stand-alone archived CQR output.
        left,first=evaluate(w,'R16',s,b,'CQR','OPEN',.7,mem=mem,life=life)
        right,second=evaluate(w,'R16',s,b,'CQR','OPEN',.7)
        align(left,right)
        np.testing.assert_array_equal(lengths(first),lengths(second))
    v.save(DEST/'smoke.ok',dict(v=V,reference='R16 9624000 B1 F/SE/SL/K/CQR OPEN + EDF'))
def fixed_job(job):
    p,s,bank,mode=job
    def compute():
        w=world(p,s)
        mem=[];life={};rows=[]
        for a in ('F',)+AB:
            if a=='F' and bank=='NATIVE' and mode=='EDF':
                rows.append(dict(archived_f_edf()[p,s],subset='all',origin='archived_B1'))
                continue
            t,e=evaluate(w,p,s,849,a,mode,.8,mem=mem,life=life,bank=bank)
            t['origin']='replayed'
            if mode=='OPEN':
                y,d=lengths(e)
                if a=='F':
                    ref=t.copy();h=d.copy();target=y.copy()
                    rejected=np.array([z['rejected_e'] for z in e],bool)
                    unused=np.array([z['rejected_e'] or z['rejected_l'] for z in e],bool)
                    rejected_l=np.array([z['rejected_l'] for z in e],bool)
                align(ref,t)
                np.testing.assert_array_equal(y,target)
                if a=='NOE':np.testing.assert_array_equal(h[~rejected],d[~rejected])
                breach=d>y+1e-8
                breach_f=h>y+1e-8
                for label,mask in [('all',np.ones(len(d),bool)),('reject_E',rejected),('reject_L',rejected_l),('any_rejected',unused)]:
                    rows.append(dict(t,subset=label,eligible=int(mask.sum()),issued=int(mask.sum()),
                        effective=float(np.minimum(d,y)[mask].sum()),events=int((d[mask]>y[mask]+1e-8).sum()),
                        changed=int((h[mask]!=d[mask]).sum()),shorter_F=int((h[mask]<d[mask]).sum()),
                        prevented_by_F=int((mask & breach & ~breach_f).sum()),
                        introduced_by_F=int((mask & ~breach & breach_f).sum()),
                        mean_d_sum=float(d[mask].sum())))
            else:rows.append(dict(t,subset='all'))
        return rows
    return checkpoint(f'fixed/{p}-{s}-{bank}-{mode}',compute)
def fixed():
    archived_f_edf()
    tasks=[(g,s,'NATIVE',m) for g,s,m in product(G,REPLAY,['OPEN','EDF'])]
    tasks.extend(('R16',s,k,'OPEN') for s,k in product(REPLAY[:48],['FORK_OK96','FORK_BAD96']))
    rows=[z for grp in pools(fixed_job,tasks) for z in grp]
    v.table(DEST/'fixed.csv',rows)
    stats.report(DEST,'fixed')


def fit_data(job):
    panel,s,b=job
    f=DEST/'trees'/'features'/f'{panel}-{s}-{b}.npz'
    f.parent.mkdir(parents=True,exist_ok=True)
    def compute():
        w=world(panel,s)
        sim.reset_bank()
        head=heads.Head(v.row('F',panel,b),1.)
        plans=[]; xyz=[]; X=[]; ids=[]
        for j,start in enumerate(v.sensing_starts(b)):
            t=start+v.p.closed.COST
            if t>170:break
            u=j%16
            o=w.observe(u,t)
            q=head.buy(u,o)
            tr=head.tracks[u]
            X.append(features(tr.result[2],q.center,o,*tr.kf_result))
            plans.append(q.center)
            ids.append((u,round(t,8)))
            xyz.append(v.p.truth(w,u,t,np.arange(501)*.02))
        y=heads.lifetime(np.stack(plans),np.stack(xyz))
        x=np.asarray(X)
        assert x.shape==((803 if b==849 else 410),635) and np.isfinite(x).all()
        assert np.isfinite(y).all() and len(y)==len(x)
        tmp=f.with_suffix('.part')
        with tmp.open('wb') as dst:np.savez_compressed(dst,x=x,y=y,ids=ids)
        tmp.replace(f)
        return dict(sha=v.sha(f))
    z=checkpoint('features/'+f.stem,compute)
    assert z['sha']==v.sha(f)
    return str(f)
def train_control(paths):
    # No neural networks here. The archive model is never modified or overwritten.
    def subset(panel,s):
        with np.load(paths[panel,s,849]) as z:
            x=z['x'];y=z['y'];keys=z['ids']
        with np.load(paths[panel,s,433]) as z:
            rng=np.random.default_rng([1428,s,G.index(panel)])
            sparse=np.sort(rng.choice(len(z['y']),348,replace=False))
            collisions={tuple(i) for i in z['ids'][sparse]}
            pool=[i for i,r in enumerate(keys) if tuple(r) not in collisions]
            dense=np.sort(rng.choice(pool,455,replace=False))
            return (x,y),(np.concatenate([x[dense],z['x'][sparse]]),np.r_[y[dense],z['y'][sparse]])
    def sample(k,group):
        xy=[subset(g,s)[k] for s in group for g in G]
        return np.vstack([x for x,_ in xy]),np.concatenate([y for _,y in xy])
    ans={}
    for k,a in enumerate(PAIR):
        x,y=sample(k,FIT[:24])
        assert x.shape==(38544,635)
        model=regression_model().fit(x,y)
        del x,y
        xc,yc=sample(k,FIT[24:])
        assert xc.shape==(12848,635)
        q=float(np.sort(model.predict(xc)-yc)[12206])
        del xc,yc
        f=DEST/'trees'/(a+'.joblib')
        tmp=f.with_suffix('.tmp')
        joblib.dump({'CQR':(model,q)},tmp,compress=3)
        tmp.replace(f)
        ans[a]=q
    return ans
def trees():
    f=DEST/'trees.lock.json'
    paths=[DEST/'trees'/(a+'.joblib') for a in PAIR] if design['mixed'] else []
    if not f.exists():
        if design['mixed']:
            todo=list(product(G,FIT,B))
            files=dict(zip(todo,pools(fit_data,todo)))
            qs=train_control(files)
        else:qs={}
        seal(f,dict(v=V,corrections=qs,hashes=sha_files(paths)))
    assert v.read(f)['v']==V and sha_files(paths)==v.read(f)['hashes']
def qcal():
    z=DEST/'geom.lock.json'
    if not z.exists():
        t=geometry.fit_q()
        assert set(t)==set(AB+('F',))
        np.testing.assert_allclose(t['F'],geometry.frozen_q(),rtol=1e-5,atol=1e-6)
        for a,r in t.items():
            if r is not None:assert len(r)==4 and np.isfinite(r).all()
        seal(z,dict(v=V,q=t))
    print('q calibration',v.read(z))
def arms(b):
    return STD + (PAIR if design['mixed'] else ()) + (tuple(a for a in AB if QS[a] is not None) if b==849 else ())
def refq(a):return QS[a] if a in AB else None
def tune_open(job):
    g,s,b=job
    def compute():
        w=world(g,s);mem=[];life={};report=[]
        for a in arms(b):
            t,e=evaluate(w,g,s,b,a,'OPEN',1.,mem=mem,life=life,q=refq(a))
            if a=='F':ref=t
            align(t,ref)
            y,h=lengths(e)
            raw=np.array([x['raw'] for x in e],float)
            assert np.isfinite(raw).all()
            durations=np.minimum(10.,np.floor(np.maximum(raw,0)[None]*np.array(GRID)[:,None]*50+1e-8)/50)
            np.testing.assert_array_equal(h,durations[GRID.index(1.)])
            for alpha,d in zip(GRID,durations):
                report.append(dict(panel=g,seed=s,budget=b,arm=a,alpha=alpha,
                                   events=int((d>y+1e-8).sum()),issued=len(y),effective=float(np.minimum(y,d).sum())))
        return report
    return checkpoint(f'tuneo/{g}-{s}-{b}',compute)
def one_edf(job):
    g,s,b,a,alpha=job
    def compute():
        return evaluate(world(g,s),g,s,b,a,'EDF',alpha,q=refq(a))[0]
    return checkpoint(f'tunee/{g}-{s}-{b}-{a}-{alpha:.2f}',compute)
def run_tune():
    import pandas as pd
    all_rows=[z for grp in pools(tune_open,product(G,TUNE,B)) for z in grp]
    df=pd.DataFrame(all_rows)
    v.table(DEST/'tune-open.csv',all_rows)
    # Reuse exact EDF rows that the frozen coarse-grid search actually evaluated.
    # OPEN replay at each overlapping old multiplier is an additional regression check.
    old_edf={}; matched=0
    reg={(x['panel'],x['seed'],x['budget'],x['arm'],x['alpha']):x for x in all_rows}
    valid={f'{a}.{b}.32x32':(a,b) for a in STD for b in B}
    for z in v.rows(ARCH/'tune_scores.csv'):
        if z['scale_key'] not in valid:continue
        a,b=valid[z['scale_key']]
        key=(z['panel'],int(z['seed']),b,a,float(z['scale']))
        assert z['status']=='OK' and key in reg,key
        row=reg[key]
        assert int(z['issued'])==int(z['eligible'])==row['issued']
        if z['mode']=='OPEN':
            assert int(z['events'])==row['events'] and math.isclose(float(z['effective']),row['effective'],abs_tol=1e-6,rel_tol=0),key
            matched+=1
        elif z['mode']=='EDF':
            assert key not in old_edf
            old_edf[key]=dict(panel=key[0],seed=key[1],budget=b,arm=a,alpha=key[4],events=int(z['events']),issued=int(z['issued']))
    assert matched>0
    print('Archived OPEN comparisons',matched,'EDF rows available',len(old_edf))
    reused=0
    agg=df.groupby(['budget','arm','alpha','panel'])[['effective','issued','events']].sum()
    candidates={};audit=[];selected={}
    for b in B:
        selected[str(b)]={}
        for a in arms(b):
            pile=[]
            for c in GRID:
                v1=[agg.loc[(b,a,c,g)] for g in G]
                assert all(r.issued==len(TUNE)*(803 if b==849 else 410) for r in v1)
                r=dict(budget=b,arm=a,alpha=c,T=sum(x.effective/x.issued for x in v1)/2,
                       open_max=max(x.events/x.issued for x in v1),edf_max=None,worst=None,status='open_failed')
                audit.append(r)
                if r['open_max']<=.012:
                    r['status']='lower_T_not_evaluated'
                    pile.append(r)
            candidates[b,a]=sorted(pile,key=lambda r:(-r['T'],r['alpha']))
    # No monotonicity of EDF risk is assumed. Evaluate all ties at the highest eligible OPEN T.
    active={k for k in candidates if candidates[k]}
    while active:
        subset=[]
        for k in sorted(active):
            pile=candidates[k];top=pile[0]['T']
            while pile and abs(pile[0]['T']-top)<1e-12:subset.append(pile.pop(0))
        jobs=[(g,s,r['budget'],r['arm'],r['alpha']) for r in subset for g,s in product(G,TUNE)]
        cached=[old_edf[k] for k in jobs if k in old_edf]
        reused+=len(cached)
        new=pools(one_edf,[k for k in jobs if k not in old_edf])
        w=pd.DataFrame(cached+new).groupby(['budget','arm','alpha','panel'])[['events','issued']].sum()
        for r in subset:
            u=[w.loc[(r['budget'],r['arm'],r['alpha'],g)] for g in G]
            r['edf_max']=max(x.events/x.issued for x in u)
            r['worst']=max(r['edf_max'],r['open_max'])
            r['status']='eligible_tie' if r['worst']<=.012 else 'edf_failed'
        for b,a in sorted(active):
            ok=[r for r in subset if (b,a)==(r['budget'],r['arm']) and r['worst']<=.012]
            if ok:
                pick=min(ok,key=lambda z:(z['worst'],z['alpha']))
                pick['status']='chosen'
                selected[str(b)][a]=pick['alpha']
            if ok or not candidates[b,a]:active.remove((b,a))
        v.table(DEST/'tune-path.csv',audit)
    v.table(DEST/'tune-path.csv',audit)
    missing=[f'{b}:{a}' for b in B for a in arms(b) if a not in selected[str(b)]]
    boundary=[f'{b}:{a}' for b,z in selected.items() for a,c in z.items() if c in (GRID[0],GRID[-1])]
    history=v.read(ARCH/'choices.json')
    compare=[]
    for key,(a,b) in valid.items():
        if key not in history:continue
        old=history[key]
        now=next((r for r in audit if r['budget']==b and r['arm']==a and r['status']=='chosen'),{})
        compare.append(dict(budget=b,arm=a,old_scale=old.get('scale'),old_T=old.get('T'),old_worst=old.get('worst'),
                            fine_scale=now.get('alpha'),fine_T=now.get('T'),fine_worst=now.get('worst')))
    v.table(DEST/'grid-audit.csv',compare)
    seal(DEST/'choices.lock.json',dict(v=V,parents=parents,selected=selected,ineligible=missing,boundary=boundary,
                                      archived_edf_rows=reused,open_regression_rows=matched))
    print('Selected',selected,'TUNE ineligible',missing,'boundary flags',boundary)
def paired_job(job):
    g,s,b,phase=job
    def compute():
        w=world(g,s);rows=[];ref=None;mem=[];life={}
        for a,alpha in sorted(choices[str(b)].items()):
            t,_=evaluate(w,g,s,b,a,'OPEN',alpha,q=refq(a),mem=mem,life=life)
            if ref is None:ref=t
            align(ref,t)
            rows.append(dict(t,subset='all'))
            z,_=evaluate(w,g,s,b,a,'EDF',alpha,q=refq(a))
            rows.append(dict(z,subset='all'))
        return rows
    return checkpoint(f'{phase}/{g}-{s}-{b}',compute)
def check_test(phase):
    selected=CHECK if phase=='check' else TEST
    jobs=list(product(G,selected,[b for b in B if choices[str(b)]],[phase]))
    if not jobs:raise RuntimeError('No TUNE-eligible methods. See tune-path.csv.')
    rows=[z for grp in pools(paired_job,jobs) for z in grp]
    v.table(DEST/(phase+'.csv'),rows)
    passed=stats.report(DEST,phase)
    if phase=='check':
        seal(DEST/'check.lock.json',dict(v=V,chosen=v.sha(DEST/'choices.lock.json'),passed=passed,
                                         data=v.sha(DEST/'check.csv')))
        print('CHECK (failed settings remain diagnostic only)',passed)
    else:
        seal(DEST/'test.lock.json',dict(v=V,checked=v.sha(DEST/'check.lock.json'),data=v.sha(DEST/'test.csv')))
def main():
    global QS,parents,choices,SCOPE
    start=time.monotonic()
    print('Stage',STAGE,'workers',NPROC,'UTC',time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'design',V)
    if STAGE=='report':
        for stage in ('fixed','check','test'):
            if (DEST/(stage+'.csv')).exists():stats.report(DEST,stage)
        return
    v.p.warm()
    geometry.install()
    if STAGE=='smoke':smoke()
    else:
        assert v.read(DEST/'smoke.ok')['v']==V
        if STAGE=='fixed':fixed()
        elif STAGE=='calibrate':qcal()
        elif STAGE=='trees':trees()
        elif STAGE in ('tune','check','test'):
            files=[DEST/'geom.lock.json',DEST/'trees.lock.json']
            for f in files:assert v.read(f)['v']==V
            parents=sha_files(files)
            QS=v.read(files[0])['q']
            SCOPE=v.digest([V,parents])
            if STAGE=='tune':run_tune()
            else:
                freeze=v.read(DEST/'choices.lock.json')
                assert freeze['v']==V and freeze['parents']==parents
                choices=freeze['selected']
                SCOPE=v.digest([V,v.sha(DEST/'choices.lock.json')])
                if STAGE=='test':
                    audit=v.read(DEST/'check.lock.json')
                    assert audit['chosen']==v.sha(DEST/'choices.lock.json') and audit['data']==v.sha(DEST/'check.csv')
                    SCOPE=v.digest([V,v.sha(DEST/'check.lock.json')])
                check_test(STAGE)
        else:raise ValueError(STAGE)
    print('DONE',STAGE,'seconds',round(time.monotonic()-start,1),DEST)
if __name__=='__main__':main()

