"""Paired mother-seed inference. The original Holm family is never modified."""
from runner import *
from collections import defaultdict
import math
def weights(n):
 rng=np.random.default_rng(20261213)
 return np.stack([np.bincount(t,minlength=n) for t in rng.integers(0,n,(10000,n))])
def upper(theta,boot):
 return float(theta-np.quantile(boot-theta,.05)),bool(np.ptp(boot)<1e-14 or not np.isfinite(boot).all())
def check_results(tasks):
 w=weights(64);rows=[]
 for t in tasks:
  r=receipt(t)
  rows.append(dict(r['scores'][0],mbps=r['summary']['mbps']))
 assert len(rows)==256
 parts=[]
 for key,z in v.pd.DataFrame(rows).groupby(['scale_key','panel','mode']):
  z=z.sort_values('seed');assert z.seed.tolist()==design['seeds']['CHECK']
  r=z.events.sum()/z.issued.sum()
  boot=(w@z.events.to_numpy())/(w@z.issued.to_numpy())
  up,bad=upper(r,boot)
  parts.append(dict(zip(['scale_key','panel','mode'],key),risk=r,upper95=up,uncertain=int(bad),passed=int(not bad and up<=.015),events=z.events.sum(),issued=z.issued.sum(),n=64))
 assert len(parts)==4
 v.table(RES/'check.csv',rows);v.table(RES/'check_groups.csv',parts)
 return {k.split('.')[0]:int(all(x['passed'] for x in parts if x['scale_key']==k)) for k in design['calibration_points']}
def replay_audit(j,r):
 a=r['summary']
 ev=v.json.loads(zstandard.ZstdDecompressor().decompress(files(j)[1].read_bytes()))
 assert a['prefix_hash']==v.digest([x['input_sha'] for x in ev])
 assert a['centers']==v.digest([x['center'] for x in ev])
 assert a['uid_hash']==v.digest([x['uid'] for x in ev])
 assert a['hold_hash']==v.digest([x['d'] for x in ev])
 assert all(x['delay']==j['seconds'] and x['queue']==0 and x['pair']==[32,32] for x in ev)
 scale=1. if j['factor']=='RAW_ONCE' else j['factor']
 expires=np.zeros(16);origin=np.zeros(16);pending=deque()
 for i,(x,start) in enumerate(zip(ev,v.sensing_starts(849),strict=True)):
  assert x['t']==start+v.p.closed.COST and x['d']==heads.duration(x['raw'],scale)
  assert ('L' in x)==(i<803)
  while pending and pending[0][0]<=start+1e-12:
   _,u,anchor,d=pending.popleft();expires[u]=anchor+d;origin[u]=anchor
  uid=i%16 if i<16 or j['mode']=='OPEN' else int(np.lexsort((np.arange(16),origin,expires))[0])
  assert uid==x['uid']
  pending.append((x['t']+x['delay'],uid,x['t'],x['d']))
 y=np.array([x['L'] for x in ev[:803]]);d=np.array([x['d'] for x in ev[:803]])
 s=simulation.summary(y,d,803)
 assert all(s[k]==a[k] for k in s)
 assert v.digest(r['scores'])==v.digest(evaluate(j,a,ev))
 if j['mode']=='EDF':
  assert abs(sum(a[k] for k in 'sensing_s switch_s recovery_data_s no_plan_s empty_s active_s'.split())-180)<1e-6
  assert len(a['users'])==16 and sum(x['fixes'] for x in a['users'])==849
  assert abs(sum(x['bits'] for x in a['users'])/180e6-a['mbps'])<1e-6
def test_tables(data):
 by=defaultdict(list)
 for x in data:by[x['panel'],x['arm']].append(x)
 assert len(by)==16
 summary=[];effects=[];w=weights(192)
 draws={}
 for (g,arm),groupdata in sorted(by.items()):
  z=sorted(groupdata,key=lambda x:int(x['seed']))
  assert [int(x['seed']) for x in z]==design['seeds']['TEST']
  assert len({float(r['scale']) for r in z})==1 and len({round(float(r['delay_s']),10) for r in z})==1
  arr=lambda k:np.array([float(r[k]) for r in z])
  assert np.all(arr('eligible')==803) and np.all(arr('issued')==803)
  vals=dict(T_s=arr('effective')/arr('eligible'),risk_pct=100*arr('events')/arr('issued'),G_Mbps=arr('mbps'),min_user_Mbps=arr('min_user'))
  draws[g,arm]={k:(t.mean(),(w@t)/192) for k,t in vals.items()}
  up,bad=upper(*draws[g,arm]['risk_pct'])
  summary.append(dict(panel=g,arm=arm,n=192,scale=float(z[0]['scale']),events=int(arr('events').sum()),issued=int(arr('issued').sum()),**{k:x.mean() for k,x in vals.items()},
   upper95_pct=up,degenerate=int(bad),min_across_all_Mbps=min(vals['min_user_Mbps']),P95_ms=arr('delay_s').mean()*1000,max_worker_pss_MiB=arr('pss').max()/2**20,
   overlap_fraction=arr('overlap').sum()/arr('intervals').sum(),over_next_start_fraction=arr('over_next_start').sum()/arr('intervals').sum(),mean_overlap_s=arr('overlap_s').mean()))
 for g in ('R16','M8'):
  for left,arm in [('C7','C6'),('F','C7'),('C4','C7')]:
   for metric,(theta,boot) in draws[g,left].items():
    u,b=draws[g,arm][metric]
    effect=theta-u;delta=boot-b-effect
    lo,hi=np.quantile(delta,[.025,.975])
    effects.append(dict(panel=g,comparison=left+' - '+arm,n=192,metric='risk_pp' if metric=='risk_pct' else metric,effect=effect,lo95=effect-hi,hi95=effect-lo,degenerate=int(np.ptp(delta)<1e-14)))
 v.table(RES/'test_by_seed.csv',data)
 v.table(RES/'test_summary.csv',summary)
 v.table(RES/'paired_effects.csv',effects)
 return summary,effects
def deliver(jobs):
 refs=v.rows(AUD/'references.csv')
 checks=[];data=[];uids=[];cpu=0
 for j in jobs:
  r=receipt(j);a=r['summary']
  replay_audit(j,r)
  cpu+=r['cpu_s']
  checks.append(dict(task_id=j['task_id'],split=j['split'],arm=j['arm'],mode=j['mode'],version=j['version'],world=j['world'],event_sha=r['event_sha'],receipt_sha=v.sha(files(j)[0]),pss=r['pss'],cpu_s=r['cpu_s'],wall_s=r['wall_s'],status='OK'))
  row=dict(task_id=j['task_id'],arm=j['arm'],panel=j['panel'],seed=j['seed'],version=j['version'],scale=j['factor'],clock=j['clock'],budget=849,
    **{k:a.get(k,'') for k in ('events','issued','eligible','effective','mbps','min_user','delay_s','prefix_hash','centers')},
    pss=r['pss'],world=j['world'],event_sha=r['event_sha'],receipt_sha=checks[-1]['receipt_sha'],source='C7_cpu_retrain_001',mode=j['mode'],T_s=a['effective']/803,risk_pct=100*a['events']/803,
    **{k:a[k] for k in ('intervals','over_next_start','overlap','overlap_s','min_gap_s')})
  if j['split']=='TEST':
   refs.append(row)
   for u in a['users']:uids.append(dict(task_id=j['task_id'],uid=u['uid'],mbps=u['bits']/180e6,fixes=u['fixes'],bits=u['bits']))
  data.append(dict(row,split=j['split']))
 assert len(refs)==3072 and len(uids)==6144
 assert len(set(x['task_id'] for x in refs))==3072
 assert all(x['world']==worlds[v.worldfile(x['panel'],int(x['seed'])).name]['sha'] for x in refs)
 summary,effects=test_tables(refs)
 v.table(RES/'acceptance.csv',checks)
 v.table(RES/'jobs.csv',data)
 v.table(RES/'test_by_uid.csv',uids)
 choices=v.read(RES/'choice_lock.json');lock=v.read(RES/'test_lock.json')
 k=choices['k']
 counts=Counter(j['split']+'_'+j['mode'] for j in jobs)
 assert counts=={'TUNE_OPEN':128,'TUNE_EDF':128*k,'CHECK_OPEN':128,'CHECK_EDF':128,'TEST_EDF':384}
 assert len(jobs)==768+128*k
 assert len(v.rows(RES/'tune_scores.csv'))==1152+128*k and choices['pruned']+128*k==1152
 accept=dict(actual=len(jobs),counts=counts,k=k,pruned=choices['pruned'],tune_ok=lock['tune_ok'],check_ok=lock['check_ok'],missing=0,duplicates=0,invalid=0,old_refs=2688,benchmark=15282,
   failures=len(list((RES/'failures').glob('*.json'))),quarantines=len(list((RES/'quarantine').glob('*'))),cpu_hours=cpu/3600,utc=v.now(),
   report_hashes=v.sign([*RES.glob('*.csv'),*RES.glob('*lock.json'),RES/'gate/selection.json']))

 lines=['# Chronos-2 LoRA 独立 EDF 闭环补测','',f'正式实算 {len(jobs)} 项，包含 128 项 TUNE OPEN、{128*k} 项 TUNE EDF、256 项 CHECK 和 384 项 TEST。剪枝 {choices["pruned"]} 项。原 2,688 项同种子对照只读引用。48 对仅为 192 对的前缀。','',
 '本次为事后增加的系统级对照。中心和期限同时变化，不能分离期限头的单独因果效应。未修改原 12 项 Holm 主检验。C7 采用 v6 的模拟域 LoRA 方案，由本机 CPU 复训一次。其原始微调权重未随仓库发布。C6 为此前的冻结零样本结果。仅使用本用户已付费的历史。开发至测试使用各模型独立校准和时钟，未模拟单核排队。','',
 '## 资格与时钟','']
 for arm in ('C7',):
  lines.append(f'- {arm} 倍率 {lock["scales"][arm]}，tune_ok={lock["tune_ok"][arm]}，check_ok={lock["check_ok"][arm]}，P95 为 {1000*lock["clocks"][arm]:.4f} ms。')
 lines.extend(['','未通过资格的结果保留为诊断。各格单侧上界与退化标记见 check_groups.csv。计时原始数据和各轮兄弟核负载见 benchmark。NEW_P95 只模拟延迟激活，不模拟单核排队。相邻服务重叠时不能据此声称单核实时可部署。','',
 '## 192 对 TEST','', '|场景|服务|T 秒|事件 / 签发|风险 %|单侧上界 %|G Mbps|世界内最低单机均值 Mbps|相邻重叠 %|','|---|---|---:|---:|---:|---:|---:|---:|---:|'])
 for x in summary:lines.append('|{panel}|{arm}|{T_s:.4f}|{events} / {issued}|{risk_pct:.4f}|{upper95_pct:.4f}|{G_Mbps:.3f}|{min_user_Mbps:.3f}|'.format(**x)+f'{100*x["overlap_fraction"]:.4f}|')
 lines.extend(['','## 配对差及双侧 95% 区间','','按场景用母种子配对重抽 10,000 次，随机种子 20261213，使用基本自举区间。正值代表左侧模型数值更大，风险差单位为百分点。T 是有效秒数总和除以可评期限数。','',
 '|场景|方向|指标|差|下限|上限|退化|','|---|---|---|---:|---:|---:|---:|'])
 for x in effects:lines.append('|{panel}|{comparison}|{metric}|{effect:.5f}|{lo95:.5f}|{hi95:.5f}|{degenerate}|'.format(**x))
 lines.extend(['',f'验收缺失 0，重复 0，无效 0。正式运行失败尝试 {accept["failures"]} 次，隔离回执 {accept["quarantines"]} 份。测试风险退化标记见 test_summary.csv。'])
 v.write(RES/'REPORT.md',('\n'.join(lines)+'\n').encode())
 v.save(RES/'accepted.json',accept)
