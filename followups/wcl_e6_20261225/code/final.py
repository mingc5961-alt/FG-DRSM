"""E6 automatic analysis and local archives. Runs only after both locked TEST phases."""
from base import *
from register import main as verify_design
import stats,tarfile,platform,importlib.metadata
from pathlib import PurePosixPath
os.environ['MPLCONFIGDIR']=str(cache/'mpl')
os.environ['XDG_CACHE_HOME']=str(cache)
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
def fmt(x,n=3):
    if x in ('',None):return 'NA'
    return f'{float(x):.{n}f}'
def csvrows(name):return v.rows(res/(name+'.csv'))
def atomictext(f,s):v.write(Path(f),s.encode('utf8'))
def tex(name,caption,columns,data):
    def escape(x):return str(x).replace('_',r'\_').replace('%',r'\%')
    body=['\\begin{table*}[t]','\\centering','\\caption{'+caption+'}','\\label{tab:e6-'+name+'}','\\small','\\begin{tabular}{'+'l'+'r'*(len(columns)-1)+'}',r'\hline']
    for row in [columns]+data:
        body.append(' & '.join(map(escape,row))+r' \\')
        if row==columns:body.append(r'\hline')
    body+=['\\hline','\\end{tabular}','\\end{table*}']
    atomictext('tables/'+name+'.tex','\n'.join(body)+'\n')
def assess():
    verify_design()
    for name in ['check','primary','scan']:
        lk=read(cfg/(name+'.lock.json'))
        assert lk['choices']==sha(cfg/'choices.lock.json') and sha(res/(name+'_seeds.csv'))==lk['seeds'] and sha(res/(name+'_cells.csv'))==lk['cells']
    choices=read(cfg/'choices.lock.json')['choices']
    elig={**read(cfg/'primary.lock.json')['eligibility'],**read(cfg/'scan.lock.json')['eligibility']}
    assert len(elig)==len(choices)==42
    qual={(r['cap'],r['arm']):r for r in elig.values()}
    cells=csvrows('primary_cells')+csvrows('scan_cells')
    ix={(float(r['cap']),r['arm'],r['panel'],r['mode']):r for r in cells}
    assert len(ix)==len(cells)
    by=defaultdict(dict)
    for r in csvrows('primary_seeds')+csvrows('scan_seeds'):
        s=int(r['seed']);k=r['arm'],float(r['alpha']),r['panel'],r['mode']
        assert int(r['N'])==803 and s in DATA['TEST']
        for col in ['N','T','events','D','U','O','L','zero']:
            r[col]=float(r[col])
        assert abs(r['T']+r['O']-r['D'])<1e-6 and abs(r['T']+r['U']-r['L'])<1e-6
        if s in by[k]:
            for col in ['events','T','D','L','centers','prefix_hash']:assert by[k][s][col]==r[col]
        by[k][s]=r
    for k in by:assert set(by[k])==set(DATA['TEST'])
    for g,s in itertools.product(P,DATA['TEST']):
        assert len({(d[s]['centers'],d[s]['prefix_hash'],d[s]['L']) for k,d in by.items() if k[2:]==(g,'OPEN')})<=1
    unique=[r for group in by.values() for r in group.values()]
    table(res/'test_unique_seeds.csv',unique)
    outcome=[];costs=[];pairrows=[];tests=[]
    for (cap,a),r in sorted(qual.items()):
        block=[ix[cap,a,g,m] for g,m in itertools.product(P,('OPEN','EDF')) if (cap,a,g,m) in ix]
        assert len(block) in (0,4)
        assert (r['status']=='qualified')==(len(block)==4 and all(x['cell']=='pass' for x in block))
        for x in block:
            assert int(x['windows'])==154176 and int(x['n'])==192
        for g in P:
            z=ix.get((cap,a,g,'OPEN'),{});edf=ix.get((cap,a,g,'EDF'),{})
            outcome.append(dict(**r,panel=g,**{k:z.get(k) for k in ['R','R_upper','T','T_lo','T_hi','D','L','U','O','zero','available_n','fallback','replacement']},EDF_R=edf.get('R'),EDF_upper=edf.get('R_upper')))
    def vals(cap,g,a):
        x=qual[cap,a]
        h=by.get((a,x['alpha'],g,'OPEN'))
        if (cap,a,g,'OPEN') not in ix:return None
        return stats.metric([h[s] for s in DATA['TEST']])
    for t,g in itertools.product(CAPS,P):
        x=vals(t,g,'F')
        for a in ARMS[1:]:
            y=vals(t,g,a)
            status=[qual[t,k]['status'] for k in ['F',a]]
            good=all(z=='qualified' for z in status)
            z=dict(cap=t,panel=g,contrast='F-'+a,F_status=status[0],other_status=status[1],eligible=good,delta_ms=None,delta_ms_lo=None,delta_ms_hi=None,risk_pp=None,relative_pct=None)
            if x is not None and y is not None:z.update(stats.pair(x,y))
            pairrows.append(z)
            if t==1.5 and a in ('SEL','SHUF','WQ'):
                val=stats.pc(x['T']-y['T']) if good else 1.
                tests.append(dict(z,p=val,placeholder=not good))
    stats.holm(tests)
    bad=[r for r in elig.values() if r['status']!='qualified']
    table(res/'failures.csv',bad);table(res/'TEST_summary.csv',outcome);table(res/'pairs.csv',pairrows);table(res/'main_tests.csv',tests)
    assert len(outcome)==84 and len(tests)==6 and len(pairrows)==72
    for (a,k,g,m),units in sorted(by.items()):
        if a not in ('MIN','WQ','DISP','SHUF'):continue
        def total(key):return sum(float(x.get(key) or 0) for x in units.values())
        def div(key,den):return total(key)/total(den) if total(den)>0 else None
        costs.append(dict(arm=a,alpha=k,panel=g,mode=m,N=total('N'),no_route=div('fallback','N') if a!='SHUF' else None,
            equal_min=div('eq','routes') if a in ('MIN','WQ') else None,first_mass=div('first_mass','routes') if a in ('MIN','WQ') else None,
            effective_count=div('ne','routes'),candidate_cap=div('capped','nroute') if a in ('MIN','WQ') else None,
            opportunity=div('attempt','N') if a=='SHUF' else None,replaced=div('matched','attempt')))
    table(res/'diagnostics.csv',costs)
    return outcome,tests,bad
def figures(data):
    plt.rcParams.update({'font.size':9,'pdf.fonttype':42,'axes.spines.right':False,'axes.spines.top':False})
    colors=['#0d406c','#ca6337','#348c77','#70469c','#909441','#197faa','#a73b65']
    for which in ('cap','R'):
        fig,ax=plt.subplots(1,2,figsize=(8.4,3.55),layout='constrained')
        for g,plot in zip(P,ax):
            for a,col in zip(ARMS,colors):
                rows=sorted([x for x in data if x['panel']==g and x['arm']==a and x['T'] not in ('',None)],key=lambda r:float(r[which]))
                good=[x for x in rows if x['status']=='qualified']
                bad=[x for x in rows if x['status']!='qualified']
                plot.plot([float(x[which]) for x in good],[float(x['T']) for x in good],color=col,marker='o',markersize=4,
                   linestyle='-' if which=='cap' else 'none',linewidth=1.3,label=a)
                plot.scatter([float(x[which]) for x in bad],[float(x['T']) for x in bad],color=col,marker='x',s=18)
            plot.grid(alpha=.2);plot.set_title(g);plot.set_xlabel('Target ceiling (%)' if which=='cap' else 'Observed OPEN overrun risk (%)')
        ax[0].set_ylabel('Effective reuse time (s)')
        ax[1].legend(frameon=False,bbox_to_anchor=(1,1),loc='upper left')
        fig.suptitle('E6 · Independent paired TEST    |    ×  failed or uncertain risk gate',fontsize=10)
        for ext in ['pdf','png']:fig.savefig('figures/reuse_'+which+'.'+ext,dpi=300)
        plt.close(fig)
def report(out,tests,bad):
    primary=[x for x in out if x['cap']==1.5]
    fixed=csvrows('fixed_pairs');flights=csvrows('flight_pairs');mat=csvrows('matching')
    tex('primary','Effective reuse at the 1.5 percent ceiling. Risks and upper bounds in percent. Qualification requires all four cells.',
        ['Panel','Method','Scale','T (s)','OPEN risk','Upper','EDF risk','Upper','Status'],
        [[x['panel'],x['arm'],fmt(x['alpha'],2),fmt(x['T']),fmt(x['R']),fmt(x['R_upper']),fmt(x['EDF_R']),fmt(x['EDF_upper']),x['status']] for x in primary])
    tex('tests','Paired differences in effective reuse on fresh worlds. Ineligible contrasts retain a unit p-value in the Holm family.',
        ['Panel','Contrast','Diff. (ms)','95% CI low','CI high','Risk diff. (pp)','Holm p','Eligible'],
        [[x['panel'],x['contrast'],fmt(x['delta_ms'],2),fmt(x['delta_ms_lo'],2),fmt(x['delta_ms_hi'],2),fmt(x['risk_pp']),fmt(x['holm'],5),str(x['eligible'])] for x in tests])
    tex('flight','Exploratory date-clustered trajectory replay using past other aircraft for AMOV and the simulation bank for IDF.',
        ['Source','Spacing (s)','Contrast','Diff. (ms)','CI low','CI high','Risk diff. (pp)'],
        [[x['panel'],x['cadence'],x['contrast'],fmt(x['delta_ms'],2),fmt(x['delta_ms_lo'],2),fmt(x['delta_ms_hi'],2),fmt(x['risk_pp'])] for x in flights])
    lines=['# E6 双源轨迹证据与波束有效复用期限','',
        '## 主要结果','',f'共 42 个方法与风险上限组合，{42-len(bad)} 个通过资格流程。主档的六项预设期限比较中，{sum(int(r["advantage"]) for r in tests)} 项支持 F 具有确认性优势。','',
        '测试采用 192 对新母种子、两场景、849 次付费定位、180 s、32×32 阵列和 3 dB 首次失配。每格 154,176 个完整窗口，冷启动和零签发保留在分母内。T 是 min(d,L) 的窗口均值。各法在四格风险约束下最大化平均 OPEN 有效期限。EDF 只用于闭环风险资格，共用历史 F 延时，不代表每个新方法单独实测的处理时延。','',
        '|场景|主对照|F 减对照 ms|配对 95% 区间|风险差 pp|Holm p|结论|','|---|---|---:|---|---:|---:|---|']
    for r in tests:
        conclusion='确认 F 更长' if r['advantage'] else '未确认优势' if r['eligible'] else '资格不足，p=1 占位'
        lines.append(f"|{r['panel']}|{r['contrast']}|{fmt(r['delta_ms'],2)}|{fmt(r['delta_ms_lo'],2)} 至 {fmt(r['delta_ms_hi'],2)}|{fmt(r['risk_pp'])}|{fmt(r['holm'],5)}|{conclusion}|")
    lines+=['','## 主档的实际风险和期限','', '|场景|方法|倍率|有效秒数|OPEN 风险 / 上界 %|EDF 风险 / 上界 %|四格资格|','|---|---|---:|---:|---|---|---|']
    for r in primary:lines.append(f"|{r['panel']}|{r['arm']}|{fmt(r['alpha'],2)}|{fmt(r['T'])}|{fmt(r['R'])} / {fmt(r['R_upper'])}|{fmt(r['EDF_R'])} / {fmt(r['EDF_upper'])}|{r['status']}|")
    lines+=['','## 固定规则机制分析','', '使用历史 192 对已见母种子和固定 0.80 倍率。下表显示全体及四组中 F 相对主错配的结果。正的期限差表示 F 延长有效复用，负的风险差表示 F 减少超期。原 SEL 同时影响本机对外库速度的修正，NOE 同时影响越界放大。SEL_KEEP 保留已修正路线。分组均按干预前正权重和中心分支定义。','',
       '|场景|组|F−SHUF ms|95% 区间|风险差 pp|避免 / 新增超期|','|---|---|---:|---|---:|---|']
    fa={(x['panel'],x['group'],x['arm']):x for x in csvrows('fixed_summary')}
    for r in fixed:
        if r['contrast']!='F-SHUF':continue
        x=fa[r['panel'],r['group'],'SHUF']
        lines.append(f"|{r['panel']}|{r['group']}|{fmt(r['delta_ms'],2)}|{fmt(r['delta_ms_lo'],2)} 至 {fmt(r['delta_ms_hi'],2)}|{fmt(r['risk_pp'])}|{x['avoided']} / {x['introduced']}|")
    for g in P:
        r=next(x for x in mat if x['panel']==g and x['arm']=='SHUF')
        z=[float(x['delta_ms']) for x in fixed if x['panel']==g and x['group']=='all' and x['contrast'] in ['F-SHUF','F-SHUF1','F-SHUF2','F-SHUF3','F-SHUF4'] and x['delta_ms']]
        lines+=['',f"{g} 主错配可干预比例 {fmt(r['intervention_pct'],2)}%，成功替换率 {fmt(r['replacement_pct'],2)}%。五个预定流的全体期限差范围为 {min(z):.2f} 至 {max(z):.2f} ms。重复流未增加独立样本。"]
    lines+=['','## 真实航迹配对回放','', '25 个采集日、199 航次。AMOV 采用先前日期其他无人机，IDF 使用仿真库。每臂共 20,855 个完整窗口。历史 E2 的 IDF 采用 PAST_DAY，不能充当 SIM_BANK 主结果。其他历史库另列。','',
        '|数据集|间隔 s|对照|差 ms|95% 区间|风险差 pp|','|---|---:|---|---:|---|---:|']
    for r in flights:lines.append(f"|{r['panel']}|{r['cadence']}|{r['contrast']}|{fmt(r['delta_ms'],2)}|{fmt(r['delta_ms_lo'],2)} 至 {fmt(r['delta_ms_hi'],2)}|{fmt(r['risk_pp'])}|")
    lines+=['','## 六档风险与未通过项目','', '六档全表见 results/TEST_summary.csv 和 results/pairs.csv。实际 OPEN 风险不同，图中仅绘制观测点，不对共同支持范围外的表现作推断。无可行点、未通过 CHECK、TEST 超限或统计待定均不参加合规排名。']
    for r in bad:lines.append(f"- {r['cap']:g}% 档 {r['arm']} 为 {r['status']}，最坏实测风险 {fmt(r.get('worst_risk'))}%，单侧上界 {fmt(r.get('worst_upper'))}%。")
    lines+=['','## 统计、来源及限制','',
        '复用原 CAL，四组校准独立估计。TUNE 64 对，CHECK 另 64 对。六档全部锁定后生成新 TEST。仿真按母种子、航迹按日整块配对重抽 10,000 次，每次先加总再求比值，报告 basic 双侧区间和风险单侧 95% 上界。主档六项双侧中心化检验按 Holm 校正。其余结果为探索性。完整冻结方法、差异、计算流程和数据边界见 E6_VALIDATION_PLAN_CN.md、design.lock.json 和源码。','',
        '历史已见结果、重校准正式结果、固定规则诊断与实飞回放应分开引用。仿真只覆盖当前生成器，实飞只覆盖 17 个 AMOV 日和 8 个 IDF 日，不是实测无线链路。简单 DISP 使用几何近似，WQ 内部分位数不保证部署风险。错配归因仅限能实施干预的窗口。433 定位预算只引用既有边界。未找到可核验的独立 SEL 树权重，CQR-SEL 和 DQ-SEL 暂未执行，未训练或以屏蔽代替。已有 EL/L/E/0 及其他参照另列。','',
        '本地压缩包为 E6_paper.tar.gz 和 E6_repro.tar.gz。最终校验写入 archive/verification.json 和 SHA256SUMS。未上传。']
    atomictext('REPORT_CN.md','\n'.join(lines)+'\n')
def historical():
    agg=defaultdict(lambda:Counter())
    with (O/'evaluation.csv').open(encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            if r['block'] not in ('B1_MAIN','B2_TREE') or r['panel'] not in P or r['mode']!='OPEN' or r['bank']!='NATIVE' or r['aperture']!='32x32' or r['budget']!='849' or r['status']!='OK':continue
            agg[r['block'],r['panel'],r['arm'],r['scale']].update(N=int(r['eligible']),events=int(r['events']),T=float(r['effective']),n=1)
    table(res/'historical_only.csv',[dict(block=b,panel=g,arm=a,scale=k,n=x['n'],windows=x['N'],T=x['T']/x['N'],R=100*x['events']/x['N']) for (b,g,a,k),x in sorted(agg.items()) if x['N']])
    agg=defaultdict(lambda:Counter())
    for r in v.rows(O.parents[2]/'new/flight_d81/results/per_flight_3.csv'):
        if r['arm']=='F':agg[r['panel'],r['bank'],r['cadence']].update(n=1,N=int(r['eligible']),T=float(r['effective']),events=int(r['events']))
    table(res/'historical_flight_banks.csv',[dict(panel=g,bank=b,cadence=c,flights=x['n'],N=x['N'],T=x['T']/x['N'],R=100*x['events']/x['N']) for (g,b,c),x in sorted(agg.items())])
def pack(label,files,counts):
    target=base/(label+'.tar.gz');tmp=target.with_suffix('.pending')
    files=sorted(set(f for f in files if f.is_file() and not f.is_symlink()))
    entries={str(f.relative_to(base)):sha(f) for f in files}
    manifest=''.join(h+'  '+name+'\n' for name,h in entries.items()).encode()
    with tarfile.open(tmp,'w:gz',compresslevel=2) as tf:
        for f in files:tf.add(f,arcname=str(f.relative_to(base)),recursive=False)
        info=tarfile.TarInfo('SHA256SUMS');info.size=len(manifest);tf.addfile(info,io.BytesIO(manifest))
    with tarfile.open(tmp,'r:gz') as tf:
        received={}
        for member in tf:
            assert member.isfile() and not member.name.startswith('/') and '..' not in PurePosixPath(member.name).parts
            with tf.extractfile(member) as z:
                if member.name=='SHA256SUMS':assert z.read()==manifest;continue
                if member.name in counts:
                    b=z.read();assert len(list(csv.DictReader(io.StringIO(b.decode('utf8')))))==counts[member.name]
                    h=hashlib.sha256(b).hexdigest()
                else:
                    obj=hashlib.sha256()
                    while buf:=z.read(2**20):obj.update(buf)
                    h=obj.hexdigest()
                assert member.name not in received;received[member.name]=h
        assert received==entries and set(counts)<=set(entries) and tf.getmember('SHA256SUMS')
    tmp.replace(target)
    return dict(name=target.name,sha256=sha(target),files=len(entries),bytes=target.stat().st_size,row_counts=counts,stream_extraction_verified=True)
def finish():
    outcome,tests,bad=assess()
    figures(outcome);historical();report(outcome,tests,bad)
    for f in ['fixed_summary','fixed_pairs','flight_summary','flight_pairs','matching','choices','main_tests']:
        assert len(csvrows(f))>0,f
    counts={'results/main_tests.csv':6,'results/TEST_summary.csv':84,'results/pairs.csv':72,'results/choices.csv':42,
        'results/fixed_summary.csv':120,'results/fixed_pairs.csv':110,'results/flight_summary.csv':12,'results/flight_pairs.csv':8}
    extras={'results/fixed_seed.csv':23040,'results/flight_units.csv':1194,'results/flight_days.csv':150,'results/dev_edf.csv':168,'results/cal_audit.csv':1920}
    for k,n in {**counts,**extras}.items():assert len(v.rows(base/k))==n,k
    frozen={'root':str(base),'python':sys.version,'platform':platform.platform(),'versions':{k:importlib.metadata.version(k) for k in ['numpy','scipy','pandas','matplotlib','joblib','scikit-learn']},
        'environment':{k:os.environ.get(k) for k in ['MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','CUDA_VISIBLE_DEVICES','OMP_NUM_THREADS','NUMEXPR_NUM_THREADS','NPY_DISABLE_CPU_FEATURES']}}
    save(cfg/'environment.json',frozen)
    atomictext('REPRODUCE.md','''# E6 CPU reproduction

The archived tables and tests can be inspected without the historical repository. For full replay, use the original server paths in planning/inputs.csv and the read-only run02 Python environment. No credentials, trained weights, raw bank or real flight files are included. Check SHA256SUMS inside each extracted bundle. Keep the two bundles separate.

In an isolated replica at /data/E6_reuse_cpu create directories with `mkdir -p logs cache/{tmp,mpl,world_cache,dev} archive planning/{tmp,cache} results tables figures`. Use `bash start.sh` to start or resume the foreground controller as a detached job. Use `bash status.sh` for progress. All stages inherit one file lock. Never remove a running lock. Historical world paths are verified against the signed design. Compare tables and decisions, not tar timestamps.

The controller reconstructs the donor pool from the isolated FIT inputs. For an independent replay in a clean replica retain the signed inputs, planning, code and scripts. Move the replica's generated config, design lock files and cache to a separate verification directory before re-running to regenerate and compare the design. Never alter the original run. Per-window NPZ files contain raw deadlines, common lifetimes, source weights, indices, mismatch codes, groups and center hashes. Use allow_pickle=False. Machine counts and methods are specified in design.lock.json. The EL/L/E/0 results in historical_only.csv are prior evidence only. No independently trained SEL tree was found.
''')
    # Keep a static copy of the progress evidence so the active append-only log never changes inside an archive.
    v.write(res/'resource_log.txt',(base/'logs/status').read_bytes())
    overview=['REPORT_CN.md','E6_VALIDATION_PLAN_CN.md','design.lock.json','design.lock.sha256','REPRODUCE.md']
    paper=[base/s for s in overview]+list((base/'tables').glob('*.tex'))+list((base/'figures').glob('*.*'))
    paper+=[x for x in res.glob('*.csv') if x.name not in ['fixed_seed.csv','tune_open.csv','tune_edf.csv','flight_units.csv','flight_days.csv','cal_audit.csv','cal_matching.csv','matching_seed.csv','dev_open.csv','dev_edf.csv'] and not x.name.endswith('_seeds.csv')]
    repro=paper+list(base.glob('*.sh'))+list((base/'code').glob('*.py'))+list(cfg.glob('*'))+list(res.glob('*'))+list(here.glob('**/*'))
    repro+=[x for x in (cache/'fixed').glob('*') if x.suffix in ('.npz','.json')]
    repro+=[x for phase in ['CHECK','TEST','TUNE'] for x in (cache/phase).glob('*-OPEN.npz')]
    log('archive verification started')
    a=pack('E6_paper',paper,counts);b=pack('E6_repro',repro,{**counts,**extras})
    save(base/'archive/verification.json',dict(packages=[a,b],design=sha(base/'design.lock.json'),missing=['CQR-SEL','DQ-SEL'],failed=len(bad)))
    atomictext('SHA256SUMS',''.join(x['sha256']+'  '+x['name']+'\n' for x in [a,b]))
    for x in (a,b):assert sha(base/x['name'])==x['sha256']
    log('verified both archives','tree SEL unavailable',len(bad),'unqualified configurations')
if __name__=='__main__':finish()
