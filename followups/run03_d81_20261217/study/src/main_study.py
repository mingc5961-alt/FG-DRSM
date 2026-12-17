"""Reduced primary comparison requested before any new model could access TUNE, CHECK or TEST."""
from test_matrix import *
import audit,develop as dev
from extract_tables import extract
ARMS=['F','C4-81','C7-81']
NETS=ARMS[1:]
audit.WITH_PHYS432=False
def study():
    s=read(L/'main_design.json')
    assert s['start']==9624000 and s['pairs'] in (48,192) and s['arms']==ARMS and s['clocks']==['NA','HIST']
    assert s['workers'] in (8,10,11) and s['test_count']==s['pairs']*12
    return s
def progress(msg):
    line='- '+v.now()+' '+msg
    print(line,flush=True)
    with (N/'EXPERIMENT_TRACKER.md').open('a') as f:print(line,file=f)
def manifests():
    training=[];cal=[]
    for a,steps in zip(NETS,[166016,41472]):
        path=mdl(a);m=read(path/'training.json')
        assert (m['arm'],m['steps'],m['external'],m['batch'],m['seed'],m['precision'],m['tf32'])==(a,steps,1327104,32,12072026,'float32',False)
        assert m['device']=='Quadro RTX 6000' and m['weight_sha256']==sha(path/'model.safetensors')
        assert digest(read(path/'config.json'))==m['key'] and len(m['reload_sha'])==64
        for f,h in m['inputs'].items():assert sha(f)==h
        z=np.load(path/'steps_epoch_n_loss_grad.npy')
        assert np.isfinite(z).all() and len(z)==steps and z[:,1].sum()==m['epochs']*m['train_size']
        if a=='C7-81':assert m['tensor_count']==4 and m['trainable']==36096 and m['adapter_max_change']>0
        training.append({k:t for k,t in m.items() if k not in ('inputs','epochs_log')})
        q=read(path/'inner.json')
        assert q['weight_sha256']==m['weight_sha256'] and q['calibration_key_sha256']==QKEY and q['n']==432
        cal.append(dict(arm=a,n=432,q05=q['levels']['0.05'],calibration_key_sha256=QKEY,weight=m['weight_sha256'],sha=sha(path/'inner.json')))
    table(N/'training_manifest.csv',training);table(N/'calibration.csv',cal)
def tune_arm(arm):
    assert arm in NETS
    weights=[mdl(arm)/f for f in ['model.safetensors','config.json','training.json','inner.json']]
    info=read(weights[2]);cal=read(weights[3])
    assert info['arm']==arm and sha(weights[0])==info['weight_sha256']==cal['weight_sha256']
    assert info['external']==1327104 and info['steps']=={'C4-81':166016,'C7-81':41472}[arm]
    assert cal['n']==432 and cal['calibration_key_sha256']==QKEY
    files=[*weights,L/'main_design.json',L/'turn.json',N/'world_inputs.csv',N/'cpu_e5.env',N/'check_worlds.py',H/'log/cpu_freeze.txt',
        C/'D1.json',C/'D81/manifest.json',Path(dev.gate.__file__),OUT/'final_lock.json',E/OLD[arm[:2]]/'results/test_lock.json',
        *[OUT/'code'/f for f in ['simulation.py','heads.py','binding.py','ledger.py','v2_common.py']],
        *[P/f for f in ['develop.py','scoring.py','main_study.py','study_config.py','run03_eval.py','run03_service.py','calibrate.py']]]
    version=frozen(L/f'tune_inputs_{arm}.json',dict(arm=arm,files=signed(files),grid=GRID,clock=CLOCKS[arm[:2]],splits=SPLITS))
    count=10 if arm=='C4-81' else study()['workers']
    jobs=dev.jobs_for('TUNE',arm,'OPEN',1.,version)
    dispatch(jobs,'TUNE OPEN '+arm,count)
    data=dev.collect(jobs)
    for i in range(10):
        choice=dev.decision(data)
        if not choice['request']:break
        for scale in choice['request']:
            jobs=dev.jobs_for('TUNE',arm,'EDF',scale,version)
            dispatch(jobs,f'TUNE EDF {arm} {scale}',count)
            data.extend(dev.collect(jobs))
    assert not choice['request'] and choice['scale'] in GRID
    table(R/f'tune_{arm}.csv',data)
    frozen(L/f'selected_{arm}.json',dict(version=version,choice=choice,data=sha(R/f'tune_{arm}.csv')))
    progress(f'09 {arm} 完成 TUNE，独立选择已锁定。')
def design_lock():
    manifests()
    config=study()
    for p,h in read(L/'fit.json')['inputs'].items():assert sha(p)==h
    for p,h in read(C/'D1.json')['files'].items():assert sha(p)==h
    for p,h in read(C/'D81/manifest.json')['files'].items():assert sha(C/'D81'/p)==h
    originals=[OUT/'code'/f for f in ['binding.py','ledger.py','simulation.py','heads.py','v2_common.py','sources.py']]
    for p in originals[:5]:assert sha(p)==sha(E/'C7/src/main/code'/p.name)
    files=[*[L/f'tune_inputs_{a}.json' for a in NETS],*[L/f'selected_{a}.json' for a in NETS],L/'main_design.json',L/'fit.json',L/'turn.json',C/'D1.json',C/'D81/manifest.json',N/'cpu_e5.env',N/'check_worlds.py',
      N/'calibration.csv',N/'training_manifest.csv',N/'coverage.csv',N/'world_inputs.csv',N/'prefixes.csv',N/'train_freeze.txt',
      H/'log/cpu_freeze.txt',KIT/'reference/test_grid.csv.gz',KIT/'refine-logs/EXPERIMENT_PLAN.md',KIT/'tools/donor_windows.py',
      Path(dev.gate.__file__),OUT/'choices.json',OUT/'latency.csv',OUT/'final_lock.json',E/'C7/results/test_by_seed.csv',*originals,
      *[P/f for f in ('study_config.py','prepare_data.py','run03_service.py','scoring.py','run03_eval.py','calibrate.py','develop.py',
                       'main_study.py','train_scaled.py','paired.py','audit.py','test_matrix.py')],
      *[mdl(a)/f for a in NETS for f in ('inner.json','model.safetensors','training.json','config.json','steps_epoch_n_loss_grad.npy')],
      *[OUT/f for f in ('tune_scores.csv','check.csv','check_groups.csv')],*[E/z/'results/test_lock.json' for z in OLD.values()],
      *[V6/f for f in ('gpu_models.py','foundation_service.py','deep_replay.py','deep_training.py')]]
    return frozen(L/'development.json',dict(design=config,grid=GRID,clocks=CLOCKS,files=signed(files),splits=SPLITS))
def develop():
    version=design_lock();n=study()['workers']
    # Reuse the frozen TUNE selection rule on the two preregistered models only.
    def dispatch_main(jobs,title):dispatch(jobs,'main '+title,n)
    def archived(stage):return [r for r in dev.old_scores(stage) if r['arm']=='F']
    choices={'F':dev.old_choice('F')};records=archived('TUNE')
    assert choices['F']['scale']==SCALES['F']
    for a in NETS:
        sel=read(L/f'selected_{a}.json')
        path=L/f'tune_inputs_{a}.json'
        assert sha(path)==sel['version'] and sha(R/f'tune_{a}.csv')==sel['data']
        for p,h in read(path)['files'].items():assert sha(p)==h
        data=rows(R/f'tune_{a}.csv')
        for row in data:
            for key in ['seed','events','eligible','issued']:row[key]=int(row[key])
            for key in ['scale','effective']:row[key]=float(row[key])
            assert row['arm']==a and row['version']==sha(path)
        assert dev.decision(data)==sel['choice']
        records.extend(data);choices[a]=sel['choice']
    table(N/'tune.csv',records)
    qualify=bind(dev.qualify,ALL=ARMS,BASE=['F'])
    validate=bind(dev.check,BASE=['F'],TRAINED=NETS,old_scores=archived,dispatch=dispatch_main,qualify=qualify)
    stamp=frozen(N/'choice_lock.json',dict(version=version,tune=sha(N/'tune.csv'),choices=choices))
    progress('09 TUNE 完成，choice_lock.json 固定三方案倍率。CHECK 启动。')
    eligible=validate(stamp)
    assert len(rows(N/'check.csv'))==768
    old=read(L/'development.json')
    for f,h in old['files'].items():assert sha(f)==h,f
    scales={a:c['scale'] for a,c in read(N/'choice_lock.json')['choices'].items()}
    assert set(scales)==set(eligible)==set(ARMS) and scales['F']==SCALES['F']
    paths=[L/'development.json',N/'choice_lock.json',N/'tune.csv',N/'check.csv',N/'check_groups.csv',*sorted(P.glob('*.py'))]
    assert all((P/f).exists() for f in ['main_analysis.py','main_report.py','main_figures.py'])
    s=study()
    data=dict(arms=ARMS,scales=scales,qualified=eligible,grid=GRID,local={},hist=CLOCKS,dev=old,files=signed(paths),
       stage_1=48,total=s['test_count'],primary=NETS,bootstrap=dict(seed=20261213,replicates=10000,method='paired basic',unit='mother seed'))
    signature=frozen(N/'test_lock.json',data)
    write(L/'test_lock.sha256',(signature+'\n').encode())
    progress('09 CHECK 完成。TEST 签名 '+signature+'。不因风险结果改变模型或倍率。')
def signed_test():
    lock=read(N/'test_lock.json')
    ver=sha(N/'test_lock.json')
    assert ver==(L/'test_lock.sha256').read_text().strip()
    for f,h in {**lock['dev']['files'],**lock['files']}.items():assert sha(f)==h,f
    assert lock['dev']['design']==study() and lock['grid']==GRID and lock['hist']==CLOCKS
    return lock,ver
def plan_main(lock,ver):
    s=study()
    jobs=[select('TEST',a,g,k,m,c,lock['scales'][a],ver) for a,g,k,m,c in testgrid()
          if a in ARMS and c in s['clocks'] and k<s['start']+s['pairs']]
    assert len(jobs)==s['test_count']==len({location(j)[0] for j in jobs})
    return jobs
def histories(idx,filename):
    _,records=ck.ref_files(E)
    lookup={(r['panel'],int(r['seed'])):r for r in records if r['arm']=='F'}
    out=[]
    for z in idx:
        if z['clock']!='HIST' or z['arm']!='F':continue
        orig=lookup[z['panel'],z['seed']]
        new=dict(z,budget='849',delay_s=z['delay_ms']/1000)
        bad=ck.test_values(new,orig,orig.keys())
        out.append(dict(panel=z['panel'],seed=z['seed'],arm='F',matched=int(not bad),mismatch=','.join(bad),
            archive_task=orig['task_id'],**{f+'_match':int(str(new[f])==orig[f]) for f in ['world','prefix_hash','centers','events','issued','eligible']},
            **{f+'_delta':float(new[f])-float(orig[f]) for f in ['effective','mbps','min_user','delay_s','scale']}))
    table(filename,out)
    assert len(out)==len(idx)//6 and all(r['matched'] for r in out)
def verify_subset(idx,jobs,lock):
    keys='arm panel seed mode clock'.split()
    key=lambda r:tuple(str(r[k]) for k in keys)
    by_key={key(j):j for j in jobs}
    assert len(idx)==len(by_key)==len(jobs) and {key(r) for r in idx}==set(by_key)
    worlds={};prefix={}
    for x in idx:
        job=by_key[key(x)];pair=(x['panel'],x['seed'])
        assert x['status']=='OK' and x['version']==job['version'] and x['stage']=='TEST'
        assert x['opportunities']==849 and x['censored']==46 and x['issued']==x['eligible']==803
        assert x['scale']==lock['scales'][x['arm']] and x['delay_ms']==job['seconds']*1000
        assert 0<=x['effective']<=8030 and 0<=x['events']<=803 and all(len(x[k])==64 for k in ['world','prefix_hash','centers','life_hash'])
        assert worlds.setdefault(pair,x['world'])==x['world']
        if x['mode']=='OPEN':assert x['mbps'] is None and prefix.setdefault(pair,x['prefix_hash'])==x['prefix_hash']
        else:assert 0<=x['min_user']<=x['mbps'] and np.isfinite(x['mbps'])
    assert len(prefix)==len(worlds)==len(jobs)//6
def test():
    lock,ver=signed_test()
    jobs=plan_main(lock,ver);n=study()['workers']
    for first,tag in [(True,'first48'),(False,'remaining144')]:
        subset=[j for j in jobs if (j['seed']<9624048)==first]
        if not subset:continue
        signed_test()
        for clock in ('NA','HIST'):
            for a in ARMS:
                dispatch([j for j in subset if j['clock']==clock and j['arm']==a],f'{tag} {clock} {a}',n)
        audit_batch(subset,n)
        idx=[index_row(j,lock) for j in subset]
        verify_subset(idx,subset,lock)
        table(R/(tag+'_index.csv'),idx)
        histories(idx,R/(tag+'_regression.csv'))
        frozen(L/(tag+'.json'),dict(version=ver,n=len(idx),index_sha=sha(R/(tag+'_index.csv')),regression_sha=sha(R/(tag+'_regression.csv'))))
        progress(f'10、11 {tag} 完整性验证通过，{len(idx)} 格。')
    signed_test()
    idx=[index_row(j,lock,True) for j in jobs]
    verify_subset(idx,jobs,lock)
    table(R/'test_index.csv',idx);histories(idx,N/'history_regression.csv')
    frozen(L/'test_complete.json',dict(version=ver,history=sha(N/'history_regression.csv'),index=sha(R/'test_index.csv'),n=len(idx)))
def tables():
    lock,ver=signed_test()
    jobs=plan_main(lock,ver)
    assert read(L/'test_complete.json')['n']==len(jobs)
    extract(lock,ver,jobs)
if __name__=='__main__':
    if sys.argv[1]=='tune':tune_arm(sys.argv[2])
    else:{'develop':develop,'test':test,'tables':tables}[sys.argv[1]]()
