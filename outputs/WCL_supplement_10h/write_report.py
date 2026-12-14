from pathlib import Path
import json,hashlib,os,tarfile
import pandas as pd
d=Path(__file__).resolve().parent
os.chdir(d)
info=json.load(open('accepted.json'))
assert info['logical']==66048 and info['physical']==62592
pairs=pd.read_csv('pairs.csv');trees=pd.read_csv('tree.csv');sched=pd.read_csv('schedule.csv')
p=pairs[pairs['sample']=='ALL192']
q=sched[sched['sample']=='ALL192']
t=trees[trees['sample']=='ALL192']
text=['# 补充验证与主线证据','','用户追加的探索性研究，独立于原 12 项复合检验。全部 66,048 个补测逻辑键已对账，其中 62,592 个物理任务、3,456 个同配置引用。使用原冻结的 192 对母种子，不新增训练或重新选点。','','原前 48 对和后 144 对分别列为 NEST48、TAIL144。ALL192 包含这两部分，不能计作又一次独立重复。差值区间为 10,000 次配对整簇重采样的未调整 95% 基本法区间。资格与不确定标记分别保存。','','## 双源在同中心下的增量','','在双源中心固定时，完整期限头与纯本机 SL 比较识别外库的条件增量，与纯外库 SE 比较识别本机信息的条件增量。下表为原解析头的预算迁移差值 F 减单源。风险以百分点计，时间以秒计，交付以 Mbps 计。','','|场景|预算|比较|OPEN 风险差|OPEN 时间差|EDF 交付差|','|---|---:|---|---:|---:|---:|']
def display(v):
 if int(v.uncertain):return f'{v.estimate:.3f}（不确定）'
 return f'{v.estimate:.3f} [{v.low:.3f}, {v.high:.3f}]'
for (g,b,c),a in p[p.contrast.str.startswith('X_BUDGET')].groupby(['panel','budget','contrast']):
 vals=[display(a[(a['mode']==m)&(a.metric==k)].iloc[0]) for m,k in [('OPEN','risk_pp'),('OPEN','T_s'),('EDF','mbps')]]
 text.append(f'|{g}|{b}|{c.split()[-1]}|'+'|'.join(vals)+'|')
text+=['','## 树模型同中心机制','','下列为双源树减单源树的 OPEN 有效时间差。两种输出共用同一组树，不能视作两次独立重复。资格未通过的比较仅作诊断。','']
for r in t[(t.metric=='T_s')&t.contrast.isin(['EL-L','EL-E'])&(t['mode']=='OPEN')].itertuples():
 text.append(f"- {r.panel} {r.head} {r.contrast} 为 {display(r)} 秒，开发资格{'通过' if r.dev_ok else '未通过'}。")
text+=['','## 调度交叉','','正值表示 F 在相同定位序列下交付更多。sF 为 F 产生的序列，sAlt 为相应单源头产生的序列。交互量不能解释成因果份额。','']
for (g,a),z in q.groupby(['panel','alternative']):
 v=[display(z[z.term==k].iloc[0]) for k in ['fixed_sF','fixed_sAlt','interaction']]
 text.append(f'- {g} F−{a} 在 sF 为 {v[0]} Mbps，在 sAlt 为 {v[1]} Mbps。EDF 减 RR 的交互差为 {v[2]} Mbps。')
text+=['','## 迁移和失败条件','','以下按 1.5% 风险上界和退化标志清点已测部署策略。相同的策略若出现在不同实验格，按逻辑格列示。','']
a=pd.read_csv('summary.csv');a=a[(a['sample']=='ALL192')&(a.metric=='risk_pp')]
for b,z in a.groupby('block'):
 text.append(f"- {b} 的 {len(z)} 格中，上界不超过 1.5% 且非退化的有 {((z.upper<=1.5)&(z.uncertain==0)).sum()} 格，不确定 {z.uncertain.sum()} 格，开发资格不满足 {(z.qualified==0).sum()} 格。")
text+=['','具体数值见 summary.csv、pairs.csv、tree.csv、schedule.csv。分叉是合成压力条件，不能等同于自然场景。控制变量见 matrix.csv。日回放及主检验独立见原报告。']
Path('REPORT.md').write_text('\n'.join(text)+'\n')
files=['REPORT.md','SUPPLEMENT.md','registration.json','matrix.csv','run_lock.json','accepted.json','summary.csv','pairs.csv','tree.csv','schedule.csv','supplemental.py','plan_extra.py','register.py','extra_stats.py','write_report.py','launch','supervisor']
with tarfile.open('summary.tar.gz','w:gz') as tar:
 for f in files:tar.add(f)
with open('SHA256SUMS.tmp','w') as fp:
 for f in [Path(k) for k in files+['summary.tar.gz','logical.csv']]+sorted(Path('shards').rglob('*')):
  if f.is_file():
   with f.open('rb') as src:print(hashlib.file_digest(src,'sha256').hexdigest(),f,file=fp)
Path('SHA256SUMS.tmp').replace('SHA256SUMS')
