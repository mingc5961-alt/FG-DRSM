from binding import *
from simulation import run,stress,lat,choose_pair,Head,reset_bank
from flight import replay,panel_days
from development import row
from concurrent.futures import ProcessPoolExecutor,as_completed
import csv,gzip,time,shutil,datetime,traceback,itertools,fcntl,resource
from collections import defaultdict,Counter
OUT=D.parent;A=Path(os.environ['A']);PLAN=Path(os.environ['PLAN']);R=Path(os.environ['ROOT']);OLD=R/'run01_data';LOCK=OUT/'locked_plan'
def read(f):return json.loads(f.read_bytes())
def rows(f):
 with (gzip.open if f.suffix=='.gz' else open)(f,'rt',encoding='utf-8-sig') as fp:return list(csv.DictReader(fp))
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def native(x):
 if isinstance(x,np.generic):return x.item()
 if isinstance(x,Path):return str(x)
 raise TypeError(type(x))
def encode(x):return json.dumps(x,sort_keys=True,default=native,allow_nan=False,separators=(',',':')).encode()
def digest(x):return hashlib.sha256(encode(x)).hexdigest()
def write(f,b):
 f.parent.mkdir(parents=True,exist_ok=True)
 t=f.with_suffix('.'+str(os.getpid())+'.partial');t.write_bytes(b);t.replace(f)
def save(f,x):write(f,encode(x))
def table(f,rs):
 import io
 fp=io.StringIO();w=csv.DictWriter(fp,fieldnames=list(dict.fromkeys(k for r in rs for k in r)))
 w.writeheader();w.writerows(rs);write(f,fp.getvalue().encode())
def sign(files):return {str(f.relative_to(R)):sha(f) for f in sorted(files)}
def freeze(name,files,conf):
 f=OUT/(name+'.json')
 obj=dict(files=sign(files),config=conf)
 if f.exists():
  old=read(f)
  if any(digest(old[k])!=digest(obj[k]) for k in obj):raise RuntimeError('freeze mismatch '+name)
 else:save(f,dict(obj,utc=now()))
 return sha(f)
def codehash():return digest(sign(D.glob('*.py')))
def pss():return int(next(x.split()[1] for x in Path('/proc/self/smaps_rollup').read_text().splitlines() if x.startswith('Pss:')))*1024
def memory():
 c=Path('/sys/fs/cgroup');stat=dict(x.split() for x in (c/'memory.stat').read_text().splitlines())
 return int((c/'memory.current').read_text())-int(stat['inactive_file'])
def space():
 if shutil.disk_usage(OUT).free<4*2**30:raise RuntimeError('disk reserve')
def worldfile(g,s):return D/'world_cache'/f'physical-v1-{s}-{g}.npz'
def world(g,s):
 f=worldfile(g,s);link=OLD/'world_cache'/f.name
 if s<9623000:
  assert link.exists(),link
  if not f.exists():f.symlink_to(link)
 return world_for(g,s)
def prepare(k):
 g,s=k;f=worldfile(g,s);rec=f.with_suffix('.json')
 with f.with_suffix('.lock').open('w') as fp:
  fcntl.flock(fp,fcntl.LOCK_EX)
  if f.exists() and rec.exists() and read(rec)['sha']==sha(f):return read(rec)
  if f.is_symlink() and s>=9623100:f.unlink()
  if f.exists() and not f.is_symlink():f.rename(f.with_suffix('.quarantine'))
  space();w=world(g,s)
  assert w.positions.shape==(16,len(w.times),3) and np.isfinite(w.positions).all()
  val=dict(name=f.name,sha=sha(f),world=stress.physical_hash(w),groups=w.groups)
  if s<9623000 and s>=9614000:
   assert val['sha']==read(A/'world_hashes.json')[f.name]
   val['family']=stress.families(g,s)
  if rec.exists():assert read(rec)['world']==val['world']
  if s>=9623100:
   tmp=R/'cache/new'/f.name
   tmp.parent.mkdir(parents=True,exist_ok=True)
   if shutil.disk_usage(tmp.parent).free>5*2**30:
    partial=tmp.with_suffix('.part')
    shutil.copyfile(f,partial);assert sha(partial)==val['sha'];partial.replace(tmp)
    link=f.with_suffix('.link');link.unlink(missing_ok=True);link.symlink_to(tmp);link.replace(f)
  save(rec,val);return val
def design():return read((LOCK if LOCK.exists() else PLAN)/'design.json')
def workers():return min(16,read(OUT/'fit_resources.json')['workers'])
def oldscale(m):
 if m=='CQR':return read(OUT/'corrected_points.json')['CQR:1.5:DEFAULT:DEFAULT']
 return next(float(x['scale']) for x in rows(A/'calibration_choices.csv') if x['method']==m and x['target']=='1.5' and x['domain']=='DEFAULT')
def cadence(k):
 gaps=[4.8,4.8,5.2,5.2] if k=='JITTER5' else [float(k)]
 a=[];t=0.
 for gap in itertools.cycle(gaps):
  if t+p.closed.COST>180:break
  a.extend(t+j*4.8/16 for j in range(16) if t+j*4.8/16+p.closed.COST<=180)
  t=round(t+gap,9)
 return np.array(a)
def method(arm):
 if arm not in {x.split('.')[0] for x in DESIGN['benchmark_arms']}:raise ValueError(arm)
 return arm.split('_')[0] if arm.split('_')[0] in ['DQ','CQR','NM','K','KS','Q'] else 'F'
DESIGN=design()
def config(c,clocks):
 arm=c['arm'];m=method(arm);mode=c['mode'];g=c['panel'];ap=c['aperture']
 assert m==c.get('method',m) and g in ('R16','M8','FORK','IDF','AMOV')
 assert mode in ('OPEN','EDF','REPLAY_F','REPLAY_K','TRACE_BOTH','RR')
 assert ap in ('ADAPT','32x32','16x16','16x32')
 key=arm+'.'+ap
 clock=c.get('clock','NA' if mode=='OPEN' else 'NEW_P95')
 assert (mode=='OPEN')==(clock=='NA')
 sec={'NA':0.,'OLD_P95':float(np.percentile(lat(m),95)),'COMMON_8MS':.008,'NEW_P95':clocks[key]}[clock]
 r=dict(row(m,g,c['budget']),arm=arm,mode={'OPEN':'OPEN','TRACE_BOTH':'TRACE_RADIO'}.get(mode,'CLOSED'),
        schedule=mode,delay=clock,seconds=sec,bank=c.get('bank','NATIVE'),aperture='ADAPT_CODEBOOK' if ap=='ADAPT' else ap,
        amc='ARCHIVE',pilot='ARCHIVE',shift={'FORK':'COHERENT_WRONG'}.get(c.get('shift'),c.get('shift','NONE')),load_mbps='650',
        block=c['block'],cadence_s=c.get('cadence','-'))
 if c['budget']=='FIXED':r['starts']=cadence(c['cadence'])
 return r
dates={(r['panel'],r['day']):int(r['slot']) for r in rows(A/'day_map.csv')}
assert len(dates)==25
def simulate(c,unit,r,factor,save_slots=False):
 if c['mode']=='TRACE_BOTH':
  slot=dates[c['panel'],unit];a,ev,slots=replay(r,slot,factor);assert a['day']==unit and a['duration']>0
  assert abs(a['mbps']-a['bits']/a['duration']/1e6)<1e-6
 else:
  a,ev,slots=run(r,int(unit),factor,save_slots)
  if c['budget']=='849':assert (a['opportunities'],a['issued'],a['eligible'],a['censored'])==(849,803,803,46)
  if c['mode']!='OPEN':
   assert abs(sum(a[x] for x in 'sensing_s switch_s recovery_data_s no_plan_s empty_s active_s'.split())-180)<=1e-6
   assert abs(sum(x['bits'] for x in a['users'])/180e6-a['mbps'])<=1e-6
   for user in a['users']:
    ts=np.array([x['t'] for x in ev if x['uid']==user['uid']])
    user['scored']=int(sum(ts<=170));user['max_gap']=np.diff(ts).max() if len(ts)>1 else None
    user['random']=r['world'].groups[user['uid']]==engine.GROUPS[5]
 assert len(ev)==a['opportunities'] and a['events']<=a['issued']==a['eligible']
 a['centers']=digest([x['center'] for x in ev])
 a['prefix_hash']=digest([x.get('input_sha',x.get('prefix')) for x in ev])
 return a,ev,slots
