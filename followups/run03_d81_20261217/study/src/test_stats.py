"""Independent synthetic checks without reading or creating TEST results."""
from analyze import *
from audit import issued,heads
def checks():
    rng=np.random.default_rng(34)
    a=rng.normal(size=(192,3))**2;b=rng.integers(100,805,size=192)
    idx=np.random.default_rng(20261213).integers(0,192,(10000,192))
    ds=[]
    for i in range(2):
        e=est(a[:,i],b,True)
        assert np.isclose(e.point, np.sqrt(a[:,i].sum()/b.sum()))
        ref=np.sqrt(a[:,i][idx].sum(1)/b[idx].sum(1))
        np.testing.assert_allclose(e.samples,ref,rtol=1.e-14)
        ds.append(e)
    v1,v2=ds;d=v1.point-v2.point;delta=v1.samples-v2.samples
    z=difference(dict(section='synthetic'),'rmse','left','right',v1,v2)
    np.testing.assert_allclose([z['lo95'],z['hi95']],2*d-np.quantile(delta,[.975,.025]))
    assert np.isclose(bt.upper(d,delta),2*d-np.percentile(delta,5))
    assert z['relative_gain_pct']==-100*d/v2.point
    assert np.isnan(bt.ci(0.,np.zeros(10000))).all() and np.isnan(bt.upper(0.,np.zeros(10000)))
    assert np.isnan(bt.safe(1.,0.))
    r=rng.integers(0,12,(512,9))/200;t=rng.integers(0,10,(512,9))*.2
    r[0]=.015
    cur=hull(r,t)
    for tar in [.01,.0125,.015,.02,.065]:
        z=interpolation(cur,tar)
        ref=[]
        for x,y in zip(r,t):
            pts=[]
            for rx in sorted(set(x)):
                val=max(y[x==rx])
                if not pts or pts[-1][1]<val:pts.append((rx,val))
            ref.append(np.interp(tar,*zip(*pts),left=np.nan,right=np.nan))
        np.testing.assert_allclose(z,ref,atol=1e-13,equal_nan=True)
    raw=np.r_[rng.uniform(0,15,1000),np.arange(501)*.02,-1.,0.]
    for scale in GRID:
        assert np.array_equal([heads.duration(x,scale) for x in raw],issued(raw,scale))
    print('PASS basic paired and upper, degeneracy, zero denominators, 2560 frontiers and 13527 quantized durations')
if __name__=='__main__':checks()
