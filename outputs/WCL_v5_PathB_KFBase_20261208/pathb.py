"""Paired fixed-prefix KF-base comparison. Readers access only listed validation/calibration panels."""
import os, sys, json
from pathlib import Path
OUT = Path(__file__).resolve().parent
PRE = OUT.parent / 'WCL_v5_PreUnseal_Check_20261208'
os.environ['MPLCONFIGDIR'] = str(OUT/'.mplconfig')
sys.path.insert(0, str(PRE))
import workpoints as wp
from panel import m, kf, extrapolate, np, pd
from functools import lru_cache
from types import FunctionType

ref = m.reference()
mf = m.m4
flat = np.ones(21)
arms = ['KF-Base-Blind','KF-PS-Centered','KF-PS-Offset','KF-PS-Profiled']
diag = 'IMM-Base-Blind-flat'
shape_spec = [('mu0',(21,2)), ('base',(21,2,2)), ('anchor',(21,2,2)),
              ('mu_e',(21,2)),('e2',(21,2,2)),('ne',()),('cost',()),
              ('mu_l',(21,2)),('l2',(21,2,2)),('nl',())]
q_kf = json.loads((OUT.parent/'WCL基线初验_20261205/center/source_fit.json').read_bytes())['kf_q']

def files(kind):
    if kind=='cal':
        return sorted(wp.DIR/f'cal-{g}-{seed}-{b}.npz' for b,ss in m.CAL.items() for seed in ss for g in m.SCENES)
    sims=[wp.DIR/f'val-{g}-{seed}-849.npz' for seed in range(819974,819979) for g in m.SCENES]
    return sorted(sims+list(wp.DIR.glob('val-AMOVFLY-*.npz'))+list(wp.DIR.glob('val-IDF_DS-*.npz')))

def source(path):
    kind,scene,unit,budget=path.stem.split('-')
    with np.load(path) as z:
        feats,plan,oldS,anchor=z['feat'],z['plan'],z['ownS'],z['ownA']
        data={k:z[k] for k in ('src','err','key')}
        data['L']=z['geo'][:,-1]
        old_limit=z['kf']
        tscore,uscore=z['time'],z['uid']
    if scene in ('R16','M8'):
        users,paid,ix,*_=wp.sim(scene,int(unit),int(budget),kind=='cal')
        t=np.array([o.t for o in paid]); xyz=np.stack([o.position for o in paid])
    else:
        prefix='field' if scene=='AMOVFLY' else 'idf'
        path_paid=OUT.parent/'IMM主线_Pre2至Pre6_20261207/gate/paths'/f'{prefix}-{scene}-{unit}.npz'
        with np.load(path_paid) as p:
            t,xyz,users,ix=(p[k] for k in ('t','xyz','uid','idx'))
    np.testing.assert_array_equal(uscore,users[ix])
    np.testing.assert_allclose(t[ix],tscore,atol=1e-8,rtol=0)
    predicted,var=extrapolate(t,xyz,users,q_kf)
    predicted,var=predicted[ix],var[ix]
    np.testing.assert_allclose(kf.directional_limit(plan,predicted,var),old_limit,rtol=1e-9,atol=1e-9)
    tok={}; start=0
    for name,shape in shape_spec:
        end=start+int(np.prod(shape,dtype=int))
        tok[name]=feats[:,start:end].reshape((len(plan),)+shape)
        start=end
    assert start==feats.shape[1]
    np.testing.assert_array_equal(anchor,tok['anchor'])
    old_mu,_,old_cov=mf.components(tok,ref.profile,ref.tau)
    old_raw=old_cov+mf.outprod(old_mu)
    tr=lambda a:np.trace(a,axis1=-2,axis2=-1)
    mult=np.divide(tr(oldS),tr(old_raw),out=np.ones(len(plan)*21).reshape(-1,21),where=tr(old_raw)>0)
    np.testing.assert_allclose(oldS,old_raw*mult[...,None,None],atol=1e-13,rtol=1e-8)
    assert np.all((mult>=1-1e-6)&(mult<=4.00001))
    data['imm_base']=tok['base'];data['imm_mu']=tok['mu0']
    uv=mf.direction(predicted)
    dyn=np.maximum(var-var[:,:1],0)/np.linalg.norm(predicted,axis=-1)**2
    tok['base']=(np.eye(2)-mf.outprod(uv))*dyn[...,None,None]
    tok['mu0']=uv-mf.direction(plan)
    np.testing.assert_allclose(tok['mu0'][:,0],0,atol=1e-9)
    tok['base'][:,0]=0
    data.update(tok);data['mult']=mult
    data['unit']=np.repeat(unit,len(plan))
    return data

def subset(z,ix):
    return {k:v[ix] for k,v in z.items()}

def geometry(z,arm,profile,parent):
    token=dict(z)
    offset=(parent if arm==arms[3] else arm)==arms[2]
    if arm==diag:
        token.update(mu0=z['imm_mu'],base=z['imm_base'])
    def moments(t):
        mu,A,S=mf.components(t,profile,ref.tau)
        if offset:return mu,S
        return np.zeros_like(mu),S+mf.outprod(mu)
    pm,P=moments(dict(token,ne=np.zeros_like(z['ne']),nl=np.zeros_like(z['nl'])))
    mu,S=moments(token)
    return pm,P,mu,S*z['mult'][...,None,None],offset

def counts(z,geom,mask):
    pm,P,mu,S,_=geom;A=z['anchor'][mask];er=z['err'][mask]
    p=mf.knot_scores(er,pm[mask],A,P[mask]).max(1)
    r=mf.knot_scores(er,mu[mask],A,S[mask]).max(1)
    return np.sort(p),[np.sort(r[z['src'][mask]==g]) for g in range(4)]

# Reuse the frozen probe interpolation and boundary search verbatim, substituting
# only the 32-facet support test in an isolated function namespace.
def outside32(mu,root,polygon_only=False):
    n,b=mf.hull(32)[:2]
    support=mu@n.T+np.linalg.norm(root.swapaxes(-1,-2)@n.T,axis=-2)
    return (support>b).any(-1)

issue32=FunctionType(mf.issue_values.__code__,dict(mf.issue_values.__globals__,_outside=outside32),
                     'issue32',mf.issue_values.__defaults__)

def issue(z,geo,scores,arm,alpha,exact=False):
    pm,P,mu,S,offset=geo
    triples=[m.parameters(scores[0],s,alpha) for s in scores[1]]
    q0,q1,w=np.array(triples)[z['src']].T
    if arm in (arms[0],diag):w=np.zeros_like(w)
    mix=lambda v:v[:,None,None,None]
    cov=mix((1-w)*q0**2)*P+mix(w*q1**2)*S
    mean=pm*(1-w[:,None,None])+mu*w[:,None,None]
    solve=issue32 if offset and not exact else mf.issue_values
    return solve(mean,z['anchor'],cov,1.)

def main():
    chunks=[source(p) for p in files('cal')]
    cal={k:np.concatenate([v[k] for v in chunks]) for k in chunks[0]}
    _,ix=np.unique(cal['key'],return_index=True)
    cal=subset(cal,ix);assert len(ix)==1440
    rows=[]; choices=[]
    for arm in arms[1:3]:
        geo=geometry(cal,arm,flat,None);d=np.empty(len(ix))
        for seed in np.unique(cal['unit']):
            test=cal['unit']==seed
            scores=counts(cal,geo,~test)
            d[test]=issue(subset(cal,test),tuple(v[test] if isinstance(v,np.ndarray) else v for v in geo),scores,arm,.05)
        risk=float((d>cal['L']+1e-8).mean());use=float(np.minimum(d,cal['L']).mean())
        choices.append((max(0.,risk-.05),-use,arm))
        rows.append(dict(arm=arm,risk_pct=risk*100,use_s=use))
    parent=min(choices)[-1]
    pm,P,*_=geometry(cal,parent,flat,parent)
    qm=mf.knot_scores(cal['err'],pm,cal['anchor'],P)
    med=np.median(qm[:,1:],axis=0)
    profile=np.r_[1.,np.clip(med/max(np.median(med),1e-8),.25,4.)]
    models={}
    for arm in [*arms,diag]:
        prof=profile if arm==arms[3] else flat
        geo=geometry(cal,arm,prof,parent)
        models[arm]=(prof,counts(cal,geo,np.ones(len(ix),bool)))
    fit=dict(n=len(ix),kf_q=q_kf,profile_parent=parent,profile=profile.tolist(),folds=rows,
             cal_keys_sha256=wp.hashlib.sha256(cal['key'].tobytes()).hexdigest(),
             params={arm:{str(a):[m.parameters(scores[0],s,a) for s in scores[1]] for a in m.ALPHAS}
                     for arm,(_,scores) in models.items()})
    (OUT/'fit.json').write_text(json.dumps(fit,indent=2),encoding='utf8')
    holds=OUT/'holds';holds.mkdir(exist_ok=True); audit=[]
    for p in files('val'):
        z=source(p)
        with np.load(PRE/'holds'/p.name) as paired:
            for k in ('key','L'):np.testing.assert_array_equal(z[k],paired[k])
        o={}
        for arm,(prof,scores) in models.items():
            geo=geometry(z,arm,prof,parent)
            ds=[issue(z,geo,scores,arm,a) for a in m.ALPHAS]
            o[arm]=np.vstack([ds,wp.scaled(ds[3])])
            if arm==arms[2]:o['offset_exact5']=issue(z,geo,scores,arm,.05,True)
        np.savez_compressed(holds/p.name,**o,key=z['key'],L=z['L'])
        audit.append(dict(panel=p.stem.split('-')[1],file=p.name,n=len(z['L']),L_key_exact=True,
                          max_offset_solver_shift_s=float(np.abs(o[arms[2]][3]-o['offset_exact5']).max())))
    pd.DataFrame(audit).to_csv(OUT/'audit.csv',index=False)
    print('finished',len(audit),'arrays',flush=True)

if __name__=='__main__':main()
