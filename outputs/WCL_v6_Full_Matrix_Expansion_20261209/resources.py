"""Resource sizing and read-only checks for moving the expansion workspace."""
import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def cpu_budget():
    limits = [len(os.sched_getaffinity(0))]
    mount = Path('/sys/fs/cgroup')
    for line in Path('/proc/self/cgroup').read_text().splitlines():
        if not line.startswith('0::'):
            continue
        group = mount / line[3:].lstrip('/')
        while group.is_relative_to(mount):
            limit = group / 'cpu.max'
            if limit.is_file():
                quota, period = limit.read_text().split()
                if quota != 'max':
                    limits.append(max(1, int(quota) // int(period)))
            group = group.parent
    return min(limits)


def workers(cap=None):
    available = max(1, cpu_budget() - 2)
    if cap is None:
        return available
    cap = int(cap)
    if cap < 1:
        raise ValueError('WCL_WORKERS 必须为正整数')
    return min(cap, available)


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def check_transfer():
    proc = subprocess.run([sys.executable, '-B', HERE.parent/'WCL_v6_Freeze_20261208/verify_freeze.py'],
                          capture_output=True, text=True)
    log = HERE/'hashes/hash_transfer_check.txt'
    tmp = log.with_suffix('.txt.tmp')
    tmp.write_text(proc.stdout + proc.stderr)
    os.replace(tmp, log)
    print(proc.stdout, end='')
    proc.check_returncode()
    if proc.stdout.splitlines() != ['formal_freeze.sha256: ok=49, bad=0, missing=0',
                                   'formal_freeze_v6.sha256: ok=128, bad=0, missing=0']:
        raise ValueError('冻结项数与规范不符')
    subprocess.run([sys.executable, '-B', HERE/'inventory.py'], check=True)
    models = json.loads((HERE/'model_manifest.json').read_bytes())
    cache = ROOT/'.model-cache'
    for model in models:
        path = cache/model['id']/model['revision']/model['weight']
        if not path.resolve().is_relative_to(cache.resolve()) or sha(path) != model['sha256']:
            raise ValueError(f"权重校验失败 {model['id']}")
    state = HERE/'state'
    ledger = json.loads((state/'progress.json').read_bytes())
    checks = ledger['archive_checks']
    for key, expected in checks.items():
        if key not in ('sim', 'loop', 'real'):
            raise ValueError(f'未知冒烟分片 {key}')
        receipt = json.loads((state/f'verified_{key}.json').read_bytes())
        if receipt != [sha(HERE/'smoke.py'), expected] or sha(state/f'smoke_{key}.json') != expected:
            raise ValueError(f'冒烟分片校验失败 {key}')
    print(f'数据清单通过。已校验清单内权重 {len(models)} 个、账本内 E0 冒烟分片 {len(checks)} 个。')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['workers','check-transfer'])
    args = parser.parse_args()
    count = workers(os.environ.get('WCL_WORKERS'))
    if args.action == 'workers':
        print(count)
    else:
        print(f'可用 CPU 配额与亲和性取小值 {cpu_budget()}，CPU 阶段工作进程上限 {count}。', flush=True)
        check_transfer()
