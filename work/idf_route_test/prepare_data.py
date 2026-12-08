"""Build the external cohort before running any predictors. Never interpolate across lap gaps."""
import hashlib
import io
import json
import re
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE.parent / 'idf_speedybee_16992976.zip'
OUT = HERE.parents[1] / 'outputs' / 'IDF_DS独立实飞路线对照'


def signed_varint(i):
    u = (i << 1) ^ (i >> 31)
    return bytes(((u >> s) & 127) | (128 if u >> (s+7) else 0)
                 for s in range(0, max(1,u.bit_length()), 7))


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    with ARCHIVE.open('rb') as f:
        assert hashlib.file_digest(f,'md5').hexdigest()=='fa6210078d8f615118027a5310dfc99c'
    rows=[]
    sessions={}
    with ZipFile(ARCHIVE) as z:
        for name in sorted(z.namelist()):
            if not re.search(r'/GPS/Lap\d+_gps\.csv$',name): continue
            raw=z.read(name)
            row=dict(member=name,sha256=hashlib.sha256(raw).hexdigest(),reason='empty')
            rows.append(row)
            try: d=pd.read_csv(io.BytesIO(raw))
            except pd.errors.EmptyDataError: continue
            if len(d)<2: continue
            home=d[['GPS_home_lat','GPS_home_lon']].drop_duplicates().to_numpy()
            if len(home)!=1 or not np.isfinite(home).all():
                row['reason']='unstable_home';continue
            h=tuple(np.rint(home[0]*1e7).astype(int))
            sessions.setdefault(h,[])
            t=d['time (us)'].to_numpy()*1.e-6
            valid=d[['GPS_coord[0]','GPS_coord[1]','GPS_altitude','GPS_velned[0]','GPS_velned[1]','GPS_velned[2]']].to_numpy()
            row.update(home=h,start=float(t[0]),end=float(t[-1]),reason='eligible')
            if t[-1]-t[0]<180 or np.diff(t).min()<=0 or np.diff(t).max()>.5 or not np.isfinite(valid).all() or (d.GPS_fixType<2).any():
                row['reason']='short_or_invalid_gps'
        for name in sorted(z.namelist()):
            if not name.endswith('.TXT'):continue
            data=z.read(name)
            sha=hashlib.sha256(data).hexdigest()
            date=re.findall(rb'H Log start datetime:(\d{4}-\d\d-\d\dT[0-9:.]+)',data[:30000])
            for h,logs in sessions.items():
                signature=b'H'+b''.join(signed_varint(int(v)) for v in h)
                if data.count(signature)>=2:
                    logs.append((sha,name,date[0].decode() if date else ''))
        plan=json.loads(z.read(next(n for n in z.namelist() if n.endswith('.plan'))))
    candidates=[]
    for h,logs in sessions.items():
        unique={log[0]:log for log in logs}
        members=sorted((r for r in rows if r.get('home')==h and r['reason']=='eligible'),key=lambda x:x['start'])
        if len(unique)!=1 or not members:continue
        sha,name,date=next(iter(unique.values()))
        if not date:continue
        # Use only truly adjacent source laps. No synthesized transit or repeated points.
        pairs=[(a,b) for a,b in zip(members,members[1:]) if 0<b['start']-a['end']<=90 and
               int(re.search(r'Lap(\d+)',b['member'])[1])==int(re.search(r'Lap(\d+)',a['member'])[1])+1]
        if not pairs:continue
        a,b=pairs[0]
        candidates.append(dict(log=Path(name).stem,raw_sha=sha,date=date[:10],datetime=date,
                               home=list(map(int,h)),members=[a['member'],b['member']],
                               lap_gap_s=b['start']-a['end'],gps_sha=[a['sha256'],b['sha256']]))
    selected={}
    for c in sorted(candidates,key=lambda x:x['datetime']):
        selected.setdefault(c['date'],c)
    assert len(selected)>=2
    manifest=dict(source='https://zenodo.org/records/16992976',home_amsl=plan['mission']['plannedHomePosition'],
                  policy='First eligible timestamped log per acquisition date, first two adjacent quality laps with unique raw home-frame match',
                  gps_files=len(rows),eligible_logs=candidates,cohort=list(selected.values()))
    pd.DataFrame(rows).to_csv(OUT/'gps_inventory.csv',index=False,encoding='utf-8-sig')
    (OUT/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf8')
    print('dates, logs, GPS members:',len(selected),len(candidates),len(rows),flush=True)


if __name__=='__main__': main()
