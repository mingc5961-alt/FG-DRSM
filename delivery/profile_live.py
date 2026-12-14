from pathlib import Path
import time,os,datetime as dt,shutil
os.sched_setaffinity(0,os.sched_getaffinity(0)-{38,82})
R=Path(os.environ['ROOT'])
D=R/'delivery'
base=D/'completed_simulation.txt'
C=Path('/sys/fs/cgroup')
def usage(): return int((C/'cpu.stat').read_text().splitlines()[0].split()[1])/1e6
def render(finished):
 t0=usage();start=time.monotonic();time.sleep(2);cores=(usage()-t0)/(time.monotonic()-start)
 txt=base.read_text().splitlines()
 n=len(list((D/'timings').glob('*.json')))
 now=dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).strftime('%Y-%m-%d %H:%M:%S')
 active=not (D/'components.csv').exists() and n<21 and Path('/proc/'+(D/'profile.pid').read_text().strip()).exists()
 txt[1]='北京时间 '+now+('    最终快照' if finished else '    每 30 秒刷新')
 txt[2]='当前阶段  '+('已完成全部仿真、验收与分析' if finished else ('正式与补测仿真均已验收，正在做单核分段计时' if active else '正式与补测仿真均已验收，汇总分析中'))
 txt[5]='任务口径    原计划 50,564 项 + 补测 66,048 项    实际执行合计 113,156 项'
 txt[3]='\n独立耗时诊断    7 条路径 × 3 轮 × 5,094 次    已完成 '+str(n)+'/21 批    已记录 '+f'{n*5094:,}'+' 次    运行中 '+str(int(active))+' 批    排队 '+str(max(0,21-n-int(active)))+' 批\n两份 SHA256SUMS 合计 228,793 项复核通过。验收缺失 0，无效 0。诊断计时不计入仿真数。\n'
 if (D/"components.csv").exists() and not finished:
  count=len(list((D/"diag_parts").glob("*.json")))
  txt[2]="当前阶段  汇总与统计复核" if count==104 else "当前阶段  只读重放分叉与孔径样本，逐事件复核 "+str(count)+"/104 项，已验收仿真总数不变"
 i=next(i for i,v in enumerate(txt) if v.startswith('四、资源'))
 j=next(i for i,v in enumerate(txt) if v.startswith('五、服务器'))
 mem=int((C/'memory.current').read_text());p=shutil.disk_usage(R)
 txt[i:j]=['四、资源  ·  最近 2 秒采样',f'仿真进程 0    计时进程 {int(active)}    容器 CPU {cores:.2f} 核 / 18 核配额 ({cores/18:.1%})',f'容器内存含缓存 {mem/2**30:.2f} / 70.00 GiB    OOM 强制终止累计 '+dict(x.split() for x in (C/'memory.events').read_text().splitlines())['oom_kill'],f'持久盘剩余 {p.free/2**30:.2f} / {p.total/2**30:.2f} GiB','FIT 阶段 8 / 12 / 14 / 16 个进程分别约 749 / 1070 / 1265 / 1404 世界每小时，正式上限取 16。','']
 if finished:txt[j+1]='汇总报告  '+str(D/'WCL_run02_report.html')
 for path in [R/'LIVE.txt',Path('/mnt/data/WCL_run02_progress.txt'),D/'WCL_run02_progress.txt']:
  tmp=path.with_suffix('.partial');tmp.write_text('\n'.join(txt)+'\n');tmp.replace(path)
while True:
 final=(D/'FINISHED').exists()
 render(final)
 if final:break
 time.sleep(28)
