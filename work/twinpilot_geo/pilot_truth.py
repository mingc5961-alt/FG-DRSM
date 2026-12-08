"""Offline geometry for the CPU two-memory pilot, using frozen November 29 records.

Only load_paid() is an input to an online replay. load_truth() and scoring
functions belong on the evaluator side, after predictions have been written.
"""
import hashlib
import json
import os
import pickle
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE.parent / "nov29_cagent"
ENGINE = ARCHIVE / "routeclock_runs/confirm_0db/work/code/routeclock_refine"
sys.path.insert(0, str(ENGINE))
sys.path.insert(0, str(ARCHIVE))
from routeclock.geometry import angles
from routeclock.radio import array_gain
from scenes import PairedWorld

SPLITS = {"fit":"fitting", "cal":"calibration", "dev":"development", "confirm":"confirmation"}
GRID = np.arange(21) * 0.5
PROBES = np.arange(501) * 0.02
HORIZONS = np.array([2, 3, 5])


def _inputs(split, pair, cohort):
    if split not in SPLITS or cohort not in ("M8", "R16"):
        raise ValueError((split, pair, cohort))
    directory = ARCHIVE / "chronos_dual/prefixes" / f"{split}-{pair:02d}-{cohort}"
    receipt = json.loads((directory / "receipt.json").read_bytes())
    if receipt["split"] != split or receipt["cohort"] != cohort:
        raise ValueError(f"receipt disagrees with {directory}")
    return directory, receipt


def _unpack_verified(directory, name, expected):
    payload = (directory / name).read_bytes()
    if hashlib.sha256(payload).hexdigest() != expected:
        raise ValueError(f"checksum mismatch for {directory / name}")
    return pickle.loads(payload)


def load_paid(split, pair, cohort):
    """Chronological tuples (uid, paid observation, prefix hash, native center, tube)."""
    directory, receipt = _inputs(split, pair, cohort)
    paid = _unpack_verified(directory, "paid.pkl", receipt["sha256"][0])
    if receipt["count"] != len(paid):
        raise ValueError("receipt count mismatch")
    return paid


def _sample_path(path, source_times, query_times):
    return np.stack([np.interp(query_times, source_times, xyz) for xyz in path.T], axis=-1)


def beam_life(center, true_path):
    """32×32 UPA, first loss above 3 dB, last safe probe, capped at ten seconds."""
    if np.shape(center) != (21, 3) or np.shape(true_path) != (501, 3):
        raise ValueError("expected center on 0.5 s grid and true path on 0.02 s grid")
    pred = _sample_path(center, GRID, PROBES)
    loss = 10 * np.log10(1024 / array_gain(angles(pred), angles(true_path), (32, 32)))
    bad = np.flatnonzero(loss > 3)
    return PROBES[max(int(bad[0]) - 1, 0)] if len(bad) else 10.0


def position_and_angle(center, true_path):
    """Return 3D position error (m), spherical separation (degrees), loss (dB) at 2/3/5 s."""
    pred = np.asarray(center)[HORIZONS * 2]
    truth = np.asarray(true_path)[HORIZONS * 50]
    meters = np.linalg.norm(pred - truth, axis=-1)
    degrees = np.rad2deg(np.arctan2(np.linalg.norm(np.cross(pred, truth), axis=-1),
                                     np.einsum("ij,ij->i", pred, truth)))
    db = 10 * np.log10(1024 / array_gain(angles(pred), angles(truth), (32, 32)))
    return meters, degrees, db


def load_truth(split, pair, cohort, paid):
    """Return (xyz[issue,501,3], offline labels), aligned with the supplied chronological rows.

    The supplied paid rows should already be the verified output of load_paid.
    All truth paths are persisted in the scratch directory; the receipt hash
    binds the cache to the same immutable observations/labels. Raw measurements
    and all non-censored stored native lifetimes are checked on cache creation.
    """
    directory, receipt = _inputs(split, pair, cohort)
    labels = _unpack_verified(directory, "evaluation.pkl", receipt["sha256"][1])
    if len(labels) != len(paid):
        raise ValueError("truth and paid row counts differ")
    cache = HERE / "cache" / (directory.name + "-" + receipt["sha256"][0][:12] + "-" +
                               receipt["sha256"][1][:12] + ".npy")
    if cache.exists():
        return np.load(cache, mmap_mode="r"), labels
    world = PairedWorld(receipt["seed"], cohort, SPLITS[split])
    paths = np.empty((len(paid), len(PROBES), 3), dtype=np.float64)
    largest = 0.0
    checked = 0
    for i, ((uid, observation, key, center, width), label) in enumerate(zip(paid, labels, strict=True)):
        largest = max(largest, float(np.max(np.abs(world.observe(uid, observation.t).raw - observation.raw))))
        paths[i] = _sample_path(world.positions[uid], world.times, observation.t + PROBES)
        if label is not None:
            computed = beam_life(center, paths[i])
            if computed != label[0]:
                raise ValueError(f"{directory.name} row {i}, lifetime {computed} differs from {label[0]}")
            checked += 1
    if largest >= 1e-7:
        raise ValueError(f"{directory.name} raw observation mismatch {largest:g}")
    cache.parent.mkdir(parents=True, exist_ok=True)
    tmp = cache.with_suffix(f".{os.getpid()}.tmp")
    with tmp.open("wb") as file:
        np.save(file, paths, allow_pickle=False)
    os.replace(tmp, cache)
    cache.with_suffix(".json").write_text(json.dumps({"world":directory.name, "observations":len(paid),
        "max_raw_abs_delta":largest,"lifetimes_checked":checked,"native_lifetime_mismatches":0,
        "paid_sha256":receipt["sha256"][0], "labels_sha256":receipt["sha256"][1]}), encoding="utf-8")
    return np.load(cache, mmap_mode="r"), labels


if __name__ == "__main__":
    split, pair, cohort = sys.argv[1:]
    paid = load_paid(split,int(pair),cohort)
    xyz, labels = load_truth(split,int(pair),cohort,paid)
    first = next(i for i,r in enumerate(labels) if r and r[1])
    print(split,pair,cohort,xyz.shape,position_and_angle(paid[first][3],xyz[first])[0].tolist())
