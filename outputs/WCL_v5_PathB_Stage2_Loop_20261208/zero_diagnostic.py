"""Reconstruct one observed zero per scenario/nominal point using only its own paid prefix."""
from pathb_edf_service import *
def audit():
    rows=[]
    for g in SCENES:
        for a in (.03,.05):
            pol=cg.Policy('old',PS,a,1)
            for s in TEST:
                traces=pd.read_csv(D/'worlds'/f'{g}-{s}-433.csv.gz')
                receipts=traces[traces.policy==pol.tag]
                zero=receipts[receipts.hold==0]
                if zero.empty:continue
                end=zero.iloc[0];u=int(end.uid);track=OnlineTrack();world=closed.world_for(g,s)
                my=receipts[(receipts.receipt<=end.receipt)&(receipts.uid==u)]
                for f in my.itertuples():
                    t=closed.SLOTS[int(f.tick)]+closed.COST
                    obs=world.observe(u,float(t));mu,var=track.update_kf(obs.t,obs.position)
                    (plan,_),_,c=track.paid(obs,True,False,True)
                h=sign(c,plan,obs,mu,var,[pol])[0][0]
                assert h==0 and track.key.hex()==end.prefix
                src=group(c);q0,q1,w=config()['coeff']['mixed'][PS][str(a)][src]
                A,P,S=matrices(c,plan,obs.covariance,mu,var,True)
                mat=(1-w)*q0*q0*P+w*q1*q1*S
                root=m4.matrix_fn(A+mat,lambda v:np.sqrt(np.maximum(v,0)))
                probe=np.stack([root[0],.96*root[0]+.04*root[1],root[1]])
                fail=m4._outside(np.zeros((3,2)),probe)
                rows.append(dict(scene=g,seed=s,alpha=a,aircraft=u,receipt=int(end.receipt),prefix=track.key.hex(),
                                 source=src,q0=q0,q1=q1,weight=w,paid_fixes=len(my),last_gap_s=float(my.end.diff().iloc[-1]),
                                 fail_at_0=bool(fail[0]),fail_at_20ms=bool(fail[1]),fail_at_500ms=bool(fail[2]),signed_s=h))
                break
    pd.DataFrame(rows).to_csv(D/'zero_examples.csv',index=False)
if __name__=='__main__':audit()

