from model import *
import pandas as pd
from concurrent.futures import ProcessPoolExecutor
def collect(job):
    seed,scene,budget=job;dest=OUT/'cal'/f'{seed}-{scene}-{budget}.csv'
    if dest.exists():return
    world=closed.world_for(scene,seed);since=np.full(16,-100.);rows=[];tracks=[Track() for _ in range(16)]
    for i,tick in enumerate(closed.calendar(budget)):
        u=i%16;t=float(closed.SLOTS[tick]+closed.COST)
        obs=world.observe(u,t);track=tracks[u];plans,name,c=track.paid(obs)
        if t>170 or t-since[u]<10-1.e-8:continue
        since[u]=t
        for label,plan in zip(CENTERS,plans):
            A,P,S=moments(c,plan,obs.covariance)
            err=m4.direction(truth(world,u,t,H))-m4.direction(plan)
            def score(m):return m4.knot_scores(err[None],np.zeros_like(err)[None],A[None],m[None]).max()
            rows.append(dict(seed=seed,scene=scene,budget=budget,uid=u,t=t,key=track.key.hex(),center=label,source=group(c),physical=score(P),route=score(S)))
    pd.DataFrame(rows).to_csv(dest,index=False);print('cal',dest.name,len(rows),flush=True)

def finish():
    data=pd.concat(pd.read_csv(f) for f in sorted((OUT/'cal').glob('*.csv')))
    assert set(data.seed)==set(sum([list(v) for v in CAL.values()],[]))
    assert not set(data.seed)&set(DEV+TEST)
    data=data.drop_duplicates(['key','center'])
    agg=[]
    for center in CENTERS:
        z=data[data.center==center]; pool=np.sort(z.physical)
        for alpha in ALPHAS:
            for src in range(4):
                for arm,col in [('ps','route'),('strat','physical'),('blind','physical')]:
                    child=np.sort(z.loc[z.source==src,col])
                    q0,q1,weight=parameters(pool,child,alpha)
                    if arm=='blind':weight=0.;q1=0.
                    agg.append(dict(center=center,alpha=alpha,source=src,arm=arm,n=len(child),n_pool=len(pool),q0=q0,q1=q1,weight=weight))
    pd.DataFrame(agg).to_csv(OUT/'calibration.csv',index=False)
    data.groupby(['center','budget','source']).size().rename('retained').to_csv(OUT/'support.csv')
if __name__=='__main__':
    (OUT/'cal').mkdir(exist_ok=True)
    jobs=[(s,c,b) for b,ss in CAL.items() for s in ss for c in SCENES]
    with ProcessPoolExecutor(2) as pool:list(pool.map(collect,jobs))
    finish()
