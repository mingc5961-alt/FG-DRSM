"""Fixed-prefix CPU replay with explicit bank protocols and separately signed arm files."""
import hashlib
import json
import os
from collections import defaultdict
from functools import lru_cache
from types import FunctionType, SimpleNamespace
import joblib
import numpy as np
from revised_heads import HERE,p,features,zhang_delta,zhang_holds

OUT = HERE/'E1'
CAL = OUT/'calibration_v2'
SIM_BANK = (p.m.legacy.old_bank,p.rc.public_bank)
ORIG_WINS = json.loads((p.F3/'windows.json').read_bytes())
ORIG_LOGS = {r['log']:r for r in p.panel.idf['eligible_logs']}
COHORT = {r['log'] for r in p.panel.idf['cohort']}
PROTOCOLS = json.loads((OUT/'amov_protocols.json').read_bytes()) if (OUT/'amov_protocols.json').exists() else {}
p.panel.dense_donor = lru_cache(maxsize=220)(p.panel.dense_donor)


def no_external(hist,n,cov,hint):
    return n


def empty_external(times, positions, native, progress, biased_progress, speed):
    # A single point triggers the frozen no-donor packet before retrieval.
    return p.panel.published_packet(times[-1:],positions[-1:],native,progress,biased_progress,speed)


class LocalOnly(p.ReceiptTrack):
    implementation=FunctionType(p.m.Track.paid.__code__,dict(vars(p.m),old_external=no_external,rc=SimpleNamespace(**(vars(p.rc)|{'external_packet':empty_external}))),
                                argdefs=p.m.Track.paid.__defaults__)
    def paid(self,*args,**kwargs):
        self.result=self.implementation(*args,**kwargs)
        return self.result


@lru_cache(maxsize=1)
def models():
    return joblib.load(CAL/'gbdt_v6.joblib')


@lru_cache(maxsize=1)
def cheng_quant():
    keys=[];ratios=[]
    for b,ss in p.m.CAL.items():
        for seed in ss:
            for scene in p.m.SCENES:
                with np.load(p.wp.DIR/f'cal-{scene}-{seed}-{b}.npz') as z:
                    keys.extend(z['key']);ratios.append(z['perr']/z['sigma'])
    ks,idx=np.unique(keys,return_index=True)
    assert hashlib.sha256(ks.tobytes()).hexdigest()==p.LOCK['calibration_inputs']['prefix_keys_sha256']
    return np.sort(np.concatenate(ratios)[idx],axis=0)[int(np.ceil(.9*(len(ks)+1)))-1]


def data_and_bank(scene,unit,mode):
    p.m.legacy.old_bank,p.rc.public_bank=SIM_BANK
    p.m.legacy.source.query=p.panel.published_query
    p.rc.external_packet=p.panel.published_packet
    p.panel.wins=ORIG_WINS
    p.panel.logs=ORIG_LOGS
    donors=[]
    if scene in ('R16','M8'):
        u,obs,ix,truth,laps,_=p.fixed_sim(scene,int(unit))
        archived=p.pd.read_csv(p.F2/f'{scene}-{unit}.csv')
        return u,obs,ix,truth,laps,archived,donors
    if scene=='AMOVFLY':
        w=ORIG_WINS[unit]
        if mode!='sim_bank':
            ids=PROTOCOLS[unit][mode]
            p.panel.wins={k:ORIG_WINS[k] for k in ids}
            donors=p.panel.swap_bank(scene,w['session'].split()[0],mode!='LODO')
            if donors!=ids: raise ValueError('外库供体清单不符')
        _,pairs,truth=p.panel.fr.load_flight(w)
        obs=[pair[1] for pair in pairs]
        ref=p.F3/f'AMOVFLY-{unit}-past_days_only.csv'
        return np.zeros(len(obs),int),obs,np.arange(len(obs)),truth,np.ones(len(obs),int),p.pd.read_csv(ref),donors
    if mode!='sim_bank':
        donors=p.panel.swap_bank('IDF_DS',ORIG_LOGS[unit]['date'],mode=='past_days_only')
    u,obs,ix,truth,laps,_=p.fixed_idf(unit)
    return u,obs,ix,truth,laps,p.pd.read_csv(p.F3/f'IDF-{unit}-sim_bank.csv'),donors


def memory_mask(c,external):
    k='donor_weights' if external else 'local_weights'
    return dict(c,**{k:np.zeros_like(c[k])})


def cheng_grid(plan,native,cov):
    widths=p.m.legacy.angular_widths(native,cov)
    theta=np.hypot(widths[:,:,0]*np.cos(p.angles(plan)[:,:,1]),widths[:,:,1])
    sigma=np.maximum(.1,np.linalg.norm(plan,axis=-1)*np.tan(np.clip(theta,0,np.pi/3)))
    # Frozen geometric mapping, with enclosures computed once per panel batch.
    from routeclock.radio import Radio
    ang=p.angles(plan).reshape(-1,2)
    lo=np.zeros(len(ang));hi=np.full(len(ang),.4)
    for _ in range(15):
        mid=(lo+hi)*.5
        da=np.arcsin(np.clip(np.sin(mid)/np.maximum(np.cos(ang[:,1]),1e-9),0,1))
        da=np.where(mid>=np.pi/2-np.abs(ang[:,1]),np.pi,da)
        valid=Radio.worst_losses(None,ang,np.column_stack([da,mid]),(32,32))<=3
        lo=np.where(valid,mid,lo);hi=np.where(valid,hi,mid)
    radius=np.linalg.norm(plan,axis=2)*np.tan(lo.reshape(plan.shape[:2]))
    k=np.minimum(np.arange(501)//25,19)
    f=np.arange(501)/25-k
    def interp(x):return x[:,k]*(1-f)+x[:,k+1]*f
    ratio=interp(radius)/np.maximum(interp(sigma*cheng_quant()),1e-9)
    grid=[]
    for width in p.wp.WIDTH:
        bad=ratio<width
        grid.append(np.where(bad.any(1),np.maximum(0,bad.argmax(1)-1)/50,10.))
    return np.array(grid)


def write_arm(folder,name,**values):
    path=folder/(name+'.npz')
    p.write_npz(path,**values)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def job(spec):
    scene,unit,mode=spec
    folder=OUT/'fixed_prefix'/scene/unit/mode
    folder.mkdir(parents=True,exist_ok=True)
    stamp=folder/'receipt.json'
    version=hashlib.sha256((HERE/'fixed_replay.py').read_bytes()+(HERE/'revised_heads.py').read_bytes()+
                           (CAL/'gbdt_v6.json').read_bytes()+(CAL/'zhang_v2.json').read_bytes()).hexdigest()
    if stamp.exists():
        marker=json.loads(stamp.read_bytes())
        if marker['version']==version and all((folder/(k+'.npz')).is_file() and hashlib.sha256((folder/(k+'.npz')).read_bytes()).hexdigest()==v for k,v in marker['sha256'].items()):
            return spec
    u,obs,ix,truth,laps,ref,donors=data_and_bank(scene,unit,mode)
    tracks={k:defaultdict(cls) for k,cls in [('C0',p.ReceiptTrack),('C10',LocalOnly),('C11',p.NoLocal)]}
    selected=set(ix.tolist());hist=defaultdict(list);out=defaultdict(list)
    policies={arm:[q for q in p.GRID if q.arm==arm] for arm in (p.PS,p.STRAT,p.BLIND,p.NAT)}
    pol=list(policies[p.PS])+list(policies[p.STRAT])+list(policies[p.BLIND])+list(policies[p.NAT])
    signatures={}
    for i,(uid,o) in enumerate(zip(u,obs)):
        hist[uid].append((o.t,p.m.m4.direction(o.position)))
        for arm,states in tracks.items():
            tr=states[uid]
            mu,var=tr.update_kf(o.t,o.position)
            (plan,_),_,c=tr.paid(o,True,False,True)
            if i not in selected:continue
            out[arm].append(plan)
            if arm!='C0':
                masked=memory_mask(c,arm=='C10')
                out[arm+'_tube'].append([h for h,_ in p.core.sign(masked,plan,o,mu,var,policies[p.PS])])
                continue
            out['order'].append(len(hist[uid]));out['key'].append(tr.key.hex())
            out['source'].append(p.core.group(c));out['C1'].append(mu);out['C2'].append(c['native'])
            out['cov'].append(c['cov']);out['var'].append(var)
            out['common'].append([h for h,_ in p.core.sign(c,plan,o,mu,var,pol)])
            out['x'].append(features(c,plan,o,mu,var))
            for name,center in [('2A',plan),('2B',c['native'])]:
                out['dz'+name].append(zhang_delta(hist[uid],center))
            for label,external in [('T7',True),('T8',False)]:
                masked=memory_mask(c,external)
                out[label].append([h for h,_ in p.core.sign(masked,plan,o,mu,var,policies[p.PS])])
    d={k:np.array(v) for k,v in out.items()}
    np.testing.assert_array_equal(ref.key,d['key'])
    np.testing.assert_array_equal(ref.uid,u[ix])
    base=dict(key=d['key'],uid=u[ix],time=np.array([obs[i].t for i in ix]),lap=laps,order=d['order'],source=d['source'])
    for col in ('group','bend','day'):
        if col in ref:base[col]=ref[col].to_numpy(str)
    if scene=='AMOVFLY':
        base['flight_group']=np.repeat(AMOV_GROUPS()[unit],len(ix))
    if scene=='IDF_DS':base['main_cohort']=np.repeat(unit in COHORT,len(ix))
    freeze_match=scene in ('R16','M8') or (scene=='AMOVFLY' and mode=='past_days_only') or (scene=='IDF_DS' and mode=='sim_bank')
    for arm in tracks.keys()|{'C1','C2'}:
        metrics=p.geometry(d[arm],truth)
        if arm=='C0' and freeze_match:
            for k in ['position_m_3s','angle_deg_3s','beam_pass_pct_3s','life_s']:
                np.testing.assert_allclose(metrics[k],ref[k],rtol=0,atol=1e-9)
        signatures[arm]=write_arm(folder,arm,**base,plan=d[arm],**metrics)
    for k,arm in [('T0',p.PS),('T6',p.STRAT),('T9',p.BLIND),('T1_2A',p.NAT)]:
        columns=[i for i,q in enumerate(pol) if q.arm==arm]
        signatures[k]=write_arm(folder,k,holds=d['common'][:,columns].T,keys=d['key'],grid=[pol[i].tag for i in columns])
    for k,data in [('T7',d['T7']),('T8',d['T8']),('C10_T7',d['C10_tube']),('C11_T8',d['C11_tube'])]:
        signatures[k]=write_arm(folder,k,holds=data.T,keys=d['key'],grid=[q.tag for q in policies[p.PS]])
    best=json.loads((CAL/'zhang_v2.json').read_bytes())['nominal_width']
    widths=np.unique(np.r_[0,1e-14,best,p.wp.WIDTH])
    for center,view in [('C0','2A'),('C2','2B'),('C1','2B_CV')]:
        limit=p.core.limit(d[center],d['C1'],d['var'])
        if center!='C0':
            signatures['T1_'+view]=write_arm(folder,'T1_'+view,keys=d['key'],grid=p.wp.WIDTH,holds=p.core.natural.holds(limit,p.wp.WIDTH))
        if center=='C1':continue
        cold=p.core.natural.holds(limit,[p.core.config()['default_width']])[0]
        zh=np.stack([zhang_holds(d['dz'+view],d['order'],cold,w) for w in widths])
        for k,grid,holds in [('T3',widths,zh),('T2',p.wp.WIDTH,cheng_grid(d[center],d['C2'],d['cov']))]:
            name=k+'_'+view
            signatures[name]=write_arm(folder,name,keys=d['key'],grid=grid,holds=holds)
    m=models()
    corrections=np.array([m['corrections'][str(g)]['subtract_s'] for g in d['source']])
    for key,y in [('T4',m['direct'].predict(d['x'])),('T5a',m['cqr'].predict(d['x'])-corrections)]:
        signatures[key]=write_arm(folder,key,keys=d['key'],grid=p.wp.SCALES,holds=p.wp.scaled(np.clip(y,0,10)))
    p.jsonwrite(stamp,dict(version=version,panel=scene,unit=unit,protocol=mode,donors=donors,n=len(ix),sha256=signatures))
    return spec


@lru_cache(maxsize=1)
def AMOV_GROUPS():
    return p.pd.read_csv(p.F3/'screening.csv').set_index('flight_id').group.to_dict()


def jobs():
    for s in range(821100,821148):
        for g in ('R16','M8'): yield g,str(s),'sim_bank'
    for mode in ('past_days_other_uav','past_days_only','LODO','sim_bank'):
        for u in sorted(ORIG_WINS,key=lambda x:PROTOCOLS[x]['day']):yield 'AMOVFLY',u,mode
    for mode in ('sim_bank','past_days_only','LODO'):
        for u in ORIG_LOGS:yield 'IDF_DS',u,mode
