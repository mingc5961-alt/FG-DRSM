"""Shared, nested simulated donor windows for GRU and Chronos-2 LoRA.
This module never imports a model or accesses TEST. D1-archive uses the original dt.simulation_samples().
"""
from pathlib import Path
import numpy as np
import hashlib, json

VERSION='run03-grid-v1'
DATA_SEED=12072026
SHAPES={'seq':(16,7),'reg':(32,5),'y':(20,3)}
BANK_SHA='36998ba652a1a5eb38dd9d8ee68b6bf2b3a77001449c61004485f38d33ae4eba'

def sha(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def order(flight):
    # Row j is the jth anchor in a donor-specific permutation, not a chronological sort.
    return np.random.default_rng([DATA_SEED,0,int(flight)]).permutation(81)

def sample(track,flight,anchor_id,encode):
    j=int(anchor_id)
    if not 0<=j<81 or track.shape!=(9001,3):raise ValueError('Track or anchor out of range')
    end=500+100*j
    rng=np.random.default_rng([DATA_SEED,1,int(flight),j])
    gaps=rng.integers(50,351,size=int(rng.integers(0,16)))
    ids=np.r_[end-np.cumsum(gaps)[::-1],end]
    ids=ids[ids>=0]
    measured=track[ids].astype(float)+rng.normal(0,.7,size=(len(ids),3))
    seq,reg,origin=encode(ids*.02,measured)
    y=(track[end+25*np.arange(1,21)]-origin).astype('f4')
    return (seq,reg,y),ids

def build(bank_file,dest,encode):
    # One common D81 cache. Write manifest LAST. Never reuse an incomplete directory.
    if sha(bank_file)!=BANK_SHA:raise ValueError('Bank checksum')
    data=np.load(bank_file,mmap_mode='r',allow_pickle=False)
    if data.shape!=(16384,9001,3):raise ValueError('Unexpected external bank')
    N=len(data);dest=Path(dest);dest.mkdir(parents=True,exist_ok=False)
    mem=np.lib.format.open_memmap
    arrays={name:mem(dest/(name+'.npy'),mode='w+',dtype='<f4',shape=(N,81,*shape)) for name,shape in SHAPES.items()}
    slots=mem(dest/'anchor.npy',mode='w+',dtype='u1',shape=(N,81))
    pos=mem(dest/'observed_ticks.npy',mode='w+',dtype='<i2',shape=(N,81,16))
    for flight,t in enumerate(data):
        ids=order(flight)
        slots[flight]=ids
        for k,j in enumerate(ids):
            triple,ix=sample(t,flight,j,encode)
            for destarray,v in zip(arrays.values(),triple,strict=True):
                if not np.isfinite(v).all():raise ValueError((flight,k,'nonfinite sample'))
                destarray[flight,k]=v
            pos[flight,k]=-1
            pos[flight,k,-len(ix):]=ix
    for a in [*arrays.values(),slots,pos]:a.flush()
    rec=dict(version=VERSION,data_seed=DATA_SEED,bank=BANK_SHA,flights=N,per_flight=81,
             source=sha(__file__),files={p.name:sha(p) for p in sorted(dest.glob('*.npy'))})
    (dest/'manifest.json').write_text(json.dumps(rec,indent=2)+'\n',encoding='utf8')

def take(array,d,flat_indices):
    if d not in (1,8,32,81):raise ValueError(d)
    ix=np.asarray(flat_indices,dtype=np.int64)
    if np.any(ix<0) or np.any(ix>=len(array)*d):raise IndexError('bad simulated row id')
    return array[ix//d,ix%d]

def selftest():
    # Synthetic test, NOT experimental evidence. The real build must call gpu_models.encode.
    def enc(t,x):
        return (t.copy(),x.copy(),x[-1].copy())
    test=np.arange(27003,dtype='f4').reshape(9001,3)
    for i in (0,1,16383):
        assert sorted(order(i))==list(range(81))
        for j in order(i):
            a,ix=sample(test,i,j,enc)
            end=500+100*int(j)
            assert ix[-1]==end and ix[0]>=0 and 1<=len(ix)<=16
            assert np.all((np.diff(ix)>=50)&(np.diff(ix)<=350))
            assert a[2].shape==(20,3) and end+500<=9000
            tmp=test.copy();tmp[end+1:]+=500
            b,_=sample(tmp,i,j,enc)
            assert np.array_equal(a[0],b[0]) and np.array_equal(a[1],b[1]) and not np.array_equal(a[2],b[2])
    ar=np.array([order(i) for i in range(5)])
    for d in (1,8,32,81):
        assert np.array_equal(take(ar,d,np.arange(5*d)),ar[:,:d].reshape(-1))
    print('PASS: deterministic anchor grid, nested indexing, legal histories and future-only labels (synthetic)')

if __name__=='__main__':selftest()
