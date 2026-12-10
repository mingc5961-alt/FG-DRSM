"""Fit the lower CQR bound on signed development prefixes only (shared C0 center)."""
import hashlib
import json
import math
import os
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor

HERE = Path(__file__).resolve().parent
DEV = HERE.parent/'WCL_v5_PreUnseal_Check_20261208/panels'
LOCK = HERE.parent/'WCL_v6_Freeze_20261208/formal_lock_v6.json'


def calibration_data():
    keys, groups, rows, targets = [], [], [], []
    for seed in range(819970, 819974):
        budget = 849 if seed < 819972 else 433
        for scene in ('R16','M8'):
            with np.load(DEV/f'cal-{scene}-{seed}-{budget}.npz', allow_pickle=False) as shard:
                n = len(shard['key'])
                keys.extend(shard['key'])
                groups.extend((seed,int(uid)) for uid in shard['uid'])
                rows.append(np.column_stack([shard['feat'], shard['ownS'].reshape(n,-1), shard['counts']]))
                targets.extend(shard['geo'][:,3])
    unique, index, inverse = np.unique(keys, return_index=True, return_inverse=True)
    digest = hashlib.sha256(unique.tobytes()).hexdigest()
    if digest != json.loads(LOCK.read_bytes())['calibration_inputs']['prefix_keys_sha256']:
        raise ValueError('校准前缀摘要与冻结清单不符')
    labels = np.asarray(groups)
    if not np.array_equal(labels[index][inverse], labels):
        raise ValueError('重复前缀跨越不同训练分组')
    x = np.concatenate(rows)[index]
    if x.shape != (1440,551):
        raise ValueError(x.shape)
    return unique, labels[index], x, np.asarray(targets)[index]


def calibration_mask(groups):
    # Keep both scenes of the same (seed, UID) together. Choose groups using
    # only their IDs and sizes, before reading any response values for fitting.
    ids, membership, sizes = np.unique(groups,axis=0,return_inverse=True,return_counts=True)
    order = sorted(range(len(ids)), key=lambda i: hashlib.sha256(f'wcl-cqr-v1/{tuple(map(int,ids[i]))}'.encode()).digest())
    target = len(groups)*3//10
    choices = {0: ()}
    for i in order:
        for size, selected in list(choices.items()):
            candidate = size+int(sizes[i])
            if candidate <= target:
                choices.setdefault(candidate, (*selected,i))
        if target in choices:
            return np.isin(membership,choices[target])
    raise ValueError('归档分组无法构成严格的 70/30 切分')


def fit():
    keys, groups, x, y = calibration_data()
    cal = calibration_mask(groups)
    model = HistGradientBoostingRegressor(loss='quantile',quantile=0.05,max_iter=90,
              max_leaf_nodes=15,min_samples_leaf=25,early_stopping=False,random_state=17)
    model.fit(x[~cal],y[~cal])
    scores = model.predict(x[cal])-y[cal]
    rank = math.ceil((len(scores)+1)*0.95)
    correction = float(np.sort(scores)[rank-1])
    info = dict(stage='development_only',center='C0',features=x.shape[1],seeds=[819970,819971,819972,819973],
                train_prefixes=int((~cal).sum()),calibration_prefixes=int(cal.sum()),
                train_keys_sha256=hashlib.sha256(keys[~cal].tobytes()).hexdigest(),
                calibration_keys_sha256=hashlib.sha256(keys[cal].tobytes()).hexdigest(),
                split_group='seed,uid',alpha=0.05,finite_sample_rank=rank,lower_bound_subtract_s=correction)
    return model, info


if __name__ == '__main__':
    _, info = fit()
    path = HERE/'state/cqr_development.json'
    tmp = path.with_suffix('.json.tmp')
    tmp.write_text(json.dumps(info,indent=2)+'\n')
    os.replace(tmp,path)
    print(json.dumps(info))
