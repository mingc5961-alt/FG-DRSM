#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
python - <<'PY'
from pathlib import Path
import csv,json,collections,datetime
names=['仿真同中心期限','九系统 RR 与 EDF','零时延 RR','预算与风险扫描','负载与延迟','感知耦合及恢复','孔径与 MCS','库失配与分布漂移','来源消融','公式敏感性','跨域倍率迁移','实飞几何','实飞链路模型','实飞来源消融']
r=list(csv.DictReader(open('plan/matrix.csv',encoding='utf-8-sig')))
times={a['budget']:float(a['cpu_s']) for a in csv.DictReader(open('timing.csv'))}
fields=['实验块','类型','配置数','任务数','仿真固定前缀','闭环世界','实飞日键','闭环预排定位机会','方法','仿真参考核时']
out=[]
for g,name in zip(dict.fromkeys(a['block'] for a in r),names,strict=True):
 a=[t for t in r if t['block']==g]
 counts=collections.Counter()
 for t in a:counts[t['unit']]+=int(t['n_units'])
 hrs=sum(times.get(t['budget'],0)*int(t['n_units']) for t in a)/3600
 out.append([g,name,len(a),sum(counts.values()),counts['paired_seed_prefix_set'],counts['paired_seed_policy_world'],counts['logged_day_nominal'],sum(int(t['n_units'])*int(t['budget']) for t in a if t['mode']=='CLOSED'),'/'.join(sorted(set(t['method'] for t in a))),round(hrs,2) if hrs else '另计'])
sums=[sum(v[j] for v in out) for j in range(2,8)]
assert sums==[1140,56222,10656,43008,2558,45797760]
out.append(['总计','全部',*sums,'9 种',136.15])
with open('experiment_inventory.csv','w',encoding='utf-8-sig') as f:
 w=csv.writer(f);w.writerow(fields);w.writerows(out)
with open('experiment_inventory.md','w') as f:
 print('# WCL 验证矩阵和并行安排\n',file=f)
 print('主确认含 192 个配对母种子。压力测试使用同一批中的前 48 个。AMOV 的 181 航次分布在 17 日，IDF 的 18 份日志分布在 8 日。任务键数量不能作为独立样本数。\n',file=f)
 for v in [fields,['---']*len(fields),*out]:print('| '+' | '.join(map(str,v))+' |',file=f)
 print('\n## 开发批次另计\n',file=f)
 print('- 32 个拟合种子生成 64 个场景世界。24 对训练，8 对校准。\n- 九种方法各 3 轮，每轮 5,094 笔。合计 137,538 笔完整调用，另有 Q 分项计时 5,094 笔。\n- 六档预算计时与 64 个开发探测任务。\n- 64 个调参种子形成 2,048 个分片。每片一组共同历史，九个独立 EDF 倍率。\n- 独立校准检查 64 个母种子，共 2,688 片，每片共同历史和 EDF 各一组。',file=f)
 print('\n## 并行与估时\n\nCPU 配额为 40 核。使用逻辑 CPU 0 至 39，对应 40 个不同物理核。每个工作进程只用一个数值计算线程。保留 153 个扩容前的调参分片。\n\n表中仿真核时按 R16 拟合种子 9613000、F、零延迟 EDF、已缓存世界分预算外推。136.15 核时除以 40 为约 3.40 小时，不含调参、校准、实飞、世界生成、并行损耗及汇总。实际耗时以流水为准。',file=f)
PY
