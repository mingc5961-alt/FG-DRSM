"""Predeclared M8 849 grid, calibrated on the original 1,440 development prefixes."""
from types import FunctionType
import copy
import hashlib
import numpy as np
from revised_heads import HERE,p

CAL=HERE/'E1/calibration_v2'
ALPHA=.015
SCALES=(.8,.85,.9,.95)


def prepare():
    keys=[];values=[];errors=[];groups=[]
    for b,seeds in p.m.CAL.items():
        for s in seeds:
            for g in p.m.SCENES:
                with np.load(CAL/f'{g}-{s}-{b}.npz') as d, np.load(p.wp.DIR/f'cal-{g}-{s}-{b}.npz') as frozen:
                    np.testing.assert_array_equal(d['key'],frozen['key'])
                    keys.extend(d['key']);values.append(d['x'][:,:252]);errors.append(frozen['err']);groups.extend(d['src'])
    unique,ix=np.unique(keys,return_index=True)
    if hashlib.sha256(unique.tobytes()).hexdigest()!=p.LOCK['calibration_inputs']['prefix_keys_sha256']:
        raise ValueError('calibration fingerprint')
    a,phys,route=np.concatenate(values)[ix].reshape(-1,3,21,2,2).transpose(1,0,2,3,4)
    e=np.concatenate(errors)[ix];src=np.array(groups)[ix]
    scored=[p.m.m4.knot_scores(e,np.zeros_like(e),a,mat).max(1) for mat in (phys,route)]
    def params(alpha):
        return [list(p.m.parameters(np.sort(scored[0]),np.sort(scored[1][src==i]),alpha)) for i in range(4)]
    for alpha in (.01,.02,.05):
        np.testing.assert_allclose(params(alpha),p.core.config()['coeff']['mixed'][p.PS][str(alpha)],rtol=0,atol=1e-9)
    p.jsonwrite(CAL/'fine_grid.json',dict(alpha=ALPHA,scales=SCALES,n=len(ix),coefficients=params(ALPHA)))


def signer():
    import json
    cfg=copy.deepcopy(p.core.config())
    cfg['coeff']['mixed'][p.PS][str(ALPHA)]=json.loads((CAL/'fine_grid.json').read_bytes())['coefficients']
    return FunctionType(p.core.sign.__code__,dict(p.core.sign.__globals__,config=lambda:cfg))


def frontier_at_one(rows):
    # Supply one paired-seed mean per fixed configuration, including the frozen grid.
    from analyze import frontier
    tab=p.pd.DataFrame(rows).sort_values('risk_pct')
    x=tab.risk_pct.to_numpy();y=tab.net_mbps.to_numpy()
    ids=frontier(x,y);xs,ys=x[ids],y[ids]
    interp=float(np.interp(1.,xs,ys)) if len(ids) and xs[0]<=1<=xs[-1] else None
    feasible=tab[tab.risk_pct<=1]
    single=None if feasible.empty else feasible.loc[feasible.net_mbps.idxmax()].to_dict()
    return dict(empirical_hull_at_one_pct_mbps=interp,best_single_config_le_one_pct=single)


if __name__=='__main__':
    prepare()
