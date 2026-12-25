from evaluate import *
setup()
assert five(np.array([1.,2.]),np.array([.05,.95]),.05)==1.
assert five(np.array([1.]),np.array([1.]),.05)==1.
assert five(np.array([1.,1.]),np.array([.01,.99]),.05)==1.
np.testing.assert_array_equal(quant(np.array([-.1,0,.01999,.02,10.,11.]),1),[0,0,0,.02,10,10])
jobs=oj('dev')
op=batch('DEV_shared',open_job,jobs[:1],1)+batch('DEV_shared',open_job,jobs[1:],16)
# Test determinism of the complete window calculation, plus cache reuse.
if not (cfg/'dev.lock.json').exists():
    z0=get_open(*jobs[0]);z1,_=eventrun('R16',9623000,'OPEN',FIX+SIMPLE,{},.8,True)
    for key in z0:np.testing.assert_array_equal(z0[key],z1[key])
    assert open_job(jobs[0])==op[0]
closed=[(*j,a,k) for j in jobs for a in ARMS for k in ((.7,.8,.9) if j[2]<9623002 else (.8,))]
assert len(closed)==168
ed=batch('DEV_EDF',edf_job,closed)
table(res/'dev_edf.csv',ed)
out=[]
for j in jobs:
    z=get_open(*j)
    for a in FIX+SIMPLE:out.append(dict(panel=j[1],seed=j[2],arm=a,**summary(z,a,.80)))
table(res/'dev_open.csv',out)
for a in ['SHUF','SHUF_E','SHUF_L','DUP']:
    sub=[r for r in out if r['arm']==a]
    matched=sum(r['matched'] for r in sub);attempt=sum(r['attempt'] for r in sub)
    log('dev',a,'replaced',matched,'of',attempt)
    if a=='SHUF':assert matched>0
assert len({(x['seed'],x['panel'],x['arm'],x['alpha']) for x in ed})==168
seal(cfg/'dev.lock.json',dict(methods=sig(),op=digest(op),edf=digest(ed),tasks=232,grid='diagnostic',count=len(out)))
