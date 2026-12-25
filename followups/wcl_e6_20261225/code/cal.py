"""Preserve E13's CAL checks, with one additional causal packet transformation."""
from evaluate import *
def calibrate():
    setup()
    f=cfg/'cal.lock.json'
    if f.exists():
        assert read(f)['design']==sha(base/'design.lock.json') and sha(res/'cal_audit.csv')==read(f)['audit']
        return
    code=inspect.getsource(geometry.fit_q)
    old='a, s = _matrices(c, plan, obs.covariance, mu, var, str(branch), arm)'
    new='''packet, kind = c, arm
                        if arm == "SHUF":
                            dt = obs.t-tr.hist[-2].t if len(tr.hist)>1 else 0.
                            packet, diag = change(c,str(branch),(panel,seed,int(user),obs.t,dt),"SHUF")
                            counts.append(diag)
                            kind = "F"
                        a, s = _matrices(packet, plan, obs.covariance, mu, var, str(branch), kind)'''
    assert code.count(old)==1
    code=code.replace(old,new).replace("to_csv('results/cal_audit.csv'", "to_csv('cache/cal.tmp'")
    env=dict(vars(geometry),ARMS=('F','SEL','NOE','SHUF'),counts=[],change=change)
    exec(compile(code,'<E6_CAL>','exec'),env)
    q=env['fit_q']()
    past=read(R/'results/geom.lock.json')['q']
    for a in ('F','SEL','NOE'):np.testing.assert_allclose(q[a],past[a],atol=1e-10,rtol=0)
    a=v.rows(cache/'cal.tmp');b=v.rows(R/'results/cal_audit.csv')
    assert len(a)==len(b)==1920 and len({x['archive_key'] for x in a})==1440
    for x,y in zip(a,b):
        for k in ['panel','seed','budget','index','archive_key']:assert x[k]==y[k]
    (cache/'cal.tmp').replace(res/'cal_audit.csv')
    assert len(env['counts'])==1920
    table(res/'cal_matching.csv',env['counts'])
    seal(f,dict(q=q,design=sha(base/'design.lock.json'),audit=sha(res/'cal_audit.csv'),matches=sha(res/'cal_matching.csv')))
    log('CAL locked',q)
if __name__=='__main__':calibrate()
