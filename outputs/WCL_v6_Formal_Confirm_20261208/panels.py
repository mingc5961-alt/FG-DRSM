from common import *
from types import FunctionType, SimpleNamespace
from collections import defaultdict
import model as m
import multiprocessing as mp
sys.path.insert(0,str(core.PRE))
import workpoints as wp
import panel
from routeclock.radio import angles
from score180 import _dense,array_gain
from module1 import world_for
F2=D/'module2_fixed_prefix'; F3=D/'module3_real_flight'
INFO=json.loads((core.PRE/'fit_info.json').read_bytes())
GRID=policies(849)
PANEL_POLS=[p for p in GRID if p.arm==PS]
def write_npz(path,**data):
    tmp=path.with_suffix('.tmp')
    with tmp.open('wb') as f:np.savez_compressed(f,**data)
    tmp.replace(path)
def empty_local(track,base,H,points,times,native,need_v4,speed):
    return {},{},dict(local=native,speed_bias=0.)
class NoLocal(ReceiptTrack):
    # Ablation removes both local residual memories, local velocity bias, and own-lap phase hint.
    implementation=FunctionType(m.Track.paid.__code__,dict(vars(m),settled=SimpleNamespace(lookup=empty_local),phase=SimpleNamespace(MIN_SEGMENTS=m.phase.MIN_SEGMENTS,closes=lambda *args:None)),argdefs=m.Track.paid.__defaults__)
    def paid(self,*args,**kwargs):
        self.result=self.implementation(*args,**kwargs)
        return self.result
def fixed_sim(scene,seed):
    w=world_for(scene,seed)
    t=closed.SLOTS[np.asarray(closed.calendar(849),int)]+closed.COST
    u=np.arange(len(t))%16
    obs=[w.observe(int(i),float(a)) for i,a in zip(u,t)]
    ix=np.flatnonzero(np.isin(np.arange(len(t))//16+1,[1,2,3,4,6,8,12,24,40])&(t<=170))
    tr=np.stack([truth(w,u[i],t[i],panel.fr.PROBES) for i in ix])
    hz={i:[w.observe(i,float(a)) for a in np.arange(t[0],171,1)] for i in range(16)}
    return u,obs,ix,tr,np.ones(len(ix),int),hz
def fixed_idf(unit):
    obs=[];indices=[];laps=[];tr=[]
    for lap,(t,xyz,vel) in enumerate(panel.idf_parts(unit),1):
        w=panel.World.__new__(panel.World);w.cfg=panel.config();w.dt=.02
        w.times=np.arange(int(np.ceil(t[-1]/.02))+2)*.02
        w.noise=panel.rng_for('idf-speedybee-frozen-v1',int(panel.logs[unit]['raw_sha'][:8],16)).normal(size=(1,len(w.times),4))
        w.truth=lambda u,s:(panel.fr.linear(t,xyz,s),panel.fr.linear(t,vel,s))
        for ts in .0031+3.5*np.arange(max(0,int(np.ceil((t[0]-.0031)/3.5))),int(np.floor((t[-1]-.0031)/3.5))+1):
            if ts+10<=t[-1]:
                tr.append(panel.fr.linear(t,xyz,ts+panel.fr.PROBES));indices.append(len(obs));laps.append(lap)
            obs.append(w.observe(0,float(ts)))
    return np.zeros(len(obs),int),obs,np.array(indices),np.stack(tr),np.array(laps),{}
def gather(data,ablate=False):
    u,paid,ix,truths,laps,hz=data
    svc=load_service(849);svc.tracks=defaultdict(NoLocal if ablate else ReceiptTrack)
    selected=set(ix);rows=[];out=[];native=[];kfplan=[];packets=[];holds=[]
    snapshots={p:load_service(849) for p in PANEL_POLS if p!=svc.policy}
    for p,s in snapshots.items():s.policy=p
    for j,(uid,o) in enumerate(zip(u,paid)):
        result=svc.buy(uid,o)
        if j not in selected:continue
        track=svc.tracks[uid];(plan,_),choice,c=track.result;mu,var=track.kf_result
        src=core.group(c)
        rows.append(dict(uid=int(uid),time=o.t,key=track.key.hex(),choice=str(choice),source=src))
        out.append(plan);native.append(c['native']);kfplan.append(mu);packets.append(c)
        hs={svc.policy:result.hold}
        for p,s in snapshots.items():
            s.tracks[uid]=PaidSnapshot(track,o)
            hs[p]=s.buy(uid,o).hold
        if not ablate:
            others=[p for p in GRID if p.arm not in (PS,OLD)]
            hs.update(zip(others,[h for h,_ in core.sign(c,plan,o,mu,var,others)]))
            olds=[p for p in GRID if p.arm==OLD]
            hs.update(zip(olds,[h for h,_ in cg.deadlines(c,plan,o.covariance,src,[cg.Policy('old','ps',p.alpha,p.scale) for p in olds])]))
        holds.append([hs[p] for p in (PANEL_POLS if ablate else GRID)])
    plan=np.stack(out);raw=pd.DataFrame(rows);raw['lap']=laps
    metrics=geometry(plan,truths)
    for k in ('position_m_3s','angle_deg_3s','beam_pass_pct_3s','life_s'):raw[k]=metrics[k]
    return raw,np.array(holds).T,plan,np.stack(native),np.stack(kfplan),packets
def fit_external():
    # Exact pre-unseal routine with output redirected; inputs are the eight archival panels only.
    cal=list(wp.DIR.glob('cal-*.npz'))
    assert {p.name for p in cal}=={f'cal-{g}-{s}-{b}.npz' for b,ss in m.CAL.items() for s in ss for g in m.SCENES}
    keys=[]
    for path in sorted(cal):
        with np.load(path) as f:keys.append(f['key'])
    keys=np.unique(np.concatenate(keys))
    digest=hashlib.sha256(keys.tobytes()).hexdigest()
    assert len(keys)==1440 and digest==LOCK['calibration_inputs']['prefix_keys_sha256']
    jsonwrite(F2/'calibration_provenance.json',dict(seeds=LOCK['calibration_inputs']['seeds'],unique_prefixes=len(keys),digest=digest,files=[p.name for p in sorted(cal)]))
    wp.D=F2
    _,model,q,cuts=wp.fit()
    assert json.loads((F2/'fit_info.json').read_bytes())==INFO
    return model,q
def evaluate_external(data,res):
    u,paid,ix,tr,_,_=data
    raw,_,plan,native,_,packets=res
    times=np.array([o.t for o in paid]);xyz=np.stack([o.position for o in paid]);rays=m.m4.direction(xyz)
    v=np.zeros((len(xyz),2));acc=v.copy();gap=np.zeros(len(xyz))
    for uid in np.unique(u):
        j=np.flatnonzero(u==uid);dt=np.diff(times[j]);v[j[1:]]=np.diff(rays[j],axis=0)/dt[:,None];gap[j[1:]]=dt
        acc[j[2:]]=np.diff(v[j[1:]],axis=0)/(.5*(dt[1:]+dt[:-1]))[:,None]
    z={k:[] for k in ('feat','ownS','counts')}
    for j,pl,c in zip(ix,plan,packets):
        R=paid[j].covariance;token=m.m4.build(c,pl,'dual',R)
        vals=np.concatenate([np.ravel(token[k]) for k in ('mu0','base','anchor','mu_e','e2','ne','cost','mu_l','l2','nl')])
        z['feat'].append(np.nan_to_num(vals,posinf=1e5,neginf=-1e5))
        z['counts'].append([c['donor_count'],c['local_count']])
        z['ownS'].append(m.moments(c,pl,R)[2])
    z={k:np.array(val) for k,val in z.items()};z['src']=raw.source.to_numpy()
    g=panel.fr.PROBES[None,:,None]
    widths=m.legacy.angular_widths(native,np.stack([c['cov'] for c in packets]))
    theta=np.hypot(widths[:,:,0]*np.cos(angles(plan)[:,:,1]),widths[:,:,1])
    z.update(plan=plan,sigma=np.maximum(.1,np.linalg.norm(plan,axis=-1)*np.tan(np.clip(theta,0,np.pi/3))),
        zhang=np.abs(v[ix,None]*g+.5*acc[ix,None]*(g*g+gap[ix,None,None]*g)-(m.m4.direction(_dense(plan))-rays[ix,None])).max(-1),
        kf=np.zeros((len(plan),501)))  # unused natural comparator output; actual KF from frozen online head
    model,q=EXTERNAL
    out=wp.outside(z,q);pred=np.clip(model.predict(wp.features(z)),0,10)
    return {wp.base[6]:out[wp.base[6]],wp.base[7]:out[wp.base[7]],wp.base[8]:wp.scaled(pred)}
def simjob(job):
    g,s=job;path=F2/f'{g}-{s}.npz'
    if path.exists():return
    data=fixed_sim(g,s);res=gather(data);raw,holds,plan,native,kf,_=res
    u,p,ix,tr,_,hz=data
    xt=np.array([o.t for o in p]);one=np.empty_like(plan)
    for uid,fix in hz.items():
        jj=np.flatnonzero(u[ix]==uid)
        one[jj]=panel.horizon_one(np.array([o.t for o in fix]),fix,xt[ix[jj]])
    bend=[]
    for pathtruth in tr:
        vel=np.diff(pathtruth[:151,:2],axis=0);vel=vel[np.linalg.norm(vel,axis=1)>1e-8]
        bend.append(np.rad2deg(np.abs(np.diff(np.unwrap(np.arctan2(vel[:,1],vel[:,0])))).sum()))
    from scene_assignment import assign
    groups=assign(s,s-821100,'mixed_balanced' if g=='M8' else 'all_regular')
    raw['group']=['U' if groups[i]['motion_type']==5 else 'R' for i in raw.uid]
    raw['bend_deg']=bend;raw['bend']=np.array(['straight','moderate','strong'])[np.digitize(bend,INFO['bend_tertiles_deg'])]
    errors=[]
    for name,pr in [('IMM dual',plan),('IMM no memory',native),('CV-KF',kf),('1 Hz IMM',one)]:
        for h in (1,2,3):
            a=pr[:,2*h];b=tr[:,50*h]
            errors.append(raw.assign(method=name,horizon=h,error_m=np.linalg.norm(a-b,axis=1),angle_deg=np.degrees(np.arctan2(np.linalg.norm(np.cross(a,b),axis=1),(a*b).sum(1))),
                hit_pct=100*(10*np.log10(1024/array_gain(angles(a),angles(b),(32,32)))<=3)))
    ext=evaluate_external(data,res)
    csvwrite(path.with_suffix('.centers.csv.gz'),pd.concat(errors));csvwrite(path.with_suffix('.csv'),raw)
    write_npz(path,holds=holds,keys=raw.key.to_numpy(str),**ext)
def fieldjob(job):
    src,unit,mode=job
    path=F3/f'{src}-{unit}-{mode}.npz'
    if path.exists():return
    if src=='AMOVFLY':
        day=panel.wins[unit]['session'].split()[0]
        donors=[] if mode=='sim_bank' else panel.swap_bank(src,day,mode=='past_days_only')
        # Reapply date exclusion with canonical dates for every donor.
        d=pd.Timestamp(day).date()
        ds=[pd.Timestamp(panel.wins[a]['session']).date() for a in donors]
        assert all(x!=d and (mode!='past_days_only' or x<d) for x in ds)
        _,p,tr=panel.fr.load_flight(panel.wins[unit])
        data=(np.zeros(len(p),int),[r[1] for r in p],np.arange(len(p)),tr,np.ones(len(p),int),{})
    else:
        data=fixed_idf(unit);day=panel.logs[unit]['date'];donors=[]
    raw,holds,plan,*_=gather(data)
    if src=='AMOVFLY' and mode=='sim_bank':
        archive=D.parent/'IMM主线_Pre2至Pre6_20261207/gate/paths'/f'field-AMOVFLY-{unit}.npz'
        with np.load(archive) as ref:np.testing.assert_allclose(plan,ref['center'],atol=2e-6,rtol=0)
    extra={}
    if src=='IDF':
        diff,nh,*_=gather(data,True)
        assert (diff.key==raw.key).all()
        for col in ['choice','source','position_m_3s','angle_deg_3s','beam_pass_pct_3s','life_s']:raw['nolocal_'+col]=diff[col]
        extra['nolocal']=nh
    raw['day']=str(pd.Timestamp(day).date())
    csvwrite(path.with_suffix('.csv'),raw);write_npz(path,holds=holds,keys=raw.key.to_numpy(str),donors=np.array(donors,str),**extra)
def main():
    global EXTERNAL
    mode=sys.argv[1]
    if mode=='sim':
        warm();EXTERNAL=fit_external();jobs=[(g,s) for s in SEEDS for g in LOCK['scenes']];fn=simjob
    else:
        lock=json.loads((F3/'screening_lock.json').read_bytes())
        assert all(hashlib.sha256((F3/key).read_bytes()).hexdigest()==v for key,v in lock.items())
        panel.wins=json.loads((F3/'windows.json').read_bytes())
        panel.logs={v['log']:v for v in panel.idf['eligible_logs']}
        if mode in ('idf','regression'):warm()
        jobs=([('IDF',u,'sim_bank') for u in sorted(panel.logs)] if mode=='idf' else [('AMOVFLY',u,v) for u in sorted(panel.wins) for v in ('LODO','past_days_only')]);fn=fieldjob
        if mode=='regression':jobs=[('AMOVFLY',u,'sim_bank') for u in sorted(panel.fr.windows(),key=lambda w:w['flight_id']) for u in [u['flight_id']]]
    with mp.get_context('fork').Pool(int(sys.argv[2])) as pool:
        for _ in pool.imap_unordered(fn,jobs):pass
if __name__=='__main__':main()
