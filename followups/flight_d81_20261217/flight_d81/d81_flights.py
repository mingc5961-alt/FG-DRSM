"""Replay the run02 B5 traces with frozen run03 services. One service instance per flight."""
import os,sys,hashlib,time,json,io,concurrent.futures as cf,multiprocessing as mp
from pathlib import Path
sys.path.insert(0,os.environ['SRC'])
from run03_service import factory, Guard, N, v, simulation, heads, np, sha, read, save, write, rawsha, mdl, CLOCKS
import flight,real_link,scoring
FL=Path(os.environ['FLY'])
OLD=Path(os.environ['B'])
LOCK=read(N/'test_lock.json')
VER=sha(N/'test_lock.json')
assert VER==(N/'locks/test_lock.sha256').read_text().strip()
for a in ['C4-81','C7-81']:
    for f in ['model.safetensors','inner.json','training.json']:
        p=mdl(a)/f
        assert sha(p)==LOCK['dev']['files'][str(p)]
assert LOCK['scales']=={'F':.8,'C4-81':1.,'C7-81':.9}
for f in ['flight.py','simulation.py','heads.py']:
    assert sha(v.D/f)==sha(OLD/'code'/f)
MODES={'PAST_DAY':'past_days_only','SIM_BANK':'sim_bank','PAST_OTHER_UAV':'past_days_other_uav','NO_BANK':None}
DAYS={g:v.panel_days(g) for g in ('AMOV','IDF')}
SCENES={'AMOV':'AMOVFLY','IDF':'IDF_DS'}
assert [sum(map(len,t.values())) for t in DAYS.values()]==[181,18]
def inputs(panel,unit,cad):
    parts,ts,obs=real_link.traces(SCENES[panel],unit,cad)
    flat=[o for seq in obs for o in seq]
    assert all(a.t<b.t for a,b in zip(flat,flat[1:]))
    vals=np.array([[o.t,*o.position,*o.covariance.ravel(),*o.raw] for o in flat],dtype='<f8')
    assert np.all(np.isfinite(vals))
    return parts,ts,obs,rawsha(vals)

def load_bank(panel,unit,day,bank):
    simulation.reset_bank()
    mode=MODES[bank]
    if not mode:
        simulation.empty_bank()
        return []
    *_,donors=flight.data_and_bank(SCENES[panel],unit,mode)
    if mode=='past_days_other_uav':
        assert all(v.PROTOCOLS[k]['uav']!=v.PROTOCOLS[unit]['uav'] for k in donors)
    if mode!='sim_bank':
        prior={k for d in DAYS[panel] if d<day for k in DAYS[panel][d]}
        assert set(donors)<=prior
    return donors

def jobs(arm):
    for g,days in DAYS.items():
        banks=(['PAST_OTHER_UAV','PAST_DAY','NO_BANK','SIM_BANK'] if g=='AMOV' else ['PAST_DAY','SIM_BANK','NO_BANK']) if arm=='F' else ['FROZEN']
        for bank in banks:
            for cad in (3.4,6.7):
                for day,units in days.items():
                    for unit in units:
                        yield (arm,g,day,unit,bank,cad)

def dest(job):
    arm,g,day,u,bank,cad=job
    return FL/'runs'/arm/g/bank/str(cad)/(u+'.npz')

def run(job):
    arm,panel,day,unit,bank,cad=job
    path=dest(job)
    deep=arm!='F'
    scale=LOCK['scales'][arm]
    delay=CLOCKS[arm.split('-')[0]]
    assert delay==LOCK['hist'][arm.split('-')[0]]
    t=time.time()
    if path.exists():
        with np.load(path,allow_pickle=False) as r:
            assert str(r['stamp'])==v.digest([job,VER,sha(Path(__file__))])
        return 0
    cls=factory(arm)
    donors=[] if deep else load_bank(panel,unit,day,bank)
    parts,ts,obs,obs_sha=inputs(panel,unit,cad)
    row=dict(v.row('F',panel,'LOG'),arm=arm,bank=bank,mode='TRACE_RADIO',schedule='TRACE_BOTH',delay='NEW_P95',seconds=delay,
             aperture='32x32',amc='ARCHIVE',pilot='ARCHIVE',shift='NONE',load_mbps='650',block='B5_FLIGHT',cadence_s=str(cad))
    svc=cls(row,scale)
    plans=[];raw=[];prefix=[];groups=[];times=[]
    for j,seq in enumerate(obs):
        issued=[]
        for o in seq:
            q=svc.buy(0,o)
            assert q.end==o.t and np.isfinite(q.center).all() and q.center.shape==(21,3)
            assert heads.duration(svc.extra['raw'],scale)==q.hold
            issued.append(q);raw.append(float(svc.extra['raw']));prefix.append(svc.extra.get('prefix',''))
            groups.append(j+1);times.append(float(o.t))
        plans.append(issued)
    assert not Guard.hits
    radio=flight.delayed_measure(delay)(unit,parts,ts,plans)
    # Use the same 10s eligibility rule and interpolation as run02 flight.replay.
    life=[];actual=[];mask=[]
    for (lo,hi,w),seq,issued in zip(parts,obs,plans,strict=True):
        for o,q in zip(seq,issued,strict=True):
            good=o.t+10<=hi
            mask.append(good)
            if good:
                steps=np.arange(501)*.02
                truth=v.p.truth(w,0,o.t,steps) if hasattr(w,'positions') else w.truth(0,o.t+steps)[0]
                life.append(heads.lifetime(q.center[None],truth[None])[0])
                actual.append(truth[scoring.HZ*50])
    centers=np.stack([q.center for seq in plans for q in seq])
    dur=np.array([q.hold for seq in plans for q in seq])
    ok=np.asarray(mask);truth=np.stack(actual);L=np.asarray(life)
    err=scoring.errors(centers[ok],truth)
    assert len(L)==ok.sum() and len(dur)==len(times) and np.isfinite(err).all()
    assert np.all((L>=0)&(L<=10)) and np.array_equal(scoring.issued(raw,scale),dur)
    assert np.isfinite(radio['net_mbps']) and 0<=radio['net_mbps']<=40.62500001
    meta=dict(arm=arm,panel=panel,day=day,unit=unit,bank=bank,cadence=cad,scale=scale,delay=delay,obs_sha=obs_sha,truth_sha=rawsha(truth),donors=donors,
              lock=VER,radio=radio,run_s=time.time()-t,retrieval_violations=Guard.hits)
    stream=io.BytesIO()
    np.savez_compressed(stream,stamp=v.digest([job,VER,sha(Path(__file__))]),meta=v.encode(meta).decode(),times=times,lap=groups,
        prefix=prefix,ok=ok,raw=raw,d=dur,L=L,centers=centers,truth=truth,errors=err)
    write(path,stream.getvalue())
    return len(dur)
if __name__=='__main__':
    arm=sys.argv[1]
    todo=list(jobs(arm))
    if sys.argv[2]=='test':
        for panel in DAYS:
            j=next(j for j in todo if j[1]==panel)
            print(j,run(j),flush=True)
    else:
        # Keep long IDF flights near the front of the pool.
        todo.sort(key=lambda j:(j[1]!='IDF',j[-1],j[4],j[2]))
        start=time.time();total=0
        with cf.ProcessPoolExecutor(int(sys.argv[2]),mp_context=mp.get_context('fork')) as pool:
            pending={pool.submit(run,j):j for j in todo}
            for k,f in enumerate(cf.as_completed(pending),1):
                try: total+=f.result()
                except Exception:
                    print('FAIL',pending[f],flush=True)
                    for a in pending:a.cancel()
                    raise
                if k<=3 or k%10==0 or k==len(todo):print(v.now(),arm,k,len(todo),'new observations',total,'elapsed_s',round(time.time()-start,1),flush=True)
