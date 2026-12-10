"""Reduce scored prefixes by paired science unit, retaining the full operating grids."""
import numpy as np
from fixed_replay import OUT,HERE,ORIG_LOGS,ORIG_WINS,COHORT,PROTOCOLS,jobs,p
from pathlib import Path
from collections import defaultdict
import json


def strata(scene,unit,base):
    masks={'all':np.ones(len(base['order']),bool)}
    if scene in ('M8','R16'):
        for col in ('bend','group'):
            masks.update({str(k):base[col]==k for k in np.unique(base[col])})
    elif scene=='IDF_DS':
        if unit in COHORT:masks['two_lap_cohort']=masks['all']
        masks['revisit']=base['lap']>1
    else:
        masks[str(base['flight_group'][0])]=masks['all']
    return {k:v for k,v in masks.items() if v.any()}


def aggregate(spec):
    scene,unit,mode=spec
    tab=HERE/'tables_csv/E1'/scene/unit/mode
    tab.mkdir(parents=True,exist_ok=True)
    folder=OUT/'fixed_prefix'/scene/unit/mode
    day=PROTOCOLS[unit]['day'] if scene=='AMOVFLY' else ORIG_LOGS[unit]['date'] if scene=='IDF_DS' else unit
    centers={};geo=[]
    with np.load(folder/'C0.npz') as z: masks=strata(scene,unit,z);order=z['order'];keys=z['key']
    from fixed_replay import data_and_bank
    from e1_supplement import sensors,clock_plan
    users,_,ix,truth,_,_,_=data_and_bank(scene,unit,'sim_bank')
    one=truth[:,50]
    u=users[ix]
    parts=None
    for arm in ('C0','C1','C2','C10','C11','C3_async','C3_in_phase'):
        path=folder/f'{arm}.npz' if not arm.startswith('C3_') else OUT/'clocks'/scene/unit/(arm[3:]+'.npz')
        with np.load(path) as z:
            np.testing.assert_array_equal(keys,z['key'])
            centers[arm]=z['life_s']
            if 'plan' in z:
                pred=z['plan'][:,2]
            else:
                if parts is None:parts=sensors(scene,unit)
                store=OUT/'clock_1s'/scene/unit
                store.mkdir(parents=True,exist_ok=True)
                sidecar=store/(arm+'.npz')
                if sidecar.exists():
                    with np.load(sidecar) as c:
                        np.testing.assert_array_equal(c['key'],z['key']);pred=c['plan_1s']
                else:
                    pred=np.empty_like(one)
                    for uid in np.unique(u):
                        sel=u==uid
                        pred[sel]=clock_plan(parts,int(uid),z['time'][sel],arm.endswith('in_phase'))[:,2]
                    # Multiple bank views can share this read-only forecast. Use a process-specific temporary.
                    tmp=store/(arm+f'.{__import__("os").getpid()}.tmp')
                    with tmp.open('wb') as f:np.savez_compressed(f,key=z['key'],plan_1s=pred)
                    tmp.replace(sidecar)
            error1=np.linalg.norm(pred-one,axis=1)

            for label,mask in masks.items():
                r=dict(scene=scene,unit=unit,cluster=day,bank=mode,method=arm,subgroup=label,n=int(mask.sum()))
                for h in (1,2,3):
                    err=(error1 if h==1 else z[f'position_m_{h}s'])[mask]
                    r[f'rmse_{h}s_m']=np.sqrt(np.mean(err**2));r[f'p90_{h}s_m']=np.quantile(err,.9)
                r.update(angle_deg_3s=z['angle_deg_3s'][mask].mean(),hit_pct_3s=z['beam_pass_pct_3s'][mask].mean(),geometry_life_s=z['life_s'][mask].mean())
                geo.append(r)
    p.csvwrite(tab/'centers.csv',p.pd.DataFrame(geo))
    headrows=[]
    for path in sorted(folder.glob('*.npz'))+[OUT/'aci'/scene/unit/mode/'T5b.npz']:
        name=path.stem
        if name in centers:continue
        with np.load(path) as z:
            np.testing.assert_array_equal(keys,z['keys' if 'keys' in z else 'key'])
            grid=z['grid' if 'grid' in z else 'target']
            holds=z['holds' if 'holds' in z else 'hold']
        owner='C1' if name.endswith('_2B_CV') else 'C2' if name.endswith('_2B') else name.split('_')[0] if name.startswith(('C10_','C11_')) else 'C0'
        life=centers[owner]
        sets=dict(masks)
        if name.startswith('T3'):
            sets.update(order1=order==1,order2=order==2,order3plus=order>=3)
        for label,mask in sets.items():
            count=int(mask.sum())
            if count==0:continue
            delta=holds[:,mask]-life[mask]
            rows=p.pd.DataFrame(dict(workpoint=grid.astype(str),risk_pct=100*(delta>1e-8).mean(1),effective_s=np.minimum(holds[:,mask],life[mask]).mean(1),
                        U_s=np.maximum(-delta,0).mean(1),O_s=np.maximum(delta,0).mean(1),mean_hold_s=holds[:,mask].mean(1)))
            rows=rows.assign(scene=scene,unit=unit,cluster=day,bank=mode,method=name,center=owner,subgroup=label,n=count)
            headrows.append(rows)
    p.csvwrite(tab/'holds.csv.gz',p.pd.concat(headrows,ignore_index=True))
    return tab
