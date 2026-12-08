"""M3 on a single UAV's paid fixes. No future label or historical truth argument."""
from collections import deque

import numpy as np


GRID = np.arange(21) * 0.5
NAMES = np.array(["native", "local", "external"])
KNOTS = [4, 6, 10]
EPS = 1e-8


def angle(a, b):
    return np.degrees(np.arctan2(np.linalg.norm(np.cross(a, b), axis=-1),
                                 np.sum(a * b, axis=-1)))


def blend(native, route, hstar):
    if not np.isfinite(hstar) or hstar < 0:
        raise ValueError("hstar must be finite and nonnegative")
    if hstar == 0:
        return route.copy()  # angular hard-choice ablation
    lam = GRID ** 2 / (GRID ** 2 + hstar ** 2)
    return native + lam[:, None] * (route - native)


class GateState:
    def __init__(self, hstar, station=None, *, metric="angle"):
        if metric not in ("angle", "position"):
            raise ValueError(metric)
        self.hstar = hstar
        self.station = np.zeros(3) if station is None else np.asarray(station, dtype=float)
        self.metric = metric
        self.ordinal = 0
        self.prior = deque()     # only paths up to the ten-second verification horizon
        self.last_times = deque(maxlen=2)
        self.paired = deque(maxlen=6)
        self.single = deque(maxlen=6)
        self.pair_count = self.single_count = 0
        self.reason = "cold_native"

    def distance(self, a, b):
        if self.metric == "position":
            return np.linalg.norm(a - b, axis=-1)
        return angle(a - self.station, b - self.station)

    def _block(self, entries, xyz, t, weights):
        errors, distinct = [], np.zeros(3, bool)
        for (_, start, paths), weight in zip(entries, weights):
            age = min(20., max(0., (t - start) * 2.))
            k = int(age)
            p = paths[:, k] + (age - k) * (paths[:, min(20, k+1)] - paths[:, k])
            errors.append(weight * self.distance(p, xyz))
            distinct |= np.linalg.norm(p - p[:1], axis=-1) > .001
        return np.sum(errors, axis=0), distinct

    def _settle(self, t, xyz):
        while self.prior and self.prior[0][1] < t - 10. - EPS:
            self.prior.popleft()
        near, far = [], []
        for record in self.prior:
            age = t - record[1]
            if 2. - EPS <= age <= 5. + EPS:
                near.append(record)
            elif 5. + EPS < age <= 10. + EPS:
                far.append(record)
        pair_near = [r for r in near if r[0] >= 2]
        pair_far = [r for r in far if r[0] >= 2]
        if self.ordinal >= 4 and pair_near and pair_far:
            a = min(pair_near, key=lambda r: abs(t-r[1]-3.5))
            b = min(pair_far, key=lambda r: abs(t-r[1]-7.))
            return self._block((a, b), xyz, t, (2/3, 1/3)), None
        single_far = [r for r in far if t-r[1] <= 7. + EPS]
        if not near and single_far:
            b = min(single_far, key=lambda r: abs(t-r[1]-7.))
            return None, self._block((b,), xyz, t, (1.,))
        return None, None

    def update(self, t, xyz, native, external, local):
        xyz = np.asarray(xyz, dtype=float)
        paths = np.stack((native, local, external))
        if self.last_times and t <= self.last_times[-1]:
            raise ValueError("paid timestamps must increase for each aircraft")
        if paths.shape != (3, 21, 3) or not np.isfinite(paths).all():
            raise ValueError("expected finite forecasts on 0:.5:10 s")
        if np.max(np.abs(paths[:, 0]-xyz)) > 2e-5:
            raise ValueError("branch issue points do not match this paid fix")
        paired, single = self._settle(t, xyz)
        self.paired.append(paired)
        self.single.append(single)
        self.pair_count += int(paired is not None)
        self.single_count += int(single is not None)
        sparse = ((len(self.last_times) == 2 and t-self.last_times[0] > 10.+EPS)
                  or (self.last_times and t-self.last_times[-1] > 10.+EPS))
        use_single = single is not None or (paired is None and sparse)
        recent = [r for r in (self.single if use_single else self.paired) if r is not None]
        cold = self.single_count < 3 if use_single else self.pair_count < 4
        displacement = np.linalg.norm(paths[:, KNOTS] - paths[:1, KNOTS], axis=-1).mean(axis=-1)
        step = self.distance(paths[:, KNOTS], paths[:1, KNOTS]).mean(axis=-1)
        radius = np.median([r[0][0] for r in recent]) if recent else 0.
        cand = 0
        self.reason = "cold_native" if cold else "native_veto"
        if cold and displacement[2] > .001:
            cand, self.reason = 2, "cold_external"
        elif not cold:
            best = 0.
            for j in (1, 2):  # tie preference local
                gains = np.array([e[0]-e[j] for e, moved in recent if moved[j]])
                if (displacement[j] <= .001 or len(gains) < 3 or
                        (gains > 0).mean() < 2/3 or step[j] > 2*radius):
                    continue
                score = gains.mean() - gains.std(ddof=1) / np.sqrt(len(gains))
                if score > best:
                    cand, best, self.reason = j, score, "paid_gain"
        self.prior.append((self.ordinal, float(t), paths))
        self.last_times.append(float(t))
        self.ordinal += 1
        self.feedback = "paired" if paired is not None else ("single" if single is not None else "none")
        return blend(paths[0], paths[cand], self.hstar), NAMES[cand]


def center_plan(t, xyz, uid, native, external, local, hstar, station=None, *, metric="angle"):
    out = np.empty_like(native)
    choices = np.full(len(t), "native", dtype="U8")
    states = {}
    for i, u in enumerate(uid):
        if u not in states:
            states[u] = GateState(hstar, station, metric=metric)
        out[i], choices[i] = states[u].update(
            t[i], xyz[i], native[i], external[i], local[i])
    return out, choices
