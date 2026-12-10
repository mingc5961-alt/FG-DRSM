"""Resume the available E0 archive comparisons, publishing verified results atomically."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from progress_report import ProgressDisplay

here = Path(__file__).resolve().parent
state = here / 'state'
freeze = here.parent / 'WCL_v6_Freeze_20261208/verify_freeze.py'
started = time.monotonic()
display = ProgressDisplay()


def atomic(path, data):
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(data)
    os.replace(tmp, path)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(name):
    result = subprocess.run([sys.executable, '-B', freeze], text=True, capture_output=True)
    atomic(here / 'hashes' / name, result.stdout + result.stderr)
    result.check_returncode()
    expected = ['formal_freeze.sha256: ok=49, bad=0, missing=0',
                'formal_freeze_v6.sha256: ok=128, bad=0, missing=0']
    if result.stdout.splitlines() != expected:
        raise ValueError(result.stdout)


def progress(message, *, force=False):
    atomic(state / 'progress.json', json.dumps(dict(stage='E0', status=message,
           completed_stages=[], archive_checks=done, elapsed_this_run_s=time.monotonic()-started,
           eta_s=None), ensure_ascii=False, indent=2)+'\n')
    display.update(force=force)


done = {}
verify('hash_resume_E0.txt')
try:
    for kind in ('sim', 'loop', 'real'):
        output = state / f'smoke_{kind}.json'
        receipt = state / f'verified_{kind}.json'
        fingerprint = digest(here/'smoke.py')
        if output.exists() and receipt.exists() and json.loads(receipt.read_text()) == [fingerprint,digest(output)]:
            done[kind] = digest(output)
            continue
        progress(f'正在复算 {kind}')
        env = dict(os.environ, PYTHONPATH=str(state/'numeric_runtime'))
        result = subprocess.run([sys.executable,'-B',here/'smoke.py',kind],env=env,
                                text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        atomic(state / f'smoke_{kind}.log', result.stdout)
        result.check_returncode()
        done[kind] = digest(output)
        atomic(receipt,json.dumps([fingerprint,done[kind]])+'\n')
        progress(f'已核验 {kind}')
finally:
    verify('hash_after_E0.txt')

previous = json.loads((state/'progress.json').read_text())
previous.update(stage='E1', status='准备 E1 正式分片', completed_stages=['E0'], archive_checks=done,
                acceptance='仿真 C0/T0/L0、实飞 C0/T0 已对齐；实飞 L0 在 E3B 首测')
atomic(state/'progress.json',json.dumps(previous,indent=2,ensure_ascii=False)+'\n')
display.update(force=True)
verify('hash_before_E1.txt')
