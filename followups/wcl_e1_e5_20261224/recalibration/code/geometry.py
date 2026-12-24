"""Local E1 and E3 extensions to run02 heads.Head.buy.

Call install() *after* loading the upstream simulation module. No original file
is changed. Only explicit geom rows with the F steering path take this branch.
The sole function with access to calibration truth is fit_q().
"""
from __future__ import annotations

from collections import defaultdict
import hashlib
import inspect
import textwrap
import warnings

import numpy as np
import heads
from binding import p
from tree_sources import packet_for


ARMS = ("F", "COV", "MEAN", "SEL", "NOE")
NAMES = ("native", "external", "local")


def frozen_q():
    """The mixed .05 fitter assigns unit child weight in all four strata."""
    coeff = np.asarray(p.core.config()["coeff"]["mixed"][p.PS]["0.05"], float)
    if coeff.shape != (4, 3) or not np.all(coeff[:, 2] == 1.):
        raise RuntimeError("Unexpected parent mixing weight, check upstream revision")
    return coeff[:, 1].tolist()


def _evidence(c, branch, arm):
    """Return a read-only input packet or a new restricted copy. Never edit a memo."""
    if arm not in ARMS or branch not in NAMES:
        raise ValueError((arm, branch))
    if arm == "SEL":
        # 'E' also removes the local velocity correction from donor paths.
        return packet_for(c, {"native": "0", "external": "E", "local": "L"}[branch])
    if arm == "NOE" and branch != "external" and np.any(c["donor_weights"] > 0):
        # The projected donor weight and crossing inflation both disappear.
        return packet_for(c, "L")
    return c


def _matrices(c, plan, R, mu, var, branch, arm):
    """Return sensing A and motion S with the native KF and source weights.

    E1 subtracts the unwanted part *after* the original centered mixture has
    been mapped back to the beam origin. Passing a covariance as a raw second
    moment to m4.components with unchanged means would trigger PSD clipping.
    """
    packet = _evidence(c, branch, arm)
    if arm not in ("COV", "MEAN"):
        a, _, s = p.core.matrices(packet, plan, R, mu, var, True)
        return a, s
    m = p.m.m4
    z = m.build(c, plan, "dual", R)
    z.update(mu0=(m.direction(mu) - m.direction(plan))[None],
             base=p.core.dynamic(mu, var)[None])
    tau = p.m.reference().tau
    u, _, residual = m.components(z, np.ones(len(plan)), tau)
    full = (residual + m.outprod(u))[0]
    eta_e = float(z["ne"][0] * np.exp(-z["cost"][0] / tau) / 8)
    eta_l = float(z["nl"][0] / 8)
    remove = np.zeros_like(full)
    for x, tag in ((eta_e, "e"), (eta_l, "l")):
        if x:
            outer = m.outprod(z["mu_" + tag][0])
            remove += x * (outer if arm == "COV" else z[tag + "2"][0] - outer)
    remove[0] = 0.  # Native components force exactly zero motion at the fix.
    delta = m.direction(c["donor_paths_bias"]) - m.direction(plan)[None]
    rho = c["donor_weights"] @ np.maximum.accumulate(m.power(delta) < m.GAIN, axis=-1)
    s = (full - remove / (1. + eta_e + eta_l)) * ((1. + rho) ** 2)[:, None, None]
    if not np.isfinite(s).all() or np.linalg.eigvalsh(s).min() < -1e-11:
        raise ValueError(f"{arm}: invalid angular matrix")
    return z["anchor"][0], s


def _positive(c, tag):
    return bool(np.any(np.asarray(c[tag + "_weights"]) > 0))


def _issue(row, c, plan, obs, mu, var, choice):
    """Use only inputs already available to the upstream paid-only head."""
    arm = row["geom"]
    branch = str(choice)
    if arm not in ARMS or branch not in NAMES:
        raise ValueError((arm, branch))
    group = int(p.core.group(c))  # availability *before* the intervention
    frozen = frozen_q()
    coeff = row.get("geom_q")
    if coeff is None:
        coeff = frozen
    if len(coeff) != 4 or not np.all(np.isfinite(coeff)) or min(coeff) <= 0:
        raise ValueError(f"Invalid {arm} geometry scales: {coeff}")
    q = float(coeff[group])
    pos_e, pos_l = _positive(c, "donor"), _positive(c, "local")
    rej_e, rej_l = pos_e and branch != "external", pos_l and branch != "local"
    info = dict(geom=arm, geom_q_used=q, branch=branch,
                positive_e=pos_e, positive_l=pos_l,
                rejected_e=rej_e, rejected_l=rej_l,
                engaged_e=pos_e and (arm not in ("SEL", "NOE") or branch == "external"),
                engaged_l=pos_l and (arm != "SEL" or branch == "local"))
    if (arm == "F" or (arm == "NOE" and not rej_e)) and q == frozen[group]:
        (h, _), = p.core.sign(c, plan, obs, mu, var,
                              [p.cg.Policy("old", p.PS, .05, 1.)])
    else:
        a, s = _matrices(c, plan, obs.covariance, mu, var, branch, arm)
        # Match core.sign's arithmetic before the outer deployment multiplier.
        mat = q * q * s
        h = p.m.m4.issue_values(np.zeros((1, len(plan), 2)), a[None], mat[None], 1.)[0]
        h = heads.duration(h, 1.)
    return float(h), info


def install():
    """Keep upstream stages, including memo reuse, and swap only the F signer."""
    original = heads.Head.buy
    if getattr(original, "_e14_ready", False):
        return
    text = textwrap.dedent(inspect.getsource(original))
    old = "else:(h,_),=p.core.sign(c,plan,o,mu,var,[p.cg.Policy('old',p.PS,.05,1.)])"
    ret = "return p.closed.Purchase(o.t,plan,duration(h,self.scale),choice)"
    if text.count(old) != 1 or text.count(ret) != 1:
        raise RuntimeError("Unexpected heads.Head.buy. Check the run02 code fingerprint.")
    code = text.replace(old, "else:h,geom_info=_e14_issue(self.r,c,plan,o,mu,var,choice)")
    code = code.replace(ret, "self.extra.update(geom_info)\n " + ret)
    scope = dict(vars(heads), _e14_issue=_issue)
    exec(compile(code, "<run02 geometry adapter>", "exec"), scope)
    modified = scope["buy"]

    def dispatch(self, u, o):
        if "geom" not in self.r:
            return original(self, u, o)
        if self.name != "F" or self.arm != "F":
            raise ValueError("geom requires method=F and arm=F")
        return modified(self, u, o)

    dispatch._e14_ready = True
    heads.Head.buy = dispatch


def fit_q():
    """Replay only the historical 1,440 CAL prefixes; never select on TEST.

    Returns {arm: [q_neither, q_E, q_L, q_EL] or None}. A failed F calibration
    blocks the experiment. A nonfinite required order statistic for a variant
    excludes that variant from reselected comparisons, with no pooled fallback.
    """
    import simulation
    import sources
    from revised_heads import features,HERE
    from pathlib import Path
    import json
    audit=[]
    simulation.reset_bank()
    if p.m.CAL != {849: (819970, 819971), 433: (819972, 819973)}:
        raise RuntimeError("Unexpected historical calibration seeds")
    tracks_cls = sources.track("F")
    keys, groups, budgets, scores = [], [], [], []
    for b, seeds in p.m.CAL.items():
        for seed in seeds:
            for panel in ("R16", "M8"):
                # panel.sim only reads archived arrays and ordered CAL CSVs.
                uid, paid, ix, truth, *_ = p.panel.sim(panel, seed, b, True)
                f = p.panel.DIR / f"cal-{panel}-{seed}-{b}.npz"
                with np.load(f, allow_pickle=False) as old:
                    expected = {k: old[k] for k in ("key", "plan", "src", "err", "uid", "time")}
                if len(set(ix)) != len(ix) or len(ix) != len(expected["key"]):
                    raise ValueError(f"Bad frozen CAL indices {f}")
                # Match the signed v6 stage_e1 builder across three frozen archives.
                ref=p.pd.read_csv(p.m.OUT/'cal'/f'{seed}-{panel}-{b}.csv').query("center=='old'")
                pack=HERE/'E1/calibration_v2'/f'{panel}-{seed}-{b}.npz'
                assert hashlib.sha256(pack.read_bytes()).hexdigest()==json.loads(pack.with_suffix('.json').read_bytes())[1]
                with np.load(pack,allow_pickle=False) as arc:
                    for field in ('key','uid','src'):np.testing.assert_array_equal(arc[field],expected[field])
                    x=arc['x']
                np.testing.assert_array_equal(ref.key,expected['key'])
                np.testing.assert_array_equal(ref.uid,expected['uid'])
                np.testing.assert_array_equal(ref.source,expected['src'])
                np.testing.assert_allclose(ref.t,expected['time'],atol=1e-8,rtol=0)
                np.testing.assert_array_equal(ix,np.sort(ix))
                index = {int(i): k for k, i in enumerate(ix)}
                tracks = defaultdict(tracks_cls)
                for j, (user, obs) in enumerate(zip(uid, paid)):
                    tr = tracks[int(user)]
                    mu, var = tr.update_kf(obs.t, obs.position)
                    (plan, _), branch, c = tr.paid(obs, True, False, True)
                    if j not in index:
                        continue
                    k = index[j]
                    key = str(ref.key.iloc[k])
                    live=tr.key.hex()
                    vfeat=features(c,plan,obs,mu,var)
                    np.testing.assert_allclose(vfeat,x[k],atol=1e-9,rtol=1e-9)
                    audit.append([panel,seed,b,k,key,live,float(np.max(np.abs(vfeat-x[k])))])
                    group = int(p.core.group(c))
                    if (key != expected["key"][k] or group != expected["src"][k]
                            or int(user) != expected["uid"][k]
                            or abs(obs.t - expected["time"][k]) > 1e-8):
                        raise RuntimeError(f"Historical CAL join failed {f} at index {k}")
                    np.testing.assert_allclose(plan, expected["plan"][k], atol=1e-8, rtol=0.)
                    m = p.m.m4
                    err = m.direction(truth[k, ::25]) - m.direction(plan)
                    np.testing.assert_allclose(err, expected["err"][k], atol=1e-9, rtol=0.)
                    ss = []
                    for arm in ARMS:
                        a, s = _matrices(c, plan, obs.covariance, mu, var, str(branch), arm)
                        value = m.knot_scores(err[None], np.zeros_like(err)[None],
                                              a[None], s[None]).max()
                        ss.append(value)
                    keys.append(key)
                    groups.append(group)
                    budgets.append(b)
                    scores.append(ss)
    keys, idx = np.unique(np.asarray(keys, dtype="<U64"), return_index=True)
    spec = p.core.config()
    if len(keys) != 1440 or hashlib.sha256(keys.tobytes()).hexdigest() != spec["key_sha"]:
        raise ValueError("CAL prefix digest differs from the frozen KF-PS-Centered digest")
    if np.count_nonzero(np.asarray(budgets)[idx] == 849) != 816:
        raise ValueError("Unexpected calibration budget mix")
    src = np.asarray(groups)[idx]
    np.testing.assert_array_equal(np.bincount(src), [249, 133, 423, 635])
    all_scores = np.asarray(scores)[idx]
    if np.isnan(all_scores).any():
        raise ValueError("NaN in geometric calibration scores")
    out = {}
    for col, arm in enumerate(ARMS):
        values = [float(p.m.finite_rank(np.sort(all_scores[src == g, col]), .05))
                  for g in range(4)]
        if arm == "F":
            np.testing.assert_allclose(values, frozen_q(), atol=1e-6, rtol=1e-5)
            out[arm] = frozen_q()
        elif not np.isfinite(values).all() or min(values) <= 0:
            warnings.warn(f"{arm}: unsupported calibration, {values}; omit recalibrated arm")
            out[arm] = None
        else:
            out[arm] = values
    p.pd.DataFrame(audit,columns=['panel','seed','budget','index','archive_key','live_key','max_feature_error']).to_csv('results/cal_audit.csv',index=False)
    return out
