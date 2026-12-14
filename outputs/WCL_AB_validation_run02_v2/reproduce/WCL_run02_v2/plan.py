"""Generate and check plan keys, no simulation. Python >=3.11, standard library only."""
import argparse, csv, gzip, hashlib, itertools, json
from collections import Counter
from pathlib import Path
base=Path(__file__).resolve().parent
a=json.loads((base/'archive_inputs.json').read_text(encoding='utf-8'))
p=argparse.ArgumentParser()
p.add_argument('--out',type=Path,required=True)
p.add_argument('--offset',type=int,default=0,help='Only before locking. Move all NEW ranges together.')
p.add_argument('--expand',action='store_true')
p.add_argument('--fine16',action='store_true',help='Only for a previously locked fine-grid run or a predeclared alternative')
p.add_argument('--archive',type=Path,help='Optional: verify archive and enumerate conditional repairs')
p.add_argument('--corrected',type=Path,help='Corrected 9-point scale JSON with same keys as archive_inputs.points')
args=p.parse_args()
out=args.out
out.mkdir(parents=True,exist_ok=True)
def write(name,rows):
    with (out/name).open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
def save(name,o):
    (out/name).write_text(json.dumps(o,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
if args.corrected and not args.archive:p.error('--corrected requires --archive')
if args.archive:
    for k,h in a['sha256'].items():
        if hashlib.sha256((args.archive/k).read_bytes()).hexdigest()!=h:raise ValueError('archive hash '+k)
    pts=a['points']
    changed=[]
    if args.corrected:
        new=json.loads(args.corrected.read_text(encoding='utf-8-sig'))
        assert set(pts)==set(new) and all(v in [.25,.4,.55,.7,.8,.9,1.,1.15,1.4] for v in new.values())
        changed=[k for k in pts if new[k]!=pts[k]]
    with (base/'repair_dependencies.csv').open(encoding='utf-8') as f:
        idx={r['cell_id']:r for r in csv.DictReader(f)}
    with (args.archive/'tasks.csv').open(encoding='utf-8-sig') as f:
        add=[dict(task_id=r['task_id'],selection=idx[r['cell_id']]['selection']) for r in csv.DictReader(f)
             if r['cell_id'] in idx and idx[r['cell_id']]['already_repaired']=='0' and idx[r['cell_id']]['selection'] in changed]
    assert len(set(r['task_id'] for r in add))==len(add)<=10056
    save('conditional.json',{'status':'compare_scales' if args.corrected else 'awaiting_corrected_scales','changed':changed,'n_extra':len(add),'tasks':add})
    print('archive hashes OK, conditional additions',len(add))
def ran(x,n):return list(range(x+args.offset,x+args.offset+n))
sets={'FIT':ran(9623000,32),'TUNE':ran(9623100,64),'CHECK':ran(9623200,64),'TEST':ran(9624000,192)}
allnew=sum(sets.values(),[])
assert min(allnew)>0 and len(set(allnew))==len(allnew)==352
known=set(range(9613000,9613032))|set(range(9613100,9613164))|set(range(9613200,9613264))|set(range(9614000,9614192))|set(range(821100,821148))|set(range(819965,819979))
assert not known.intersection(allnew)
sets['NEST']=sets['TEST'][:48]
sets['OLD']=list(range(9614000,9614048))
for panel,n in [('AMOV',17),('IDF',8)]:
    sets[panel]=[a['days'][f'{panel}-{i}'] for i in range(1,n+1)]
modes=('OPEN','EDF')
panels=('R16','M8')
main='F K KS DQ CQR SL SE HL'.split()
support='Q NM HE H0 PL PE A0 AS AJ NC'.split()
transfer='F K DQ CQR'.split()
gates='G14 GA GC GH'.split()
apertures=['16x32','16x16','ADAPT']
grid=[.25,.4,.55,.65,.7,.725,.75,.775,.8,.825,.85,.875,.9,1.,1.15,1.4]
qgrid=[.04,.08,.12,.18,.25,.275,.3,.325,.35,.375,.40,.45,.5,.6,.7,1.]
old9=[.25,.4,.55,.7,.8,.9,1.,1.15,1.4]
oldq9=[.04,.08,.12,.18,.25,.35,.5,.7,1.]
if not args.fine16:grid,qgrid=old9,oldq9
tree_arms=[f'{m}_{kind}' for kind in ('0','L','E') for m in ('DQ','CQR')]
arms=set(main+support+gates+['BIAS0','HINT0']+tree_arms)
cells=[]
def method(m):return m.split('_')[0] if m in tree_arms or m in ('K','KS','DQ','CQR','Q','NM') else 'F'
def tune(m,b=849,w='32x32'):return f'{m}.{b}.{w}'
def cost(m,b,mode,panel,ap):
    c=a['mean_cpu_s']
    if panel in ['AMOV','IDF']:return c['day/'+panel]
    b=640 if b=='FIXED' else b
    k='OPEN' if mode=='OPEN' else 'CLOSED'
    t=method(m)
    keys=[f'{v}/{b}/{j}' for v in (t,'CQR' if t=='DQ' else 'F') for j in (k,'CLOSED')]
    return next(c[z] for z in keys if z in c)*(1.15 if ap=='ADAPT' else 1)
def add(block,ms,which=modes,ss='NEST',b=849,op=None,ps=panels,bank='NATIVE',shift='NONE',ap='32x32',cad='-',delay=None,old='-'):
    for s,m,mode in itertools.product(ps,ms,which):
        assert m in arms
        clock='NA' if mode=='OPEN' else (delay or 'NEW_P95')
        scale=op or tune(m,849,ap)
        sec=a['mean_cpu_s']['repair'] if ss=='OLD' else cost(m,b,mode,s,ap)
        cells.append(dict(cell=f'R{len(cells)+1:04}',block=block,panel=s,arm=m,method=method(m),mode=mode,
            budget=b,scale_key=scale,clock=clock,bank=bank,shift=shift,aperture=ap,cadence=cad,
            split=ss,n=len(sets[ss]),run01_cell=old,proxy_cpu_h=round(sec*len(sets[ss])/3600,6)))
for x,r in sorted(a['repairs'].items()):
    m=r['method']
    add('R0_FIX',[m],['EDF' if r['mode']=='CLOSED' else 'OPEN'],'OLD',op='OLD_CORRECTED.'+m,
        ps=[r['panel']],bank=r['bank'],delay='OLD_P95',old=x)
for bank in ['BALANCED96','SAME96']:
    for m in ['F','K','Q','CQR']:
        add('R0_CONTROL',[m],ss='OLD',op='OLD_CORRECTED.'+m,bank=bank,delay='OLD_P95')
add('B1_MAIN',main,ss='TEST')
add('B1_MAIN',['F','K'],['RR'],'TEST')
add('B1_MAIN',['NM'],['EDF'],'TEST')
add('B1_MAIN',['Q'],ss='TEST')
add('B2_SOURCE',['HE','H0','PL','PE'])
add('B2_MASK',['HL','HE','H0','SL','SE','BIAS0','HINT0'],op=tune('F'))
add('B2_FORM',['A0','AS','AJ','NC'])
for b in [849,433]:
    add('B2_FIXED',['A0','AS','AJ','NC'],b=b,op=tune('F'))
add('B2_FORM',['A0','AS','AJ','NC'],b=433)
add('B3_CROSS',['K'],['REPLAY_F'],'TEST')
add('B3_CROSS',['F'],['REPLAY_K'],'TEST')
add('B3_TIME',['F','K','DQ','CQR'],['EDF'],delay='COMMON_8MS')
for ap in apertures:
    add('B3_WIDTH',['F','K'],ap=ap)
    for m in ['F','K']:add('B3_SWAP',[m],['EDF'],ap=ap,op=tune(m))
for b in [433,640,1440]:add('B4_BUDGET',transfer,b=b)
for m in transfer+gates:add('B4_RETUNE',[m],b=433,op=tune(m,433))
add('B4_GATE',gates,b=433,op=tune('F'))
for cadence in ['4.9','5.0','5.1','JITTER5']:
    add('B4_SPAN',['F','G14','GC','GH','GA'],['OPEN'],b='FIXED',op=tune('F'),cad=cadence)
for shift in ['NOISE_X2','TURN_SHIFT']:
    add('B4_SHIFT',transfer,shift=shift)
for bank in ['FORK_OK96','FORK_BAD96','NO_BANK']:
    add('B4_FORK',transfer,ps=['FORK'],bank=bank,shift='FORK')
for panel,bank in [('AMOV','PAST_OTHER_UAV'),('AMOV','PAST_DAY'),('AMOV','NO_BANK'),('IDF','SIM_BANK'),('IDF','PAST_DAY'),('IDF','NO_BANK')]:
    for cad in ['3.4','6.7']:
        add('B5_FLIGHT',transfer+['SL','SE'],['TRACE_BOTH'],ss=panel,b='LOG',ps=[panel],bank=bank,cad=cad)
add('B2_TREE',tree_arms)
# All new evaluation cells appended to preserve the original 526 IDs.
dev=[]
for b,ms,ap in [(849,main+support,'32x32'),(433,transfer+gates,'32x32')]+[(849,['F','K'],u) for u in apertures]+[(849,tree_arms,'32x32')]:
    for m in ms:
        for s,split,mode in itertools.product(panels,['TUNE','CHECK'],modes):
            grid0=(qgrid if m=='Q' else grid) if split=='TUNE' else ['LOCKED']
            factors=['RAW_ONCE'] if split=='TUNE' and mode=='OPEN' else grid0
            for scale in factors:
                n=len(sets[split])
                dev.append(dict(cell=f'D{len(dev)+1:04}',block=split,panel=s,arm=m,budget=b,mode=mode,
                    aperture=ap,scale_key=tune(m,b,ap),factor=scale,split=split,n=n,score_rows=n*(len(grid0) if scale=='RAW_ONCE' else 1),
                    proxy_cpu_h=round(n*cost(m,b,mode,s,ap)/3600,6),
                    dispatch=('DEMAND' if mode=='EDF' and split=='TUNE' else 'REQUIRED')))
tkeys=set(c['scale_key'] for c in dev)
assert {c['scale_key'] for c in cells if c['split']!='OLD'}==tkeys
assert len(tkeys)==38 and len(dev)==38*2*(len(grid)+3)
assert len(set(tuple(str(v) for k,v in c.items() if k not in ('cell','block','proxy_cpu_h','run01_cell','split','n')) for c in cells))==len(cells)
assert all(c['n']==192 for c in cells if c['block'] in ['B1_MAIN','B3_CROSS'])
assert sum(c['n'] for c in cells if c['run01_cell']!='-')==1536
assert all(len(sets[k])==len(set(sets[k])) for k in sets)
def groups(data):
    result={}
    for c in data:
        r=result.setdefault(c['block'],dict(cells=0,tasks=0,proxy_cpu_h=0))
        r['cells']+=1
        r['tasks']+=c['n']
        r['proxy_cpu_h']+=c['proxy_cpu_h']
    for r in result.values():r['proxy_cpu_h']=round(r['proxy_cpu_h'],3)
    return result
def total(data):return dict(cells=len(data),tasks=sum(c['n'] for c in data),proxy_cpu_h=round(sum(c['proxy_cpu_h'] for c in data),3))
bench=sorted(set(c['arm']+'.'+c['aperture'] for c in cells if c['clock']=='NEW_P95'))
assert all(c['arm']+'.'+c['aperture'] in bench for c in dev)
fixed=[r for r in dev if r['dispatch']=='REQUIRED']
pool=[r for r in dev if r['dispatch']=='DEMAND']
assert len(bench)==36 and len(cells)==550 and total(cells)['tasks']==30468
assert total(fixed)['tasks']==14592 and total(pool)['tasks']==len(grid)*4864
meta=dict(status='design_only_not_run',history='7442228dea195529ba0b2984bee2bf831d4e8eca',archive='c2b314035d20925541c88fa5a8d82be5b858ef05',
          profile='fine16' if args.fine16 else 'light9',workers_cap=24,
          groups_ceiling=groups(cells+dev),evaluation=total(cells),development_ceiling=total(dev),
          fixed_development=total(fixed),edf_pool=total(pool),development_score_ceiling=sum(c['score_rows'] for c in dev),
          required_keys=total(cells+fixed)['tasks'],candidate_keys=total(pool)['tasks'],
          minimum_keys=total(cells+fixed)['tasks']+4864,maximum_keys=total(cells+dev)['tasks'],
          extra_tree_fits=3,old_fit_seeds=list(range(9613000,9613024)),old_cal_seeds=list(range(9613024,9613032)),
          tree_arms=tree_arms,tree_full_controls=['DQ','CQR'],tree_paired_n=48,
          coarse_grid=old9,coarse_Q_grid=oldq9,
          benchmark_arms=bench,benchmark_calls=len(bench)*15282,fit_base_worlds=64,bootstrap_seed=20261213,bootstrap_draws=10000,
          primary_test_family=['B.F-K','A.F-K','T.F-SL','R.F-SL','T.F-SE','R.F-SE'],
          holm_family_size=12,risk_limit=.015,risk_NI=.003,T_NI_s=.05,development_limit=.012,grid=grid,Q_grid=qgrid,
          target=.015,calibration_points=sorted(tkeys),seeds=sets,offset=args.offset)
save('design.json',meta)
write('matrix.csv',cells)
write('development.csv',dev)
subgroup=[]
for head,panel,mode,info in itertools.product(['DQ','CQR'],panels,modes,['EL','L','E','0']):
    arm=head if info=='EL' else head+'_'+info
    sel=[c for c in cells if c['arm']==arm and c['panel']==panel and c['mode']==mode and c['block'] in ('B1_MAIN','B2_TREE')]
    assert len(sel)==1
    c=sel[0]
    subgroup.append(dict(head=head,panel=panel,mode=mode,sources=info,arm=arm,
                         origin=c['block'],cell=c['cell'],model_group=info,scale_key=c['scale_key'],
                         paired_seeds='NEST',paired_n=48,new_tasks=0 if info=='EL' else 48))
assert sum(r['new_tasks'] for r in subgroup)==1152
write('tree_matrix.csv',subgroup)
if args.expand:
    for filename,rows in [('jobs.csv.gz',cells+fixed),('edf_pool.csv.gz',pool)]:
      with gzip.GzipFile(filename=str(out/filename),mode='wb',mtime=0) as f:
        f.write(b'task_id,cell,unit,kind\n')
        for c in rows:
            for unit in sets[c['split']]:
                f.write(f"{c['cell']}_{unit},{c['cell']},{unit},{c['block']}\n".encode())
print(json.dumps({k:meta[k] for k in ['profile','evaluation','fixed_development','edf_pool','required_keys','minimum_keys','maximum_keys','development_score_ceiling','benchmark_calls']},indent=2))
print('Design only. No experiments executed.')
