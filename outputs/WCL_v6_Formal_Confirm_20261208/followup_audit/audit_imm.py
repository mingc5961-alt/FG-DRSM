"""Paired, read-only fixed-prefix diagnostics on archived physical worlds."""

from pathlib import Path
import sys, multiprocessing as mp

A = Path(__file__).resolve().parent
sys.path.insert(0, str(A.parent))
from common import D, SEEDS, np, pd, closed, rc
from module1 import world_for, CACHE
from types import SimpleNamespace
from panels import panel

imm = rc.imm


def posterior(t, z):
    return imm._posteriors(t, z, np.zeros(len(t), int))


def forecast(state, i, dt):
    x, p, w = (s[i] for s in state)
    a, b, v = imm.pre1.predict(x, p, w, float(dt))
    return v @ a[:, :3]


def work(job):
    scene, seed = job
    assert (CACHE / f"physical-v1-{seed}-{scene}.npz").exists()
    w = world_for(scene, seed)
    ticks = closed.SLOTS[np.array(closed.calendar(849))] + closed.COST
    archive = pd.read_csv(D / "module2_fixed_prefix" / f"{scene}-{seed}.centers.csv.gz")
    archive = archive[archive.horizon == 3].pivot(
        index=["uid", "time"], columns="method", values="error_m"
    )
    rows = []
    for u in range(16):
        st = ticks[u::16]
        orders = np.array([1, 2, 3, 4, 6, 8, 12, 24, 40])
        ts = st[orders - 1]
        st = st[: orders[-1]]
        dt = ticks[0] + np.arange(int(np.ceil(ts[-1] - ticks[0])) + 1)

        def inputs(t):
            obs = [w.observe(u, float(x)) for x in t]
            return np.stack([o.position for o in obs]), np.stack([w.truth(u, x)[0] for x in t])

        dz, clean_d = inputs(dt)
        sz, clean_s = inputs(st)
        states = [posterior(t, z) for t, z in [(dt, dz), (dt, clean_d), (st, sz), (st, clean_s)]]
        orig = panel.horizon_one(dt, [SimpleNamespace(position=z) for z in dz], ts)[:, 6]
        for k, (order, t) in enumerate(zip(orders, ts)):
            i = np.searchsorted(dt, t + 1e-10) - 1
            age = max(0, t - dt[i])
            assert 0 <= age < 1 + 1e-9
            target = w.truth(u, t + 3)[0]
            # Phase-shift the 1 Hz clock to hit the issue time. Same frequency,
            # independent of outcomes, starts in [t0,t0+1), real sensor samples.
            aligned = t - np.arange(i, -1, -1)
            az, ac = inputs(aligned)
            a_state = posterior(aligned, az)
            e = lambda x: np.linalg.norm(x - target)
            dense = forecast(states[0], i, 3 + age)
            sparse = forecast(states[2], order - 1, 3)
            ref = archive.loc[u].iloc[k]
            assert abs(archive.loc[u].index[k] - t) < 1e-9
            np.testing.assert_allclose(
                [e(dense), e(sparse), e(orig[k])],
                [ref["1 Hz IMM"], ref["IMM no memory"], ref["1 Hz IMM"]],
                rtol=0,
                atol=1e-7,
            )

            def vel_error(state, j, at):
                x, p, ww = state
                return np.linalg.norm(ww[j] @ x[j, :, 3:6] - w.truth(u, at)[1])

            rows.append(
                dict(
                    scene=scene,
                    seed=seed,
                    uid=u,
                    order=order,
                    time=t,
                    age=age,
                    sparse_gap=t - st[order - 2] if order > 1 else np.nan,
                    hz=e(dense),
                    sparse=e(sparse),
                    cv=ref["CV-KF"],
                    hz_clean=e(forecast(states[1], i, 3 + age)),
                    sparse_clean=e(forecast(states[3], order - 1, 3)),
                    hz_aligned=e(forecast(a_state, len(aligned) - 1, 3)),
                    sensor_hz=np.linalg.norm(dz[i] - clean_d[i]),
                    sensor_sparse=np.linalg.norm(sz[order - 1] - clean_s[order - 1]),
                    vel_hz=vel_error(states[0], i, dt[i]),
                    vel_sparse=vel_error(states[2], order - 1, t),
                )
            )
    return rows


if __name__ == "__main__":
    with mp.get_context("fork").Pool(24) as pool:
        raw = pd.DataFrame(
            [
                r
                for part in pool.map(work, [(g, s) for g in ("R16", "M8") for s in SEEDS])
                for r in part
            ]
        )
    raw.to_csv(A / "imm_prefixes.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
    groups = []
    for g, v in raw.groupby("scene"):
        for name, sel in [
            ("all", v),
            ("age<0.25", v[v.age < 0.25]),
            ("age>=0.75", v[v.age >= 0.75]),
            *list(v.groupby("order")),
        ]:
            groups.append(
                dict(
                    scene=g,
                    stratum=str(name),
                    n=len(sel),
                    age_mean=sel.age.mean(),
                    age_max=sel.age.max(),
                    **{
                        k: np.sqrt(np.mean(sel[k] ** 2))
                        for k in [
                            "hz",
                            "sparse",
                            "cv",
                            "hz_clean",
                            "sparse_clean",
                            "hz_aligned",
                            "sensor_hz",
                            "sensor_sparse",
                            "vel_hz",
                            "vel_sparse",
                        ]
                    },
                )
            )
    pd.DataFrame(groups).to_csv(A / "imm_diagnostics.csv", index=False)
