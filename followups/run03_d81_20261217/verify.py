"""Check the public run03 tables with the Python standard library, without training."""
from pathlib import Path
from collections import defaultdict
from itertools import product
import argparse
import csv
import hashlib
import json
import math
import zipfile
import tempfile

ROOT = Path(__file__).resolve().parent
D = ROOT / 'study'
ZIP_SHA = '618c3eb04e3da8d8530770f2d05422f9fbb5c74302ffe50f6114580b73905876'


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def read_csv(name):
    with (D / name).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def match(a, b):
    assert math.isclose(float(a), float(b), rel_tol=1e-12, abs_tol=1e-10), (a, b)


def tables():
    for line in (ROOT / 'SHA256SUMS').read_text().splitlines():
        h, name = line.split('  ', 1)
        assert sha(ROOT / name) == h, name
    run = json.loads((D / 'locks/test_complete.json').read_text())
    original = (D / 'locks/test_lock.sha256').read_text().strip()
    assert run['version'] == original and run['n'] == 2304
    assert run['index'] == sha(D / 'results/test_index.csv') == sha(D / 'results/index_recheck.csv')
    assert run['history'] == sha(D / 'history_regression.csv') == sha(D / 'results/regression_recheck.csv')
    checked = json.loads((D / 'results/verified.json').read_text())
    for name, h in checked['csv'].items():
        assert sha(D / Path(name).name) == h, name
    arms = ['F', 'C4-81', 'C7-81']
    panels = ['R16', 'M8']
    seeds = range(9624000, 9624192)
    idx = read_csv('results/test_index.csv')
    expected = set(product(arms, panels, seeds, ('OPEN', 'EDF')))
    grouped = defaultdict(list)
    worlds = {}
    for r in idx:
        k = r['arm'], r['panel'], int(r['seed']), r['mode']
        expected.remove(k)
        assert r['status'] == 'OK' and r['version'] == original and r['stage'] == 'TEST'
        assert r['clock'] == ('NA' if r['mode'] == 'OPEN' else 'HIST')
        assert r['issued'] == r['eligible'] == '803' and r['opportunities'] == '849'
        sig = (r['world'], r['physical'], r['arrivals'])
        assert worlds.setdefault(k[1:3], sig) == sig
        grouped[k[0], k[1], k[3]].append(r)
    assert not expected and len(worlds) == 384
    for mode, name in [('OPEN', 'hold_summary.csv'), ('EDF', 'edf_summary.csv')]:
        cells = set(product(arms, panels))
        for r in read_csv(name):
            cells.remove((r['arm'], r['panel']))
            items = grouped[r['arm'], r['panel'], mode]
            n = len(items) * 803
            assert n == int(r['n']) == 154176
            match(math.fsum(float(i['effective']) for i in items) / n, r['T'])
            match(100 * sum(int(i['events']) for i in items) / n, r['R_pct'])
            if mode == 'EDF':
                for m in ['mbps', 'min_user']:
                    match(math.fsum(float(i[m]) for i in items) / len(items), r[m])
        assert not cells
    by_horizon = defaultdict(list)
    for r in read_csv('center_by_seed.csv'):
        by_horizon[r['arm'], r['panel'], int(r['horizon'])].append(r)
    cells = set(product(arms, panels, (1, 2, 3, 5, 7, 10)))
    for r in read_csv('center_summary.csv'):
        key = r['arm'], r['panel'], int(r['horizon'])
        cells.remove(key)
        items = by_horizon.pop(key)
        assert len(items) == 192 and {int(i['seed']) for i in items} == set(seeds)
        n = sum(int(i['n']) for i in items)
        assert n == 154176
        match(math.sqrt(math.fsum(float(i['sse']) for i in items) / n), r['rmse'])
        match(100 * sum(int(i['hit_n']) for i in items) / n, r['hit_pct'])
    assert not cells and not by_horizon
    prior = read_csv('history_regression.csv')
    assert len(prior) == 384 and all(i['matched'] == '1' for i in prior)
    expected = set(product(panels, seeds, ('OPEN', 'EDF')))
    for r in read_csv('results/F_run02_run03.csv'):
        expected.remove((r['场景'], int(r['母种子']), r['模式']))
        assert r['中心指纹一致'] == r['观测历史一致'] == r['世界文件一致'] == '1'
        for key, value in r.items():
            if key.startswith('run02_'):
                assert value == r[key.replace('run02_', 'run03_', 1)]
    assert not expected
    assert len(read_csv('contrasts.csv')) == 1410
    for r in read_csv('training_manifest.csv'):
        weight = D / 'models' / r['arm'] / 'model.safetensors'
        if weight.is_file():
            assert sha(weight) == r['weight_sha256']
    print('OK  2304 TEST runs, 36 center summaries, 12 OPEN/EDF summaries, 768 F comparisons')
    return idx


def join(folder):
    path = folder / 'WCL_run03_records.zip'
    if path.exists():
        assert sha(path) == ZIP_SHA, 'Existing ZIP differs'
        return path
    with tempfile.TemporaryDirectory(dir=folder) as scratch:
        temp = Path(scratch) / 'records.zip'
        with temp.open('xb') as out:
            for line in (ROOT / 'RECORD_PARTS.sha256').read_text().splitlines():
                h, name = line.split('  ', 1)
                p = folder / name
                assert sha(p) == h, name
                with p.open('rb') as part:
                    for chunk in iter(lambda: part.read(2**20), b''):
                        out.write(chunk)
        assert sha(temp) == ZIP_SHA
        temp.rename(path)
    return path


def records(path, idx):
    assert sha(path) == ZIP_SHA, path
    with zipfile.ZipFile(path) as z:
        manifest = z.read('study/RAW_SHA256SUMS').decode()
        hashes = {name: h for h, name in (line.split('  ', 1) for line in manifest.splitlines())}
        assert len(hashes) == 12288 and len(z.namelist()) == 12289
        for r in idx:
            for key, h in [('receipt', 'receipt_sha'), ('events_file', 'event_sha'), ('trajectory', 'trajectory_sha')]:
                assert hashes[r[key]] == r[h], r[key]
        for name, h in hashes.items():
            assert hashlib.sha256(z.read('study/' + name)).hexdigest() == h, name
    print('OK  All 12288 files in', path)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Run without -O or PYTHONOPTIMIZE')
    parser = argparse.ArgumentParser(description=__doc__)
    option = parser.add_mutually_exclusive_group()
    option.add_argument('--parts', type=Path, help='Directory with the 22 Release parts')
    option.add_argument('--records', type=Path, help='Already assembled records ZIP')
    args = parser.parse_args()
    index = tables()
    if args.parts or args.records:
        records(join(args.parts) if args.parts else args.records, index)
