"""Replay the locked IDF field cohort with the released CPU models and 32x32 geometry."""
import hashlib
import io
import json
import os
import sys
from pathlib import Path
from zipfile import ZipFile
from types import SimpleNamespace
for k in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS'): os.environ[k]='1'
import numpy as np
import pandas as pd
from prepare_data import HERE, ARCHIVE, OUT
sys.path.insert(0,str(HERE.parent/'unified_dual'))
import budget_eval as be
from route_variants import select_dual
from local_ablation import base, visit_extension
from center_router import route_centers, MAIN_FEEDBACK_MODE
sys.path.insert(0,str(HERE.parent/'local_dec02_e1'))
from center_controls import proposals
from own_swap import build as wrong_own

KEYS=['beam_pass_pct','angle_deg','position_m','position_m_3s','loss_db','life_s']
cr=be.bn.cr
fr=be.bn.fr


def measured_inputs(item,site,z):
    fix=[]; outcomes=[]; previous=[]; previous_vel=[]; previous_t=[]
    first=None
    fingerprint=hashlib.sha256()
    anchor_lon=site[1]; anchor_lat=site[0]
    for lap_num,(member,digest) in enumerate(zip(item['members'],item['gps_sha'])):
        raw=z.read(member); assert hashlib.sha256(raw).hexdigest()==digest
        d=pd.read_csv(io.BytesIO(raw))
        seconds=d['time (us)'].to_numpy()*1.e-6
        if first is None: first=seconds[0]
        t=seconds-first
        # Virtual station at the author's planned home horizontal location, 5 m above its AMSL.
        xyz=np.column_stack([6371000*np.cos(np.deg2rad(anchor_lat))*np.deg2rad(d['GPS_coord[1]']-anchor_lon),
                             6371000*np.deg2rad(d['GPS_coord[0]']-anchor_lat),d.GPS_altitude-site[2]-5])
        vel=d[['GPS_velned[1]','GPS_velned[0]','GPS_velned[2]']].to_numpy()*[.01,.01,-.01]
        start=.0031
        paid_t=start+3.5*np.arange(max(0,int(np.ceil((t[0]-start)/3.5))),int(np.floor((t[-1]-start)/3.5))+1)
        # World.observe implements the same range, angle, radial velocity and covariance model as AMOVFLY.
        obj=fr.World.__new__(fr.World); obj.cfg=fr.load_config(); obj.dt=.02
        obj.times=np.arange(int(np.ceil(t[-1]/.02))+2)*.02
        seed=int(item['raw_sha'][:8],16)
        obj.noise=fr.rng_for('idf-speedybee-frozen-v1',seed).normal(size=(1,len(obj.times),4))
        obj.truth=lambda uid,tt:(fr.linear(t,xyz,tt),fr.linear(t,vel,tt))
        hist_pos=np.concatenate(previous+[xyz]); hist_vel=np.concatenate(previous_vel+[vel]); hist_t=np.concatenate(previous_t+[t])
        for ti in paid_t:
            obs=obj.observe(0,float(ti))
            fingerprint.update(np.asarray([ti,*obs.raw],dtype='<f8').tobytes())
            idx=len(fix);fix.append((0,obs,fingerprint.hexdigest(),None,None))
            if ti+10>t[-1]: continue
            path=fr.linear(t,xyz,ti+fr.PROBES)
            v=fr.linear(t,vel,ti); speed=np.linalg.norm(v)
            past=hist_t<=ti
            dist=np.linalg.norm(hist_pos[past]-path[0],axis=1)
            leave=np.flatnonzero(dist>50) # quick lower bound only; exact 30 m departure tested below
            norms=np.linalg.norm(hist_vel[past],axis=1)
            eligible=np.flatnonzero((hist_t[past]<=ti-10)&(dist<=20)&(norms>=.5)&
                                    ((hist_vel[past]@v)>=norms*speed*np.cos(np.pi/6)))
            revisit=False
            if speed>=.5:
                for j in eligible:
                    if len(leave) and leave[-1]>j:
                        revisit=True;break
                    if (np.linalg.norm(hist_pos[past][j+1:]-hist_pos[past][j],axis=1)>30).any():
                        revisit=True;break
            outcomes.append((idx,lap_num+1,ti,revisit,path))
        previous.append(xyz);previous_vel.append(vel);previous_t.append(t)
    return fix,outcomes


def limit_weights(w,k):
    if len(w)==k:return w
    if not k:return {}
    ids=sorted(w,key=lambda i:(-w[i],i))[:k]
    scale=sum(w.values())/sum(w[i] for i in ids)
    return {i:w[i]*scale for i in ids}


def local_arms(paid,native):
    hist=[];laps=base.Lap(); results={}; counts=[]
    for row,c in zip(paid,native):
        base.append_fix(hist,laps,row[1],c)
        temporal,strict,delta,ends=base.memory(hist)
        visit=visit_extension(hist,strict,delta,ends)
        wt,ws,wv=[base.weights(x,ends) for x in (temporal,strict,visit)]
        joint=base.both(wt,wv,ends)
        k=min(len(wt),len(joint))
        a,b=limit_weights(wt,k),limit_weights(joint,k)
        assert len(a)==len(b)==k
        arms=dict(temporal=wt,visit=wv,strict=ws,time_strict=base.both(wt,ws,ends),local=joint,
                  time_k=a,route_k=b)
        for name,w in arms.items():
            results.setdefault(name,[]).append(base.corrected(c,w,delta))
        counts.append((len(wt),len(joint),k,len(wv)))
    return {key:np.stack(v) for key,v in results.items()},np.array(counts)


def replay(item,site,z,models):
    paid,outcomes=measured_inputs(item,site,z)
    ix,lap,ts,rv,truth=map(np.array,zip(*outcomes))
    n=len(paid); points=np.stack([r[1].position for r in paid]); t=np.array([r[1].t for r in paid])
    contexts=be.bn.rebuild(paid,np.arange(n))
    plain=be.sim.source.length_bank.retrieve(paid,'legacy')
    shared={key:plain[key] for key in (*be.sim.source.FIELDS,'count')}
    libs,phase=be.sim.libraries(t,points,[np.arange(n)],shared)
    for k in ('short','long'):
        np.testing.assert_array_equal(libs[k]['count'],libs['plain_'+k]['count'])
    dates=[]; diagnostics=[]
    for b,model in models.items():
        forecasts=[]
        for j in range(0,n,16):
            for i,q in enumerate(model.batch(contexts[j:j+16]),j):
                forecasts.append(cr.native.forecast(q,paid[i][1]))
        native,width=map(np.stack,zip(*forecasts))
        loc,cnt=local_arms(paid,native)
        theta,full_theta,_,cfg=cr._weights(b)
        prefix=[r[2] for r in paid]
        ext={k:proposals(native,width,lib,theta,prefix) for k,lib in libs.items()}
        s,l,ps,pl=[ext[k][0] for k in ('short','long','plain_short','plain_long')]
        def router(s,l,p,**opts): return select_dual(t,points,native,s,l,p,**opts)
        full,fullchoice=router(s,l,loc['local'])
        paths={'native':native,'external7':s,'external40':l,'local':loc['local'],'dual':full,
               'external7_nophase':ps,'hard9':np.where((np.arange(n)<9)[:,None,None],ps,loc['local'])}
        mask=np.ones(n,bool)
        paths['legacy_full']=be.sim.memory.local_predict(ps,be.sim.memory.local_inputs(paid,ps,mask),full_theta,cfg['FULL'])
        for name,ss,ll,local,opts in [
             ('generic_k',ps,pl,loc['time_k'],{}),('revisit_k',ps,pl,loc['route_k'],{}),
             ('joint_route_k',s,l,loc['route_k'],{}),('generic',ps,pl,loc['temporal'],{}),
             ('dual_no_revisit',s,l,loc['temporal'],{}),('dual_no_phase',ps,pl,loc['local'],{}),
             ('dual_no_temporal',s,l,loc['visit'],{}),('dual_no_external',s,l,loc['local'],{'external_enabled':False}),
             ('dual_no_local',s,l,loc['local'],{'local_enabled':False}),('dual_no_veto',s,l,loc['local'],{'preserve_native':False}),
             ('single7',s,s,loc['local'],{}),('single40',l,l,loc['local'],{}),
             ('wrong_external',ext['short'][1],ext['long'][1],loc['local'],{}),
             ('time_only_routed',ps,pl,loc['temporal'],{'external_enabled':False})]:
            paths[name],_ =router(ss,ll,local,**opts)
        right,wrong,_,swapped=wrong_own(paid,native)
        np.testing.assert_allclose(right,loc['local'],atol=1e-8)
        paths['wrong_own'],_=router(s,l,wrong)
        paths.update({k:v for k,v in loc.items() if k in ('temporal','visit','strict','time_strict')})
        for name,p in paths.items():
            np.testing.assert_allclose(p[:,0],points,atol=1e-8)
            metrics=be.score180.geometry(p[ix],truth)
            dates.append(pd.DataFrame(dict(log=item['log'],date=item['date'],lap=lap,t=ts,revisit=rv,backbone=b,arm=name,
                                           **{k:metrics[k] for k in KEYS})))
        diagnostics.append(pd.DataFrame(dict(log=item['log'],backbone=b,t=t,prefix=prefix,scored=np.isin(np.arange(n),ix),
                        temporal_count=cnt[:,0],combined_count=cnt[:,1],matched_local_count=cnt[:,2],spatial_support=cnt[:,3],
                        ext_short=shared['count'],ext_long=libs['long']['count'],phase=phase,full_choice=fullchoice,wrong_own_swapped=swapped,
                        change_k=np.linalg.norm((paths['generic_k']-paths['revisit_k']).reshape(n,-1),axis=1)>1e-8)))
    return pd.concat(dates),pd.concat(diagnostics)


if __name__=='__main__':
    spec=json.loads((OUT/'manifest.json').read_text())
    parts=OUT/'sorties';parts.mkdir(exist_ok=True)
    models=cr.models(2)
    with ZipFile(ARCHIVE) as z:
        for c in spec['cohort']:
            dst=parts/(c['log']+'.csv.gz')
            if dst.exists():continue
            data,diag=replay(c,spec['home_amsl'],z,models)
            diag.to_csv(parts/(c['log']+'-checks.csv.gz'),index=False)
            tmp=dst.with_suffix('.partial')
            data.to_csv(tmp,index=False,compression='gzip');tmp.replace(dst)
            print('completed',c['log'],c['date'],len(diag)//2,flush=True)
