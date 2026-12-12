"""Supplementary split timings on same historical paid inputs. Excluded from deployed P95."""
from development import *
from cpu_benchmark import least_busy
import heads
def split():
    p.warm()
    core=least_busy()
    os.sched_setaffinity(0,{core})
    now=time.perf_counter_ns
    rows=[]
    for seed in range(821100,821103):
        for g in ('R16','M8'):
            w=world_for(g,seed);svc=Head(row('Q',g))
            frame=pd.read_csv(p.D/'module1_closed_loop'/f'{g}-{seed}-849.receipts.csv.gz')
            frame=frame[frame.policy==p.load_service().policy.tag].sort_values('receipt')
            for r in frame.itertuples():
                u=int(r.uid);o=w.observe(u,float(p.closed.SLOTS[r.tick]+p.closed.COST))
                a=now();tr=svc.tracks[u];mu,var=tr.update_kf(o.t,o.position);b=now()
                (plan,_),_,c=tr.paid(o,True,False,True);d=now()
                k=heads.physical(plan,mu,var);e=now()
                h,x=heads.simple(c,plan,o,k,.015,(32,32));h=heads.duration(h,1.);f=now()
                rows.append([seed,g,r.receipt,core,b-a,d-b,e-d,f-e,c['donor_count'],c['local_count']])
    pd.DataFrame(rows,columns='seed panel receipt core kf_ns paid_center_and_retrieval_ns fallback_ns quantile_ns donor_count local_count'.split()).to_csv(D/'q_components.csv',index=False)
if __name__=='__main__':split()
