from front import *
from plots import charts,flightfig
def get(k):return pd.read_csv('results/'+k+'.csv')
def historical():
 root=Path(os.environ['H'])/'new/study/results'
 p=root/'test_index.csv'
 assert sha(p)==read('config/input_manifest.json')[str(p)]
 d=pd.read_csv(p);assert len(d)==2304 and d.status.eq('OK').all()
 d=d.rename(columns=dict(scale='alpha',issued='N',effective='T'))
 d['budget']=849;d['split']='historical';d['duration']=180;d['loaded']=d.mbps*180e6
 q=pd.read_csv(Path(os.environ['OUT'])/'evaluation.csv',low_memory=False)
 q=q[(q.block=='B1_MAIN')&q.arm.isin(cfg['arms'])].rename(columns=dict(scale='alpha',issued='N',effective='T'))
 q['duration']=180;q['loaded']=q.mbps*180e6;q['delay_ms']=q.delay_s*1000;q['budget']=849;q['split']='historical'
 x=pd.concat([d[d.arm!='F'],q])[keys+['seed','N','T','events','delay_ms','duration','loaded']]
 assert x.groupby(keys).size().eq(192).all()
 return summary(x)
def shifts(test,f,h):
 fixed={'F':.8,'CQR':.7,'K':.8,'SE':.9,'SL':1.4}
 sim=test[(test['mode']=='EDF')&(test.alpha==test.arm.map(fixed))]
 ref=h[h['mode']=='EDF']
 sh=pd.concat([sim,f[f.original],ref],ignore_index=True)
 sh['exceeds']=sh.R>1.5;sh['upper_exceeds']=sh.R_upper>1.5
 save('deployment_shift',sh)
 diff=[]
 for _,u in sh.iterrows():
  for _,v in sh[sh.arm==u.arm].iterrows():
   if u.split==v.split=='TEST' and ((u.budget==849 and v.budget==433 and u.panel==v.panel) or (u.panel=='R16' and v.panel=='M8' and u.budget==v.budget)):cross=False
   elif u.split=='historical' and v.split=='exploratory':cross=True
   else:continue
   diff.append(dict(arm=u.arm,start=f'{u.split}-{u.panel}-{u.budget}',end=f'{v.split}-{v.panel}-{v.budget}',delta_R_pp=v.R-u.R,delta_loaded=None if cross else v.G_loaded-u.G_loaded,upper=v.R_upper,violation=v.exceeds))
 save('deployment_changes',diff)
 return sim
def report():
 f=get('flight_shared_frontier');o=get('sim_open_frontier');e=get('sim_edf_frontier');t=get('TEST');h=historical()
 save('historical_frozen',h)
 sh=shifts(t,f,h)
 analyze(pd.concat([f,o,e],ignore_index=True))
 flightboot();flightfig(f)
 q=pd.concat([get('CHECK_targets'),get('TEST_targets')],ignore_index=True)
 charts(f,e,o,get('TEST_targets'),sh)
 a=get('flight_equal_risk');a['task']=a.metric
 r=pd.concat([q,a],ignore_index=True)
 save('equal_risk_throughput',r[r.task.str.startswith('G_')]);save('equal_risk_deadline',r[r.task=='T_s'])
 save('equal_throughput_risk',pd.concat([q[q.task.str.startswith('min')],get('flight_service_pairs')],ignore_index=True))
 pairs=pd.concat([get(k) for k in ['formal_pairs','flight_risk_pairs','flight_service_pairs']],ignore_index=True)
 save('paired_contrasts',pairs)
 allrows=pd.concat([h,o,e,get('CHECK'),t,f],ignore_index=True);save('summary',allrows)
 save('bootstrap_intervals',pd.concat([allrows,pairs],ignore_index=True))
 tests=get('significance_tests')
 dom=get('pareto_dominance')
 code=Path('results/regression_check.csv')
 assert len(tests)==4 and len(get('regression_check'))==12
 for lang in ['CN','EN']:
  cn=lang=='CN';lines=[]
  def add(c,en):lines.append(c if cn else en)
  def table(z,cols,title):
   lines.append('### '+title)
   def fmt(v):return '—' if pd.isna(v) else f'{v:.5g}' if isinstance(v,float) else str(v)
   lines.append('|'+'|'.join(cols)+'|\n|'+'---|'*len(cols)+'\n'+'\n'.join('|'+'|'.join(map(fmt,row))+'|' for row in z[cols].itertuples(index=False,name=None)))
  add('# E5 风险与吞吐量权衡','# E5 Risk and throughput')
  add('主比较采用 192 对新种子，按 TUNE 选择，CHECK 通过后进入 TEST。风险为百分数，差为百分点，吞吐量为 Mb/s。空缺表示无资格或无法估计。以面板、预算、方法、目标及指标定位下列 CSV 行。','Primary comparison uses 192 new paired seeds after TUNE and CHECK. Risks are percentages, differences percentage points, throughput Mb/s. Missing entries mean unavailable or ineligible. Identify CSV rows by panel, budget, method, target and metric.')
  table(tests,list(tests),'significance_tests.csv · EDF 1.5% · F − CQR')
  pp=get('formal_pairs')
  core=pp[(pp.baseline=='CQR')&(pp['mode']=='EDF')&(pp.task=='G_loaded')&pp.target.isin([1,1.5])&(pp.metric=='G_loaded')]
  table(core,'panel budget target F other value relative_pct lo hi F_R F_upper other_R other_upper'.split(),'formal_pairs.csv · TEST')
  for _,z in tests.iterrows():
   u=core[(core.panel==z.panel)&(core.budget==z.budget)&(core.target==1.5)]
   ok=q[(q.split=='TEST')&(q.panel==z.panel)&(q.budget==z.budget)&(q.task=='G_loaded')&(q.target==1.5)&q.arm.isin(['F','CQR'])]
   win=len(u)==1 and len(ok)==8 and ok.all_pass.all() and z.holm<.05 and u.lo.iloc[0]>0
   label=f'{z.panel} / {z.budget} · '
   add(label+('满足联合报告条件，F 吞吐更高。' if win else '不能确认 F 在该约束下吞吐更高。'),label+('F has higher throughput under the specified checks.' if win else 'A constrained gain for F is unconfirmed.'))
  table(pp[(pp.baseline=='CQR')&(pp.task=='min_loaded')&(pp.metric=='R')&(pp['mode']=='EDF')],'panel budget target F other value lo hi relative_pct'.split(),'formal_pairs.csv · TEST service targets · ΔR')
  add('实际服务偏差及达标情况见 equal_throughput_risk.csv。未达标的配对不解释为同吞吐。','See equal_throughput_risk.csv for service deviations and attainment. Missed targets do not establish equal service.')
  for group,m in [(e,'G_loaded'),(f,'G_full')]:
   y=group[group.arm.isin(['F','CQR'])]
   table(y.loc[y.groupby(['panel','budget','arm'])[m].idxmax()],['panel','budget','arm','alpha',m,m+'_lo',m+'_hi','R','boundary_hit'],'summary.csv · '+group.split.iloc[0]+' · grid peak')
  fp=get('flight_risk_pairs')
  table(fp[(fp.baseline=='CQR')&(fp.task=='G_full')],'panel target F other value lo hi valid'.split(),'flight_risk_pairs.csv · exploratory shared full buffer')
  add('实飞按日配对，未独立选点。共享满载在 1% 上限下两组均为 F 较高，1.5% 下仅 AMOVFLY 较高。AMOVFLY 七臂前沿无共同服务区间。IDF_DS 内部三个共享满载目标的风险差区间均跨零。','Flight data are paired by date without independent selection. F leads both at 1% and only AMOVFLY at 1.5% under shared full buffer. AMOVFLY lacks seven-arm service overlap. Three interior IDF_DS service contrasts include zero.')
  table(get('deployment_shift').query('arm in ["F","CQR"]'),'split panel budget arm R R_upper G_loaded'.split(),'deployment_shift.csv · frozen')
  add('冻结后两实飞集上 F 风险低于 CQR，但 IDF_DS 超过 1.5%。跨协议不比较吞吐损失率。','Frozen F has lower flight risk than CQR on both datasets but exceeds 1.5% on IDF_DS. No cross-protocol throughput loss is inferred.')
  w=dom[(dom.arm=='F')&(((dom['mode']=='EDF')&(dom.metric=='G_loaded'))|((dom['mode']=='flight')&(dom.metric=='G_full')))]
  table(w.groupby(['panel','budget']).FC_front.sum().reset_index(),['panel','budget','FC_front'],'pareto_dominance.csv · F vs CQR · non-dominated count / 35')
  add('grid_intervals.csv 给出离散交叉及无支持区间。点估计领先不证明整段显著。历史固定消融见 mechanism.csv，签发保守性可解释部分差异。旧 CAL 在索引 16 失败，不能判定重校准后的几何贡献或 MIX 对照。','See grid_intervals.csv for discrete switches and unsupported regions. Point ordering does not prove interval-wide significance. Fixed ablations in mechanism.csv may reflect conservatism. Historical CAL failed at index 16, leaving recalibration and MIX unresolved.')
  add('正文建议图 2 展示同中心消融与有效期限，图 3 展示两预算主比较与实际风险，表 II 展示两实飞集七种方法的冻结风险及共享满载。投稿前优先解决 CAL 并验证 MIX。当前证据可用于限定场景的比较，不能主张普遍优越，也不能预测录用。','Use Fig. 2 for common-center ablations and hold, Fig. 3 for primary comparisons and actual risk by budget, and Table II for frozen seven-arm flight risk and shared service. Resolve CAL and verify MIX before a broad claim. Evidence is scenario-specific and cannot predict acceptance.')
  Path('REPORT_'+lang+'.md').write_text('\n\n'.join(lines)+'\n')
if __name__=='__main__':
 save('mechanism',pd.read_csv(Path(os.environ['RESULT'])/'sim/fixed-pairs.csv'))
 report()
