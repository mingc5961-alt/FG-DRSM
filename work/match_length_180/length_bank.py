"""Rerank the original bank shortlist with different amounts of paid history."""
import sys
from pathlib import Path

import numpy as np

RAW = Path(__file__).resolve().parent.parent / 'raw180'
sys.path.insert(0, str(RAW))
import external

WINDOWS = ('legacy', 7, 20, 40, 60)
TOLERANCE_S = 1.e-8


def _legacy_tail(history):
    if len(history) < 3:
        return []
    short = history[-4:]
    if len(short) == 4 and short[-1].t - short[0].t > 10:
        short = short[1:]
    if short[-1].t - short[0].t > 10:
        return []
    return short


def _coarse(short, tree):
    ts = np.array([o.t for o in short]) - short[-1].t
    pos = np.stack([o.position for o in short])
    vel = np.diff(pos, axis=0) / np.diff(ts)[:, None]
    speed = np.linalg.norm(vel[-1, :2])
    if speed < .5:
        return None
    axes = external.bases(vel[-1:])[0]
    descriptor = [speed, vel[-1, 2], np.linalg.norm(vel[0, :2]), vel[0, 2],
                  (external.unit(vel[-1]) - external.unit(vel[0])) @ axes[1] * 3]
    _, pool = tree.query(descriptor, k=min(64, tree.n))
    ids, ia = np.divmod(np.atleast_1d(pool), len(external.ANCHORS))
    return ids, external.ANCHORS[ia], axes, speed


def _sample(traces, ids, times):
    fractions = times / external.DT
    low = np.floor(fractions).astype(int)
    if low.min() < 0 or low.max() >= traces.shape[1]:
        raise ValueError('Donor sample outside bank')
    high = np.minimum(low+1, traces.shape[1]-1)
    p = traces[ids[:, None], low]
    return p + (fractions - low)[..., None] * (traces[ids[:, None], high] - p)


def _rank(tail, short_gaps, traces, coarse):
    ids, anchors, axes, target_speed = coarse
    ts = np.array([o.t for o in tail]) - tail[-1].t
    gaps = np.diff(ts)
    pos = np.stack([o.position for o in tail])
    vel = np.diff(pos, axis=0) / gaps[:, None]
    # The coarse query guarantees the most recent interval fits every anchor.
    pair = _sample(traces, ids, anchors[:, None]+ts[-2:])
    speed = np.linalg.norm(((pair[:, 1]-pair[:, 0]) / gaps[-1])[:, :2], axis=1)
    stretch = np.clip(target_speed / np.maximum(speed, 1.e-16), .7, 1.3)
    good = (speed >= .5) & (anchors + 10*stretch <= 180) & (anchors + ts[0]*stretch >= 0)
    if not good.any():
        return None, 0
    ids, anchors, stretch = ids[good], anchors[good], stretch[good]
    ref = _sample(traces, ids, anchors[:, None]+ts*stretch[:, None])
    rb = external.bases(ref[:, -1]-ref[:, -2])
    shape = (ref - ref[:, -1:]) @ rb.swapaxes(1, 2)
    diff = (pos - pos[-1]) @ axes.T - shape
    dv = np.linalg.norm(vel, axis=1) - np.linalg.norm(np.diff(ref, axis=1)/gaps[:, None], axis=2)
    # The old cost sums squared interval errors. Keep its equivalent number
    # of intervals, so that adding paid fixes does not inflate the gate input.
    speed_err = np.linalg.norm(dv, axis=1) * np.sqrt(short_gaps / len(gaps))
    cost = speed_err/5 + np.sqrt(np.mean(diff**2, axis=(1,2)))/8
    order = np.lexsort((anchors, ids, cost))
    selected = []
    seen = set()
    for ix in order:
        if ids[ix] not in seen:
            seen.add(ids[ix])
            selected.append(ix)
            if len(selected) == external.K:
                break
    sel = np.asarray(selected)
    future = _sample(traces, ids[sel], anchors[sel, None] + external.GRID*stretch[sel, None])
    paths = (future-future[:, :1]) @ rb[sel].swapaxes(1, 2) @ axes + pos[-1]
    return (paths, cost[sel], ids[sel], anchors[sel], stretch[sel]), int(good.sum())


def retrieve(paid, window, scored_indices=None):
    """Outputs align to all receipts; an optional index array/mask restricts scoring only.

    match_count and span_s describe real paid fixes entering a reranking query;
    pool_legal counts donors legal for that window, before unique-flight top 8.
    A zero count produces the native fallback downstream. No losses/labels used.
    """
    if window != 'legacy' and (not np.isfinite(window) or window <= 0):
        raise ValueError('Window must be legacy or a positive duration in seconds')
    n, k = len(paid), external.K
    score = np.ones(n, bool)
    if scored_indices is not None:
        score[:] = False
        score[np.asarray(scored_indices)] = True
    data = dict(paths=np.full((n,k,21,3), np.nan), costs=np.full((n,k), np.nan),
                flight_ids=np.full((n,k), -1, dtype=np.int32), anchors=np.full((n,k), np.nan),
                stretches=np.full((n,k), np.nan), count=np.zeros(n, dtype=np.uint8),
                match_count=np.zeros(n, dtype=int), span_s=np.zeros(n), pool_legal=np.zeros(n, dtype=int))
    traces, tree = external.bank()
    histories = {}
    for i, (uid, o, *_) in enumerate(paid):
        h = histories.setdefault(uid, [])
        if h and o.t <= h[-1].t:
            raise ValueError('Non-increasing paid timestamps for this aircraft')
        h.append(o)
        if not score[i]:
            continue
        short = _legacy_tail(h)
        if not short:
            continue
        if window == 'legacy':
            tail = short
        else:
            cutoff = o.t - window - TOLERANCE_S
            tail = [p for p in h if p.t >= cutoff]
        if len(tail) < 3:
            continue
        coarse = _coarse(short, tree)
        if coarse is None:
            continue
        data['match_count'][i] = len(tail)
        data['span_s'][i] = o.t - tail[0].t
        candidate, data['pool_legal'][i] = _rank(tail, len(short)-1, traces, coarse)
        if candidate is None:
            continue
        m = len(candidate[1])
        data['count'][i] = m
        for name, values in zip(('paths', 'costs', 'flight_ids', 'anchors', 'stretches'), candidate):
            data[name][i, :m] = values
    return data
