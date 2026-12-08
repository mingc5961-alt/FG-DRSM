"""Derive route progress and time to the next corner using only prior paid positions."""
from dataclasses import dataclass
import numpy as np

GRID = np.arange(21) * 0.5
MIN_SEGMENTS = 7
CLOSE_HEADING = np.cos(np.deg2rad(35))
TURN_THRESHOLD = np.deg2rad(40)


def cross2(a, b):
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


@dataclass
class Loop:
    start: int
    end: int
    p: np.ndarray
    arc: np.ndarray
    clock: np.ndarray
    corners: np.ndarray
    turns: np.ndarray
    obs_index: np.ndarray


def find_corners(points, length):
    # Collapse adjacent same-sign changes into one polygon corner if sparse
    # sampling has split a physical turn across two or more displacements.
    shape = points[:-1, :2]
    count = len(shape)
    edge = np.roll(shape, -1, axis=0) - shape
    prev = np.roll(edge, 1, axis=0)
    angle = np.arctan2(cross2(prev, edge), (prev*edge).sum(1))
    sign = np.where(np.abs(angle) >= np.deg2rad(15), np.sign(angle), 0)
    starts = np.flatnonzero((sign != 0) & (sign != np.roll(sign, 1)))
    corners, amounts = [], []
    for start in starts:
        ids = [start]
        while len(ids) < count and sign[(ids[-1]+1) % count] == sign[start]:
            ids.append((ids[-1]+1) % count)
        total = angle[ids].sum()
        if abs(total) < TURN_THRESHOLD or abs(total) > np.deg2rad(175):
            continue
        s = (length[ids] - length[start]) % length[-1]
        # Arc location of observed direction change, not a commanded waypoint.
        corners.append((length[start] + np.average(s, weights=np.abs(angle[ids]))) % length[-1])
        amounts.append(total)
    if len(corners) < 3:
        return None
    order = np.argsort(corners)
    return np.array(corners)[order], np.array(amounts)[order]


def closes(p, t, k, j):
    # Require a same-direction crossing of the line perpendicular to the old
    # flight direction. Interpolating the crossing avoids a sample-grid lock.
    incoming = p[k,:2] - p[k-1,:2]
    last = p[j,:2] - p[j-1,:2]
    ni, nl = np.linalg.norm(incoming), np.linalg.norm(last)
    if ni < .5*(t[k]-t[k-1]) or nl < .5*(t[j]-t[j-1]):
        return None
    axis = incoming / ni
    if last @ axis < CLOSE_HEADING*nl:
        return None
    a = (p[j-1,:2]-p[k,:2]) @ axis
    b = (p[j,:2]-p[k,:2]) @ axis
    if not (a < 0 <= b):
        return None
    frac = -a/(b-a)
    edge = p[j-1] + frac*(p[j]-p[j-1])
    if abs(edge[2]-p[k,2]) > 6.:
        return None
    original = np.vstack((p[k:j],edge))
    perim = np.linalg.norm(np.diff(original[:,:2],axis=0),axis=1).sum()
    if perim < 32 or np.linalg.norm((edge-p[k])[:2]) > min(8.,.075*perim):
        return None
    radial = original[:,:2] - np.mean(original[:-1,:2],axis=0)
    wind = np.arctan2(cross2(radial[:-1],radial[1:]),(radial[:-1]*radial[1:]).sum(1)).sum()
    area = abs(cross2(radial[:-1],radial[1:]).sum())/2
    if not (.85 <= abs(wind)/(2*np.pi) <= 1.15) or area/perim**2 < .018:
        return None
    # The physical path is closed within the tolerance above. Reconcile the seam
    # so cyclic interpolation is continuous without extrapolating any telemetry.
    points = original.copy()
    points[-1] = points[0]
    clock = np.r_[t[k:j]-t[k], t[j-1]+frac*(t[j]-t[j-1])-t[k]]
    obs = np.r_[np.arange(k,j,dtype=float), j-1+frac]
    # Remove a tiny final sampling stub at a crossing; it provides no heading.
    if np.linalg.norm(original[-1,:2]-original[-2,:2]) < 1.0:
        points = np.delete(points, -2, axis=0)
        clock = np.delete(clock,-2)
        obs = np.delete(obs,-2)
    length = np.r_[0.,np.cumsum(np.linalg.norm(np.diff(points[:,:2],axis=0),axis=1))]
    if len(points)-1 < MIN_SEGMENTS or np.min(np.diff(length)) < .35:
        return None
    corners = find_corners(points, length)
    if corners is None:
        return None
    return Loop(k, j, points, length, clock, *corners, obs)


def at_arc(loop, s):
    meters = np.asarray(s) % loop.arc[-1]
    return np.stack([np.interp(meters,loop.arc,v) for v in loop.p.T],axis=-1)


def locate(loop, recent, times):
    p, arc = loop.p, loop.arc
    edge = np.diff(p[:,:2],axis=0)
    edge_len = np.diff(arc)
    unit = edge/edge_len[:,None]
    signed = ((recent[-1,:2] - p[:-1,:2])*unit).sum(1)
    s = arc[:-1]+np.clip(signed,0,edge_len)
    steps = np.diff(recent[:,:2],axis=0)
    travel = np.linalg.norm(steps,axis=1)
    if travel[-1] < .5*(times[-1]-times[-2]):
        return None
    hd = steps[-1]/travel[-1]
    dist = np.linalg.norm(at_arc(loop,s)[:,:2]-recent[-1,:2],axis=1)
    # Heading and two past positions guard against localizing on the wrong side
    # of a crossing or on the opposite leg merely because its position is close.
    prior1 = at_arc(loop,s-travel[-1])[:,:2]
    prior2 = at_arc(loop,s-travel.sum())[:,:2]
    trailing = (np.linalg.norm(prior1-recent[-2,:2],axis=1)+
                np.linalg.norm(prior2-recent[-3,:2],axis=1))/2
    agreement = unit @ hd
    threshold = min(12.,max(5.,.06*arc[-1]))
    ok = (dist<=threshold) & (trailing<=1.6*threshold) & (agreement>=.5)
    if not ok.any():
        return None
    cost = dist + .5*trailing + 4*(1-agreement)
    ix = np.argmin(np.where(ok,cost,np.inf))
    here = s[ix] % arc[-1]
    forward = (loop.corners-here) % arc[-1]
    next_i = int(np.argmin(forward))
    distance = forward[next_i]
    prior_distance = (here-loop.corners[(next_i-1)%len(loop.corners)]) % arc[-1]
    now = np.interp(here,arc,loop.clock)
    next_time = np.interp(loop.corners[next_i],arc,loop.clock)
    last_time = np.interp(loop.corners[(next_i-1)%len(loop.corners)],arc,loop.clock)
    # Scale time with current paid speed, bounded as for the external query.
    lookback = max(1.,travel.sum())
    before = np.interp((here-lookback)%arc[-1],arc,loop.clock)
    duration = (now-before)%loop.clock[-1]
    if duration < .05 or lookback >= arc[-1]:
        return None
    stretch = np.clip((travel.sum()/(times[-1]-times[0]))/(lookback/duration),.7,1.3)
    future_t = (now+GRID*stretch)%loop.clock[-1]
    ahead = at_arc(loop,np.interp(future_t,loop.clock,arc)) - at_arc(loop,here)
    # Compare the old path in its own incoming heading frame to donor shapes
    # which are also expressed in their incoming heading frame.
    heading_pair = at_arc(loop,here)[:2] - at_arc(loop,here-max(travel[-1],1.))[:2]
    norm = np.linalg.norm(heading_pair)
    if norm < 1.e-8:
        return None
    u = heading_pair/norm
    axes = np.array([[u[0],u[1],0.],[-u[1],u[0],0.],[0.,0.,1.]])
    return dict(progress=float(here/arc[-1]),leg_progress=float(prior_distance/(prior_distance+distance)),
                tturn=float(((next_time-now)%loop.clock[-1])/stretch),
                since_turn=float(((now-last_time)%loop.clock[-1])/stretch),turn=float(loop.turns[next_i]),
                period=float(loop.clock[-1]),lap_start=loop.start,lap_end=loop.end,
                max_source_index=loop.end,mapped_index=float(np.interp(here,arc,loop.obs_index)),
                match_distance_m=float(dist[ix]),path_local=ahead@axes.T)


def phase_features(xyz, t):
    """Map a paid prefix to an earlier closed loop; unavailable estimates are None.

    tturn and since_turn are seconds, turn is radians (left positive), progress
    and leg_progress are normalized arclengths in the closed loop and current
    leg. path_local is the old-loop displacement continuation on 0:.5:10s in
    local forward/left/up coordinates aligned by the old incoming chord.
    """
    xyz, t = np.asarray(xyz,dtype=float), np.asarray(t,dtype=float)
    if xyz.shape!=(len(t),3) or not np.isfinite(xyz).all() or not np.isfinite(t).all() or (np.diff(t)<=0).any():
        raise ValueError('Expected finite chronological paid positions and times')
    out = [None]*len(t)
    loop = None
    old_anchor = None
    for i in range(3,len(t)):
        # Leave the entire latest three-point matching prefix separate from the
        # closed exemplar. No raw data after i or within its prediction window enter.
        j = i-3
        if old_anchor is None:
            candidates = range(1,j-MIN_SEGMENTS+1)
        else:
            candidates = ()
        for k in candidates:
            accepted = closes(xyz,t,k,j)
            if accepted is not None:
                loop,old_anchor = accepted,k
                break
        if loop is not None:
            out[i] = locate(loop,xyz[i-2:i+1],t[i-2:i+1])
    return out
