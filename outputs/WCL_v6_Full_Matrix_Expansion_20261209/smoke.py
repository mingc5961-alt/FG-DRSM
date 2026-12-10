"""Score archived E0 references using the frozen deployment unchanged."""
import json
import os
import sys
from pathlib import Path

out = Path(__file__).resolve().parent
archive = out.parent / 'WCL_v6_Formal_Confirm_20261208'
sys.path.insert(0, str(archive))
os.environ['MPLCONFIGDIR'] = str(out / 'state/mpl')
import panels as p
import module1 as loop
import numpy as np
import pandas as pd


def compare(actual, ref):
    np.testing.assert_allclose(actual, ref, atol=1e-9, rtol=0)
    delta = np.abs(np.asarray(actual) - np.asarray(ref))
    return float(np.nanmax(delta))


def open_loop(kind):
    if kind == 'sim':
        name = 'R16-821100'
        table = p.F2 / name
        data = p.fixed_sim('R16', 821100)
    else:
        unit = 'UavY_P0A30S2_2'
        name = f'AMOVFLY-{unit}-past_days_only'
        table = p.F3 / name
        p.panel.wins = json.loads((p.F3 / 'windows.json').read_bytes())
        window = p.panel.wins[unit]
        donors = p.panel.swap_bank('AMOVFLY', window['session'].split()[0], True)
        assert all(pd.Timestamp(p.panel.wins[u]['session']).date() < pd.Timestamp(window['session']).date() for u in donors)
        with np.load(table.with_suffix('.npz')) as ref:
            np.testing.assert_array_equal(donors, ref['donors'])
        _, fixes, truth = p.panel.fr.load_flight(window)
        data = (np.zeros(len(fixes), int), [f[1] for f in fixes], np.arange(len(fixes)), truth, None, None)
    users, obs, selected, truth, _, _ = data
    service = p.load_service()
    wanted = set(selected.tolist())
    plans, holds, keys, choices = [], [], [], []
    for i, (uid, fix) in enumerate(zip(users, obs)):
        issue = service.buy(uid, fix)
        if i in wanted:
            plans.append(issue.center)
            holds.append(issue.hold)
            keys.append(service.tracks[uid].key.hex())
            choices.append(issue.choice)
    ref = pd.read_csv(table.with_suffix('.csv'))
    np.testing.assert_array_equal(keys, ref.key)
    np.testing.assert_array_equal(choices, ref.choice)
    metrics = p.geometry(np.stack(plans), truth)
    err = {k: compare(metrics[k], ref[k]) for k in ('position_m_3s','angle_deg_3s','beam_pass_pct_3s','life_s')}
    with np.load(table.with_suffix('.npz')) as z:
        np.testing.assert_array_equal(keys, z['keys'])
        err['hold'] = compare(holds, z['holds'][p.GRID.index(service.policy)])
    return dict(panel=name, prefixes=len(keys), max_abs_error=err)


def closed_loop():
    world = loop.world_for('R16', 821100)
    e = loop.closed.Engine.__new__(loop.closed.Engine)
    e.world = world
    e.radio = loop.closed.Radio(world.cfg)
    e.radio.threshold -= 5
    e.records = []
    service = p.load_service(849)
    path = loop.F / 'R16-821100-849'
    table = pd.read_csv(path.with_suffix('.receipts.csv.gz'))
    ref = table.loc[table.policy == service.policy.tag].reset_index(drop=True)
    expiry = np.zeros(16)
    origin = np.zeros(16)
    assert len(ref) == 849
    errors = []
    for j,tick in enumerate(loop.closed.calendar(849)):
        uid = j if j < 16 else int(np.lexsort((np.arange(16), origin, expiry))[0])
        t = float(loop.closed.SLOTS[tick] + loop.closed.COST)
        issue = service.buy(uid, world.observe(uid,t))
        r = ref.iloc[j]
        assert (j,uid,tick,service.tracks[uid].key.hex(),loop.closed.signature(issue.center)) == (r.receipt,r.uid,r.tick,r.prefix,r.center_hash)
        errors.append(compare([issue.hold,t],[r.hold,r.end]))
        expiry[uid],origin[uid] = t+issue.hold,t
        e.records.append((uid,t,issue,issue.hold))
    rates = loop.closed.loads(e,821100)
    rows = pd.read_csv(path.with_suffix('.csv'))
    row = rows.loc[(rows.policy==service.policy.tag)&(rows.group=='all')].iloc[0]
    return dict(receipts=len(ref), receipt_max_abs_error=max(errors), radio_max_abs_error={k:compare(v,row[k]) for k,v in rates.items()})


if __name__ == '__main__':
    kind = sys.argv[1]
    result = closed_loop() if kind == 'loop' else open_loop(kind)
    p.jsonwrite(out / 'state' / f'smoke_{kind}.json',result)
    print(result)
