"""CPU replay of both frozen 180-s center pipelines on causal real-flight fixes."""
import json
import os
import sys
import tempfile
from functools import lru_cache
from pathlib import Path

for variable in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[variable] = '1'
os.environ['HF_HUB_OFFLINE'] = '1'
import numpy as np

HERE = Path(__file__).resolve().parent
RAW = HERE.parent / 'raw180'
sys.path.insert(0, str(RAW))
import raw_native as native
import external
import memory_model
from routeclock.world import Observation


def _checkpoints():
    platform = Path('D:/低空论文/routeclock_platform_20261113')
    base = platform / '.cache/huggingface/hub/models--amazon--chronos-2/snapshots'
    snapshot = base / '29ec3766d36d6f73f0696f85560a422f50e8498c'
    base = Path(os.environ.get('ROUTE_TRANSFER_BASE', snapshot))
    if 'ROUTE_TRANSFER_TUNED' in os.environ:
        tuned = Path(os.environ['ROUTE_TRANSFER_TUNED'])
    else:
        pattern = 'rc4505_*/gru4505/confirm_0db/training/Chronos-2/7/best.pt'
        roots = [Path(tempfile.gettempdir()),Path.home()/'AppData/Local/Temp']
        paths = sorted({p for directory in roots for p in directory.glob(pattern)})
        if not paths:
            raise FileNotFoundError('Set ROUTE_TRANSFER_TUNED to the original Chronos-2 seed 7 checkpoint.')
        tuned = paths[0]
    if native.sha_file(base / 'model.safetensors') != native.BASE_SHA or native.sha_file(tuned) != native.TUNED_SHA:
        raise ValueError('Backbone weights differ from the paired 180 s experiment.')
    return base, tuned


@lru_cache(maxsize=1)
def models(threads):
    base, tuned = _checkpoints()
    raw_model = native.BaseModel(base, threads)
    tuned_model = native.BaseModel(base, threads)
    state = tuned_model.torch.load(str(tuned), map_location='cpu', weights_only=True, mmap=True)
    tuned_model.model.load_state_dict(state, strict=True)
    return {'raw': raw_model, 'tuned': tuned_model}


def evidence(paid):
    """Build shared Chronos contexts and independent-bank neighbors from paid prefixes."""
    if not paid:
        raise ValueError('Empty paid series')
    n = len(paid)
    counts = np.zeros(n, dtype=int)
    k = external.K
    lib = dict(paths=np.full((n,k,21,3),np.nan), costs=np.full((n,k),np.nan),
               flight_ids=np.full((n,k),-1,dtype=int), anchors=np.full((n,k),np.nan),
               stretches=np.full((n,k),np.nan), count=np.zeros(n,dtype=int))
    fields = ('paths','costs','flight_ids','anchors','stretches')
    bank, tree = external.bank()
    histories = [[] for _ in range(16)]
    contexts = []
    for i, (uid, obs, *_) in enumerate(paid):
        if uid not in range(16) or not np.isfinite(obs.t) or np.shape(obs.position)!=(3,):
            raise ValueError('Expected a valid aircraft and a finite metric xyz fix.')
        h = histories[uid]
        if h and obs.t <= h[-1].t:
            raise ValueError('Fix times must increase per aircraft.')
        h.append(obs)
        counts[i] = len(h)
        times = np.array([o.t for o in h])
        points = np.stack([o.position for o in h])
        contexts.append(native.context(times,points,obs.t))
        candidate = external.query(h,bank,tree)
        if candidate is not None:
            size = len(candidate[1])
            lib['count'][i] = size
            for name, value in zip(fields,candidate,strict=True):
                lib[name][i,:size] = value
    return contexts, lib, counts


@lru_cache(maxsize=2)
def _weights(b):
    fit = RAW/'fits'
    choices = json.loads((fit/f'{b}_choice.json').read_bytes())
    return (np.load(fit/f'{b}_external.npy'),np.load(fit/f'{b}_FULL.npy'),
            np.load(fit/f'{b}_L.npy'),choices)


def predict(paid, threads=4, batch=16):
    """Return native/full 21×3 forecast paths, original 21×2 tubes, and shared library.

    Pass a chronological series of (uid, obs, ...) containing only paid fixes. Reset the
    series at independent flight/window boundaries. obs.position is relative to the
    assumed base station in local metric coordinates; obs.covariance is in m².
    """
    if batch<1 or threads<1:
        raise ValueError('Batch size and threads must be positive.')
    contexts, lib, counts = evidence(paid)
    result = {'library':lib, 'counts':counts}
    mask = np.ones(len(paid),bool)
    for b, model in models(threads).items():
        c, tube = [], []
        for start in range(0,len(paid),batch):
            qs = model.batch(contexts[start:start+batch])
            for i, q in enumerate(qs,start):
                center, widths = native.forecast(q,paid[i][1])
                c.append(center)
                tube.append(widths)
        c, tube = np.stack(c),np.stack(tube)
        theta_e, theta_full, theta_l, choices = _weights(b)
        inputs = memory_model.external_inputs(c,tube,lib,mask)
        delta, _, weight, _ = memory_model.combine(theta_e, inputs)
        e = c + delta
        prop = memory_model.local_inputs(paid,e,mask)
        full = memory_model.local_predict(e,prop,theta_full,choices['FULL'])
        native_local = memory_model.local_inputs(paid,c,mask)
        local = memory_model.local_predict(c,native_local,theta_l,choices['L'])
        np.testing.assert_array_equal(full[:,0],np.stack([row[1].position for row in paid]))
        if not np.isfinite(full).all() or np.any(tube<=0):
            raise ValueError('Nonfinite center or invalid angular widths')
        result.update({b+'0':c, b+'_FULL':full, b+'_L':local, b+'_tube':tube,
                       b+'_E':e, b+'_external_weight':weight,
                       b+'_local_support':prop[1][:,choices['FULL'][0],0]>0})
    return result


if __name__=='__main__':
    # Regression against the previous, archived 180 s pipelines on one multi-fix track.
    import run180
    paid, n, library = run180.world('confirm',24,'R16')
    uid = paid[0][0]
    idx = np.flatnonzero(n['uid']==uid)[:16]
    out = predict([paid[i] for i in idx])
    for key in ('flight_ids','count','paths','costs'):
        np.testing.assert_allclose(out['library'][key],library[key][idx],equal_nan=True,atol=1.e-10)
    for b in ('raw','tuned'):
        np.testing.assert_allclose(out[b+'0'],n[b+'_center'][idx],rtol=0,atol=.003)
        np.testing.assert_allclose(out[b+'_tube'],n[b+'_tube'][idx],rtol=0,atol=.00002)
        with np.load(RAW/'fits/issued'/f'{b}-24-R16.npz') as prev:
            _,current,archived=np.intersect1d(idx,prev['event'],return_indices=True)
            assert len(current)>=6
            for arm in ('_L','_E'):
                np.testing.assert_allclose(out[b+arm][current],prev[b+arm][archived],rtol=0,atol=.003)
        with np.load(HERE.parent/'life_factorial/prepared'/f'{b}-confirm-24-R16.npz') as data:
            ref = data['c'][idx]
            np.testing.assert_allclose(out[b+'_FULL'],ref,rtol=0,atol=.003)
            print(b,'max_abs_native_full_m',np.max(np.abs(out[b+'0']-n[b+'_center'][idx])),
                  np.max(np.abs(out[b+'_FULL']-ref)),flush=True)
