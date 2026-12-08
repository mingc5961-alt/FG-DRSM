"""Materialize fixed paid prefixes. Calibration is archival replay, with mandatory hash joins."""
import os,sys,json,hashlib,io
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile
for key in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[key]='1'
D=Path(__file__).resolve().parent; ROOT=D.parents[1]; W=ROOT/'work'; F=D.parent/'WCL_v5_Fix123'
sys.path.insert(0,str(F))
import model as m
import numpy as np,pandas as pd
from scipy.spatial import cKDTree
from routeclock.world import World,rng_for
from scenes import config
sys.path.insert(0,str(W/'real_transfer'))
import flights_real as fr
sys.path.insert(0,str(W/'wcl_baseline_pilot/tube'))
import kf_natural as kf
from steered_kf import extrapolate
from m4 import sensor_covariance
DIR=D/'panels'; DIR.mkdir(exist_ok=True)
H=m.H
wins={r['flight_id']:r for r in fr.windows()}
idf=json.loads((D.parent/'IDF_DS独立实飞路线对照/manifest.json').read_bytes())
logs={r['log']:r for r in idf['cohort']}
def sim(scene,seed,budget,cal):
    assert seed in (m.CAL[budget] if cal else m.TEST)
    # Only read the existing trajectory/sensor arrays. Never call world_for on a calibration seed.
    w=World.__new__(World);w.cfg=config();w.dt=.02;w.n=16
    f=W/'local_dec02_engine/world_cache'/f'physical-v1-{seed}-{scene}.npz'
    with np.load(f) as arc:
        for k in ['times','positions','velocities','noise']:setattr(w,k,arc[k])
    ticks=m.closed.calendar(budget); tt=m.closed.SLOTS[np.asarray(ticks,int)]+m.closed.COST
    users=np.arange(len(tt))%16; order=np.arange(len(tt))//16+1
    paid=[w.observe(int(u),float(t)) for u,t in zip(users,tt)]
    if cal:
        ref=pd.read_csv(F/'cal'/f'{seed}-{scene}-{budget}.csv').query("center=='old'")
        ix=np.array([np.flatnonzero((users==r.uid)&np.isclose(tt,r.t,rtol=0,atol=1e-8))[0] for r in ref.itertuples()])
    else: ix=np.flatnonzero(np.isin(order,[1,2,3,4,6,8,12,24,40])&(tt<=170))
    tr=np.stack([m.truth(w,users[i],tt[i],np.arange(501)*.02) for i in ix])
    hz={u:[w.observe(u,float(t)) for t in np.arange(tt[0],171,1)] for u in range(16)} if not cal else {}
    return users,paid,ix,tr,np.zeros(len(ix),bool),str(seed),hz
def idf_parts(unit):
    rec=logs[unit]; home=idf['home_amsl'];first=None
    with ZipFile(W/'idf_speedybee_16992976.zip') as z:
        for member,digest in zip(rec['members'],rec['gps_sha']):
            raw=z.read(member);assert hashlib.sha256(raw).hexdigest()==digest
            f=pd.read_csv(io.BytesIO(raw)); t=f['time (us)'].to_numpy()*1e-6
            if first is None:first=t[0]
            xyz=np.column_stack([6371000*np.cos(np.deg2rad(home[0]))*np.deg2rad(f['GPS_coord[1]']-home[1]),6371000*np.deg2rad(f['GPS_coord[0]']-home[0]),f.GPS_altitude-home[2]-5])
            v=f[['GPS_velned[1]','GPS_velned[0]','GPS_velned[2]']].to_numpy()*[.01,.01,-.01]
            yield t-first,xyz,v
def field(scene,unit):
    if scene=='AMOVFLY':
        meta,fix,tr=fr.load_flight(wins[unit]); _,dense,_=fr.load_flight(wins[unit],1.)
        p=[r[1] for r in fix];ix=np.arange(len(p))
        return np.zeros(len(p),int),p,ix,tr,np.zeros(len(p),bool),meta['session'].split()[0],{0:[r[1] for r in dense]}
    with np.load(W/'wcl_baseline_pilot/center/idf_cache'/f'{unit}.npz') as z:
        t,idx,xyz,tr,rv,day=[z[k] for k in ['t','idx','xyz','truth','revisit','group']]
    p=[];hz=[]
    for times,pts,v in idf_parts(unit):
        w=World.__new__(World);w.cfg=config();w.dt=.02; w.times=np.arange(int(np.ceil(times[-1]/.02))+2)*.02
        w.noise=rng_for('idf-speedybee-frozen-v1',int(logs[unit]['raw_sha'][:8],16)).normal(size=(1,len(w.times),4))
        w.truth=lambda u,s:(fr.linear(times,pts,s),fr.linear(times,v,s))
        for ts in t[(t>=times[0])&(t<=times[-1])]:p.append(w.observe(0,float(ts)))
        ts=.0031+np.arange(max(0,int(np.ceil(times[0]-.0031))),int(np.floor(times[-1]-.0031))+1)
        hz.extend(w.observe(0,float(s)) for s in ts)
    np.testing.assert_allclose([o.position for o in p],xyz,rtol=0,atol=1e-8)
    return np.zeros(len(p),int),p,idx,tr[idx],rv,str(day),{0:hz}
def dense_donor(scene,unit):
    if scene=='IDF_DS':
        for t,x,_ in idf_parts(unit):
            if t[-1]-t[0]>=180:return fr.linear(t,x,t[0]+np.arange(9001)*.02)
        raise ValueError(unit)
    w=wins[unit];f=pd.read_csv(fr.source_path(unit));t=f.time.to_numpy()-w['first_t']
    xy=fr.horizontal(f.real_lat,f.real_long,w['site_ref'])
    x=np.column_stack([xy,f.gps_z-w['ground_z']])-w['station_enu']
    return fr.linear(t,x,np.arange(9001)*.02)
published_packet=m.rc.external_packet
published_query=m.legacy.source.query
def swap_bank(scene,day,past_only=False):
    days={u:r['session'].split()[0] for u,r in wins.items()} if scene=='AMOVFLY' else {u:r['date'] for u,r in logs.items()}
    ids=[u for u,d in days.items() if d!=day and (not past_only or pd.Timestamp(d)<pd.Timestamp(day))]
    assert day not in {days[u] for u in ids}
    m.rc.external_packet=published_packet;m.legacy.source.query=published_query
    if not ids:
        m.legacy.old_bank=lambda:(None,None,None)
        m.legacy.source.query=lambda *a,**kw:None
        m.rc.external_packet=lambda times,positions,*rest:published_packet(times[:0],positions[:0],*rest)
        return []
    traces=np.stack([dense_donor(scene,u) for u in ids]).astype('f4')
    ix=np.rint((np.arange(10,171,2)[:,None]+[-6,-4,-2,0])/.02).astype(int)
    v=np.diff(traces[:,ix],axis=2)/2
    desc=m.rc.lookup._motion_descriptor(v[:,:,0],v[:,:,-1]).reshape(-1,5)
    arc=np.zeros((len(ids),901),'f4');arc[:,1:]=np.cumsum(np.linalg.norm(np.diff(traces[:,::10,:2].astype(float),axis=1),axis=2),axis=1)
    old=(traces,cKDTree(desc),m.legacy.source.phase.TurnIndex(traces))
    new=(traces,cKDTree(m.rc.descriptor(desc)),arc)
    m.legacy.old_bank=lambda:old;m.rc.public_bank=lambda:new
    return ids
def horizon_one(times,obs,targets):
    # Direct IMM mixture at fractional age+h; never use an observation later than the common issue time.
    xyz=np.stack([o.position for o in obs]); x,p,w=m.rc.imm._posteriors(times,xyz,np.zeros(len(times),int))
    j=np.searchsorted(times,targets+1e-10)-1
    if (j<0).any():raise ValueError('1 Hz source starts after scoring time')
    age=np.maximum(0,targets-times[j]); x=x[j];w=w[j]
    hh=age[:,None]+H;stay=(1+np.exp(-2*m.rc.imm.pre1.MODE_RATE*hh))/2
    trans=np.stack([stay,1-stay,1-stay,stay],-1).reshape(len(j),21,2,2)
    joint=w[:,None,:,None]*trans;pr=joint.sum(2)
    branch=np.einsum('nhab,nac->nhbc',joint/pr[:,:,None,:],x)
    b=branch[:,:,:,:3].copy();v=branch[:,:,:,3:6]
    b[:,:,0]+=hh[:,:,None]*v[:,:,0]
    a=hh*branch[:,:,1,6];si=np.sinc(a/np.pi);co=.5*a*np.sinc(a/(2*np.pi))**2
    b[:,:,1,0]+=hh*(si*v[:,:,1,0]-co*v[:,:,1,1]);b[:,:,1,1]+=hh*(co*v[:,:,1,0]+si*v[:,:,1,1]);b[:,:,1,2]+=hh*v[:,:,1,2]
    out=(b*pr[:,:,:,None]).sum(2);exact=age<1e-8;out[exact,0]=xyz[j[exact]]
    return out
def geometry(plan,tr):
    keys=['position_m_3s','angle_deg_3s','beam_pass_pct_3s','life_s']
    g=m.geometry(plan,tr);return np.stack([g[k] for k in keys],1)
def extract(scene,unit,kind='val',budget=849):
    dest=DIR/f'{kind}-{scene}-{unit}-{budget}.npz'
    if dest.exists():return
    cal=kind=='cal';real=scene in ('IDF_DS','AMOVFLY')
    u,paid,ix,tr,rev,day,hz=field(scene,unit) if real else sim(scene,int(unit),budget,cal)
    replacement=kind in ('lodo','historical')
    donors=swap_bank(scene,day,kind=='historical') if replacement else []
    t=np.array([o.t for o in paid]); xyz=np.stack([o.position for o in paid]); tracks={i:m.Track() for i in set(u)}
    arrays={}; selected=set(ix); paths=[]; native=[]; packets=[]
    for i,(uid,o) in enumerate(zip(u,paid)):
        (plan,_),_,c=tracks[uid].paid(o,True,False,True)
        if i in selected:
            paths.append(plan);native.append(c['native']);packets.append(c)
            arrays.setdefault('key',[]).append(tracks[uid].key.hex())
    plan=np.stack(paths);native=np.stack(native);assert len(plan)==len(tr)
    if cal:
        ref=pd.read_csv(F/'cal'/f'{unit}-{scene}-{budget}.csv').query("center=='old'")
        np.testing.assert_array_equal(ref.key,arrays['key'])
    if real and kind=='val':
        old=D.parent/'IMM主线_Pre2至Pre6_20261207/gate/paths'/f"{'field' if scene=='AMOVFLY' else 'idf'}-{scene}-{unit}.npz"
        with np.load(old) as z:np.testing.assert_allclose(plan,z['center'][ix],rtol=0,atol=2e-6)
    choice=['own','common'] if replacement else ['own']
    for view in choice:
        center=plan if view=='own' else np.load(DIR/f'val-{scene}-{unit}-{budget}.npz')['plan']
        for k,(c,cen,o) in enumerate(zip(packets,center,[paid[j] for j in ix])):
            A,P,S=m.moments(c,cen,o.covariance)
            for name,mat in [('A',A),('P',P),('S',S)]:arrays.setdefault(view+name,[]).append(mat)
            if view=='own':
                for name,source in [('E','external'),('J','local')]:
                    z=m.m4.build(c,cen,source,o.covariance);mu,_,s=m.m4.components(z,m.reference().profile,m.reference().tau)
                    mm=(s+m.m4.outprod(mu))[0]
                    if source=='external':
                        delta=m.m4.direction(c['donor_paths_bias'])-m.m4.direction(cen)[None]
                        frac=c['donor_weights']@np.maximum.accumulate(m.m4.power(delta)<m.m4.GAIN,axis=-1)
                        mm*=((1+frac)**2)[:,None,None]
                    arrays.setdefault(name,[]).append(mm)
                arrays.setdefault('src',[]).append(m.group(c))
                arrays.setdefault('counts',[]).append([c['donor_count'],c['local_count']])
                token=m.m4.build(c,cen,'dual',o.covariance)
                feat=np.concatenate([np.ravel(token[k]) for k in ('mu0','base','anchor','mu_e','e2','ne','cost','mu_l','l2','nl')])
                arrays.setdefault('feat',[]).append(np.nan_to_num(feat,posinf=1e5,neginf=-1e5))
    if not cal and not replacement:
        one=np.empty_like(plan)
        for uid,fix in hz.items():
            jj=np.flatnonzero(u[ix]==uid)
            if len(jj):one[jj]=horizon_one(np.array([o.t for o in fix]),fix,t[ix[jj]])
        arrays['hz']=geometry(one,tr)
    q=json.loads((D.parent/'WCL基线初验_20261205/center/source_fit.json').read_bytes())['kf_q']
    mu,var=extrapolate(t,xyz,u,q);arrays['kf']=kf.directional_limit(plan,mu[ix],var[ix])
    rays=m.m4.direction(xyz); v=np.zeros((len(t),2));a=v.copy();gap=np.zeros(len(t))
    for uid in set(u):
        j=np.flatnonzero(u==uid); dt=np.diff(t[j]);v[j[1:]]=np.diff(rays[j],axis=0)/dt[:,None];gap[j[1:]]=dt
        a[j[2:]]=np.diff(v[j[1:]],axis=0)/(.5*(dt[1:]+dt[:-1]))[:,None]
    from score180 import _dense
    g=np.arange(501)[None,:,None]*.02
    delta=v[ix,None]*g+.5*a[ix,None]*(g*g+gap[ix,None,None]*g)-(m.m4.direction(_dense(plan))-rays[ix,None])
    arrays['zhang']=np.abs(delta).max(-1)
    widths=m.legacy.angular_widths(native,np.stack([c['cov'] for c in packets]))
    theta=np.hypot(widths[:,:,0]*np.cos(m.closed.angles(plan)[:,:,1]),widths[:,:,1]) if hasattr(m.closed,'angles') else None
    from routeclock.radio import angles
    theta=np.hypot(widths[:,:,0]*np.cos(angles(plan)[:,:,1]),widths[:,:,1])
    arrays['sigma']=np.maximum(.1,np.linalg.norm(plan,axis=-1)*np.tan(np.clip(theta,0,np.pi/3)))
    # Consecutive horizontal velocity headings, wrapped at pi; remove zero displacements.
    bend=[]
    for path in tr:
        vel=np.diff(path[:151,:2],axis=0);vel=vel[np.linalg.norm(vel,axis=1)>1e-8]
        bend.append(np.abs(np.diff(np.unwrap(np.arctan2(vel[:,1],vel[:,0])))).sum()*180/np.pi)
    arrays.update(plan=plan,geo=geometry(plan,tr),imm=geometry(native,tr),err=m.m4.direction(tr[:,::25])-m.m4.direction(plan),
        perr=np.linalg.norm(tr[:,::25]-plan,axis=-1),bend=bend,rv=rev,day=day,uid=u[ix],time=t[ix],donors=donors)
    np.savez_compressed(dest,**arrays)
if __name__=='__main__':
    mode=sys.argv[1]
    if mode=='cal':jobs=[(g,s,'cal',b) for b,ss in m.CAL.items() for s in ss for g in m.SCENES]
    elif mode=='sim':jobs=[(g,s,'val',849) for s in m.TEST for g in m.SCENES]
    else:jobs=[(g,s,mode,849) for g,ids in [('AMOVFLY',wins),('IDF_DS',logs)] for s in ids]
    for job in jobs:
        extract(*job); print(job,flush=True)

