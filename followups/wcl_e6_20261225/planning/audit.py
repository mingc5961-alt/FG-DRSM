"""Size a proposed E6 study from existing server evidence. No trial selection or new test data."""
from pathlib import Path
import collections as co, csv, hashlib, math, json, statistics as st, subprocess, os, fcntl, io
base=Path('/data/E6_reuse_cpu')
dest=base/'planning'
assert Path.cwd()==base and base.resolve()==base and __debug__
lock=(base/'run.lock').open('a')
fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
def read(p):
    return json.loads(p.read_bytes())
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def save(p,data):
    t=p.with_suffix('.part');t.write_text(data);t.replace(p)
def rows(p):
    with p.open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def table(p,rs):
    f=io.StringIO();w=csv.DictWriter(f,list(rs[0]));w.writeheader();w.writerows(rs)
    save(dest/p,f.getvalue())
def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,allow_nan=False,separators=(',',':')).encode()).hexdigest()
H=Path('/data/coding/wcl_run03_192');O=Path(os.environ['OUT'])
R=Path('/data/E13_recal');E5=Path('/data/E5_risk_throughput')
E=Path('/data/e14-results/v01');F=H/'new/flight_d81'
git=Path('/data/fg-publish-20261224/export')
commit='18a97bbb63c9f51afade80d9530170d6b544af1f'
files={E/'sim/fixed.csv':'archive/sim/fixed.csv',R/'results/test.csv':'recalibration/results/test.csv'}
for n in ('sim.py','geometry.py'):
    files[Path('/data/e14')/n]='e14/'+n
    files[R/'code'/n]='recalibration/code/'+n
def gc(*args):
    return subprocess.check_output(['git','-C',str(git),*args],text=True).strip()
ids={}
for local,rel in files.items():
    ids[str(local)]=gc('rev-parse',commit+':followups/wcl_e1_e5_20261224/'+rel)
    assert gc('hash-object',str(local))==ids[str(local)]
for phase in ['check','test']:
    assert sha(R/f'results/{phase}.csv')==read(R/f'results/{phase}.lock.json')['data']
refs={'fixed':{'R16':[1.49418,1.46261],'M8':[1.34127,1.35088]},'recal':{'R16':[1.47965,1.26742],'M8':[1.33746,1.18160]}}
history=[];precision=[]
for label,path,first in [('fixed',E/'sim/fixed.csv',9624000),('recal',R/'results/test.csv',9760000)]:
    rr=rows(path)
    for panel in ['R16','M8']:
        z={}
        for j,a in enumerate(['F','SEL','NOE']):
            sub=[r for r in rr if (r['bank'],r['budget'],r['mode'],r['subset'],r['panel'],r['arm'])==('NATIVE','849','OPEN','all',panel,a)]
            z[a]={int(r['seed']):r for r in sub}
            assert len(sub)==len(z[a])==192 and set(z[a])==set(range(first,first+192))
            assert all(int(r['eligible'])==int(r['issued'])==803 for r in sub)
            assert len(set(r['alpha'] for r in sub))==1
            n=sum(int(r['eligible']) for r in sub)
            t=math.fsum(float(r['effective']) for r in sub)/n
            if j<2:assert abs(t-refs[label][panel][j])<.00001
            ev=sum(int(r['events']) for r in sub)
            history.append(dict(batch=label,panel=panel,arm=a,alpha=sub[0]['alpha'],pairs=192,windows=n,events=ev,R_pct=100*ev/n,T_s=t))
            if j:
                assert all(z['F'][s][k]==z[a][s][k] and z[a][s][k] for s in z[a] for k in ['prefix_hash','centers'])
                dif=[1000*(float(z['F'][s]['effective'])-float(z[a][s]['effective']))/803 for s in z[a]]
                precision.append(dict(batch=label,panel=panel,contrast='F-'+a,mean_ms=st.mean(dif),sd_ms=st.stdev(dif),
                    **{f'se_{n}_ms':st.stdev(dif)/math.sqrt(n) for n in [8,32,64,192]}))
table('historical.csv',history);table('precision.csv',precision)
cal=rows(R/'results/cal_audit.csv')
calcheck=dict(rows=len(cal),distinct=len({x['archive_key'] for x in cal}),mismatches=sum(x['archive_key']!=x['live_key'] for x in cal),max_feature_diff=max(float(x['max_feature_error']) for x in cal))
assert calcheck['rows']==1920 and calcheck['distinct']==1440
b5=rows(F/'results/per_flight_3.csv')
e2=rows(E/'e2/per_flight.csv')
for file,h in read(E/'e2/verified.json')['files'].items():assert sha(E/'e2'/file)==h
flights=[]
for p,b in [('AMOV','PAST_OTHER_UAV'),('IDF','SIM_BANK')]:
    for c in ['3.4','6.7']:
        g=[r for r in b5 if (r['panel'],r['bank'],r['cadence'],r['arm'])==(p,b,c,'F')]
        kv={(r['day'],r['unit']) for r in g}
        assert len(g)==len(kv)==(181 if p=='AMOV' else 18)
        assert all(int(x['issued'])==int(x['eligible']) and float(x['scale'])==.8 for x in g)
        if c=='3.4':
            e2bank={"AMOV":"PAST_OTHER_UAV","IDF":"PAST_DAY"}[p]
            b5check=[r for r in b5 if (r["panel"],r["bank"],r["cadence"],r["arm"])==(p,e2bank,c,"F")]
            assert kv=={(r["day"],r["unit"]) for r in b5check}
            h={(r['day'],r['unit']):r for r in e2 if (r['panel'],r['bank'],r['arm'])==(p,e2bank,'F')}
            assert set(h)==kv
            for r in b5check:
                o=h[r['day'],r['unit']]
                for k in ['events','eligible','effective']:assert abs(float(o[k])-float(r[k]))<1e-6,(p,b,k)
        else:assert kv==prior
        prior=kv
        flights.append(dict(panel=p,bank=b,interval_s=c,days=len(set(d for d,u in kv)),flights=len(kv),windows=sum(int(r['eligible']) for r in g),zero_d=sum(int(r['zero']) for r in g)))
table('flight_counts.csv',flights)
# Census of historical grid completeness only. Do not tune on pilot outcomes.
rs=rows(R/'results/tune-open.csv')
arms=['F','SEL','NOE']
g={(r['arm'],r['panel'],int(r['seed']),round(100*float(r['alpha']))):r for r in rs if r['arm'] in arms and r['budget']=='849'}
assert len(g)==len([r for r in rs if r['arm'] in arms])==3*35*128
et=rows(E5/'results/TUNE.csv');ec=rows(E5/'results/CHECK_targets.csv')
for a in arms:
    for p in ['R16','M8']:
        for k in range(10,181,5):
            sub=[g[a,p,s,k] for s in range(9623100,9623164)]
            assert all(int(r['issued'])==803 for r in sub)
            if a=='F':
                t,=[r for r in et if r['panel']==p and r['arm']==a and r['budget']=='849' and r['mode']=='OPEN' and abs(float(r['alpha'])-k/100)<1e-9]
                assert int(t['units'])==64 and abs(float(t['R'])-100*sum(int(r['events']) for r in sub)/(64*803))<1e-9
                assert abs(float(t['T_s'])-sum(float(r['effective']) for r in sub)/(64*803))<1e-9
edf=co.Counter()
for f in (R/'results/units/tunee').glob('*.json'):
    u=read(f);r=u['data']
    assert digest(r)==u['digest']
    if r['arm'] in arms:edf[r['arm'],r['alpha']]+=1
assert set(edf.values())=={128}
fc=sorted({(float(r['target']),float(r['alpha'])) for r in ec if r['task']=='T_s' and r['budget']=='849' and r['arm']=='F'})
assert len(fc)==6
# Verify F grid and receipt integrity on both modes in TUNE, six historical CHECK choices.
reuse=co.Counter();cache_digests={}
for split,first in [('TUNE',9623100),('CHECK',9623200)]:
    for p in ['R16','M8']:
        for s in range(first,first+64):
            for mode in ['OPEN','EDF']:
                folder=E5/'cache'/({'OPEN':'open','EDF':'edf'}[mode] if split=='TUNE' else 'CHECK')
                mask=f'{p}-{s}-849-{mode}-'+('all.json' if mode=='OPEN' else 'F*.json')
                pts={}
                for f in folder.glob(mask):
                    fp=sha(f);assert read(Path(str(f)+'.sha'))==fp
                    cache_digests[str(f)]=fp
                    for r in read(f):
                        if r['arm']!='F':continue
                        assert (r['split'],r['panel'],r['seed'],r['budget'],r['mode'],r['N'])==(split,p,s,849,mode,803)
                        k=round(r['alpha']*100)
                        assert k not in pts
                        pts[k]=r
                expected=set(range(10,181,5)) if split=='TUNE' else {round(a*100) for _,a in fc}
                assert expected<=pts.keys()
                for k in expected:
                    if split=='TUNE' and mode=='OPEN':
                        z=g['F',p,s,k]
                        assert int(z['events'])==pts[k]['events'] and abs(float(z['effective'])-pts[k]['T'])<1e-6
                    reuse[split+'_'+mode]+=1
pilots=[]
for f in sorted((dest/'receipts').glob('*.json')):
    d=read(f);r=d['row'];assert d['digest']==digest(r);pilots.append(r)
assert {(r['seed'],r['panel'],r['mode']) for r in pilots}=={(s,p,m) for s in [9623100,9623101] for p in ['R16','M8'] for m in ['OPEN','EDF']} and len(pilots)==8
timing=[]
for m in ['OPEN','EDF']:
    part=[r for r in pilots if r['mode']==m]
    timing.append(dict(mode=m,cells=len(part),windows=sum(r['eligible'] for r in part),median_s=st.median(r['geometry']['wall_s'] for r in part),max_s=max(r['geometry']['wall_s'] for r in part),original_median_s=st.median(r['original']['wall_s'] for r in part),groups=[sum(r['groups'][j] for r in part) for j in range(4)]))
import shutil
size=dict(snapshot_bytes=(O/'code/world_cache/physical-v1-9623100-R16.npz').stat().st_size,path_mib=next(r['geometry'] for r in pilots if r['mode']=='OPEN')['path_mib'],slots=next(r['geometry'] for r in pilots if r['mode']=='OPEN')['slots'],pilot_rss_mib=max(r[impl]['peak_mib'] for r in pilots for impl in ['geometry','original']),cpu=Path('/sys/fs/cgroup/cpu.max').read_text().strip(),affinity=len(os.sched_getaffinity(0)),memory_cap=int(Path('/sys/fs/cgroup/memory.max').read_text()),disk_free=shutil.disk_usage(base).free)
paths=list(files)+[Path('/data/coding/E6_CPU_CODEX.md'),O/'code/heads.py',O/'code/simulation.py',O/'code/tree_sources.py',O/'code/v2_common.py',O/'choices.json',O/'final_lock.json',O/'tune_scores.csv',O/'latency.csv',H/'restored/v6/work/local_dec02_engine/engine.py',E/'e2/verified.json',F/'results/per_flight_3.csv',E5/'results/TUNE.csv',E5/'results/CHECK_targets.csv',R/'results/tune-open.csv',R/'results/cal_audit.csv',R/'results/geom.lock.json',R/'results/check.csv']
table('inputs.csv',[dict(path=str(p),sha256=sha(p),git_blob=ids.get(str(p),'')) for p in paths])
obj=dict(scope='Historical and development records for sizing only',git=commit,cal=calcheck,resources=size,pilot=timing,open_3=len(g),E5_F_rows=dict(reuse),E5_F_files=len(cache_digests),E5_index_sha=digest(cache_digests),E5_F_past_choices=fc,recal_edf={str(k):v for k,v in edf.items()},flight_windows=sum(x['windows'] for x in flights))
save(dest/'audit.json',json.dumps(obj,indent=2)+'\n')
print(json.dumps(obj,indent=2))
