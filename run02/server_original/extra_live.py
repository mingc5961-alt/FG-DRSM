from pathlib import Path
import os,json,hashlib,csv
S=Path(os.environ['ROOT'])/'outputs/WCL_supplement_10h'
with (S/'matrix.csv').open() as f:matrix=list(csv.DictReader(f))
v=hashlib.sha256((S/'run_lock.json').read_bytes()).hexdigest()
def show(add,primary_done,speed,pp,labels):
 stage=(S/'stage').read_text().strip()
 st=json.loads((S/'status.json').read_text()) if (S/'status.json').exists() else {}
 name={'WAIT':'等待原计划归档','SIM':'补充仿真','VERIFY':'核验和分析','REPORT':'报告和归档','COMPLETE':'完成'}[stage]
 parts={}
 for f in (S/'shards'/v).glob('X*'):
  names=set(os.listdir(f));parts[f.name]=sum(a.endswith('.json') and a[:-5]+'.zst' in names for a in names)
 logical=sum(parts.get(r['physical'],0) for r in matrix);n=sum(parts.values())
 busy=sum(i in speed and speed[i]>.1 and 'supplemental.py' in labels.get(pp[i],'') and 'supplemental.py' in labels.get(i,'') for i in labels)
 running=min(busy,62592-n)
 queue=62592-n-running if stage=='SIM' and st else 0
 add('')
 add('五、后加探索性补测  ·  单独登记，原确认矩阵保持不变')
 add(f"阶段 {name}    PID {(S/'worker.pid').read_text().strip()}    时间目标 北京时间 12 月 14 日 08:42 左右")
 add(f'原计划加补测共 116,612 个逻辑键    已落盘 {logical+primary_done:,}    未完成 {116612-logical-primary_done:,}    进度 {(logical+primary_done)/116612:.2%}')
 add(f'补测单列 66,048 键    实际新增 62,592 次    完全相同配置共用 3,456 份，已有 {logical-n:,} 份可引用')
 add(f'补测实际仿真    已落盘 {n:,}    运行中 {running}    排队 {queue:,}    等待前置条件 {62592-n-running-queue:,}    未完成 {62592-n:,}')
 if st.get('per_h') and stage=='SIM':add(f"补测吞吐 {st['per_h']:,.0f} 项/小时    按已完成任务均速估计还需 {st.get('eta_h',0):.2f} 小时，后续任务成本不同")
 add('以下分类为逻辑键数，含配置复用。每行显示已落实 / 总量。')
 for k,title in [('B2','机制、公式和受限树扩展至 192 对'),('B3','时延与孔径扩展至 192 对'),('B4','预算、门限与扰动扩展至 192 对'),('X_BUDGET','单源预算迁移'),('X_SHIFT','单源转弯与噪声'),('X_FORK','单源分叉与错向库'),('X_TIME','单源统一 8 ms'),('X_RR','单源轮转调度'),('X_CROSS','单源双向交叉回放')]:
  vals=[r for r in matrix if r['block'].startswith(k)]
  add(f"{k:<10} {sum(parts.get(r['physical'],0) for r in vals):>7,} / {sum(int(r['n']) for r in vals):>7,}    {title}")
 add('补测目录 '+str(S))
