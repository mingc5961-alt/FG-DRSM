"""One chronological target-domain calibration check on fixed full centers."""
from datetime import datetime
import csv
import json
from pathlib import Path
import sys

import numpy as np


HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / 'life_factorial'
sys.path.insert(0, str(SOURCE))
import compare as source
from summarize import DEFAULT_OUT, write


def event_curves(flights):
    data = {}
    for flight in sorted(flights):
        with np.load(HERE / 'events' / f'{flight}.npz', allow_pickle=False) as r:
            for b in ('raw','tuned'):
                lifetime = r[b+'_full_life']
                assert lifetime.shape == (49,)
                active = np.ones(len(lifetime),bool)
                for arm in source.ARMS:
                    q = r[f'{b}_full_q_{arm}']
                    data[flight,b,arm] = source.metrics(q,lifetime,active)
    return data


def point(cal):
    allowed = np.flatnonzero((cal[:,0]<=source.RISK+1.e-12) & (cal[:,1]<=source.CAP+1.e-12))
    return int(allowed[np.argmin(cal[allowed,2])])


def main():
    records = json.loads((HERE/'amov_windows.json').read_bytes())['records']
    manifest = {r['flight_id']:(r['route'],datetime.strptime(r['session'],'%Y/%m/%d %H:%M').date()) for r in records}
    days = sorted({v[1] for v in manifest.values()})
    earlier = {f for f,(_,d) in manifest.items() if d in days[:4]}
    later = set(manifest)-earlier
    if len(days)!=13 or len(earlier)!=15 or len(later)!=44 or max(manifest[f][1] for f in earlier)>=min(manifest[f][1] for f in later):
        raise ValueError('The expected four-day calibration / nine-day chronological split changed')
    assert {p.stem for p in (HERE/'events').glob('*.npz') if not p.stem.endswith('.partial')}==set(manifest)
    DEFAULT_OUT.mkdir(exist_ok=True,parents=True)
    dev = event_curves(earlier)
    plan = {}
    for b in ('raw','tuned'):
        frozen = json.loads((SOURCE/'policies'/f'{b}-R16.json').read_bytes())['frozen']
        plan[b] = {}
        for a in source.ARMS:
            panel = np.mean([dev[f,b,a] for f in sorted(earlier)],axis=0)
            k = point(panel)
            z = np.flatnonzero(np.isclose(source.GRID, frozen[a][0][0], atol=1.e-12,rtol=0))
            assert len(z)==1 and frozen[a][0][1]==1 and len(frozen[a])==1
            plan[b][a] = {'real_cal':k, 'sim_zero_shot':int(z[0])}
    # Freeze deterministic factors using only the first four days, before loading held-out outcomes.
    path = HERE/'chronological_factors.json'
    path.write_text(json.dumps(dict(grid=source.GRID.tolist(),calibration_dates=list(map(str,days[:4])),
                                    evaluation_dates=list(map(str,days[4:])),plan_indices=plan),indent=2), encoding='utf-8')
    plan = json.loads(path.read_bytes())['plan_indices']
    test = event_curves(later)
    rows = []
    for split,data,ids in [('calibration',dev,earlier),('later_test',test,later)]:
        cohorts = {'ALL':sorted(ids)}
        for route in sorted({manifest[f][0] for f in ids}):
            cohorts[route]=sorted(f for f in ids if manifest[f][0]==route)
        for subset,flights in cohorts.items():
            for b in ('raw','tuned'):
                for policy in ('sim_zero_shot','real_cal'):
                    reference = np.array([data[f,b,'G'][plan[b]['G'][policy]] for f in flights])
                    for a in source.ARMS:
                        k = plan[b][a][policy]
                        panel = np.array([data[f,b,a][k] for f in flights])
                        freq,over,miss,issued = panel.mean(0)
                        mae = over+miss
                        row = dict(split=split,subset=subset,calibration=policy,backbone=b,center='full',head=a,
                                   flights=len(flights),dates=len({manifest[f][1] for f in flights}),
                                   issues=49*len(flights),factor=source.GRID[k],unsafe_issues_pct=100*freq,
                                   unsafe_s=over,missed_s=miss,issued_s=issued,deadline_mae_s=mae,
                                   delta_unsafe_issues_pp_vs_G=100*(freq-reference[:,0].mean()),
                                   saved_missed_s_vs_G=reference[:,2].mean()-miss,
                                   saved_mae_s_vs_G=(reference[:,1]+reference[:,2]).mean()-mae,
                                   less_missed_flights=int((reference[:,2]-panel[:,2]>1e-9).sum()),
                                   within_1pct_and_0p02s=int(freq<=source.RISK+1.e-12 and over<=source.CAP+1.e-12))
                        if policy=='real_cal' and split=='calibration' and subset=='ALL':
                            assert row['within_1pct_and_0p02s']==1
                        rows.append(row)
    # Reconcile simulated-policy replay with the separately stored per-flight decisions.
    fixed = {}
    for file in (HERE/'results').glob('*.csv'):
        with file.open(encoding='utf-8-sig',newline='') as stream:
            for r in csv.DictReader(stream):
                if r['center']=='full':
                    fixed[r['flight_id'],r['backbone'],r['head']] = r
    for r in rows:
        if r['calibration']!='sim_zero_shot' or r['subset']!='ALL':
            continue
        ids = earlier if r['split']=='calibration' else later
        for key in ('unsafe_issues_pct','unsafe_s','missed_s','issued_s','deadline_mae_s'):
            check = np.mean([float(fixed[f,r['backbone'],r['head']][key]) for f in ids])
            np.testing.assert_allclose(r[key],check,rtol=0,atol=1e-10)
    write(DEFAULT_OUT/'时间留出风险校准.csv',rows)
    for r in rows:
        if r['split']=='later_test' and r['subset']=='ALL':
            print(r['calibration'],r['backbone'],r['head'],*[round(r[k],4) for k in
                  ('factor','unsafe_issues_pct','unsafe_s','missed_s','saved_missed_s_vs_G','deadline_mae_s')])


if __name__=='__main__':
    main()
