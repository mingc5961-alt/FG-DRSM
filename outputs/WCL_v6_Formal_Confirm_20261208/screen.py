"""Telemetry-only eligibility; imports no predictor."""
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
from pathlib import Path
import hashlib,json
import numpy as np
import pandas as pd
D=Path(__file__).resolve().parent
F=D/'module3_real_flight'
root=D.parents[1]
data=root/'datasets/multilap_audit'
old={v['flight_id']:v for v in json.loads((root/'work/real_transfer/amov_windows.json').read_bytes())['records']}
meta=pd.read_csv(D.parent/'双窗口双记忆服务器确认/AMOVFLY候选航次清单.csv')
assert len(meta)==meta.flight_id.nunique()==270
def run():
    rules=dict(duration=180,gap_seconds=.25,height_above_ground_m=5,ground='median of first second',truth_coverage=1.0,
        finite_fields='time gps_x gps_y gps_z real_lat real_long v_x v_y v_z', station='historical field reference and ENU [-100,0,5]',
        window='historical 59 use their original window; remaining flights use earliest eligible continuous airborne interval, with no route-periodicity requirement')
    rows=[];wins={}
    for _,r in meta.iterrows():
        u=r.flight_id;path=data/'amov-all'/f'{u}.csv'
        sha=hashlib.sha256(path.read_bytes()).hexdigest()
        assert sha==r['本地遥测sha256']
        d=pd.read_csv(path);t=d.time.to_numpy();ground=float(np.median(d.gps_z[t<t[0]+1]))
        valid=np.isfinite(d[rules['finite_fields'].split()]).all(axis=1)&(d.gps_z>=ground+5)&d.real_lat.between(-90,90)&d.real_long.between(-180,180)&(d.real_lat!=0)&(d.real_long!=0)
        v=valid.to_numpy();links=v[:-1]&v[1:]&(np.diff(t)>0)&(np.diff(t)<=.25+1e-9)
        spans=np.flatnonzero(np.diff(np.r_[False,links,False])).reshape(-1,2)
        start=None;reason='no_continuous_180s_airborne_truth'
        for a,b in spans:
            if u in old:
                pos=np.flatnonzero(np.isclose(t[a:b+1],old[u]['first_t'],atol=1e-7,rtol=0))
                if len(pos)!=1:continue
                a+=int(pos[0])
            if t[b]-t[a]>=180:
                start=int(a);reason='eligible';break
        group='original59' if u in old else 'manual' if r['Data Dir（采集场景）']=='Random' else 'new_task'
        if start is not None:
            w=dict(flight_id=u,route=r['Route（原始拼写）'],session=r['起飞时间原文'],uav=r['Uav编号（源表）'],first_t=float(t[start]),ground_z=ground,
                site_ref=next(iter(old.values()))['site_ref'],station_enu=[-100,0,5],warm_lap_equivalents=0,source_sha256=sha)
            wins[u]=old.get(u,w)
        rows.append(dict(flight_id=u,date=r['采集日期'],route=r['Route（原始拼写）'],group=group,eligible=start is not None,reason=reason,first_t=t[start] if start is not None else None,
            longest_continuous_s=max((t[b]-t[a] for a,b in spans),default=0),sha256=sha))
    assert set(old)<=set(wins)
    files={'screening_rules.json':json.dumps(rules,indent=2),'windows.json':json.dumps(wins,indent=2),'screening.csv':pd.DataFrame(rows).to_csv(index=False)}
    for name,s in files.items():
        path=F/name
        if path.exists():assert path.read_bytes()==s.encode()
        else:path.write_bytes(s.encode())
    digest={name:hashlib.sha256(s.encode()).hexdigest() for name,s in files.items()}
    path=F/'screening_lock.json'
    if path.exists():assert json.loads(path.read_bytes())==digest
    else:path.write_text(json.dumps(digest,indent=2))
    print(pd.DataFrame(rows).groupby('group').eligible.agg(['sum','size']))
if __name__=='__main__':run()
