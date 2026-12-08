"""Verify all PS receipts of the initial shard through the per-policy service."""
from common import *
from module1 import F,world_for
def main():
    files=[F/'M8-821116-433.csv']
    out=[]
    for path in sorted(files):
        scene,s,_=path.stem.split('-');w=world_for(scene,int(s))
        trace=pd.read_csv(path.with_suffix('.receipts.csv.gz'))
        for p in policies(433):
            if p.arm!=PS:continue
            v=trace[trace.policy==p.tag]
            svc=load_service(433);svc.policy=p
            end=np.zeros(16);expiry=np.zeros(16)
            for r in v.itertuples():
                u=r.receipt if r.receipt<16 else np.lexsort((np.arange(16),end,expiry))[0]
                assert u==r.uid
                t=float(closed.SLOTS[r.tick]+closed.COST)
                res=svc.buy(u,w.observe(u,t))
                assert res.hold==r.hold and closed.signature(res.center)==r.center_hash and svc.tracks[u].key.hex()==r.prefix
                end[u]=t;expiry[u]=t+res.hold
            out.append(dict(shard=path.name,policy=p.tag,service_verified=len(v)))
    jsonwrite(F/'initial_dispatch_audit.json',out)
if __name__=='__main__':main()
