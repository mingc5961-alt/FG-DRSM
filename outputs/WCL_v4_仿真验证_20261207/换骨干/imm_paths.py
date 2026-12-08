"""Full direct-horizon predictions from the position-only IMM used in v4 Pre-1."""
from pathlib import Path
import sys

import numpy as np
from scipy.special import ndtri, softmax

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent / 'branch'))
import imm_position as pre1

GRID = np.arange(21) * .5


def _posteriors(t, xyz, uid):
    means = np.empty((len(t), 2, 7))
    covariances = np.empty((len(t), 2, 7, 7))
    probabilities = np.empty((len(t), 2))
    for u in np.unique(uid):
        previous = None
        for i in np.flatnonzero(uid == u):
            if previous is None:
                x = np.tile(np.r_[xyz[i], np.zeros(4)], (2, 1))
                p = np.tile(np.diag([1., 1., 1., 100., 100., 100., pre1.TURN_STD**2]), (2, 1, 1))
                p[0, 6, 6] = 1e-12
                w = np.array([.8, .2])
            else:
                dt = t[i] - previous
                if dt <= 0:
                    raise ValueError('Paid times must increase within each aircraft.')
                x, p, w = pre1.predict(x, p, w, dt)
                ll = np.empty(2)
                for j in range(2):
                    innovation = xyz[i] - x[j, :3]
                    s = p[j, :3, :3] + pre1.POSITION_R
                    k = np.linalg.solve(s, p[j, :3, :]).T
                    x[j] += k @ innovation
                    jac = np.eye(7)
                    jac[:, :3] -= k
                    p[j] = jac @ p[j] @ jac.T + k @ pre1.POSITION_R @ k.T
                    ll[j] = -.5 * (np.linalg.slogdet(s)[1] + innovation @ np.linalg.solve(s, innovation))
                w = softmax(np.log(np.maximum(w, 1e-300)) + ll)
            means[i], covariances[i], probabilities[i] = x, p, w
            previous = t[i]
    return means, covariances, probabilities


def _mixture(x, p, w):
    m = np.einsum('ni,nij->nj', w, x)
    d = x - m[:, None]
    v = np.einsum('ni,nijk->njk', w, p + d[..., None] * d[:, :, None])
    return m, (v + v.swapaxes(-1, -2))/2


def _step_xyz(x, p, h, coordinated_turn):
    """Only xyz and its marginal covariance are needed for scoring or memory."""
    n = len(x)
    f = np.broadcast_to(np.eye(7)[:3], (n, 3, 7)).copy()
    f[:, 2, 5] = h
    if coordinated_turn:
        a = h * x[:, 6]
        small = np.abs(a) < 1e-4
        s = np.empty(n)
        c = np.empty(n)
        ds = np.empty(n)
        dc = np.empty(n)
        b = a[small]
        s[small], c[small] = 1-b*b/6+b**4/120, b/2-b**3/24+b**5/720
        ds[small], dc[small] = -b/3+b**3/30, .5-b**2/8+b**4/144
        b = a[~small]
        co, si = np.cos(b), np.sin(b)
        s[~small], c[~small] = si/b, (1-co)/b
        ds[~small], dc[~small] = (b*co-si)/b**2, (b*si-(1-co))/b**2
        f[:, 0, 3], f[:, 0, 4] = h*s, -h*c
        f[:, 1, 3], f[:, 1, 4] = h*c, h*s
        f[:, 0, 6] = h*h * (ds*x[:, 3] - dc*x[:, 4])
        f[:, 1, 6] = h*h * (dc*x[:, 3] + ds*x[:, 4])
    else:
        f[:, 0, 3] = f[:, 1, 4] = h
    xyz = x[:, :3] + np.einsum('nij,nj->ni', f[:, :, 3:6], x[:, 3:6])
    cov = f @ p @ f.transpose(0, 2, 1) + np.eye(3) * pre1.ACCEL_Q * h**3/3
    return xyz, cov


def paths(t, xyz, uid):
    """Return natural posterior paths (N,21,3), covariances (N,21,3,3), and posterior turn probability (N,)."""
    t, xyz, uid = np.asarray(t, float), np.asarray(xyz, float), np.asarray(uid)
    if t.ndim != 1 or uid.shape != t.shape or xyz.shape != (len(t), 3):
        raise ValueError('Expected matching paid time, xyz and aircraft arrays.')
    if not np.isfinite(t).all() or not np.isfinite(xyz).all():
        raise ValueError('Paid times and positions must be finite.')
    x, p, w = _posteriors(t, xyz, uid)
    mean = np.empty((len(t), len(GRID), 3))
    cov = np.empty((len(t), len(GRID), 3, 3))
    mean[:, 0], cov[:, 0] = _mixture(x[:, :, :3], p[:, :, :3, :3], w)
    for k, h in enumerate(GRID[1:], start=1):
        stay = (1 + np.exp(-2 * pre1.MODE_RATE * h)) / 2
        weights = w[:, :, None] * np.array([[stay, 1-stay], [1-stay, stay]])
        prior = weights.sum(axis=1)
        branch_x, branch_p = [], []
        for j in range(2):
            m, v = _mixture(x, p, weights[:, :, j] / prior[:, j, None])
            a, b = _step_xyz(m, v, h, bool(j))
            branch_x.append(a)
            branch_p.append(b)
        mean[:, k], cov[:, k] = _mixture(np.stack(branch_x, axis=1), np.stack(branch_p, axis=1), prior)
    return mean, (cov + cov.swapaxes(-1, -2))/2, w[:, 1].copy()


def angular_widths(mean, cov):
    """Project Gaussian marginal q10/q90 widths via the same |az/el Jacobian| envelope as Chronos."""
    points = np.asarray(mean)
    x, y, z = np.moveaxis(points, -1, 0)
    r2 = np.maximum(x*x + y*y, 1e-12)
    r = np.sqrt(r2)
    d = np.maximum(x*x+y*y+z*z, 1e-12)
    jac = np.stack((np.stack((-y/r2, x/r2, np.zeros_like(x)), -1),
                    np.stack((-x*z/(r*d), -y*z/(r*d), r/d), -1)), axis=-2)
    widths = np.sqrt(np.maximum(cov.diagonal(axis1=-2, axis2=-1), 0.))
    widths[:, 1:] *= ndtri(.9)
    return np.maximum(np.deg2rad(.001), (np.abs(jac) * widths[..., None, :]).sum(axis=-1))
