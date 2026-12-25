from evaluate import *
import stats
def fixed_stats(j):
    phase,g,s=j;z=get_open(*j)
    rec=read(opath(*j).with_suffix('.json'));L=z['L'];f=quant(z['F'],.8);ex=f>L+1e-8
    assert len(f)==803 and set(z['reject'])<=set(range(4))
    out=[];matched=[]
    for arm in FIX:
        d=quant(z[arm],.8);ey=d>L+1e-8
        if arm in ('F','SEL','NOE'):
            old=hist[g,s,arm];y=sums(L,d)
            assert old['centers']==rec['centers'] and old['prefix_hash']==rec['prefix_hash']
            assert abs(float(old['effective'])-y['T'])<1e-7 and int(old['events'])==y['events'] and int(old['issued'])==y['N']
        if arm+'__attempt' in z:
            h=summary(z,arm,.8)
            mrow=dict(panel=g,seed=s,arm=arm,**h)
            mrow.update(Counter(z[arm+'__reason'].tolist()))
            for k in ['local','donor']:
                for col in ('before_rms','after_rms','before_spread','after_spread'):
                    if arm+'__'+k+'_'+col in z:
                        mrow[k+'_n']=int(np.count_nonzero(z[arm+'__matched']&(z['reject']&(1 if k=='donor' else 2)>0)))
            matched.append(mrow)
        rr=[]
        for i,name in enumerate(('none','E_only','L_only','both','all')):
            mask=(z['reject']==i) if i<4 else np.ones(len(f),bool)
            y=sums(L[mask],d[mask])
            y.update(avoided=int((mask&ey&~ex).sum()),introduced=int((mask&ex&~ey).sum()),changed=int((mask&(f!=d)).sum()))
            assert int((mask&ex).sum())-y['events']==y['introduced']-y['avoided']
            if arm+'__attempt' in z:
                for k in ('attempt','matched'):y[k]=int(z[arm+'__'+k][mask].sum())
            rr.append(y);out.append(dict(panel=g,seed=s,arm=arm,group=name,**y))
        for k in rr[-1]:assert abs(sum(r[k] for r in rr[:-1])-rr[-1][k])<1e-7
    return out,matched
if __name__=='__main__':
    assert read(base/'design.lock.json')['methods_sha']==sig()
    setup()
    hist={(r['panel'],int(r['seed']),r['arm']):r for r in v.rows(Path('/data/e14-results/v01/sim/fixed.csv')) if (r['bank'],r['mode'],r['subset'],r['budget'])==('NATIVE','OPEN','all','849')}
    jobs=oj('fixed')
    # Run two full history regressions before allocating all remaining jobs.
    for name,group in [('sentinel',jobs[:2]),('main',jobs[2:])]:
        batch('P0-1_'+name,open_job,group)
        if name=='sentinel':
            for j in group:fixed_stats(j)
    rr=[];match=[]
    for a,b in batch('fixed_audit',fixed_stats,jobs,10):rr+=a;match+=b
    assert len(rr)==384*12*5 and len(match)==384*8
    table(res/'fixed_seed.csv',rr);table(res/'matching_seed.csv',match)
    aa,pp=stats.exploratory(rr,['panel','group'],'seed')
    table(res/'fixed_summary.csv',aa);table(res/'fixed_pairs.csv',pp)
    agg=[]
    for g,arm in itertools.product(P,FIX[4:]):
        block=[r for r in match if r['arm']==arm and r['panel']==g]
        counts=Counter()
        for r in block:counts.update({k:x for k,x in r.items() if k not in ('seed','panel','arm')})
        u=dict(panel=g,arm=arm,intervention_pct=counts['attempt']*100/counts['N'],replacement_pct=counts['matched']*100/counts['attempt'] if counts['attempt'] else None)
        for k in ('matched','attempt','N','empty_bin','same_donor','no_selected','no_target'):u[k]=counts[k]
        for k in counts:
            if k.endswith(('_spread','_rms')):
                n=counts[k.split('_')[0]+'_n'];u[k]=counts[k]/n if n else None
        agg.append(u)
    table(res/'matching.csv',agg)
    log('fixed regression complete',len(rr),'seed-strata',len(pp),'contrasts')
