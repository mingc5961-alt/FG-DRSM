from binding import *
from collections import defaultdict

def compare(name,rows,ref):
    a=pd.DataFrame(rows)
    assert len(a)==len(ref)
    a.to_csv(D/(name+'.csv'),index=False)
    for k in a:
        if k not in ref:raise KeyError(k)
        if a[k].dtype.kind=='f':
            np.testing.assert_allclose(a[k],ref[k],rtol=0,atol=1e-9,equal_nan=True,err_msg=k)
        else:np.testing.assert_array_equal(a[k].astype(str),ref[k].astype(str),err_msg=k)
    print(name,len(a),list(a),flush=True)

def sim():
    scene='R16';seed=821100;b=433
    w=world_for(scene,seed)
    svc=p.load_service(b);svc.tracks=defaultdict(p.ReceiptTrack)
    rows=[]
    def buy(u,o):
        r=svc.buy(u,o);tr=svc.tracks[u]
        rows.append(dict(uid=int(u),end=o.t,prefix=tr.key.hex(),center_hash=p.closed.signature(r.center),
            choice=str(tr.result[1]),source=p.core.group(tr.result[2]),hold=float(r.hold)))
        return r
    rec,rates=run_edf(w,seed,b,buy,0)
    valid=[(u,t,r) for u,t,r,h in rec if t<=170]
    life=p.geometry(np.stack([r.center for u,t,r in valid]),np.stack([p.truth(w,u,t,np.arange(501)*.02) for u,t,r in valid]))['life_s']
    for a,x in zip(rows,life):a['life_s']=x
    f=p.D/'module1_closed_loop'/f'{scene}-{seed}-{b}.receipts.csv.gz'
    ref=pd.read_csv(f)
    compare('old_world',rows,ref[ref.policy==svc.policy.tag])
    print(rates,flush=True)

def real():
    unit=sorted(PROTOCOLS)[0]
    u,obs,ix,truth,laps,ref,donors=data_and_bank('AMOVFLY',unit,'past_days_only')
    svc=p.load_service(849);svc.tracks=defaultdict(p.ReceiptTrack)
    rows=[];plans=[]
    for i,(uid,o) in enumerate(zip(u,obs)):
        r=svc.buy(uid,o)
        if i in ix:
            tr=svc.tracks[uid]
            rows.append(dict(uid=int(uid),time=o.t,key=tr.key.hex(),choice=str(tr.result[1]),source=p.core.group(tr.result[2])))
            plans.append(r.center)
    g=p.geometry(np.stack(plans),truth)
    for k in ['life_s','position_m_3s','angle_deg_3s','beam_pass_pct_3s']:
        for row,val in zip(rows,g[k]):row[k]=val
    print(unit,donors)
    compare('old_flight',rows,ref)
if __name__=='__main__':
    print([(b,p.load_service(b).policy.tag) for b in (433,849)])
    sim();real()
