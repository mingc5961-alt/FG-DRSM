"""Additional evaluation on the earlier v6 fixed-prefix schedule, NOT on B5 windows."""
from d81_flights import *
import fixed_replay as fix
from run03_service import neural
from replay_anchor import bind
from collections import defaultdict
import e1_tables
p=fix.p
V6=fix.HERE
ROOM=FL/'legacy'
MODES35={'AMOV':['past_days_other_uav','past_days_only','sim_bank','LODO'],'IDF':['sim_bank','past_days_only','LODO']}
def cases():
    for g in ['IDF','AMOV']:
        for day,units in DAYS[g].items():
            for u in units:
                yield (g,u)
def get(g,u,bank):
    payload=fix.data_and_bank(SCENES[g],u,bank)
    users,obs,ix,truth,laps,ref,donors=payload
    key=b'';keys=[]
    for o in obs:
        key=hashlib.sha256(key+np.asarray([o.t,*o.position,*o.covariance.ravel()],dtype='<f8').tobytes()).digest()
        keys.append(key.hex())
    np.testing.assert_array_equal(np.array(keys)[ix],ref.key.to_numpy(str))
    np.testing.assert_allclose([obs[j].t for j in ix],ref.time,atol=1e-10,rtol=0.)
    np.testing.assert_array_equal(laps,ref.lap)
    np.testing.assert_array_equal(users[ix],ref.uid)
    assert np.all(users==0)
    return payload
def neural_unit(job):
    g,u=job
    scene=SCENES[g]
    from run03_service import setup
    setup(True)
    import deep_replay as dp
    # Histories identical across bank choices. No neural model reads a donor.
    payload=get(g,u,'sim_bank')
    _,obs,ix,truth,laps,ref,_=payload
    rows=[]
    for arm in ['C4-81','C7-81']:
        net,quant=neural(arm)
        path=ROOM/arm/g/(u+'.npz')
        path.parent.mkdir(exist_ok=True,parents=True)
        tmp=path.with_suffix('.tmp.npz')
        score=bind(dp.score,data_and_bank=lambda *args:payload)
        score(arm[:2],net,read(mdl(arm)/'inner.json'),scene,u,'sim_bank','cpu',tmp)
        with np.load(tmp) as z:
            np.testing.assert_array_equal(z['key'],ref.key.to_numpy(str))
            np.testing.assert_array_equal(z['lap'],laps)
            assert np.all(np.isfinite(z['holds'])) and np.all(np.isfinite(z['plan']))
            assert '0.05' in z['grid']
        tmp.replace(path)
        assert not Guard.hits
        rows.append(dict(panel=g,unit=u,arm=arm,obs=len(obs),n=len(ix),prefix_match=1,keys=v.digest(ref.key.tolist()),truth=rawsha(truth),sha256=sha(path),guard_hits=Guard.hits,lock=VER))
    return rows
def old_unit(job):
    g,u,bank=job
    scene=SCENES[g]
    users,obs,ix,truth,laps,ref,donors=get(g,u,bank)
    tracks={'C0':p.ReceiptTrack(),'C10':fix.LocalOnly(),'C11':p.NoLocal()}
    sel=set(ix.tolist());out=defaultdict(list)
    policy=[q for q in p.GRID if q.arm==p.PS and '-0.05-1-mixed' in q.tag]
    assert len(policy)==1
    for j,o in enumerate(obs):
        for arm,tr in tracks.items():
            mu,var=tr.update_kf(o.t,o.position)
            (plan,_),_,c=tr.paid(o,True,False,True)
            if j not in sel:continue
            out[arm].append(plan)
            if arm=='C0':
                out['key'].append(tr.key.hex())
                out['C1'].append(mu);out['C2'].append(c['native'])
                out['T0'].append(p.core.sign(c,plan,o,mu,var,policy)[0][0])
    np.testing.assert_array_equal(ref.key,out['key'])
    m=dict(key=ref.key.to_numpy(str),order=np.arange(len(ix))+1,lap=laps)
    if g=='AMOV':m['flight_group']=np.repeat(fix.AMOV_GROUPS()[u],len(ix))
    db=V6/'tables_csv/E1'/scene/u/bank
    tab=p.pd.read_csv(db/'centers.csv').set_index(['method','subgroup'])
    b=p.pd.read_csv(db/'holds.csv.gz',dtype={'workpoint':str})
    b=b[(b.method=='T0') & (b.workpoint==policy[0].tag)].set_index('subgroup')
    rows=[]
    for arm in ['C0','C1','C2','C10','C11']:
        arr=np.stack(out[arm]);scores=p.geometry(arr,truth)
        if arm=='C0' and bank==('past_days_only' if g=='AMOV' else 'sim_bank'):
            for k in ['position_m_3s','angle_deg_3s','beam_pass_pct_3s','life_s']:
                np.testing.assert_allclose(scores[k],ref[k],rtol=0,atol=1e-9)
        for label,mask in e1_tables.strata(scene,u,m).items():
            r=summary35(arr,scores,truth,mask)
            expected=tab.loc[arm,label]
            assert expected.n==mask.sum()
            delta=max(abs(expected[k]-x) for k,x in r.items())
            assert delta<1e-9,(job,arm,label,delta,r,expected)
            td=0.
            if arm=='C0':
                h=hold35(scores['life_s'][mask],np.array(out['T0'])[mask])
                td=max(abs(b.loc[label,k]-x) for k,x in h.items())
                assert td<1e-9,(job,label,h,b,td)
            rows.append(dict(panel=g,unit=u,bank=bank,arm=arm,subgroup=label,n=int(mask.sum()),keys=v.digest(out['key']),truth=rawsha(truth),max_abs_error=delta,T0_max_abs_error=td if arm=='C0' else ''))
    return rows
def summary35(arr,scores,truth,mask):
    r={}
    for h in (1,2,3):
        v=(np.linalg.norm(arr[:,2]-truth[:,50],axis=1) if h==1 else scores[f'position_m_{h}s'])[mask]
        r[f'rmse_{h}s_m']=np.sqrt(np.mean(v**2));r[f'p90_{h}s_m']=np.quantile(v,.9)
    r.update(angle_deg_3s=scores['angle_deg_3s'][mask].mean(),hit_pct_3s=scores['beam_pass_pct_3s'][mask].mean(),geometry_life_s=scores['life_s'][mask].mean())
    return r
def hold35(life,d):
    delta=d-life
    return dict(risk_pct=100*np.mean(delta>1e-8),effective_s=np.minimum(d,life).mean(),mean_hold_s=d.mean(),U_s=np.maximum(0,-delta).mean(),O_s=np.maximum(0,delta).mean())
if __name__=='__main__':
    mode=sys.argv[1];proc=int(sys.argv[2]);fn=old_unit if mode=='old' else neural_unit
    todo=list(cases()) if mode=='deep' else [(g,u,b) for g,u in cases() for b in MODES35[g]]
    if proc==0:
        for g in DAYS:print(fn(next(j for j in todo if j[0]==g))[:1],flush=True)
    else:
        start=time.time(); rec=[]
        with cf.ProcessPoolExecutor(proc,mp_context=mp.get_context('fork')) as pool:
            pending={pool.submit(fn,j):j for j in todo}
            for i,f in enumerate(cf.as_completed(pending),1):
                try:rec.extend(f.result())
                except Exception:
                    print('FAIL',pending[f],flush=True)
                    for k in pending:k.cancel()
                    raise
                if i<=3 or i%20==0 or i==len(todo):print(v.now(),i,len(todo),round(time.time()-start,1),flush=True)
        v.table(FL/f'results/v6_{mode}_check.csv',sorted(rec,key=lambda x:(x['panel'],x['unit'],x['arm'],x.get('bank',''),x.get('subgroup',''))))
