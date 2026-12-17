from run03_eval import *
import paired
sys.path.insert(0,str(E/'C7/WCL_C7_EDF_v1'))
import tune_gate as gate
def old_path(a):
    return OUT if a in BASE[:3] else E/OLD[a[:2]]/'results'
def old_choice(a):
    key=a.split('-')[0]
    return read(OUT/'choices.json')[key+'.849.32x32'] if a in BASE[:3] else read(old_path(a)/'choice_lock.json')['choices'][key]
@lru_cache(None)
def old_scores(stage):
    filename='tune_scores.csv' if stage=='TUNE' else 'check.csv'
    records=[]
    for p in {old_path(a) for a in BASE}:
        valid={a.split('-')[0]+'.849.32x32':a for a in BASE if old_path(a)==p}
        for r in rows(p/filename):
            if r['scale_key'] not in valid:continue
            arm=valid[r['scale_key']]
            assert r['status']=='OK'
            records.append(dict(arm=arm,source='archive',seed=int(r['seed']),panel=r['panel'],mode=r['mode'],
                    scale=float(r['scale']),events=int(r['events']),issued=int(r['issued']),eligible=int(r['eligible']),
                    effective=float(r['effective']),version=r['version']))
    return sorted(records,key=lambda r:(r['arm'],r['mode'],r['scale'],r['panel'],r['seed']))
def manifests():
    models=[]
    for arm in TRAINED+MATCH:
        r=read(mdl(arm)/'training.json')
        assert r['steps']==r['epochs']*math.ceil(r['train_size']/32)
        assert r['weight_sha256']==sha(mdl(arm)/'model.safetensors')
        assert read(mdl(arm)/'config.json')['inputs']==r['inputs']
        for path,h in r['inputs'].items():assert sha(path)==h
        models.append({k:z for k,z in r.items() if k not in ['inputs','epochs_log']})
    table(N/'training_manifest.csv',models)
    heads_=[]
    for arm in ['C4-A','C7-A']+TRAINED+MATCH+['F-Phys432']:
        folder=mdl(arm)
        info=read(folder/'inner.json')
        assert info['n']==432 and info['calibration_key_sha256']==QKEY
        if arm!='F-Phys432':
            assert info['weight_sha256']==sha(folder/'model.safetensors')
        heads_.append(dict(arm=arm,n=432,calibration_key_sha256=QKEY,q05=info['levels']['0.05'],weight=info.get('weight_sha256',''),
                   sha=sha(folder/'inner.json'),source='archive' if arm in BASE else 'fresh'))
    table(N/'calibration.csv',heads_)
    for arm in ['C4','C7']:
        q,z=[read(mdl(arm+'-'+i)/'training.json') for i in ['MATCH','8']]
        assert q['steps']==z['steps'] and q['external']==z['external'] and q['development']==z['development']
def dev_lock():
    manifests()
    files=[N/'calibration.csv',N/'training_manifest.csv',N/'coverage.csv',N/'world_inputs.csv',N/'prefixes.csv',
           N/'latency.csv',N/'timing/timing_lock.json',L/'fit.json',L/'turn.json',N/'cpu_e5.env',H/'log/cpu_freeze.txt',
           C/'D1.json',C/'D81/manifest.json',KIT/'reference/test_grid.csv.gz',KIT/'refine-logs/EXPERIMENT_PLAN.md',
           Path(gate.__file__),OUT/'choices.json',OUT/'latency.csv',OUT/'final_lock.json',M/'F-Phys432/inner.json',
           *[P/f for f in ('study_config.py','prepare_data.py','run03_service.py','scoring.py','run03_eval.py','calibrate.py','develop.py','train_scaled.py','timing.py','paired.py')],
           *[mdl(a)/f for a in ALL[3:]+MATCH for f in ('inner.json','model.safetensors','training.json')],
           *[old_path(a)/f for a in BASE for f in ('tune_scores.csv','check.csv','check_groups.csv')],
           *[E/z/'results'/f for z in OLD.values() for f in ('choice_lock.json','test_lock.json')]]
    return frozen(L/'development.json',dict(arms=TRAINED,grid=GRID,clocks=CLOCKS,files=signed(files),splits=SPLITS,eta=sha(N/'ETA.md')))
def jobs_for(stage,a,mode,scale,version):
    start,n=SPLITS[stage]
    return [select(stage,a,g,s,mode,'NA' if mode=='OPEN' else 'HIST',scale,version) for s in range(start,start+n) for g in PANELS]
def collect(jobs):
    out=[]
    for job in jobs:
        o=receipt(job)
        out.extend(dict(arm=job['arm'],source='new',seed=job['seed'],panel=job['panel'],mode=job['mode'],**s,version=job['version']) for s in o['scores'])
    return out
def decision(data):
    grouped=defaultdict(dict)
    for r in data:
        k=(r['scale'],r['panel'],r['mode']);j=r['seed']
        assert j not in grouped[k] and k[0] in GRID and k[1] in PANELS
        grouped[k][j]=gate.parse(r)
    assert all(set(part)==set(range(9623100,9623164)) for part in grouped.values())
    op={};edf={}
    for scale in GRID:
        (x,r),(y,s)=[gate.aggregate(grouped[scale,p,'OPEN']) for p in PANELS]
        op[scale]=((x+y)/2,max(r,s))
        if (scale,'M8','EDF') in grouped:
            edf[scale]=max(gate.aggregate(grouped[scale,p,'EDF'])[1] for p in PANELS)
    return gate.decide(op,edf)
def tune(version):
    choices={a:old_choice(a) for a in BASE}
    records=list(old_scores('TUNE'))
    for a in BASE:
        assert SCALES[a]==choices[a]['scale']
    for a in TRAINED:
        jobs=jobs_for('TUNE',a,'OPEN',1.,version)
        dispatch(jobs,'TUNE OPEN '+a)
        data=collect(jobs)
        for i in range(10):
            choice=decision(data)
            if not choice['request']:break
            for scale in choice['request']:
                jobs=jobs_for('TUNE',a,'EDF',scale,version)
                dispatch(jobs,f'TUNE EDF {a} {scale}')
                data.extend(collect(jobs))
        assert not choice['request'] and choice['scale'] in GRID
        records.extend(data)
        choices[a]=choice
        table(R/f'tune_{a}.csv',data)
        frozen(L/f'selected_{a}.json',dict(version=version,choice=choice,data=sha(R/f'tune_{a}.csv')))
    table(N/'tune.csv',records)
    return frozen(N/'choice_lock.json',dict(version=version,tune=sha(N/'tune.csv'),choices=choices))
def qualify(records,choices):
    results=[];qualified={}
    for a in ALL:
        passed=[]
        for g in PANELS:
            for mode in ['OPEN','EDF']:
                data=sorted([r for r in records if (r['arm'],r['panel'],r['mode'])==(a,g,mode)],key=lambda r:r['seed'])
                assert [x['seed'] for x in data]==list(range(9623200,9623264))
                assert all(x['eligible']==x['issued']==803 and x['scale']==choices[a]['scale'] for x in data)
                risk,up=paired.risk([r['events'] for r in data],[r['eligible'] for r in data])
                ok=int(np.isfinite(up) and up<=.015)
                if a in BASE:
                    key=a.split('-')[0]+'.849.32x32'
                    old,=[x for x in rows(old_path(a)/'check_groups.csv') if (x['scale_key'],x['panel'],x['mode'])==(key,g,mode)]
                    assert ok==int(old['passed']) and abs(up-float(old['upper95']))<1e-14
                results.append(dict(arm=a,panel=g,mode=mode,risk=risk,upper95=up if np.isfinite(up) else '',uncertain=int(not np.isfinite(up)),passed=ok))
                passed.append(ok)
        qualified[a]=dict(tune_ok=int(choices[a]['tune_ok']),check_ok=int(all(passed)),risk_ok=int(all(passed) and choices[a]['tune_ok']))
    table(N/'check_groups.csv',results)
    return qualified
def check(version):
    choices=read(N/'choice_lock.json')['choices']
    data=list(old_scores('CHECK'))
    for a in TRAINED:
        jobs=[j for mode in ['OPEN','EDF'] for j in jobs_for('CHECK',a,mode,choices[a]['scale'],version)]
        dispatch(jobs,'CHECK '+a);data.extend(collect(jobs))
    table(N/'check.csv',data)
    return qualify(data,choices)
def lock_test(qualified):
    assert len(rows(N/'check.csv'))==3840
    dev=read(L/'development.json')
    for p,h in dev['files'].items():assert sha(p)==h,p
    scales={a:c['scale'] for a,c in read(N/'choice_lock.json')['choices'].items()}
    local={r['arm']:float(r['P95_ms'])/1000 for r in rows(N/'latency.csv')}
    assert set(scales)==set(ALL) and set(local)==set(CORE) and min(local.values())>0
    paths=[L/'development.json',N/'choice_lock.json',N/'tune.csv',N/'check.csv',N/'check_groups.csv',N/'fit_diagnostics.csv',*sorted(P.glob('*.py'))]
    for k in ['report.py','test_matrix.py','audit.py','figures.py']:assert (P/k).is_file()
    obj=dict(sel='TUNE only',scales=scales,qualified=qualified,local=local,hist=CLOCKS,grid=GRID,
             bootstrap=dict(seed=paired.SEED,reps=paired.B,method='paired basic',unit='mother seed'),
             dev=dev,files=signed(paths),stage_1=48,total=19584,primary=['C4-81','C7-81'])
    h=frozen(N/'test_lock.json',obj)
    write(L/'test_lock.sha256',(h+'\n').encode())
    return h
if __name__=='__main__':
    ver=dev_lock()
    fit_diagnostics(ver)
    chosen=tune(ver)
    qualified=check(chosen)
    print('TEST signature',lock_test(qualified))
