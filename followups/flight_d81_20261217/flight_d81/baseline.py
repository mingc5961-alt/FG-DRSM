"""Use the original B5 dispatch and compare at the day, flight and compressed event levels."""
from d81_flights import *
from types import SimpleNamespace
import gzip,zstandard
from replay_anchor import bind
from collections import defaultdict
BASE=FL/'baseline'
def init():
    global MAN,REF,SUM,UNITS
    MAN={t['id']:t for t in read(OLD/'dispatched.json')['eval'] if t['cell']['block']=='B5_FLIGHT'}
    REF={r['task_id']:r for r in v.rows(OLD/'per_day.csv')}
    assert MAN.keys()==REF.keys() and len(MAN)==900
    SUM={Path(f).stem:h for h,f in (row.split('  ',1) for row in (OLD/'SHA256SUMS').read_text().splitlines() if row.endswith('.zst'))}
    assert MAN.keys()<=SUM.keys()
    UNITS=defaultdict(list)
    with gzip.open(OLD/'per_flights.jsonl.gz') as f:
        for line in f:
            a=json.loads(line)
            UNITS[a.pop('task_id')].append(a)
    assert sum(map(len,UNITS.values()))==199*6*6
    assert sha(v.OUT/'final_lock.json')==next(iter(MAN.values()))['v']
def one(key):
    t=MAN[key];c=t['cell'];r=v.config(c,t['clocks']);g=c['panel'];arm=c['arm']
    dest=BASE/(key+'.npz')
    if dest.exists():
        with np.load(dest,allow_pickle=False) as z:
            m=json.loads(str(z['meta']))
            assert m['task']==t and m['source']==sha(Path(__file__))
            return m['check']
    ref=REF[key];cap=[];trace=[]
    class Capture(flight.Head):
        def buy(self,uid,o):
            q=super().buy(uid,o)
            cap.append(q.center.copy())
            return q
    def keep(scene,u,cad):
        parts,ts,obs=real_link.traces(scene,u,cad)
        flat=[o for seq in obs for o in seq]
        vals=np.array([[o.t,*o.position,*o.covariance.ravel(),*o.raw] for o in flat],dtype='<f8')
        trace.append((u,rawsha(vals),parts,obs))
        return parts,ts,obs
    run=v.simulate
    if arm=='F':
        replay=bind(flight.replay,Head=Capture,real_link=SimpleNamespace(traces=keep))
        run=bind(v.simulate,replay=replay)
    a,ev,_=run(c,t['unit'],r,t['factor'])
    packed=zstandard.ZstdCompressor(level=3).compress(v.encode(ev))
    blob=hashlib.sha256(packed).hexdigest()
    exact=blob==SUM[key]
    check=dict(task_id=key,panel=g,day=t['unit'],arm=arm,bank=c['bank'],cadence=c['cadence'],event_match=int(exact),event_sha=blob,original_sha=SUM[key])
    for k in ['events','eligible','issued','censored','opportunities','zero','capped','centers','prefix_hash','day']:
        assert str(a[k])==ref[k],(key,k,a[k],ref[k])
    for k in ['effective','bits','mbps','duration','delay_s']:
        val=float(a[k])-float(ref[k])
        check[k+'_delta']=val
        assert abs(val)<=(1e-4 if k=='bits' else 1e-9),(key,k,val)
    assert float(ref['scale'])==t['factor'] and float(r['seconds'])==float(ref['delay_s'])
    check.update(centers_match=1,prefix_match=1,count_match=1,flight_match=int(v.digest(a['flights'])==v.digest(UNITS[key])),flights=len(a['flights']))
    if not check['flight_match']:
        for baseline,new in zip(UNITS[key],a['flights'],strict=True):
            assert baseline.keys()==new.keys()
            for k,b in baseline.items():
                if isinstance(b,float):assert abs(b-new[k])<1e-10,(key,k,b,new[k])
                else:assert b==new[k],(key,k,b,new[k])
    ok=np.array(['L' in e for e in ev]);idx=np.where(ok)[0];h=np.array([e['d'] for e in ev])
    life=np.array([e['L'] for e in ev if 'L' in e])
    assert a['eligible']==len(life) and a['events']==int(np.count_nonzero(h[ok]>life+1e-8))
    more={}
    if arm=='F':
        xyz=[];sig={};ctr=np.stack(cap);ptr=0
        for u,oh,parts,obs in trace:
            truth=[]
            for (lo,hi,w),seq in zip(parts,obs,strict=True):
                for o in seq:
                    assert ev[ptr]['unit']==u and ev[ptr]['t']==o.t and (o.t+10<=hi)==ok[ptr]
                    assert v.p.closed.signature(ctr[ptr])==ev[ptr]['center']
                    if ok[ptr]:
                        steps=np.arange(501)*.02
                        q=v.p.truth(w,0,o.t,steps) if hasattr(w,'positions') else w.truth(0,o.t+steps)[0]
                        truth.append(q[scoring.HZ*50])
                    ptr+=1
            sig[u]=[oh,rawsha(np.stack(truth))]
            xyz.extend(truth)
        actual=np.stack(xyz);assert len(ev)==ptr==len(ctr)
        more=dict(errors=scoring.errors(ctr[ok],actual),centers=ctr,truth=actual)
        a['input_signatures']=sig
    meta=dict(task=t,summary=a,check=check,source=sha(Path(__file__)))
    stream=io.BytesIO()
    np.savez_compressed(stream,meta=v.encode(meta).decode(),ok=ok,d=h,L=life,raw=[x['raw'] for x in ev],times=[x['t'] for x in ev],
                        lap=[x['lap'] for x in ev],units=[x['unit'] for x in ev],donors=[x['donors'] for x in ev],**more)
    write(dest,stream.getvalue())
    write(BASE/(key+'.zst'),packed)
    return check
if __name__=='__main__':
    init()
    t0=time.time()
    if sys.argv[1]=='test':
        for key in ['R0455_2024-10-22','R0457_2024-10-22','R0458_2024-10-22','R0491_2025-04-06']:
            print(one(key),flush=True)
    else:
        ids=sorted(MAN,key=lambda k:(MAN[k]['cell']['arm']!='F',-len(UNITS[k]),k))
        checks=[]
        with cf.ProcessPoolExecutor(int(sys.argv[1]),mp_context=mp.get_context('fork')) as pool:
            pending={pool.submit(one,k):k for k in ids}
            for i,f in enumerate(cf.as_completed(pending),1):
                try:checks.append(f.result())
                except Exception:
                    print('FAIL',pending[f],flush=True)
                    for a in pending:a.cancel()
                    raise
                if i<4 or i%10==0:
                    print(v.now(),i,len(ids),'event exact',sum(x['event_match'] for x in checks),'flight exact',sum(x['flight_match'] for x in checks),'seconds',round(time.time()-t0,1),flush=True)
        v.table(FL/'results/regression_900.csv',sorted(checks,key=lambda x:x['task_id']))
