"""Cold-start AMOVFLY geometry transfer, with measured tracks and a shared sparse sensor."""
from functools import lru_cache
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
WORK = HERE.parent
ARCH = WORK/'nov29_cagent/routeclock_runs/confirm_0db/work/code/routeclock_refine'
OLD = WORK/'five-mpc/editions/routeclock-stages-20261123/stages/04-confirmation/code/routeclock_runs/confirm_0db'
sys.path.insert(0, str(OLD))
sys.path.insert(0, str(ARCH))
from freeze_flights import horizontal, select, SIDES
from routeclock.config import load_config
from routeclock.world import World, rng_for

DATA = Path(os.environ.get('AMOVFLY_LOCAL_DIR', 'D:/低空论文/tmp/multilap_audit'))
MANIFEST = HERE/'amov_windows.json'
PROBES = np.arange(501)*.02


def sha(data):
    return sha256(data).hexdigest()


def release_sha():
    index = WORK/'five-mpc/editions/routeclock-stages-20261123/files.csv'
    for line in index.read_text(encoding='utf-8-sig').splitlines():
        parts = line.split(',')
        if len(parts)>5 and parts[2]=='routeclock_runs/confirm_0db/work/flight_windows.json':
            return parts[4]
    raise ValueError('Historical flight-window manifest missing from release index')


def source_path(flight_id):
    return DATA/'amov-all'/f'{flight_id}.csv'


def build_windows():
    index = pd.read_csv(DATA/'amov-meta.csv',encoding='utf-8-sig')
    assert len(index)==270 and index['FlightName'].is_unique
    rows = index[index.Route.isin(SIDES)]
    initial = pd.read_csv(source_path(rows.iloc[0].FlightName),nrows=1).iloc[0]
    reference = list(map(float,(initial.real_lat, initial.real_long)))
    compact = []
    for _, row in rows.iterrows():
        flight_id = str(row.FlightName)
        flight = SimpleNamespace(source=str(source_path(flight_id)), route=row.Route,
                                 flight_id=flight_id, session=row['Date time'])
        win = select(flight,reference)
        if win is None:
            continue
        win['source'] = f"work/amovfly/{row['Data Dir']}/{row['Data Dir']}/{flight_id}.csv"
        compact.append(win)
    assert len(compact)==59 and len({w['flight_id'] for w in compact})==59, len(compact)
    # The retrospective cohort and every raw telemetry file can be checked
    # independently of this Windows rebuild, using the two releases' tables.
    published_cells = OLD.parents[2]/'protocol-and-tables/routeclock_runs/confirm_0db/results/summary/all_cells.csv'
    cells = pd.read_csv(published_cells)
    ids = set(cells.loc[cells.stage=='amovfly','unit'])
    assert ids == {w['flight_id'] for w in compact}
    field = WORK/'latest-review/editions/g1-icc-server-20261128/results/paired_linux_v2/field_extension/amov_inputs.json'
    source_hashes = {row['id']:row['original_sha256'] for row in json.loads(field.read_bytes())['tracks']}
    assert all(w['source_sha256']==source_hashes[w['flight_id']] for w in compact)
    canonical = json.dumps(compact,indent=2,allow_nan=False)
    original = release_sha()
    # Across OSes, exact trigonometric/JSON float rendering can vary marginally.
    return dict(source='https://github.com/YujiaoHu/AMOVFLY-Dataset',
                metadata_sha256=sha((DATA/'amov-meta.csv').read_bytes()),
                published_cohort_ids_verified=len(ids), published_raw_sha256_verified=len(compact),
                published_window_sha256=original, rebuilt_window_sha256=sha(canonical.encode()),
                records=compact)


@lru_cache(maxsize=1)
def windows():
    if MANIFEST.is_file():
        info=json.loads(MANIFEST.read_bytes())
    else:
        info=build_windows()
    return info['records']


def linear(times, samples, targets):
    return np.stack([np.interp(targets,times,axis) for axis in samples.T],axis=-1)


def load_flight(win, cadence_s=3.5):
    """Return (metadata, paid, measured_futures) from a single 180 s cold start.

    Each paid row is (UID, standard noisy Observation, running prefix digest, None, None).
    The frozen models fill their own centers/tubes. Only the evaluator receives the
    [N,501,3] relative-to-station ENU path from native approximately 5 Hz telemetry.
    """
    if not 0 < cadence_s <= 170.:
        raise ValueError('cadence must be positive and within 170 seconds')
    raw = source_path(win['flight_id']).read_bytes()
    if sha(raw)!=win['source_sha256']:
        raise ValueError('Original flight hash mismatch: '+win['flight_id'])
    d = pd.read_csv(io.BytesIO(raw))
    t0 = float(win['first_t'])
    lo = np.flatnonzero(np.isclose(d.time.to_numpy(),t0,rtol=0,atol=1e-7))
    if len(lo)!=1:
        raise ValueError('Frozen first airborne telemetry row not unique')
    tail = d.iloc[lo[0]:]
    stop = int(np.searchsorted(tail.time.to_numpy()-t0,180.))+1
    d = tail.iloc[:stop]
    times = d.time.to_numpy()-t0
    gaps = np.diff(times)
    if times[-1]<180 or not ((gaps>0)&(gaps<=.25+1e-9)).all():
        raise ValueError('Not a continuous 180s flight: '+win['flight_id'])
    xy = horizontal(d.real_lat,d.real_long,win['site_ref'])
    xyz = np.column_stack([xy,d.gps_z.to_numpy()-win['ground_z']])-np.array(win['station_enu'])
    velocity = d[['v_x','v_y','v_z']].to_numpy()
    if not (np.isfinite(xyz).all() and np.isfinite(velocity).all()):
        raise ValueError('Invalid measured position or velocity')
    # The sensor follows the published World.observe equation. Airframe velocity
    # enters the radial channel exclusively at an already-paid query time.
    cfg=load_config()
    cost=float(cfg['simulation']['observation_cost_s'])
    paid_ts=np.arange(cost,170.+1.e-9,cadence_s)
    targets=paid_ts[:,None]+PROBES
    assert targets.min()>=0 and targets.max() <=180. and targets.max()<=times[-1]
    truth=linear(times,xyz,targets)
    dense_t=np.arange(9001)*.02
    obj=World.__new__(World)
    obj.cfg=cfg
    obj.dt=.02
    obj.times=dense_t
    obj.positions=linear(times,xyz,dense_t)[None]
    obj.velocities=linear(times,velocity,dense_t)[None]
    # Use a stable per-sortie, topology-independent random stream for all arms.
    seed=int(sha(win['flight_id'].encode())[:8],16)
    obj.noise=rng_for('amovfly-real-fixed-180s-transfer-v1',seed).normal(size=(1,len(dense_t),4))
    paid=[]
    fingerprint=sha256()
    for t in paid_ts:
        obs=obj.observe(0,float(t))
        fingerprint.update(np.asarray([t,*obs.raw],dtype='<f8').tobytes())
        paid.append((0,obs,fingerprint.hexdigest(),None,None))
    metadata = dict(flight_id=win['flight_id'],route=win['route'],uav=win['uav'],session=win['session'],
                    first_t=t0,site_ref=win['site_ref'],station_enu=win['station_enu'],ground_z=win['ground_z'],
                    source_sha256=win['source_sha256'],n_gps=len(d),median_gps_dt=float(np.median(gaps)),
                    max_gps_dt=float(max(gaps)),lap_equivalents=float(win['warm_lap_equivalents']),
                    observations=len(paid),cadence_s=cadence_s,
                    first_paid=float(paid_ts[0]),last_paid=float(paid_ts[-1]),prefix_sha256=paid[-1][2])
    return metadata,paid,truth


if __name__=='__main__':
    import csv
    info=build_windows()
    MANIFEST.write_text(json.dumps(info,indent=2,allow_nan=False),encoding='utf-8')
    log=[]
    for win in windows():
        m,p,t=load_flight(win)
        assert t.shape==(49,501,3) and len({r[2] for r in p})==len(p)
        log.append(m)
    with (HERE/'source_audit.csv').open('w',newline='',encoding='utf-8-sig') as f:
        writer=csv.DictWriter(f,fieldnames=list(log[0]))
        writer.writeheader()
        writer.writerows(log)
    tab=pd.DataFrame(log)
    print(tab.groupby('route').size())
    print(tab[['lap_equivalents','max_gps_dt','median_gps_dt']].describe())
    print('canonical manifest',info['published_window_sha256'],info['rebuilt_window_sha256'])
