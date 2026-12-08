"""Fit from archived calibration only. Expose the complete, fixed grid for every evaluation prefix."""
from panel import *
from sklearn.ensemble import HistGradientBoostingRegressor
from model import parameters
from routeclock.radio import Radio,angles
from scipy.optimize import brentq
from functools import lru_cache
SCALES=np.r_[0.,np.geomspace(.0625,16.,25),64.]
WIDTH=np.r_[0.,np.geomspace(.0625,16.,49),np.inf]
HP=brentq(lambda d:(np.sinc(16*d)/np.sinc(d/2))**2-10**(-.3),0,2/32)
base=['PS-DS-Tube','Phys-Blind','withoutExternal','withoutLocal','adaptive_anchor','KF_plan_width_natural','Cheng Margin','Zhang BAB-AR','Direct Quantile GBDT']
def loadp(path):
    with np.load(path) as z:return {k:z[k] for k in z}
def features(z):return np.column_stack([z['feat'],z['ownS'].reshape(len(z['src']),-1),z['counts']])
def region_key(z,src,method):
    return src # original availability retained for matched ablation
def score(err,A,M):return m.m4.knot_scores(err,np.zeros_like(err),A,M).max(1)
def fit():
    files=list(sorted(DIR.glob('cal-*.npz')));assert len(files)==8
    xx=[loadp(p) for p in files]
    _,idx=np.unique(np.concatenate([z['key'] for z in xx]),return_index=True)
    z={k:np.concatenate([v[k] for v in xx])[idx] for k in ('src','ownA','ownP','ownS','J','E','geo','feat','counts','perr','sigma','err','bend','key','kf','plan','zhang')}
    assert len(idx)==1440
    qmodel=HistGradientBoostingRegressor(loss='quantile',quantile=.05,max_iter=90,max_leaf_nodes=15,min_samples_leaf=25,early_stopping=False,random_state=17)
    qmodel.fit(features(z),z['geo'][:,3])
    qs=np.sort(z['perr']/z['sigma'],axis=0)[int(np.ceil(.9*(len(idx)+1)))-1]
    tab={}
    frozen=pd.read_csv(F/'calibration.csv').query("center=='old'")
    for a in m.ALPHAS:
        for arm,field in zip(base[:5],['ownS','ownP','J','E','ownS']):
            A=z['ownA']*(np.log(a/2)/np.log(.001) if arm=='adaptive_anchor' else 1)
            phys=score(z['err'],A,z['ownP']);route=score(z['err'],A,z[field])
            for g in range(4):
                q0,q1,w=parameters(np.sort(phys),np.sort(route[z['src']==g]),a)
                if arm=='Phys-Blind':w=q1=0.
                if arm in base[:2]:
                    row=frozen[(frozen.alpha==a)&(frozen.source==g)&(frozen.arm==('ps' if arm==base[0] else 'blind'))].iloc[0]
                    np.testing.assert_allclose([q0,q1,w],[row.q0,row.q1,row.weight],atol=2e-9)
                    q0,q1,w=row.q0,row.q1,row.weight
                tab[arm,a,g]=q0,q1,w
    thresholds=np.quantile(z['bend'],[1/3,2/3])
    cuts={}
    for arm,mat in outside(z,qs).items():
        risk=(mat>z['geo'][:,3]+1e-8).mean(1);use=np.minimum(mat,z['geo'][:,3]).mean(1)
        good=np.flatnonzero(risk<=.05)
        cuts[arm]=int(good[np.argmax(use[good])]) if len(good) else -1
    (D/'fit_info.json').write_text(json.dumps(dict(n=len(idx),bend_tertiles_deg=thresholds.tolist(),external_default_grid_indices=cuts,adaptive_anchor='-2 ln(alpha/2)',features=features(z).shape[1])),encoding='utf8')
    return tab,qmodel,qs,cuts
def tubes(z,arm,tab,view='own',native=False):
    src=z['src']; field={'PS-DS-Tube':'S','Phys-Blind':'P','withoutExternal':'J','withoutLocal':'E','adaptive_anchor':'S'}[arm]
    P=z[view+'P']; S=z[field] if field in ['J','E'] else z[view+field]
    ds=[]
    for a in m.ALPHAS:
        coeff=np.array([tab[arm,a,i] for i in range(4)])[src];q0,q1,w=coeff.T
        M=((1-w)*q0**2)[:,None,None,None]*P+(w*q1**2)[:,None,None,None]*S
        A=z[view+'A']*(np.log(a/2)/np.log(.001) if arm=='adaptive_anchor' else 1.)
        d=m.m4.issue_values(np.zeros((len(P),21,2)),A,M,1.)
        ds.append(d)
    return np.vstack([ds,scaled(ds[3])]),3
def scaled(d):return np.minimum(10,np.floor(SCALES[:,None]*d*50+1e-8)/50)
def outside(z,quant):
    plan=z['plan'];ang=angles(plan).reshape(-1,2);lo=np.zeros(len(ang));hi=np.full(len(ang),.4)
    for _ in range(15):
        mid=(lo+hi)/2; da=np.arcsin(np.clip(np.sin(mid)/np.maximum(np.cos(ang[:,1]),1e-9),0,1));da=np.where(mid>=np.pi/2-np.abs(ang[:,1]),np.pi,da)
        good=Radio.worst_losses(None,ang,np.column_stack([da,mid]),(32,32))<=3
        lo=np.where(good,mid,lo);hi=np.where(good,hi,mid)
    allowed=np.linalg.norm(plan,axis=2)*np.tan(lo.reshape(plan.shape[:2]));env=z['sigma']*quant
    k=np.minimum(np.arange(501)//25,19);f=np.arange(501)/25-k
    interp=lambda x:x[:,k]*(1-f)+x[:,k+1]*f
    ratio=interp(allowed)/np.maximum(interp(env),1e-9)
    def crossing(b):return np.where(b.any(1),np.maximum(0,b.argmax(1)-1)/50,10.)
    return {base[5]:kf.holds(z['kf'],WIDTH),base[6]:np.stack([crossing(ratio<s) for s in WIDTH]),base[7]:np.stack([crossing(z['zhang']>HP*s) for s in WIDTH])}
def process():
    tab,model,qs,cuts=fit()
    folder=D/'holds';folder.mkdir(exist_ok=True)
    for p in sorted(list(DIR.glob('val-*.npz'))+list(DIR.glob('lodo-*.npz'))+list(DIR.glob('historical-*.npz'))):
        dest=folder/p.name
        if dest.exists():continue
        z=loadp(p);kind,scene,unit,_=p.stem.split('-',3);o={}
        if kind in ('lodo','historical'):
            for v in ['own','common']:o[v]=tubes(z,base[0],tab,v)[0]
        else:
            for arm in base[:5]:o[arm]=tubes(z,arm,tab)[0]
            o.update(outside(z,qs));pred=np.clip(model.predict(features(z)),0,10)
            o[base[8]]=scaled(pred)
            if scene in ('AMOVFLY','IDF_DS'):
                pp=D.parent/'IMM主线_Pre2至Pre6_20261207/gate/paths'/f"{'field' if scene=='AMOVFLY' else 'idf'}-{scene}-{unit}.npz"
                with np.load(pp) as arc:
                    ii=arc['idx'];c={k:arc[k][ii] for k in ['native','cov']}
                c.update(donor_count=np.zeros(len(ii)),local_count=np.zeros(len(ii)))
                tok=m.m4.build(c,c['native'],'physical',sensor_covariance(c['native'][:,0]))
                pm,anchor,ss=m.m4.components(tok,m.reference().profile,m.reference().tau)
                o['native_phys']=tubes(dict(z,ownP=ss+m.m4.outprod(pm),ownA=anchor),'Phys-Blind',tab)[0]
        o.update(L=z['geo'][:,3],key=z['key'],day=z['day'],rv=z['rv'],bend=z['bend'],geo=z['geo'],imm=z['imm'],src=z['src'],donors=z['donors'])
        if 'hz' in z:o['hz']=z['hz']
        np.savez_compressed(dest,**o)
if __name__=='__main__':process()

