"""Freeze nominal 3%/5% deployment points from development data only."""
import json
import numpy as np
from fixed_replay import CAL,p,models,cheng_quant


def prepare():
    keys=[];life=[];cheng=[];features=[]
    for path in sorted(CAL.glob('*.npz')):
        scene,seed,budget=path.stem.split('-')
        with np.load(path) as d,np.load(p.wp.DIR/f'cal-{scene}-{seed}-{budget}.npz') as arc:
            keys.extend(d['key']);life.extend(d['L']);features.append(d['x'])
            cheng.append(p.wp.outside({k:arc[k] for k in ('sigma','plan','kf','zhang')},cheng_quant())[p.wp.base[6]])
    _,ix=np.unique(keys,return_index=True)
    assert len(ix)==1440
    L=np.asarray(life)[ix];cm=np.concatenate(cheng,axis=1)[:,ix]
    x=np.concatenate(features)[ix]
    direct=models()['direct'].predict(x)
    from e1_supplement import residuals
    pool,child=residuals()
    z=p.pd.read_csv(CAL/'zhang_width_order.csv')
    z=z[(z.group=='all')&(z.version=='corrected')]
    settings={}
    for a in (.03,.05):
        def pick(grid,hs):
            risk=(hs>L+1e-8).mean(1);use=np.minimum(hs,L).mean(1);ok=np.flatnonzero(risk<=a)
            assert len(ok)
            return float(grid[ok[np.argmax(use[ok])]])
        zj=z[z.risk_pct<=a*100]
        corrections={}
        for src in range(4):
            q0,q1,w=p.m.parameters(pool,child[src],a)
            corrections[str(src)]=(1-w)*q0+w*q1
        settings[str(a)]=dict(cheng=pick(p.wp.WIDTH,cm),zhang=float(zj.sort_values(['use_s','width'],ascending=[False,True]).iloc[0].width),
            direct_scale=1. if a==.05 else pick(p.wp.SCALES,p.wp.scaled(np.clip(direct,0,10))),cqr_subtract_s=corrections)
    p.jsonwrite(CAL/'nominal_points.json',settings)


if __name__=='__main__':prepare()
