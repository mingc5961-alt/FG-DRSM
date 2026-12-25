"""Freeze all arms and splits before historical mechanism and any selected comparison."""
from evaluate import *
import re, subprocess
def fp(x):return hashlib.sha256(np.ascontiguousarray(x[:9001],dtype='<f4').tobytes()).hexdigest()
def inventory(f):
    f=Path(f);s,g=re.fullmatch(r'physical-v1-(\d+)-(M8|R16).npz',f.name).groups()
    with np.load(f,allow_pickle=False) as z:
        positions=z['positions']
        assert positions.shape[0]==16 and positions.shape[1]>=9001
        w=types.SimpleNamespace(positions=positions,**{k:z[k] for k in ('times','noise','shadows','velocities')})
        worldid=v.stress.physical_hash(w)
        ids=' '.join(fp(u) for u in positions)
    return dict(path=str(f),seed=int(s),panel=g,physical=worldid,tracks=ids)
def streams(s):
    e=v.engine;root=e.config()['seeds']['data_root'];ns='vtc_dec02_paired_v1'
    z=[]
    for k,it in [('',list(range(1,17))+[999]),('/noise',range(16)),('/shadow',range(16))]:
        for j in it:z.append(digest(e.rng_for(ns+k,s,j,root).bit_generator.state))
    return z
def mapping(s):
    e=v.engine
    gr=[[r['motion_type'] for r in e.assign(s,e.block_index(s),sc)] for sc in ['all_regular','mixed_balanced']]
    assert gr[0].count(5)==0 and gr[1].count(5)==8
    return dict(seed=s,block=e.block_index(s),R16=gr[0],M8=gr[1],streams=digest(streams(s)))
def main():
    assert read(cfg/'dev.lock.json')['methods']==sig()
    lock=base/'design.lock.json'
    if lock.exists():
        design=read(lock)
        assert sha(lock)==(base/'design.lock.sha256').read_text().split()[0] and design['methods_sha']==sig()
        for f,h in design['files'].items():assert sha(base/f)==h,f
        log('design reverified');return
    pths=sorted(q for q in subprocess.check_output(['find','/data','-name','physical-v1-*.npz'],text=True).splitlines() if not q.startswith(str(base)+'/') and re.fullmatch('physical-v1-[0-9]+-(R16|M8).npz',Path(q).name))
    idx=cfg/'historical_worlds.csv'
    if not idx.exists() or sorted(r['path'] for r in v.rows(idx))!=pths:
        hist=batch('world_index',inventory,pths,8)
        assert len(hist)==len(pths)>=1754
        table(idx,hist)
    hist=v.rows(idx)
    old={int(r['seed']) for r in hist}|{819970,819971,819972,819973}
    for a in v.DESIGN['seeds'].values():old.update(x for x in a if type(x)==int)
    assert not old.intersection(DATA['TEST'])
    assert all(set(DATA[phase])<=old for phase in ('TUNE','CHECK','dev','pool','fixed'))
    oldkeys={h for s in old for h in streams(s)}
    new=set()
    for s in DATA['TEST']:
        cur=streams(s)
        assert len(set(cur))==49 and not set(cur)&(oldkeys|new)
        new.update(cur)
    mappings=[mapping(s) for s in DATA['TEST']]
    seal(cfg/'seeds.json',dict(splits={k:list(vv) for k,vv in DATA.items()},CAL={'849':[819970,819971],'433':[819972,819973]},excluded=sorted(old),mappings=mappings,
        movement_namespace='vtc_dec02_paired_v1',root=v.engine.config()['seeds']['data_root'],motion_wind_noise_shadow_streams=len(new)))
    bank=Path(os.environ['FG_ROOT'])/'work/raw180/public_bank'
    train=O.parents[2]/'new/study/cache/D81/manifest.json'
    ar=np.load(bank/'coordinates.npy',mmap_mode='r')
    train_info=read(train)
    assert train_info['flights']==len(ar)==read(bank/'verified.json')['per_sortie_hashes_verified']==16384
    coords=sha(bank/'coordinates.npy')
    assert train_info['bank']==coords
    seal(cfg/'bank.json',dict(training=str(train),training_sha=sha(train),bank=str(bank),coordinates_sha=coords,verified=read(bank/'verified.json'),tracks=[fp(x) for x in ar]))
    signed=[here/'inputs.csv',here/'matrix.csv',here/'validation_tasks.csv',base/'E6_VALIDATION_PLAN_CN.md',cfg/'dev.lock.json',cfg/'seeds.json',cfg/'bank.json',idx,cfg/'strata.json',cfg/'pool.csv']
    signed += [base/'code'/x for x in ['base.py','pool.py','methods.py','evaluate.py','validate.py','register.py','cal.py','fixed.py','flight_e6.py','stats.py','policy.py','worlds.py']]
    protocol=dict(methods_sha=sig(),files={str(f.relative_to(base)):sha(f) for f in signed},source_sha=sha(Path('/data/coding/E6_CPU_CODEX.md')),
      protocol='E6 849 NATIVE 180s 16 users 32x32 prefix-only. All details in signed Chinese plan. No throughput selection.',
      arms=ARMS,fixed=FIX,fixed_q=frozen,fixed_alpha=.80,grid=GRID,caps_pct=CAPS,primary=1.5,panels=P,delay_ms=C['F.32x32']*1000,
      sampling='re-sum per mother and per flight date paired; 10000 basic two-sided 95 CI and one-sided upper; zero/degenerate risk uncertain',
      bootstrap={'CHECK':20261213,'other':20261220},holm='6 centered two-sided tests F minus SEL, SHUF, WQ by panel. ineligible p=1. alpha .05. positive direction',
      shuffle='Whole group of positive paths by descending weight, native-frame residuals, no donor overlaps, same availability, slots, speed tertiles, gap median rounded 7dp. unique SHA256 stream v1 by replicate/panel/mother/UID/time/source/slots. Unmatched retains F.',
      streams=[0,1,2,3,4],source='old CAL only; pool isolated FIT 24 pairs; exact stream & float32 180 s track dedup; diagnostics and flight exploratory',
      no_source='physical',WQ=.05,disp_halfwidth=WIDTH,exceedance='d>L+1e-8',deadline='min(10,floor(max(raw,0)*alpha*50+1e-8)/50)',
      efficiency='max mean panel OPEN T, four risks <= 0.8 * cap; ties 1e-12 by worst risk then smaller scale. CHECK + TEST four point and upper. Independent closures per scale.',
      missing='no eligible, failed CHECK, failed TEST, uncertain and technical separated. No retune. No SEL tree, report missing. No confirmed generalization if independence fails.')
    seal(lock,protocol);v.write(base/'design.lock.sha256',(sha(lock)+'  design.lock.json\n').encode())
    log('LOCK',sha(lock),'old worlds',len(hist),'new paired mothers',len(mappings))
if __name__=='__main__':main()
