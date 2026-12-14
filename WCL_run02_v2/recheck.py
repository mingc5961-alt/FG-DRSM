"""Read archived world outputs only. Python 3.11+, numpy. No simulator imports."""
import argparse, csv, gzip, json, hashlib
from collections import defaultdict
from pathlib import Path
import numpy as np

def main():
    p=argparse.ArgumentParser()
    p.add_argument("archive",type=Path)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    path=args.archive/"per_world.csv.gz"
    out=args.out
    out.mkdir(parents=True,exist_ok=True)
    data=defaultdict(dict)
    pairs=defaultdict(dict)
    total=0
    with gzip.open(path,"rt",encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            total+=1
            if not (r["method"] in {"F","K","Q","KS","NM","DQ","CQR"} and r["schedule"]=="EDF" and r["target_pct"]=="1.5"
                    and r["op_dev_panel"]=="DEFAULT" and r["op_dev_budget"]=="DEFAULT"
                    and r["bank"]=="NATIVE" and r["shift"]=="NONE" and r["pilot"]=="ARCHIVE"
                    and r["variant"]=="BASE" and r["block"] in ("DEPLOY","WIDTH","SERVICE","BUDGET")):
                continue
            seed=int(r["cluster_key"])
            key=tuple(r[k] for k in ("panel","method","budget","aperture","amc","scale","center_sources","head_sources","lap_hint","delay"))+(seed,)
            load=r["load_mbps"]
            assert load not in pairs[key]
            pairs[key][load]=r
            if load=="650" and r["aperture"]=="32x32" and r["amc"]=="ARCHIVE" and r["delay"]=="P95":
                group=(r["panel"],int(r["budget"]),r["method"])
                assert seed not in data[group]
                data[group][seed]=r
    assert total==53664
    errs=[]
    for pair in pairs.values():
        if "FULL" not in pair: continue
        a,b=pair["650"],pair["FULL"]
        assert all(a[k]==b[k] for k in ("centers","events","issued","effective","eligible","delay_s"))
        errs.append(abs(float(a["capacity_mbps"])-float(b["mbps"])))
    assert len(errs)>0 and max(errs)<1e-9
    meta=dict(archive_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),total_world_rows=total,
              matched_full_rows=len(errs),max_abs_error_mbps=max(errs),bootstrap=10000,rng=20261211,
              interpretation="Post hoc. 650 and FULL share update and steering decisions. No inference on other policies.")
    mx={data["M8",849,k][i]["task_id"]:(k,i) for k in ["F","K"] for i in data["M8",849,k]}
    subs=defaultdict(dict)
    with gzip.open(args.archive/"subgroups.csv.gz","rt",encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            if row["task_id"] in mx and row["subgroup"] in ("regular","random"):
                subs[mx[row["task_id"]]][row["subgroup"]]=float(row["n"])
    assert len(subs)==384 and all(len(a)==2 and sum(a.values())==803 for a in subs.values())
    x,y=[np.array([subs[k,i]["random"] for i in sorted(data["M8",849,k])]) for k in ["F","K"]]
    resamp=np.random.default_rng(20261211).integers(0,192,(10000,192))
    d=x-y
    meta["M8_random_fully_followed_updates"]=dict(F=x.mean(),K=y.mean(),delta=d.mean(),
        basic95=(2*d.mean()-np.quantile(d[resamp].mean(1),[.975,.025])).tolist())
    print(meta)
    (out/"capacity_check.json").write_text(json.dumps(meta,indent=2),encoding="utf-8")
    rows=[]
    for scene in ["R16","M8"]:
        for budget in [433,640,849,1440,2880,5760]:
            x=data[scene,budget,"F"]
            for other in (["K","DQ","CQR","KS","NM","Q"] if budget==849 else ["K","CQR"]):
                y=data[scene,budget,other]
                assert set(x)==set(y)
                for n in ([192,48] if budget==849 else [48]):
                    idx=sorted(x)[:n]
                    assert idx==list(range(9614000,9614000+n))
                    z=np.random.Generator(np.random.PCG64(20261211)).integers(0,n,(10000,n))
                    for m in ["mbps","capacity_mbps","risk_pp"]:
                        def stat(a):
                            if m=="risk_pp":
                                u,v=(np.array([float(a[i][k]) for i in idx]) for k in ["events","issued"])
                                return 100*u.sum()/v.sum(),100*u[z].sum(1)/v[z].sum(1)
                            u=np.array([float(a[i][m]) for i in idx])
                            return u.mean(),u[z].mean(1)
                        f,fr=stat(x)
                        c,cr=stat(y)
                        d=f-c
                        lo,hi=d-np.quantile(fr-cr-d,[.975,.025])
                        rows.append(dict(scene=scene,budget=budget,n=n,method="F",comparator=other,
                            metric=m,F=f,reference=c,delta=d,basic95_low=lo,basic95_high=hi,
                            relative_percent=100*d/c if c and m!="risk_pp" else "",analysis="secondary_unadjusted"))
                        if other=="K" and m=="capacity_mbps":
                            print(scene,budget,n,other,m,*(round(t,3) for t in [f,c,d,lo,hi]))
    with (out/"run01_pairs.csv").open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)
if __name__=="__main__":main()
