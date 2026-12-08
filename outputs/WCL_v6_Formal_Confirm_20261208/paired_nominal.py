"""Within-seed nominal PS-minus-comparator contrasts, including both mixed-scene groups."""
from inference import *
def compute():
    f=D/'module1_closed_loop'
    raw=pd.read_csv(f/'world_metrics.csv.gz')
    d=raw[raw.budget==849];rows=[];sources=[];zero=[]
    for (scene,group),v in d.groupby(['scene','group']):
        for a in (.03,.05):
            nominal=v[(v.alpha==a)&((v.scale==1)|(v.arm==NAT))]
            ref=nominal[nominal.arm==PS].sort_values('seed')
            for arm,vv in nominal.groupby('arm'):
                vv=vv.sort_values('seed')
                np.testing.assert_array_equal(ref.seed,vv.seed)
                for k in ('risk_pct','load_650_mbps','mean_hold_s','effective_s'):
                    delta=weighted_mean(ref[k].to_numpy()-vv[k].to_numpy())
                    rows.append(dict(scene=scene,group=group,alpha=a,reference=arm,metric=k,**estimate(delta)))
    for (b,g,grp,p),v in raw.groupby(['budget','scene','group','policy']):
        n=int(v.receipts.sum());zeros=int(v.zero.sum());rank=int(v.rank_collapse.sum());geom=int(v.geometric_20ms.sum())
        zero.append(dict(budget=b,scene=g,group=grp,policy=p,receipts=n,zero=zeros,rank=rank,geometric_20ms=geom,other=zeros-rank-geom,zero_pct=100*zeros/n))
        for i in range(4):
            ns=int(v[f'src{i}'].sum())
            sources.append(dict(budget=b,scene=g,group=grp,policy=p,source=i,n=ns,share_pct=100*ns/n))
    for name,data in [('nominal_paired',rows),('source_counts',sources),('zero_counts',zero)]:csvwrite(f/(name+'.csv'),pd.DataFrame(data))
if __name__=='__main__':compute()
