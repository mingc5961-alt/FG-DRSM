"""Pilot dual-source direction-cosine error tube around the already issued plan.

Every online input below is obtained at or before the current paid fix. Source
world truth is used only to fit a single simultaneous 90% radius for each arm.
No target-domain truth is used in issuing a score. The common operating-point
calibration and frozen test are carried out by the independent deadline runner.
"""
import argparse
import csv
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

for name in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[name]='1'
import numpy as np

WORK = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
PATHS = HERE.parent/'life'/'paths'
OUT = HERE.parent/'life'/'extra_scores'
META = WORK/'local_dec02_e1/features'
sys.path.insert(0,str(WORK/'twinpilot'))
import pilot

AGES = np.arange(21)*.5
ARMS = ('Tube_prior','Tube_ext','Tube_local','Tube_dual')


def directions(path):
    return path[...,1:]/np.maximum(np.linalg.norm(path,axis=-1,keepdims=True),1e-9)


def outer(v):
    return v[..., :,None]*v[..., None,:]


def prior_shape(center,width):
    x,y,z = np.moveaxis(center,-1,0)
    az,el = np.arctan2(y,x),np.arctan2(z,np.hypot(x,y))
    da = np.stack([np.cos(el)*np.cos(az),np.zeros_like(az)],axis=-1)
    de = np.stack([-np.sin(el)*np.sin(az),np.cos(el)],axis=-1)
    return outer(da*width[...,0,None])+outer(de*width[...,1,None])+1e-6*np.eye(2)


def external_shape(center,bank):
    n=len(center)
    moment=np.zeros((n,len(AGES),2,2))
    weight=np.zeros((n,len(AGES)))
    if bank is None:
        return moment,weight
    counts=bank['count']
    paths,costs=bank['paths'],bank['costs']
    steering=directions(center)
    for i in np.flatnonzero(counts):
        k=int(counts[i])
        np.testing.assert_allclose(paths[i,:k,0],np.broadcast_to(center[i,0],(k,3)),atol=1e-7)
        raw=np.exp(costs[i,:k].min()-costs[i,:k])
        w=raw/raw.sum()
        moment[i]=np.einsum('k,khij->hij',w,outer(directions(paths[i,:k])-steering[i]))
        weight[i,1:]=1/(w@w)/8
    return moment,weight


def local_shape(t,points,uid,center):
    """Use genuinely revisited, fully matured origins and disjoint paid endpoints."""
    n=len(t)
    moment=np.zeros((n,len(AGES),2,2))
    weight=np.zeros((n,len(AGES)))
    for u in np.unique(uid):
        idx=np.flatnonzero(uid==u)
        hist,lap=[],pilot.Lap()
        for g in idx:
            pilot.append_fix(hist,lap,SimpleNamespace(t=t[g],position=points[g]),center[g])
        tim=t[idx]
        for q in range(4,len(idx)):
            f=hist[q]
            if f.motion is None: continue
            eligible={}
            ends={}
            cutoff=tim[q-3]
            for j in np.flatnonzero(tim+10<cutoff):
                old=hist[j]
                if old.motion is None: continue
                dist=np.linalg.norm(old.pos-f.pos)
                cos=np.clip(old.heading@f.heading,-1.,1.)
                if dist>20 or cos<np.cos(np.pi/6): continue
                if old.lap==f.lap and not np.any(np.linalg.norm(points[idx[j+1:q]]-old.pos,axis=1)>30): continue
                end=np.flatnonzero((tim>tim[j])&(tim<=tim[j]+10))
                if not end.size: continue
                assert tim[end[-1]]<cutoff<=tim[q]
                ends[j]=set(map(int,end))
                eligible[j]=np.exp(-.5*((dist/12)**2+(np.arccos(cos)/np.deg2rad(20))**2))
            chosen=pilot.select(eligible,ends)
            if not chosen: continue
            g=idx[q]
            mass=np.zeros(len(AGES))
            for j,vote in chosen.items():
                old=hist[j]
                for e in sorted(ends[j]):
                    h=tim[e]-tim[j]
                    predicted=pilot.interp3([h],AGES,old.center)[0]
                    residual=((points[idx[e]]-predicted)@old.axes.T)@f.axes
                    angular=directions(center[g]+residual)-directions(center[g])
                    w=vote*np.exp(-np.abs(AGES-h)/1.25)
                    moment[g]+=w[:,None,None]*outer(angular)
                    mass+=w
            moment[g]/=np.maximum(mass[:,None,None],1e-12)
            weight[g]=mass/(1+mass)
            weight[g,0]=0.
    return moment,weight


def inputs(path):
    stem=path.name.removesuffix('-raw.npz')
    with np.load(path) as src:
        center,width,t,uid,xyz,prefix=[src[k] for k in ('center','width','t','uid','xyz','prefix')]
    with np.load(META/path.name) as meta:
        np.testing.assert_array_equal(prefix,meta['prefix'])
        np.testing.assert_array_equal(uid,meta['uid'])
        np.testing.assert_allclose(t,meta['t'],rtol=0,atol=1e-8)
    np.testing.assert_allclose(center[:,0],xyz,rtol=0,atol=1e-7)
    if stem.startswith('field-'):
        if stem.endswith('3.5s'):
            bankpath=WORK/'three_role_history/candidates/w40'/(stem[6:-5]+'.npz')
        else:
            assert stem.endswith('-7s')
            bankpath=None
    else:
        bankpath=PATHS/(stem+'-bank.npz')
    if bankpath:
        with np.load(bankpath) as bank:
            np.testing.assert_array_equal(prefix,bank['prefix'])
            ext,we=external_shape(center,bank)
    else:
        ext,we=external_shape(center,None)
    loc,wl=local_shape(t,xyz,uid,center)
    prior=prior_shape(center,width)
    # All candidate paths share the measured anchor; keep its localization error.
    ext+=prior[:,:1]
    shapes={}
    for arm in ARMS:
        e=we if arm in ('Tube_dual','Tube_ext') else np.zeros_like(we)
        l=wl if arm in ('Tube_dual','Tube_local') else np.zeros_like(wl)
        shapes[arm]=(prior+e[...,None,None]*ext+l[...,None,None]*loc)/(1+e+l)[...,None,None]
    no=(we==0)&(wl==0)
    np.testing.assert_array_equal(shapes['Tube_dual'][no],prior[no])
    return prefix,center,shapes


def train_scale():
    data={key:[] for key in ARMS}
    seen=set()
    audit=[]
    for scene in ('R16','M8'):
        tag=f'dev-00-{scene}'
        name=tag+'-raw.npz'
        prefix,center,shapes=inputs(PATHS/name)
        with np.load(META/name) as meta:
            ids=meta['registered']
            ids=ids[meta['complete'][ids]]
            ext=meta['e'][:,0]>0
            local=meta['l'][:,0]>0
        unique=[]
        for i in ids:
            p=str(prefix[i])
            if p not in seen:
                unique.append(i)
                seen.add(p)
        ids=np.array(unique,dtype=int)
        truthfile,=list((WORK/'twinpilot_geo/cache').glob(tag+'-*.npy'))
        truth=np.load(truthfile,mmap_mode='r')[ids,::25]
        delta=directions(truth)-directions(center[ids])
        for key in ARMS:
            eig,axes=np.linalg.eigh(shapes[key][ids])
            rel=np.einsum('...a,...ai->...i',delta,axes)
            errors=np.sqrt((rel**2/np.maximum(eig,1e-14)).sum(axis=-1))
            maxnorm=errors.max(axis=-1)
            data[key].extend(maxnorm.tolist())
            audit.extend(zip(prefix[ids],[key]*len(ids),AGES[errors.argmax(axis=-1)],maxnorm,ext[ids],local[ids]))
    scales={k:float(np.quantile(v,.9,method='higher')) for k,v in data.items()}
    (HERE/'source_fit.json').write_text(json.dumps({'unique_source_prefixes':len(seen),'simultaneous_knot_coverage':.90,'scales':scales},indent=2))
    folder=WORK.parent/'outputs/WCL基线初验_20261205/life'
    folder.mkdir(parents=True,exist_ok=True)
    with (folder/'tube_development_scale_audit.csv').open('w',encoding='utf-8',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(('prefix','model','worst_age_s','max_standardized_error','has_external','has_local'))
        writer.writerows(audit)
    return scales


def power_radius(theta):
    """First exact 3 dB array crossing along each ray in direction-cosine space."""
    hi=np.full_like(theta,.055)
    lo=np.zeros_like(theta)
    for _ in range(24):
        mid=(lo+hi)/2
        u,v=mid*np.cos(theta),mid*np.sin(theta)
        gain=(np.sinc(16*u)*np.sinc(16*v)/(np.sinc(u/2)*np.sinc(v/2)))**2
        inside=gain>=10**(-.3)
        lo,hi=np.where(inside,mid,lo),np.where(inside,hi,mid)
    return (lo+hi)/2


def boundary_ratio(shape,scale):
    # Sample 32 boundary directions, including both principal axes; the 32x32
    # array is nearly circular at half power but evaluates the actual UPA contour.
    eig,axes=np.linalg.eigh(shape)
    angles=np.arange(32)*2*np.pi/32
    ray=np.stack([np.cos(angles),np.sin(angles)],axis=-1)
    dims=scale*np.sqrt(np.maximum(eig,0))
    border=np.einsum('...ai,...i,ki->...ka',axes,dims,ray)
    theta=np.mod(np.arctan2(border[...,1],border[...,0]),np.pi/2)
    lut=np.linspace(0,np.pi/2,513)
    return (np.linalg.norm(border,axis=-1)/np.interp(theta,lut,power_radius(lut))).max(axis=-1)


def deadline(ratio):
    # Piecewise-linear interpolation of the boundary-to-half-power ratio.
    unsafe=ratio>1
    first=unsafe.argmax(axis=1)
    row=np.arange(len(first))
    hold=np.full(len(first),10.)
    hold[unsafe[:,0]]=0.
    crosses=unsafe.any(axis=1)&(first>0)
    ix=row[crosses]; k=first[ix]
    a,b=ratio[ix,k-1],ratio[ix,k]
    cross_time=(k-1+(1-a)/(b-a))*.5
    hold[ix]=np.floor(50*cross_time+1e-10)/50.
    return hold


def issue(path,scales):
    prefix,center,shapes=inputs(path)
    ratios={k:boundary_ratio(shapes[k],scales[k]) for k in ARMS}
    cols={k:deadline(ratios[k]) for k in ARMS}
    for x in cols.values():
        assert np.isfinite(x).all() and (x>=0).all() and (x<=10).all()
    temporary=(OUT/path.name).with_suffix('.partial.npz')
    np.savez_compressed(temporary,prefix=prefix,**cols)
    temporary.replace(OUT/path.name)
    folder=PATHS.parent/'tube_natural_grid'
    folder.mkdir(exist_ok=True)
    levels=np.r_[0.,np.geomspace(.0625,16.,99),np.inf]
    grid={}
    for k in ARMS:
        holds=[deadline(ratios[k]*level) for level in levels[:-1]]
        holds.append(np.zeros(len(prefix)))
        grid[k+'_natural_grid']=np.stack(holds)
        assert np.all(np.diff(grid[k+'_natural_grid'],axis=0)<=1e-8)
    temp=(folder/path.name).with_suffix('.partial.npz')
    np.savez_compressed(temp,prefix=prefix,**grid)
    temp.replace(folder/path.name)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--pattern',default='*-raw.npz')
    parser.add_argument('--fit',action='store_true')
    args=parser.parse_args()
    OUT.mkdir(parents=True,exist_ok=True)
    scales=train_scale() if args.fit else json.loads((HERE/'source_fit.json').read_text())['scales']
    paths=sorted(PATHS.glob(args.pattern))
    for i,path in enumerate(paths):
        issue(path,scales)
        if i%20==0 or i==len(paths)-1: print(i+1,len(paths),path.name,flush=True)
