from simulation import *
from development import row
from wcl_inference import weights,estimate,test
from concurrent.futures import ProcessPoolExecutor
import itertools,time,datetime,traceback
from timing import native
CORE=['F','Q','K','CQR']
METHODS=CORE+['DQ','CM','ZB','KS','NM']
GRIDS={m:[.25,.4,.55,.7,.8,.9,1.,1.15,1.4] for m in METHODS}
GRIDS['Q']=[.04,.08,.12,.18,.25,.35,.5,.7,1.]
def store(f,a):
    f.parent.mkdir(exist_ok=True,parents=True)
    tmp=f.with_suffix(f'.{os.getpid()}.tmp')
    tmp.write_text(json.dumps(a,default=native,allow_nan=False,indent=1))
    tmp.replace(f)
def lock(name,paths,contents):
    f=D/name
    meta=dict(files={str(v.relative_to(D)):sha(v) for v in paths},config=contents)
    if f.exists():
        a=json.loads(f.read_bytes())
        if a['files']!=meta['files'] or a['config']!=meta['config']:raise ValueError('Lock mismatch '+str(f))
    else:store(f,dict(**meta,utc=datetime.datetime.now(datetime.timezone.utc).isoformat()))
    return sha(f)
def settings(m,b,g,target,mode):
    return dict(row(m,g,b),target_pct=target,mode='CLOSED' if mode=='EDF' else 'OPEN',schedule=mode,delay='P95' if mode=='EDF' else 'NA',
                aperture='32x32',amc='ARCHIVE',pilot='ARCHIVE',load_mbps='650',shift='NONE')
def devjob(job):
    phase,version,m,b,g,target,seed,scales=job
    f=D/phase/version/f'{seed}_{g}_{b}_{m}_{target}.json'
    if f.exists():return json.loads(f.read_bytes())
    result=[]
    for mode in ['OPEN','EDF']:
        r=settings(m,b,g,target,mode)
        if mode=='OPEN':
            a,events,_=run(r,seed,1.)
            life=np.array([e['L'] for e in events if 'L' in e]);base=np.array([e['d'] for e in events if 'L' in e])
        for factor in scales:
            if mode=='EDF':
                a,_,_=run(r,seed,factor)
                a={k:a[k] for k in ('events','issued','effective','eligible','mbps')}
            else:
                a=summary(life,np.minimum(10,np.floor(base*factor*50+1e-8)/50),len(base))
            result.append(dict(**a,method=m,budget=b,panel=g,target=target,seed=seed,mode=mode,scale=factor))
    store(f,result)
    return result
def tasks(phase,version,choices=None):
    start=9613100 if phase=='tune' else 9613200
    for seed,g,m in itertools.product(range(start,start+64),['R16','M8'],METHODS):
        for b in ([849,433] if m in CORE and phase=='tune' else [849]):
            for target in (['1.5','1','2','5'] if m in CORE and b==849 and (phase!='tune' or m=='Q') else ['1.5']):
                yield phase,version,m,b,g,target,seed,GRIDS[m] if choices is None else [choices[m,target]]
def collect(phase,version,choices=None):
    jobs=list(tasks(phase,version,choices))
    p.warm()
    with ProcessPoolExecutor(int(os.getenv('WCL_WORKERS','8'))) as pool:
        rows=[]
        for i,res in enumerate(pool.map(devjob,jobs),1):
            rows.extend(res)
            if i%10==0:print(phase,i,len(jobs),flush=True)
    data=pd.DataFrame(rows)
    data.to_csv(D/(phase+'.csv.gz'),index=False)
    return data
def select(a):
    rows=[]
    for m in METHODS:
        domains=[('DEFAULT',849)]+(list(itertools.product(['R16','M8'],[433,849])) if m in CORE else [])
        for scene,b in domains:
            for t in (['1.5','1','2','5'] if m in CORE and scene=='DEFAULT' else ['1.5']):
                z=a[(a.budget==b)&(a.method==m)&(a.target==(t if m=='Q' else '1.5'))]
                if scene!='DEFAULT':z=z[z.panel==scene]
                g=z.groupby(['scale','panel','mode'])
                assert (g.size()==64).all() and len(g)==len(GRIDS[m])*(4 if scene=='DEFAULT' else 2)
                tab=g[['events','issued','effective','eligible']].sum().reset_index()
                tab['risk']=tab.events/tab.issued;tab['T']=tab.effective/tab.eligible
                scores=tab.groupby('scale').risk.max().to_frame()
                scores['T']=tab[tab['mode']=='OPEN'].groupby('scale')['T'].mean()
                good=scores[scores.risk<=float(t)*.008]
                ok=len(good)>0
                best=(good.reset_index().sort_values(['T','risk','scale'],ascending=[False,True,True]) if ok else
                      scores.reset_index().sort_values(['risk','scale'])).iloc[0]
                rows.append(dict(method=m,domain=scene,budget=b,target=t,scale=best.scale,qualified=ok,worst=best.risk,open_s=best['T']))
    df=pd.DataFrame(rows);df.to_csv(D/'calibration_choices.csv',index=False)
    return {(r.method,r.target):r.scale for r in df.itertuples() if r.domain=='DEFAULT'}
def check(a):
    rows=[];w=weights(64)
    for key,z in a.groupby(['method','panel','mode','target']):
        z=z.sort_values('seed')
        assert len(z)==z.seed.nunique()==64
        rec=test(estimate(w,z.events,z.issued),float(key[-1])/100,False)
        rows.append(dict(zip(['method','panel','mode','target'],key),**rec,passed=not rec['uncertain'] and rec['upper95']<=rec['margin']))
    pd.DataFrame(rows).to_csv(D/'risk_and_calibration.csv',index=False)
    from scipy.stats import norm
    rate=(norm.ppf(.995)+norm.ppf(.90))/np.sqrt(192)
    a=a[a.target=='1.5'].copy();a['T']=a.effective/a.eligible;a['risk']=a.events/a.issued
    rows=[]
    for (g,mode),z in a.groupby(['panel','mode']):
        for x in ['F','Q']:
            for metric in (['T','risk'] if mode=='OPEN' else ['mbps','risk']):
                vals=z.pivot(index='seed',columns='method',values=metric)
                sd=(vals[x]-vals.K).std()
                rows.append(dict(panel=g,mode=mode,method=x,metric=metric,sd=sd,mde192=rate*sd))
    pd.DataFrame(rows).to_csv(D/'precision.csv',index=False)
def main():
    code=sorted(D.glob('*.py'))+[D/'fit/trees.joblib',D/'fit_lock.json',D/'latency.csv',D/'day_map.csv',D/'tasks.csv']+sorted((D/'latency').glob('*.npz'))
    v=lock('tune_lock.json',code,GRIDS)
    choices=select(collect('tune',v))
    v=lock('calibration_lock.json',code+[D/'calibration_choices.csv'],GRIDS)
    check(collect('calcheck',v,choices))
if __name__=='__main__':main()
