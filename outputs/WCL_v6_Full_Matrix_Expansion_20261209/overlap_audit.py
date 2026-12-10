"""Compare shared E1 prefixes and deployment grids to their corresponding archive rows."""
import numpy as np
from fixed_replay import HERE,OUT,p,jobs
from e1_supplement import sensors,clock_plan

def audit():
    maxima={};counts={}
    def check(name,actual,reference):
        np.testing.assert_allclose(actual,reference,atol=1e-9,rtol=0)
        value=np.abs(np.asarray(actual)-np.asarray(reference))
        maxima[name]=max(maxima.get(name,0),float(value.max()))
        counts[name]=counts.get(name,0)+value.size
    for scene,unit,mode in jobs():
        sim=scene in ('R16','M8')
        if not sim and mode not in (('sim_bank','past_days_only','LODO') if scene=='AMOVFLY' else ('sim_bank',)):continue
        orig=p.F2/f'{scene}-{unit}' if sim else p.F3/f'{"AMOVFLY" if scene=="AMOVFLY" else "IDF"}-{unit}-{mode}'
        if not orig.with_suffix('.npz').exists():continue
        folder=OUT/'fixed_prefix'/scene/unit/mode
        ref=p.pd.read_csv(orig.with_suffix('.csv'))
        with np.load(folder/'C0.npz') as z:
            np.testing.assert_array_equal(z['key'],ref.key)
            for k in ('position_m_3s','angle_deg_3s','beam_pass_pct_3s','life_s'):
                check('C0',z[k],ref[k])
        with np.load(orig.with_suffix('.npz')) as arc:
            for name,arm in [('T0',p.PS),('T1_2A',p.NAT),('T6',p.STRAT),('T9',p.BLIND)]:
                with np.load(folder/(name+'.npz')) as z:
                    np.testing.assert_array_equal(z['keys'],arc['keys'])
                    check(name,z['holds'],arc['holds'][[i for i,q in enumerate(p.GRID) if q.arm==arm]])
            if sim:
                with np.load(folder/'T2_2A.npz') as z:check('T2_2A',z['holds'],arc['Cheng Margin'])
        if sim:
            raw=p.pd.read_csv(orig.with_suffix('.centers.csv.gz'))
            for name,old in [('C1','CV-KF'),('C2','IMM no memory'),('C3_async','1 Hz IMM')]:
                path=folder/(name+'.npz') if name!='C3_async' else OUT/'clocks'/scene/unit/'async.npz'
                with np.load(path) as z:
                    for h in (2,3):
                        sub=raw[(raw.method==old)&(raw.horizon==h)]
                        np.testing.assert_array_equal(z['key'],sub.key)
                        for k,v in [('position_m','error_m'),('angle_deg','angle_deg'),('beam_pass_pct','hit_pct')]:
                            check(name,z[f'{k}_{h}s'],sub[v])
    p.jsonwrite(OUT/'fixed_overlap.json',dict(compared_scalar_counts=counts,max_abs_error=maxima,
            revised_methods=['T3 Zhang 移动波束适配版首笔回退','T4 v6 动态特征'],absolute_tolerance=1e-9))


if __name__=='__main__':audit()
