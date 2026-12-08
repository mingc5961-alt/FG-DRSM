"""Independent geometry, native-telemetry resolution and covariate coverage checks."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from flights_real import HERE, WORK, horizontal, load_flight, source_path, windows

AUDIT = HERE/'audit'
LIFE = WORK/'life_factorial'
sys.path.insert(0, str(LIFE))
import compare


def metric_vectors(a, b):
    na = a/np.linalg.norm(a,axis=-1,keepdims=True)
    nb = b/np.linalg.norm(b,axis=-1,keepdims=True)
    separation = np.linalg.norm(a-b,axis=-1)
    angle = np.rad2deg(2*np.arcsin(np.clip(np.linalg.norm(na-nb,axis=-1)/2,0,1)))
    # Existing UPA convention puts its two axes along world north/up (y and z).
    uv=(nb-na)[...,1:]*.5
    ratio=np.prod(np.square(np.sinc(32*uv)/np.sinc(uv)),axis=-1)
    loss=-10*np.log10(np.maximum(ratio,1.e-12/1024))
    return {'position_m':separation,'angle_deg':angle,'loss_db':loss,'beam_pass_pct':100.*(loss<=3.)}


def first_cross(ages,loss):
    fail=loss>3.
    first=np.maximum(0,np.argmax(fail,axis=1)-1)
    return np.where(np.any(fail,axis=1),ages[np.arange(len(ages)),first],10.)


def sample_knots(center,ages):
    lo=np.minimum(np.floor(2*ages).astype(int),19)
    weight=(2*ages-lo)[...,None]
    ids=np.arange(len(center))[:,None]
    return (1-weight)*center[ids,lo]+weight*center[ids,lo+1]


def original_samples(win, ts):
    src=pd.read_csv(source_path(win['flight_id']))
    lo=np.flatnonzero(np.isclose(src.time,win['first_t'],atol=1.e-7,rtol=0))[0]
    src=src.iloc[lo:]
    times=src.time.to_numpy()-win['first_t']
    hi=np.searchsorted(times,180.)+1
    times=times[:hi]
    src=src.iloc[:hi]
    assert np.all(np.diff(times)>0) and np.max(np.diff(times))<=.25+1.e-9
    en=horizontal(src.real_lat,src.real_long,win['site_ref'])
    raw=np.column_stack([en,src.gps_z.to_numpy()-win['ground_z']])-np.array(win['station_enu'])
    a=[]
    for origin in ts:
        ix=(times>origin+1.e-8)&(times<origin+10.-1.e-8)
        a.append(np.r_[0.,times[ix]-origin,10.])
    points=max(map(len,a))
    ages=np.stack([np.pad(row,(0,points-len(row)),constant_values=10.) for row in a])
    def xyz(age):
        x=ts[:,None]+age
        return np.stack([np.interp(x,times,axis) for axis in raw.T],axis=-1)
    return ages, xyz


def one(win):
    fid=win['flight_id']
    rows=pd.read_csv(HERE/'results'/f'{fid}.csv')
    scores=[]
    md,p,_=load_flight(win)
    assert len(p)==49
    with np.load(HERE/'events'/f'{fid}.npz') as events:
        ts=events['t']
        np.testing.assert_array_equal(ts,[r[1].t for r in p])
        np.testing.assert_array_equal(events['prefix'],[r[2] for r in p])
        np.testing.assert_allclose(ts,.0031+np.arange(49)*3.5,rtol=0,atol=1.e-12)
        assert max(ts)+10.<=180.
        dense=np.tile(np.arange(501)/50.,(len(ts),1))
        actual_age, xyz=original_samples(win,ts)
        true_dense=xyz(dense)
        np.testing.assert_allclose(true_dense,events['truth'],rtol=0,atol=1.e-10)
        true_original=xyz(actual_age)
        ref_fixes=np.stack([r[1].position for r in p])
        for b in ('raw','tuned'):
            calib=json.loads((LIFE/'policies'/f'{b}-R16.json').read_bytes())['frozen']
            for c in ('native','external','local','full'):
                key=b+'_'+c
                center=events[key+'_center']
                np.testing.assert_array_equal(center[:,0],ref_fixes)
                smooth=metric_vectors(sample_knots(center,dense),true_dense)
                life=first_cross(dense,smooth['loss_db'])
                np.testing.assert_allclose(life,events[key+'_life'],atol=1.e-12,rtol=0)
                actual=metric_vectors(sample_knots(center,actual_age),true_original)
                source_life=first_cross(actual_age,actual['loss_db'])
                # Validate source output independently, including three individual time horizons.
                same=rows[(rows.backbone==b)&(rows.center==c)&(rows['head']=='G')].iloc[0]
                error=[]
                for name,x in smooth.items():
                    vals=[]
                    for h in (2,3,5):
                        value=x[:,50*h].mean()
                        vals.append(value)
                        error.append(abs(value-same[f'{name}_{h}s']))
                    error.append(abs(np.mean(vals)-same[name]))
                assert max(error)<1.e-7,(fid,b,c,max(error))
                hkeys=('G','E','L','EL') if c=='full' else ('G',)
                for arm in hkeys:
                    hold=np.clip(np.floor(events[key+'_q_'+arm]*calib[arm][0][0]*50+1.e-10)/50,0.,10.)
                    for resolution,lv in [('20ms',life),('native_GPS',source_life)]:
                        delta=hold-lv
                        output=dict(flight_id=fid,backbone=b,center=c,head=arm,resolution=resolution,
                                    issues=len(lv),life_s=lv.mean(),
                                    missed_s=np.maximum(-delta,0).mean(),unsafe_s=np.maximum(delta,0).mean(),
                                    unsafe_issues_pct=100*np.mean(delta>1.e-9),deadline_mae_s=np.abs(delta).mean(),
                                    native_minus_dense_s=np.mean(source_life-life),
                                    native_dense_abs_diff_s=np.mean(np.abs(source_life-life)),
                                    independent_metric_max_abs_diff=max(error))
                        if resolution=='20ms':
                            ref=rows[(rows.backbone==b)&(rows.center==c)&(rows['head']==arm)].iloc[0]
                            for name in ('life_s','missed_s','unsafe_s','unsafe_issues_pct','deadline_mae_s'):
                                assert abs(output[name]-ref[name])<1.e-8,(fid,b,c,arm,name)
                        scores.append(output)
    return scores


def covariates(ws):
    records=[]
    for win in ws:
        m,p,t=load_flight(win)
        xyz=np.stack([a[1].position for a in p]); ts=np.array([a[1].t for a in p])
        v=np.diff(xyz,axis=0)/np.diff(ts)[:,None]; r=np.linalg.norm(xyz[1:],axis=1)
        omega=np.linalg.norm(np.cross(v,xyz[1:]),axis=1)/r**2
        records.extend(dict(domain='real_AMOVFLY',prefix=row[2],source=win['flight_id'],
                            range_m=dist,omega_deg_s=np.rad2deg(w)) for row,dist,w in zip(p[1:],r,omega))
    # Geometry features and eligibility coincide for both backbone-specific heads.
    a=compare.train('tuned'); b=compare.train('raw')
    np.testing.assert_array_equal(a['prefix'],b['prefix'])
    np.testing.assert_array_equal(a['g'][:,:3],b['g'][:,:3])
    keep=a['g'][:,0]>np.log(2)+1.e-9
    rr=np.exp(a['g'][keep,1])
    omega=np.rad2deg(np.expm1(a['g'][keep,2])/100.)
    records.extend(dict(domain='synthetic_training',prefix=key,source='deduplicated_development',
                        range_m=r,omega_deg_s=v) for key,r,v in zip(a['prefix'][keep],rr,omega))
    frame=pd.DataFrame(records)
    assert len(frame)==49*len(ws)-len(ws)+192
    frame.to_csv(AUDIT/'coverage_prefixes.csv',index=False,encoding='utf-8-sig')
    table=[]
    for domain,x in frame.groupby('domain'):
        for metric in ('range_m','omega_deg_s'):
            y=x[metric]
            other=frame[frame.domain!=domain][metric]
            table.append(dict(domain=domain,metric=metric,n=len(y),minimum=y.min(),p10=y.quantile(.1),
                              median=y.median(),p90=y.quantile(.9),maximum=y.max(),
                              pct_outside_other_range=100*((y<other.min())|(y>other.max())).mean()))
    pd.DataFrame(table).to_csv(AUDIT/'source_target_coverage.csv',index=False,encoding='utf-8-sig')


if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument('--only-ready',action='store_true')
    args.add_argument('--coverage-only',action='store_true')
    opt=args.parse_args()
    ws=windows()
    AUDIT.mkdir(exist_ok=True)
    covariates(ws)
    if not opt.coverage_only:
        rows=[]
        for w in ws:
            if opt.only_ready and not (HERE/'results'/f"{w['flight_id']}.csv").exists():
                continue
            rows.extend(one(w))
        df=pd.DataFrame(rows)
        suffix='_partial' if opt.only_ready else ''
        df.to_csv(AUDIT/f'resolution_by_flight{suffix}.csv',index=False,encoding='utf-8-sig')
        g=df.groupby(['backbone','center','head','resolution'])
        means=g.mean(numeric_only=True).reset_index()
        means['flights']=g.size().to_numpy()
        means.to_csv(AUDIT/f'resolution_summary{suffix}.csv',index=False,encoding='utf-8-sig')
        print(len(df),int(g.size().min()),df.independent_metric_max_abs_diff.max(),flush=True)
