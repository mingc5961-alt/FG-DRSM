"""E2 B5 flight replay. Frozen inference only, no training, no threshold selection."""
import ast
import csv
import hashlib
import json
import math
import os
import sys
import types
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context

if not __debug__:
    raise RuntimeError("Do not use python -O")
out = Path(sys.argv[1]).resolve()
stage = sys.argv[2]
home = Path(os.environ["H"])
study = home / "new/study"
fl = home / "new/flight_d81"
cache = out / "frozen"
assert out != home and all(not out.is_relative_to(root.resolve()) for root in
                           (fl, study, home/"restored", home/"src-edf", home/"assets"))
workers = int(os.environ.get("E2_WORKERS", "2"))
assert workers >= 1
banks = {"AMOV": "PAST_OTHER_UAV", "IDF": "PAST_DAY"}
old = ("F", "SE", "SL", "K", "CQR")
deep = ("C4-81", "C7-81")
arms = old + deep
cad = 3.4
rate_in = 40.625e6
def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def verified(path, *hashes):
    digest = sha(path)
    if digest not in hashes:
        raise RuntimeError(f"Frozen file differs: {path}, sha256={digest}")
    return digest

# The published test_lock uses $FG_HOME. The original lock includes absolute
# paths. Pin BOTH known forms without editing the source or re-signing a lock.
hashes = {
    "manifest.json":"65d1410633e420307b23a1fb3503832bea8e172f0d3040094d940ce625ea25ab",
    "d81_flights.py":"06cadd952a9ef1d73fddefce58898fffde8d67090c48942cb68607131633ac19",
    "baseline.py":"10f7e2564e21ef57224f63725c79f711cdfdfc91d6a97a3ee489c681ee41f8f1",
    "results/by_day_views.csv":"e538d0bf7f3aa334dd2223ed04df2ff818843b6e014efae989010fd968cc62bc",
    "results/summary_8.csv":"772eff07ff2eb7aa7439eac4fde19fcfd100cac7f62b3ccc38ba9cb68d914b92",
}
for name, expected in hashes.items():
    verified(fl/name, expected)
refs = json.loads((fl/"manifest.json").read_bytes())["reference_hashes"]
orig = refs["new/study/test_lock.json"]
public = "ea6378bbb2fff2ca74c2e2e30882d6b2662a6f39639a6067bdff4f367d384dcf"
assert (study/"locks/test_lock.sha256").read_text().strip() == orig
version = verified(study/"test_lock.json", orig, public)
lock = json.loads((study/"test_lock.json").read_bytes())
assert lock["scales"] == {"F":0.8, "C4-81":1., "C7-81":0.9}
published = {
    "C4-81/inner.json":"6e5a54bae808c59f5ecc68280c9d57c209388efa9bab202fb8fe778701d9dbed",
    "C4-81/training.json":"bf7aabe12cc1a4951c93039b1040804981ce6a5a3644c2e65f6ec6f5f3bc6c87",
    "C7-81/inner.json":"9d84aeba9d689132f255cfe6ed3b0896725c27ca7f9958dabf4426abecfc2480",
    "C7-81/training.json":"bc840d835c6dce736dd31e086c28326253fa335a8d2e230792e52be695e32d12",
}
for name, expected in refs.items():
    if name.startswith("src-edf/") or name.startswith("new/study/src/") or name.endswith(
            ("/fixed_replay.py", "/real_link.py", "/final_lock.json")):
        verified(home/name, expected)
for arm in deep:
    stem = f"new/study/models/{arm}/"
    for name in ("model.safetensors","inner.json","training.json"):
        key = stem+name
        choices = [v for k,v in lock["dev"]["files"].items() if k.endswith("/"+key)]
        assert choices == [refs[key]]
        if name == "model.safetensors":
            verified(home/key, refs[key])
        else:
            verified(home/key, refs[key], published[arm+"/"+name])
            assert json.loads((home/key).read_bytes())["weight_sha256"] == refs[stem+"model.safetensors"]
print("Verified original/published lock and weights", version, flush=True)

# Reuse the hash-pinned B5 helper functions with the explicit lock check above.
# No changes to original paths or metadata. No model is instantiated unless a
# missing C4-81 or C7-81 record is explicitly requested by 'build-neural'.
sys.path[:0] = [str(fl), str(study/"src")]
import run03_service as service
import scoring
import flight
import real_link as rr
import numpy as np
v = service.v
for name in ("flight.py", "simulation.py", "heads.py"):
    verified(v.D/name, refs["src-edf/outputs/WCL_AB_validation_run02_v2/code/"+name])
for arm in ("F", "C4", "C7"):
    assert service.CLOCKS[arm] == lock["hist"][arm]
days = {g:v.panel_days(g) for g in banks}
assert [len(value) for value in days.values()] == [17,8]
assert [sum(map(len,value.values())) for value in days.values()] == [181,18]
src = fl/"d81_flights.py"
d = types.ModuleType("d81_flights")
d.__file__ = str(src)
sys.modules[d.__name__] = d
import io, time, concurrent.futures as cf, multiprocessing as mp
vars(d).update(dict(io=io,time=time,cf=cf,mp=mp,hashlib=hashlib,Path=Path,json=json,
                    flight=flight, real_link=rr,scoring=scoring,np=np,v=v,FL=fl,
                    OLD=Path(os.environ["B"]),DAYS=days,LOCK=lock,VER=version,
                    SCENES={"AMOV":"AMOVFLY","IDF":"IDF_DS"}))
for name in ("factory","Guard","N","simulation","heads","sha","read","save","write","rawsha","mdl","CLOCKS"):
    setattr(d,name,getattr(service,name))
tree = ast.parse(src.read_bytes(),filename=str(src))
functions = [x for x in tree.body if isinstance(x, ast.FunctionDef) and x.name in
             {"inputs","run","jobs","dest"}]
assert len(functions)==4
exec(compile(ast.Module(body=functions,type_ignores=[]),str(src),"exec"), vars(d))
import baseline
assert Path(baseline.__file__).resolve() == (fl/"baseline.py").resolve()
baseline.init()
baseline.BASE = cache/"baseline"
d.FL = cache
def choose(row):
    return (row["panel"] in banks and row["arm"] in arms and
            row["bank"]==banks[row["panel"]] and float(row["cadence"])==cad)
def load(path):
    with path.open(encoding="utf-8-sig",newline="") as f:
        return [x for x in csv.DictReader(f) if choose(x)]
daily = {(x["panel"],x["day"],x["arm"]):x for x in load(fl/"results/by_day_views.csv")}
total = {(x["panel"],x["arm"]):x for x in load(fl/"results/summary_8.csv")}
assert len(daily)==175 and len(total)==14
keys = {(r["panel"],r["day"],r["arm"]):k for k,r in baseline.REF.items() if choose(r)}
assert len(keys)==125
def deep_job(a,g,t,u):
    return (a,g,t,u,"FROZEN",cad)
def locate(relative):
    for parent in (fl,cache):
        path=parent/relative
        if path.exists() and (relative.parts[0]!="baseline" or path.with_suffix(".zst").exists()):
            return path
    return None
def old_path(k):
    return locate(Path("baseline")/(k+".npz"))
def neural_path(job):
    return locate(d.dest(job).relative_to(cache))
def missing():
    x=[k for k in keys.values() if old_path(k) is None]
    y=[j for arm in deep for j in d.jobs(arm) if j[-1]==cad and neural_path(j) is None]
    return x,y

def fill_base(key):
    # Archive writers create NPZ and ZST separately. Never replace an orphan.
    target=baseline.BASE/(key+".npz")
    if target.exists() or target.with_suffix(".zst").exists():
        raise RuntimeError(f"Partial scratch cache at {target}. Use a fresh E2 output path.")
    check=baseline.one(key)
    assert check["event_match"]==check["flight_match"]==1
    return key
def fill_neural(job):
    assert job[0] in deep and job[4]=="FROZEN" and job[-1]==cad
    assert not d.dest(job).exists()
    return d.run(job)
def parallel(fn,jobs):
    if not jobs:
        return
    with ProcessPoolExecutor(max_workers=workers,mp_context=get_context("fork")) as pool:
        for i,item in enumerate(pool.map(fn,jobs),1):
            if i==len(jobs) or i%10==0:
                print(fn.__name__,i,"/",len(jobs),flush=True)
            yield item

def read_npz(path):
    with np.load(path,allow_pickle=False) as z:
        r={k:z[k] for k in z.files}
    r["info"]=json.loads(str(r.pop("meta")))
    return r
def read_old(g,t,arm):
    key=keys[g,t,arm]
    path=old_path(key)
    z=read_npz(path)
    m=z["info"]
    assert m["task"]==baseline.MAN[key] and m["source"]==hashes["baseline.py"]
    assert sha(path.with_suffix(".zst"))==baseline.SUM[key]==m["check"]["event_sha"]
    assert all(m["check"][x]==1 for x in ["event_match","flight_match","count_match","centers_match","prefix_match"])
    a=m["summary"]
    assert a["flights"]==baseline.UNITS[key]
    assert float(m["task"]["factor"])==float(daily[g,t,arm]["scale"])
    return z
def read_deep(job,obs_hash,truth_hash):
    z=read_npz(neural_path(job))
    m=z["info"]
    assert m["lock"] in (orig, public)
    assert str(z["stamp"])==v.digest([job,m["lock"],hashes["d81_flights.py"]])
    assert tuple(m[k] for k in ("arm","panel","day","unit","bank","cadence"))==job
    assert not m["retrieval_violations"] and not m["donors"]
    assert m["scale"]==lock["scales"][job[0]] and m["delay"]==lock["hist"][job[0][:2]]
    assert m["obs_sha"]==obs_hash and m["truth_sha"]==truth_hash==d.rawsha(z["truth"])
    np.testing.assert_array_equal(scoring.issued(z["raw"],m["scale"]),z["d"])
    return z

def compare(x,y,atol=1e-8):
    if not math.isclose(float(x),float(y),abs_tol=atol,rel_tol=1e-11):
        raise ArithmeticError((x,y))

def tdma(lo,hi,cut,q):
    # Archive v6 real_patch.schedule, with the final cell guarded for roundoff.
    starts=lo+np.arange(int(np.ceil((hi-lo)/(16*q))))*(16*q)
    edge=np.unique(np.clip(np.r_[cut,starts,starts+q],lo,hi))
    x,y=edge[:-1],edge[1:]
    mid=.5*(x+y)
    return x,y-x,np.clip(np.searchsorted(cut,mid,side="right")-1,0,len(cut)-2),np.remainder(mid-lo,16*q)<q

def ledger(unit,parts,plans,delay):
    radio=rr.p.closed.Radio(parts[0][2].cfg)
    radio.threshold-=5.
    sums={k:0.0 for k in ("duration","exclusive","exclusive_full","full","loaded","permitted","bad","active","missed","solo_tx","solo_lost")}
    accumulated=[0.,0.]
    for j,((lo,hi,w),seq) in enumerate(zip(parts,plans,strict=True)):
        end=np.array([q.end for q in seq])
        centers=np.stack([q.center for q in seq])
        until=end+np.array([q.hold for q in seq])
        # B5's delayed_measure changes both activation and the sensing mask.
        cut=np.unique(np.clip(np.r_[lo,hi,lo+.02*np.arange(int(np.ceil((hi-lo)/.02))),
                                      end,end+delay,end-rr.p.closed.COST,until],lo,hi))
        a,b=cut[:-1],cut[1:]
        dt=b-a
        mid=(a+b)/2
        ix=np.searchsorted(end+delay,mid,side="right")-1
        nxt=np.minimum(np.searchsorted(end,mid),len(end)-1)
        sensing=(mid>=end[nxt]-rr.p.closed.COST)&(mid<end[nxt])
        allowed=(ix>=0)&(mid<until[ix])&~sensing
        rate=np.zeros(len(mid))
        bad=np.zeros(len(mid),bool)
        ts=mid[allowed]
        if len(ts):
            i=ix[allowed]
            h=np.clip((ts-end[i])*2,0,20)
            k=h.astype(int)
            pred=centers[i,k]+(h-k)[:,None]*(centers[i,np.minimum(20,k+1)]-centers[i,k])
            aim=rr.angles(pred)
            xyz=(np.column_stack([np.interp(ts,w.times,val) for val in w.positions[0].T])
                 if hasattr(w,"positions") else w.truth(0,ts)[0])
            shadow=rr.shadow_field(unit,j,w,int(np.ceil((hi-lo)/.02))+2)
            sh=np.interp((ts-lo)/.02,np.arange(len(shadow)),shadow)
            nom=radio.snr(pred,aim,(32,32))
            mcs=np.searchsorted(radio.threshold,nom,side="right").clip(1,len(radio.se))-1
            rate[allowed]=radio.goodput(radio.snr(xyz,aim,(32,32),sh),mcs)[0]
            bad[allowed]=10*np.log10(1024/rr.array_gain(aim,rr.angles(xyz),(32,32)))>3
        sums["duration"]+=hi-lo
        # Freeze the channel evaluations, splitting only their time weights.
        cfg=w.cfg["simulation"]
        q=cfg["tdma_quantum_s"]
        assert q>0
        for idx,(start,length,cell,on) in enumerate((
                (a,dt,np.arange(len(dt)),np.ones(len(dt),bool)),tdma(lo,hi,cut,q))):
            use=allowed[cell]&on
            cap=rate[cell]*np.where(use,length,0.)
            mis=bad[cell]&use
            offered=rate_in*(start-lo)+accumulated[idx]
            service=np.cumsum(cap)
            unused=np.maximum.accumulate(np.maximum(service-offered,0.))
            delivered=service-unused
            bits=delivered[-1]
            compare(bits,service[-1]-max(0.,(service-offered).max()),1e-6)
            assert -1e-3<=bits<=cap.sum()+1e-3
            accumulated[idx]+=rate_in*(hi-lo)-bits
            assert accumulated[idx]>=-1e-3
            if idx==0:
                sums["exclusive"]+=bits
                sums["exclusive_full"]+=cap.sum()
                sums["solo_tx"]+=length[use].sum()
                sums["solo_lost"]+=length[mis].sum()
                continue
            backlog=np.maximum(0.,offered-np.r_[0.,delivered[:-1]])
            frac=np.divide(np.minimum(backlog,cap),cap,out=(backlog>0).astype(float),where=cap>0)
            active=length*frac*use
            sums["full"]+=cap.sum()
            sums["loaded"]+=bits
            sums["permitted"]+=length[use].sum()
            sums["bad"]+=length[mis].sum()
            sums["active"]+=active.sum()
            sums["missed"]+=active[mis].sum()
    assert sums["active"]<=sums["permitted"]+1e-8
    assert max(sums["exclusive"],sums["full"])<=sums["exclusive_full"]+1e-3
    assert sums["loaded"]<=sums["full"]+1e-3
    assert sums["loaded"]<=rate_in*sums["duration"]+1e-3
    return sums

def one_day(spec):
    g,t=spec
    cached={arm:read_old(g,t,arm) for arm in old}
    f=cached["F"]
    ref=f["info"]["summary"]
    units=days[g][t]
    for arm,z in cached.items():
        a=z["info"]["summary"]
        assert [r["unit"] for r in a["flights"]]==units
        assert a["centers"]==ref["centers"] and a["prefix_hash"]==ref["prefix_hash"]
        for name in ("L","lap","units","times","ok"):
            np.testing.assert_array_equal(z[name],f[name])
    rows=[]
    for j,u in enumerate(units):
        parts,ts,obs,obs_hash=d.inputs(g,u,cad)
        oh,truth_hash=ref["input_signatures"][u]
        assert oh==obs_hash
        mask=f["units"]==u
        truth=f["truth"][mask[f["ok"]]]
        assert d.rawsha(truth)==truth_hash
        times=np.asarray([o.t for seq in obs for o in seq])
        laps=np.asarray([k+1 for k,seq in enumerate(obs) for _ in seq])
        ok=np.array([o.t+10<=hi for (lo,hi,w),seq in zip(parts,obs,strict=True) for o in seq])
        for arm in arms:
            b=daily[g,t,arm]
            if arm in old:
                z=cached[arm]
                selector=mask
                c=f["centers"][selector]
                radio=z["info"]["summary"]["flights"][j]
                delay=z["info"]["summary"]["delay_s"]
            else:
                z=read_deep(deep_job(arm,g,t,u),oh,truth_hash)
                selector=np.ones(len(z["d"]),dtype=bool)
                c=z["centers"]
                radio=z["info"]["radio"]
                delay=z["info"]["delay"]
                np.testing.assert_array_equal(z["truth"],truth)
            compare(b["delay_ms"],delay*1000)
            for k,values in (("times",times),("lap",laps),("ok",ok)):
                np.testing.assert_array_equal(z[k][selector],values)
            h=z["d"][selector]
            life=z["L"][selector[z["ok"]]]
            assert c.shape==(len(times),21,3) and len(life)==ok.sum()
            assert np.isfinite(c).all() and np.isfinite(h).all() and np.isfinite(life).all()
            made=[[types.SimpleNamespace(end=times[i],center=c[i],hold=h[i])
                   for i in np.flatnonzero(laps==k+1)] for k in range(len(parts))]
            a=ledger(u,parts,made,delay)
            compare(a["duration"],radio["duration_s"])
            compare(a["exclusive"]/1e6/a["duration"],radio["net_mbps"])
            compare(a["solo_tx"],radio["transmit_s"])
            compare(a["solo_lost"],radio["transmit_s"]*(radio["tx_unlock_pct"] or 0.)/100)
            rows.append(dict(panel=g,bank=banks[g],day=t,unit=u,arm=arm,delay_ms=1000*delay,
                             eligible=int(ok.sum()),events=int(np.sum(h[ok]>life+1e-8)),
                             effective=float(np.minimum(h[ok],life).sum()),**a))
    totals=[]
    for arm in arms:
        items=[r for r in rows if r["arm"]==arm]
        b=daily[g,t,arm]
        record={k:sum(float(r[k]) for r in items) for k in items[0] if k not in
                ("panel","bank","day","unit","arm","delay_ms")}
        for k in ("duration","effective","eligible","events"):
            compare(record[k],b[k])
        for k,other in [("exclusive","bits"),("solo_tx","tx"),("solo_lost","lost")]:
            compare(record[k],b[other],1e-4)
        totals.append(dict(panel=g,bank=banks[g],day=t,arm=arm,flights=len(items),**record))
    return rows,totals

def stats(x,uncertain=False):
    degenerate=uncertain or not np.isfinite(x).all() or np.ptp(x)<1e-14
    vals=(None,None,None) if degenerate else 2*x[0]-np.quantile(x[1:],[.975,.025,.05])
    return dict(estimate=x[0] if np.isfinite(x[0]) else None,low=vals[0],high=vals[1],
                upper=vals[2],uncertain=int(degenerate))

def summarize(data):
    summary=[]
    pairs=[]
    for g in banks:
        n=len(days[g])
        draw=np.random.default_rng(20261213).integers(0,n,(10000,n))
        w=np.stack([np.ones(n),*[np.bincount(a,minlength=n) for a in draw]])
        ref={}
        for arm in arms:
            rows=sorted((x for x in data if x["panel"]==g and x["arm"]==arm),key=lambda x:x["day"])
            assert [x["day"] for x in rows]==sorted(days[g])
            def col(name):
                return w@np.asarray([x[name] for x in rows])
            def ratio(a,b,scale):
                top=col(a)*scale
                bot=col(b)
                return np.divide(top,bot,out=np.full_like(top,np.nan),where=bot>0)
            metrics=dict(G_exclusive_Mbps=ratio("exclusive","duration",1e-6),
                         G_exclusive_full_Mbps=ratio("exclusive_full","duration",1e-6),
                         G_shared_Mbps=ratio("loaded","duration",1e-6),
                         G_full_Mbps=ratio("full","duration",1e-6),
                         D_shared_pct=ratio("permitted","duration",100.),
                         misaligned_loaded_pct=ratio("missed","active",100.),
                         misaligned_permitted_pct=ratio("bad","permitted",100.),
                         R_pct=ratio("events","eligible",100.),T_s=ratio("effective","eligible",1.))
            b=total[g,arm]
            for key,original in [("R_pct","risk_pp"),("T_s","effective_s"),("G_exclusive_Mbps","link_Mbps")]:
                compare(metrics[key][0],b[original])
            assert col("eligible")[0]==int(b["n"])=={"AMOV":9050,"IDF":4706}[g]
            if arm=="F":
                ref=metrics
            for name,x in metrics.items():
                meta=dict(panel=g,bank=banks[g],cadence=cad,days=n,metric=name)
                summary.append(dict(**meta,arm=arm,**stats(x)))
                if arm!="F":
                    q=ref[name]
                    uncertain=name=="R_pct" and (np.ptp(q)<1e-14 or np.ptp(x)<1e-14)
                    pairs.append(dict(**meta,left="F",right=arm,**stats(q-x,uncertain)))
    v.table(out/"summary.csv",summary)
    v.table(out/"paired_F_minus_other.csv",pairs)

def main():
    a,b=missing()
    print("Missing old day archives",len(a),"/ 125, neural flight archives",len(b),"/ 398")
    if stage in ("check","build-base"):
        v.save(out/"inventory.json",dict(version=version,source=hashes,
               worker_script=sha(Path(__file__)),missing_baseline=a,missing_neural=b))
        flag=out/"need-network"
        if b:
            flag.write_text(str(len(b)))
        elif flag.exists():
            flag.unlink()
    if stage=="check":
        print("Next: build" if a or b else "Next: smoke")
        return
    if stage=="build-base":
        list(parallel(fill_base,a))
        return
    if stage=="build-neural":
        list(parallel(fill_neural,b))
        return
    assert stage in ("smoke","run")
    if a or b:
        raise RuntimeError("Missing plan caches. Complete 'build' first.")
    jobs=[(g,t) for g in banks for t in sorted(days[g])]
    if stage=="smoke":
        jobs=[(g,sorted(days[g])[0]) for g in banks]
    flights,aggregates=[],[]
    for rec,totals in parallel(one_day,jobs):
        flights.extend(rec)
        aggregates.extend(totals)
    if stage=="smoke":
        v.table(out/"smoke_days.csv",aggregates)
        print("Two-day regression passed. No pooled estimates written.")
        return
    assert len(flights)==199*7 and len(aggregates)==25*7
    v.table(out/"per_flight.csv",flights)
    v.table(out/"per_day.csv",aggregates)
    summarize(aggregates)
    names=["per_flight.csv","per_day.csv","summary.csv","paired_F_minus_other.csv"]
    v.save(out/"verified.json",dict(script=sha(Path(__file__)),version=version,
            days=25,units=199,bootstrap=10000,seed=20261213,files={k:sha(out/k) for k in names}))
    print("B5 anchor checks passed. E2 outputs in",out)
if __name__=="__main__":
    main()
