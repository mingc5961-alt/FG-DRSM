"""Verify readiness from the archived cohort, calibration provenance and raw inputs."""
from pathlib import Path
import csv
import hashlib
import json
import os
from zipfile import ZipFile
import numpy as np

out = Path(__file__).resolve().parent
root = out.parents[1]
archive = out.parent / 'WCL_v6_Formal_Confirm_20261208'
flight = archive / 'module3_real_flight'
for name, digest in json.loads((flight/'screening_lock.json').read_bytes()).items():
    assert hashlib.sha256((flight/name).read_bytes()).hexdigest() == digest
with (flight/'screening.csv').open() as f:
    eligible = [r for r in csv.DictReader(f) if r['eligible']=='True']
for row in eligible:
    path = root/'datasets/multilap_audit/amov-all'/(row['flight_id']+'.csv')
    assert hashlib.sha256(path.read_bytes()).hexdigest() == row['sha256']
days = {r['date'] for r in eligible}
assert (len(eligible),len(days)) == (181,17)

idf = json.loads((out.parent/'IDF_DS独立实飞路线对照/manifest.json').read_bytes())
with ZipFile(root/'work/idf_speedybee_16992976.zip') as z:
    for row in idf['eligible_logs']:
        for name, sha in zip(row['members'],row['gps_sha'],strict=True):
            assert hashlib.sha256(z.read(name)).hexdigest() == sha
assert len(idf['eligible_logs']) == 18 and len({r['date'] for r in idf['cohort']}) == 8

prov = json.loads((archive/'module2_fixed_prefix/calibration_provenance.json').read_bytes())
expected = {f'cal-{scene}-{seed}-{849 if seed<819972 else 433}.npz'
            for scene in ('R16','M8') for seed in range(819970,819974)}
assert set(prov['files']) == expected
keys = []
for name in sorted(expected):
    with np.load(out.parent/'WCL_v5_PreUnseal_Check_20261208/panels'/name) as shard:
        keys.extend(shard['key'])
keys = np.unique(keys)
assert len(keys)==1440 and hashlib.sha256(keys.tobytes()).hexdigest()==prov['digest']
bank = np.load(root/'work/raw180/public_bank/coordinates.npy',mmap_mode='r')
assert bank.shape==(16384,9001,3)
cache = archive/'module1_closed_loop/world_cache'
assert all((cache/f'physical-v1-{seed}-{scene}.npz').is_file()
           for seed in range(821100,821148) for scene in ('R16','M8'))
result = dict(amov_raw_hashes_ok=len(eligible),amov_dates=len(days),idf_logs=18,idf_main_dates=8,
              donors=bank.shape[0],calibration_prefixes=len(keys),calibration_key_sha256=prov['digest'],
              formal_world_files_present=96)
tmp = out/'state/inventory.json.tmp'
tmp.write_text(json.dumps(result,indent=2)+'\n')
os.replace(tmp,out/'state/inventory.json')
