import csv,datetime as dt,fcntl,json,os,shutil,time,traceback
from collections import Counter,defaultdict
from pathlib import Path
R=Path(os.environ['ROOT']);D=Path(os.environ['OUT']);P=D/'locked_plan';C=Path('/sys/fs/cgroup')
fd=open(R/'progress.lock','w');fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
os.sched_setaffinity(0,os.sched_getaffinity(0)-{38,82})
def read(f):return json.loads(f.read_bytes())
def rows(f):
 with f.open() as fp:return list(csv.DictReader(fp))
def pid(f):return int((R/f).read_text().strip())
def fmt(n):return f'{n:,}'
def gib(n):return f'{n/2**30:.2f}'
from extra_live import show,S
def proc():
 root=pid('main.pid');pp={};cpu={};labels={}
 for f in Path('/proc').glob('[0-9]*/stat'):
  try:
   s=f.read_text().rsplit(')',1)[1].split();i=int(f.parent.name)
   pp[i]=int(s[1]);cpu[i]=(int(s[11])+int(s[12]))/os.sysconf('SC_CLK_TCK')
  except (FileNotFoundError,ProcessLookupError,PermissionError):pass
 ids={root,int((S/'worker.pid').read_text())}&set(cpu)
 while True:
  add={i for i in pp if pp[i] in ids}-ids
  if not add:break
  ids.update(add)
 for i in ids:
  try:labels[i]=Path(f'/proc/{i}/cmdline').read_bytes().decode().replace('\0',' ')
  except OSError:labels[i]=''
 return {i:cpu[i] for i in ids},pp,labels
def usage():return int((C/'cpu.stat').read_text().splitlines()[0].split()[1])/1e6
def pss(i):
 try:return int(next(s.split()[1] for s in Path(f'/proc/{i}/smaps_rollup').read_text().splitlines() if s.startswith('Pss:')))*1024
 except (OSError,StopIteration):return 0
def disk(path):
 a=shutil.disk_usage(path);return f'可用 {gib(a.free)} / {gib(a.total)} GiB，已用 {100*a.used/a.total:.1f}%'
def hours(h):
 m=round(h*60);return f'{m//60} 小时 {m%60} 分'
names={'TUNE_OPEN':'开发 · 固定历史调参','TUNE_EDF':'开发 · 按需闭环调参','CHECK':'独立核查','R0_FIX':'旧错族修复','R0_CONTROL':'等规模对照库','B1_MAIN':'主验证','B2_SOURCE':'来源干预','B2_MASK':'权重与单源','B2_FORM':'公式独立选点','B2_FIXED':'公式固定倍率','B2_TREE':'受限树消融','B3_CROSS':'交叉回放','B3_TIME':'统一时延','B3_WIDTH':'孔径校准','B3_SWAP':'直接替换孔径','B4_BUDGET':'预算迁移','B4_RETUNE':'433 重新校准','B4_GATE':'门限干预','B4_SPAN':'固定间隔','B4_SHIFT':'扰动迁移','B4_FORK':'合成分叉','B5_FLIGHT':'实飞日志回放'}
cells=rows(P/'matrix.csv')+rows(P/'development.csv')
block={r['cell']:('TUNE_'+r['mode'] if r['block']=='TUNE' else r['block']) for r in cells}
base=Counter()
for r in cells:
 b=block[r['cell']]
 if b!='TUNE_EDF':base[b]+=int(r['n'])
assert sum(base.values())==45060
def totals():
 total=base.copy();pruned=0;ready=False
 for f in sorted((D/'gate').glob('[0-9]*/selection.json')):
  m=read(f);total['TUNE_EDF']+=m['requested'];pruned=m['pruned_edf'];ready=m['ready']
 done=Counter()
 for name,types in [('tune_lock',['TUNE_OPEN','TUNE_EDF']),('check_lock',['CHECK']),('final_lock',[])]:
  f=D/(name+'.json')
  if not f.exists():continue
  import hashlib
  v=hashlib.sha256(f.read_bytes()).hexdigest()
  for d in (D/'shards'/v).glob('*'):
   if d.name not in block:continue
   b=block[d.name]
   if types and b not in types:continue
   files={x.name for x in os.scandir(d)}
   done[b]+=sum(x.endswith('.json') and x[:-5]+'.zst' in files for x in files)
 return total,done,pruned,ready
def output():
 stage=(R/'stage').read_text().strip()
 a,_,_=proc();u=usage();t=time.monotonic();time.sleep(2)
 z,pp,labels=proc();secs=time.monotonic()-t;quot=18.
 speed={i:(z[i]-a[i])/secs for i in z if i in a};cores=sum(speed.values());load=(usage()-u)/secs
 p=sum(pss(i) for i in z);now=dt.datetime.now(dt.timezone(dt.timedelta(hours=8)))
 curr=int((C/'memory.current').read_text());limit=int((C/'memory.max').read_text());mem=dict(x.split() for x in (C/'memory.stat').read_text().splitlines());resident=curr-int(mem['inactive_file'])
 bench=D/'benchmark';times=[len(list(bench.glob(f'{j}-*.json'))) for j in range(3)];n=sum(times)
 active=any('benchmark.py' in x for x in labels.values()) and n<108
 st=read(D/'status.json') if (D/'status.json').exists() else {}
 step=st.get('stage','准备基础世界') if stage=='RUN' else stage
 total,done,pruned,ready=totals()
 if stage=='RUN':
  for stagefile,target,split in [('choices','worlds_CHECK','CHECK'),('check_groups','worlds_OLD','OLD'),('final_lock','worlds_TEST','TEST')]:
   if (D/(stagefile+('.csv' if stagefile=='check_groups' else '.json'))).exists() and not (D/(target+'.json')).exists():
    seeds=read(P/'design.json')['seeds'][split]
    nw=sum((D/'code/world_cache'/f'physical-v1-{s}-{g}.json').exists() for s in seeds for g in ['R16','M8'])
    step=f'{split} 世界准备 {nw}/{2*len(seeds)}'
    st={}
 cur='TUNE_EDF' if step.startswith('TUNE_EDF') else step
 running=queued=0
 workers=[i for i in z if 'pipeline.py' in labels.get(i,'') and 'pipeline.py' in labels.get(pp[i],'')]
 if stage=='RUN' and st and (D/'status.json').stat().st_mtime>time.time()-120:
  outstanding=min(st['total']-st['done'],sum(total[b]-done[b] for b in names if b==cur or b.startswith(cur+'_')))
  running=min(max(0,outstanding),sum(speed.get(i,0)>.1 for i in workers))
  queued=max(0,outstanding-running)
 count=sum(total.values());complete=sum(done.values());remain=count-complete
 txt=[];add=txt.append
 add('FG-DSRM  ·  WCL run02 v2  |  实验进度')
 add('北京时间 '+now.strftime('%Y-%m-%d %H:%M:%S')+'    约每 30 秒刷新    '+('后台调度存活' if z else ('原计划及补测均已完成' if (S/'stage').read_text().strip()=='COMPLETE' else '已结束或需检查进程')))
 add('当前阶段  '+{'BENCHMARK':'单核时延重测','ACCEPT':'验收与统计','ARCHIVE':'打包','COMPLETE':'原计划已完成，补测状态见第五节'}.get(step,step)+'    原计划调度 PID '+str(pid('main.pid')))
 add('')
 add('一、原计划正式实验  ·  按任务键计数，不含准备和单核计时')
 add(f'固定任务 45,060    已释放 EDF 候选 {fmt(total["TUNE_EDF"])}    历史条件追加 0')
 add(f'当前已确定 {fmt(count)}    已落盘 {fmt(complete)}    运行中 {running}    已排队 {fmt(queued)}')
 add(f'等待前置条件 {fmt(max(0,remain-running-queued))}    未完成合计 {fmt(remain)}    当前阶段失败尝试 {sum(st.get("failed",{}).values())}')
 add(f'原计划总量 {fmt(count)}    整体进度 {complete/count:.2%}    剩余 {fmt(remain)}' if ready else f'预计最终总量 {fmt(max(49924,count))} 至 {fmt(88836-pruned)}，未完成 {fmt(max(49924,count)-complete)} 至 {fmt(88836-pruned-complete)}。')
 add(f'按需 EDF 候选池 43,776    已剪枝 {fmt(pruned)}    尚未判定 {fmt(43776-total["TUNE_EDF"]-pruned)}。未释放候选不计入队列。')
 if stage=='BENCHMARK':add('正式调参尚未开始。计时结束后自动准备 TUNE 世界，CHECK 和最终冻结完成后进入评估。')
 if stage=='RUN' and st:add(f'当前调度阶段 {step}    阶段吞吐 {st.get("per_h",0):,.1f} 项/小时    阶段预计剩余 '+(hours(st['eta_h']) if st.get('eta_h') else '估算中'))
 add('运行数按最近 2 秒活跃计算进程估计，排队数为已放行且尚未执行的任务。落盘数按当前冻结版本的回执与事件文件配对统计，最终以验收为准。')
 add('')
 add('二、准备、复现与计时  ·  单独计数')
 add('交接包 25/25    run01 155/155    历史冻结 49/49、128/128    旧回执 56,222/56,222')
 add('跨机复现 64/64，54,336 条定位事件一致    旧树纠错 640/640 前缀，9 个倍率无变更')
 add('受限树 3/3    新 FIT 64/64 世界    冒烟 181/181    FIT 并发实测 8/12/14/16，选用 16')
 add(f'单核计时  已完成 {n}/108 批 ({n/108:.1%})    正在计时 {int(active)} 批    排队 {108-n-int(active) if active else 0} 批    未完成 {108-n} 批')
 add(f'已保存 {fmt(n*5094)} / 550,152 次调用    剩余 {fmt((108-n)*5094)} 次（含在途批次）')
 add('正序、逆序、循环平移三轮    '+'    '.join(f'第{i+1}轮 {v}/36' for i,v in enumerate(times)))
 if active and n:
  lock=read(D/'timing_lock.json');arms=lock['config']['arms'];order=arms+arms[::-1]+arms[12:]+arms[:12]
  elapsed=time.time()-(D/'timing_lock.json').stat().st_mtime
  add(f'当前路径 {order[n]}    绑定 CPU {lock["config"]["core"]}    计时预计剩余 '+hours(elapsed*(108-n)/n/3600))
 add('')
 add('三、分类明细  ·  任务数 / 已落盘 / 未完成')
 for b,name in names.items():add(f'{b:<12} {fmt(total[b]):>7} / {fmt(done[b]):>7} / {fmt(total[b]-done[b]):>7}    {name}')
 add('评估合计 30,468 项。主验证每场景 192 个配对母种子，机制诊断取前 48 对。TUNE 和 CHECK 各 64 对。')
 add('')
 add('四、资源  ·  最近 2 秒采样')
 add(f'项目 CPU {cores:.2f} 核 / 18 核配额 ({cores/quot:.1%})    容器总 CPU {load:.2f} 核 ({load/quot:.1%})')
 if active:add('计时阶段仅用单核，约占总配额 5.6%，其余实验计算已暂停。')
 add(f'项目进程 PSS 合计 {gib(p)} GiB    容器内存 {gib(curr)} / {gib(limit)} GiB ({curr/limit:.1%}，含缓存)')
 add(f'扣除不活跃文件缓存后约 {gib(resident)} GiB    OOM 强制终止累计 '+dict(x.split() for x in (C/'memory.events').read_text().splitlines())['oom_kill'])
 add('持久盘 '+disk(R));add('系统盘 '+disk('/root'))
 show(add,complete,speed,pp,labels);add('');add('六、服务器入口');add('实时查看  watch -n 30 cat '+str(R/'LIVE.txt'));add('查看日志  tail -n 20 '+str(R/'main.log'));add('运行状态  '+str(R/'status'));add('原计划中断续跑  '+str(R/'start'));add('补测中断续跑  '+str(S/'launch'));add('结果目录  '+str(D))
 if stage=='COMPLETE':
  txt[2]='当前阶段  '+{'SIM':'补充仿真','VERIFY':'补测核验和分析','REPORT':'补测报告和归档','COMPLETE':'原计划与补测已完成','WAIT':'等待补测'}.get((S/'stage').read_text().strip(),'检查日志')+'    补测调度 PID '+(S/'worker.pid').read_text().strip()
  i=next(i for i,x in enumerate(txt) if x.startswith('五、后加'))
  j=next(i for i,x in enumerate(txt) if x.startswith('六、服务器'))
  txt=txt[:4]+[txt[i].replace('五、','')]+txt[i+1:j]+txt[4:i]+[txt[j].replace('六、','五、')]+txt[j+1:]
 for dest in [R/'LIVE.txt',Path('/mnt/data/WCL_run02_progress.txt')]:
  tmp=dest.with_suffix('.partial');tmp.write_text('\n'.join(txt)+'\n');tmp.replace(dest)
while True:
 try:output()
 except Exception:traceback.print_exc()
 time.sleep(28)
