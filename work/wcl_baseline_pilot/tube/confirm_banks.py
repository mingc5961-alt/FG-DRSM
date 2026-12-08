"""Replay the released 40 s candidate selector on paid histories only."""
import os
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parents[2]
for name in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[name] = '1'
sys.path.insert(0, str(BASE/'unified_dual'))
import sim_full as sim
from sim_full import np


def collect(key):
    seed, scene = key
    stem = f'confirm-{seed}-{scene}'
    output = BASE/'wcl_baseline_pilot/life/paths'/f'{stem}-bank.npz'
    if output.exists():
        return stem
    with np.load(sim.CENTERS/f'raw-{seed}-{scene}.npz') as src:
        t, xyz, uid, prefix, expected = [src[k] for k in ('t','xyz','uid','prefix','candidate_count')]
    with np.load(BASE/'raw180/external_cache'/f'{stem}.npz') as src:
        packet = {k:src[k].copy() for k in ('paths','costs','count')}
    # Re-run only the long-window query; there is no need to rebuild other banks.
    bank = sim.donor_bank()
    for u in np.unique(uid):
        idx = np.flatnonzero(uid==u)
        hints = sim.phase_features(xyz[idx],t[idx])
        for j,i in enumerate(idx):
            prev = idx[:j+1]
            p = sim.source.query(xyz[prev],t[prev],40,hints[j],*bank)
            n = 0 if p is None else len(p['flight_ids'])
            assert n==expected[i]
            packet['count'][i] = n
            for k in ('paths','costs'):
                packet[k][i] = np.nan
                if n:
                    packet[k][i,:n] = p[k]
    temp = output.with_suffix('.partial.npz')
    np.savez_compressed(temp,prefix=prefix,**packet)
    temp.replace(output)
    return stem


if __name__ == '__main__':
    jobs = [(i,s) for i in range(24,28) for s in ('R16','M8')]
    # Share memory with the two independent baselines running on this workstation.
    for job in jobs:
        print(collect(job),flush=True)
