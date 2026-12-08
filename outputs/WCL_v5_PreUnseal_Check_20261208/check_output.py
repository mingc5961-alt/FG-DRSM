from stats import *
from service import V5Service
from closed_grid import deadlines, Policy
import hashlib
def main():
    # Audit the independently written arbitrary-horizon 1 Hz predictor versus original scalar IMM.
    u,paid,ix,tr,_,_,hz=sim('R16',819974,849,False);observ=hz[0][:20]
    ts=np.array([o.t for o in observ]);test=ts[[0,3,6,13]]+[0,.2,.5,.73]
    pred=horizon_one(ts,observ,test)
    x,p,w=m.rc.imm._posteriors(ts,np.stack([o.position for o in observ]),np.zeros(len(ts),int))
    err=[]
    for i,t in enumerate(test):
        j=np.searchsorted(ts,t,side='right')-1
        for k,h in enumerate(H):
            dt=t-ts[j]+h
            if dt==0:origin=observ[j].position
            else:
                mu,cov,ww=m.rc.imm.pre1.predict(x[j],p[j],w[j],dt)
                origin=m.rc.imm.pre1.moment(mu,cov,ww)[0][:3]
            err.append(abs(origin-pred[i,k]).max())
    assert max(err)<2e-8
    fixed=loadp(D/'holds/val-R16-819974-849.npz');tracks={i:m.Track() for i in set(u)};errors=[]
    ind=dict(zip(ix,range(len(ix))))
    for i,(uid,o) in enumerate(zip(u,paid)):
        (plan,_),_,c=tracks[uid].paid(o,True,False,True)
        if i in ind:
            a,b=deadlines(c,plan,o.covariance,m.group(c),[Policy('old','ps',.05,1),Policy('old','blind',.05,1)])
            for label,pair in [(base[0],a),(base[1],b)]:
                errors.append(abs(pair[0]-fixed[label][3,ind[i]]))
    assert max(errors)<1e-9
    # Replot the interpolated envelope in data coordinates before transforming the axis.
    fp=pd.read_csv(D/'deadline_frontier_points.csv')
    fig,axes=plt.subplots(2,2,figsize=(13,9))
    for scene,ax in zip(['R16','M8','AMOVFLY','IDF_DS'],axes.flat):
        for arm in base:
            part=fp[(fp.panel==scene)&(fp.method==arm)];v=part[part.nondominated_hull].sort_values('risk_pct')
            gx=np.unique(np.r_[v.risk_pct,np.linspace(v.risk_pct.iloc[0],v.risk_pct.iloc[-1],800)])
            line,=ax.plot(gx,np.interp(gx,v.risk_pct,v.use_s),label=arm,lw=1.7);ax.scatter(part.risk_pct,part.use_s,s=6,alpha=.28,color=line.get_color())
        ax.set_xscale('symlog',linthresh=5);ax.set_xticks([0,1,3,5,10,30,100],labels=['0','1','3','5','10','30','100'])
        ax.set(title=scene,xlabel='Measured expiry risk (%)',ylabel='Effective use (s)',xlim=(0,100));ax.grid(alpha=.2)
    fig.legend(*axes.flat[0].get_legend_handles_labels(),loc='lower center',ncol=3);fig.tight_layout(rect=[0,.10,1,1]);fig.savefig(D/'deadline_frontiers.png',dpi=180);plt.close(fig)
    cpu=pd.concat(pd.read_csv(D/f'latency_{v}.csv') for v in ['imm','chronos']);assert (cpu.n>=1000).all();cpu.to_csv(D/'cpu_latency.csv',index=False)
    result=dict(hz_scalar_imm_max_abs_m=max(err),frozen_default_max_abs_s=max(errors),frozen_default_issue_comparisons=len(errors),
        calibration_hash_join_count=1440,sim_evaluation_seeds=list(m.TEST),real_registered={'AMOVFLY':2891,'IDF_DS':1995,'IDF_revisit':751})
    (D/'replay_audit.json').write_text(json.dumps(result,indent=2),encoding='utf8')
if __name__=='__main__':main()

