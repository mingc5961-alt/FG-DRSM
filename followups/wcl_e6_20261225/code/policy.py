"""Six targets with four risk gates. No throughput, actual test outcomes or adaptive re-selection enter tuning."""
from evaluate import *
import stats
def active():
    q=qmap('TUNE')
    return [a for a in ARMS if a in SIMPLE or a in q]
def key(a,t):return f'{a}@{t:g}'
def old():
    # Reuse verified upstream EDF only if clocks, protocol, scales and sufficient counts match.
    saved={}
    for phase,folder in [('TUNE','edf'),('CHECK','CHECK')]:
        for g,s in itertools.product(P,DATA[phase]):
            for f in sorted((E/folder).glob(f'{g}-{s}-849-EDF-F*.json')):
                assert sha(f)==read(Path(str(f)+'.sha'))
                for x in read(f):
                    assert (x['panel'],x['seed'],x['budget'],x['arm'],x['mode'],x['split'],x['N'])==(g,s,849,'F','EDF',phase,803)
                    assert abs(x['delay_ms']/1000-C['F.32x32'])<1e-10
                    a=x['alpha'];j=(phase,g,s,'F',a)
                    assert j not in saved
                    saved[j]=dict(phase=phase,panel=g,seed=s,arm='F',alpha=a,mode='EDF',origin='E5',**{k:x[k] for k in ['N','events','T','D','L','U','O','zero']})
    assert sum(j[0]=='TUNE' for j in saved)==4480
    for f in (R/'results/units/tunee').glob('*.json'):
        y=read(f);x=y['data']
        if x['arm'] not in ('SEL','NOE'):continue
        assert digest(x)==y['digest'] and x['issued']==x['eligible']==803 and abs(x['delay_s']-C['F.32x32'])<1e-10
        g,s,a,k=x['panel'],x['seed'],x['arm'],x['alpha']
        assert x['budget']==849 and x['mode']=='EDF' and s in DATA['TUNE']
        saved['TUNE',g,s,a,k]=dict(phase='TUNE',panel=g,seed=s,arm=a,alpha=k,mode='EDF',origin='E13',N=803,T=x['effective'],events=x['events'])
    return saved
def results_for(phase,configs,source):
    jobs=[(phase,g,s,a,k) for a,k in sorted(configs) for s in DATA[phase] for g in P]
    fresh=[j for j in jobs if j not in source]
    rows=batch(phase+'_EDF',edf_job,fresh)
    ready=dict(zip(fresh,rows))
    out=[source[j] if j in source else ready[j] for j in jobs]
    log(phase,'EDF required',len(jobs),'prior records',len(jobs)-len(fresh))
    return out
def score_open(phase,points):
    for j in oj(phase):
        z=get_open(*j);_,g,s=j
        for a,k in sorted(points):
            yield dict(phase=phase,panel=g,seed=s,arm=a,alpha=k,mode='OPEN',origin='E6',**summary(z,a,k))
def grouped(rows):
    data=defaultdict(dict)
    for r in rows:
        m=(r['arm'],r['alpha'],r['panel'],r['mode']);sid=r['seed']
        assert sid not in data[m] and r['N']==803
        data[m][sid]=r
    return {k:[r[s] for s in sorted(r)] for k,r in data.items()}
def mean(rows,k,mul=1):
    assert len(rows)==64 and {r['seed'] for r in rows}==set(DATA['TUNE'])
    return mul*sum(r[k] for r in rows)/sum(r['N'] for r in rows)
def tune():
    setup()
    opts=active();source=old()
    batch('TUNE_OPEN',open_job,oj('TUNE'))
    op=list(score_open('TUNE',list(itertools.product(opts,GRID))))
    assert len(op)==len(opts)*35*128
    prior={(r['arm'],r['panel'],int(r['seed']),float(r['alpha'])):r for r in v.rows(R/'results/tune-open.csv') if r['arm'] in ('F','SEL','NOE')}
    matched=0
    for r in op:
        k=r['arm'],r['panel'],r['seed'],r['alpha']
        if k in prior:
            oldrow=prior[k]
            assert int(oldrow['events'])==r['events'] and abs(float(oldrow['effective'])-r['T'])<1e-6
            r.update(T=float(oldrow['effective']),events=int(oldrow['events']),origin='E13+E6')
            matched+=1
    assert matched==13440
    table(res/'tune_open.csv',op)
    pool=grouped(op);choices={};audit=[];paths={};tried={};edf_rows=[]
    for cap,a in itertools.product(CAPS,ARMS):
        name=key(a,cap);threshold=.8*cap;lst=[]
        choices[name]=dict(cap=cap,arm=a,status='no_feasible' if a in opts else 'no_calibration',alpha=None)
        if a not in opts:continue
        for k in GRID:
            groups=[pool[a,k,g,'OPEN'] for g in P]
            val=sum(mean(x,'T') for x in groups)/2;rmax=max(mean(x,'events',100) for x in groups)
            r=dict(arm=a,cap=cap,alpha=k,T=val,open_max=rmax,edf_max=None,worst=None,status='open_failed')
            audit.append(r)
            if rmax<=threshold:
                r['status']='lower_T';lst.append(r)
        paths[name]=sorted(lst,key=lambda x:(-x['T'],x['alpha']))
    while any(paths.values()):
        ties={}
        for name,lst in paths.items():
            if lst:
                ties[name]=[];top=lst[0]['T']
                while lst and abs(lst[0]['T']-top)<1e-12:ties[name].append(lst.pop(0))
        need={(r['arm'],r['alpha']) for block in ties.values() for r in block}-set(tried)
        fresh=results_for('TUNE',need,source)
        edf_rows.extend(fresh)
        groups=grouped(fresh)
        for a,k in need:
            tried[a,k]=max(mean(groups[a,k,g,'EDF'],'events',100) for g in P)
        for name,block in ties.items():
            good=[]
            for r in block:
                r['edf_max']=tried[r['arm'],r['alpha']];r['worst']=max(r['open_max'],r['edf_max'])
                if r['worst']<=r['cap']*.8:r['status']='eligible_tie';good.append(r)
                else:r['status']='edf_failed'
            if good:
                best=min(good,key=lambda x:(x['worst'],x['alpha']))
                best['status']='chosen';choices[name]=best.copy();paths[name]=[]
        table(res/'tune_path.csv',audit)
    table(res/'tune_edf.csv',edf_rows);table(res/'choices.csv',choices.values())
    assert len(choices)==42
    rec=read(R/'results/choices.lock.json')['selected']['849']
    for a in ('F','SEL','NOE'):assert choices[key(a,1.5)]['alpha']==rec[a]
    seal(cfg/'choices.lock.json',dict(cal=sha(cfg/'cal.lock.json'),choices=choices,matched=matched,design=sha(base/'design.lock.json')))
    log('all caps frozen',len(choices),'unique EDF trials',len(tried))
def qualify(phase,which):
    setup()
    assert phase=='CHECK' or which in ('primary','scan')
    name='check' if phase=='CHECK' else which
    locked=read(cfg/'choices.lock.json')['choices']
    test=phase=='TEST'
    if test:
        assert read(cfg/'worlds.lock.json')['check']==sha(cfg/'check.lock.json')
        checked=read(cfg/'check.lock.json')['eligibility']
        locked={k:x for k,x in locked.items() if (x['cap']==1.5)==(which=='primary')}
    def permitted(k):return not test or checked[k]['status']=='qualified'
    pts={(x['arm'],x['alpha']) for k,x in locked.items() if x['alpha'] is not None and permitted(k)}
    if pts:batch(phase+'_OPEN',open_job,oj(phase))
    op=list(score_open(phase,pts)) if pts else []
    source=old() if not test else {}
    if which=='scan':
        for x in v.rows(res/'primary_seeds.csv'):
            if x['mode']=='EDF':
                r={k:(int(vv) if k in ('seed','N','events','zero') else float(vv) if k in ['D','O','U','L','T','alpha','available_n','matched','attempt','fallback'] else vv) for k,vv in x.items() if vv!=''}
                source[phase,r['panel'],r['seed'],r['arm'],r['alpha']]=r
    ed=results_for(phase,pts,source)
    rr=op+ed;by=grouped(rr)
    assert len(rr)==len(pts)*len(DATA[phase])*4
    table(res/(name+'_seeds.csv'),rr)
    details=[];eligible={};cache_stats={}
    for k,x in locked.items():
        a=x['arm'];t=x['cap'];alpha=x['alpha']
        status=x['status'] if alpha is None else 'check_'+checked[k]['status'] if test and not permitted(k) else None
        row=dict(cap=t,arm=a,alpha=alpha,status=status)
        if status is None:
            upper=[];risks=[];uncertain=False
            for g,m in itertools.product(P,('OPEN','EDF')):
                pt=(a,alpha,g,m);data=by[pt]
                assert [u['seed'] for u in data]==list(DATA[phase])
                if pt not in cache_stats:cache_stats[pt]=stats.absolute(data,20261220 if test else 20261213)
                z=cache_stats[pt];risks.append(z['R'])
                if z['R_upper'] is not None:upper.append(z['R_upper'])
                unc=z['R_uncertain'] or z['events']==0
                uncertain|=unc
                details.append(dict(phase=phase,cap=t,arm=a,alpha=alpha,panel=g,mode=m,**z,cell='uncertain' if unc else 'pass' if max(z['R'],z['R_upper'])<=t else 'fail'))
            fail=max(risks+upper)>t
            row.update(worst_risk=max(risks),worst_upper=max(upper) if len(upper)==4 else None,
                status='risk_failed' if fail else 'uncertain' if uncertain else 'qualified')
        eligible[k]=row
    table(res/(name+'_cells.csv'),details);table(res/(name+'_qualification.csv'),eligible.values())
    seal(cfg/(name+'.lock.json'),dict(eligibility=eligible,choices=sha(cfg/'choices.lock.json'),seeds=sha(res/(name+'_seeds.csv')),cells=sha(res/(name+'_cells.csv'))))
    log(name,'outcomes',dict(Counter(r['status'] for r in eligible.values())))
