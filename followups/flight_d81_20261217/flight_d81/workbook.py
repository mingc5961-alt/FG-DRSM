"""Render the audited comparison tables. Install XlsxWriter and openpyxl for this step only."""
from pathlib import Path
import csv,sys,math
from functools import lru_cache
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'excel_lib'))
import xlsxwriter,openpyxl
OUTPUT=ROOT/'Flight_comparison.xlsx'
book=xlsxwriter.Workbook(str(OUTPUT),{'strings_to_urls':False,'strings_to_formulas':False})
book.set_properties({'title':'实飞轨迹回放与历史指标对照','subject':'run02 B5 与 v6 固定观测实验','author':'WCL'})
NAVY='#102F49';GREEN='#087368';PINK='#AE3D31';INK='#163653';PURPLE='#51478F'
def fmt(**kw):return book.add_format(dict(font_name='Microsoft YaHei',font_size=10,font_color=INK,valign='vcenter')|kw)
title=fmt(font_size=15,bold=True,font_color='#FFFFFF',bg_color=NAVY,indent=1)
cap=fmt(font_size=10,bg_color='#E6F0F5',indent=1,text_wrap=True)
head=fmt(bg_color=GREEN,font_color='white',text_wrap=True,bold=True,align='center')
H=fmt(bg_color=PURPLE,font_color='white',text_wrap=True,bold=True,align='center')
bar=fmt(bg_color='#D9EDE9',font_color=GREEN,bold=True,font_size=11,indent=1)
warn=fmt(font_color=PINK,bold=True,bg_color='#FDE7DE',align='center',num_format='0.000')
@lru_cache(None)
def body(bg,kind='txt',bold=False,col=INK):
    return fmt(align='center',num_format={'txt':'General','int':'#,##0','t':'0.000','err':'0.00000','n':'0.00','pp':'0.000','s':'0.0','four':'0.0000'}.get(kind,'General'),bg_color=bg,font_color=col,bold=bold)
def data(name):
    with open(ROOT/'results'/(name+'.csv'),encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def disp(x):
    return {'AMOV':'AMOVFLY','IDF':'IDF_DS','PAST_OTHER_UAV':'过去日跨机','PAST_DAY':'过去日','SIM_BANK':'模拟库','NO_BANK':'空库',
            'sim_bank':'模拟库','past_days_other_uav':'过去日跨机','past_days_only':'过去日','LODO':'留一日¹','C4-81':'GRU-81','C7-81':'Chronos-81'}.get(x,x)
def display(row):
    return {k:disp(v) for k,v in row.items()}
def sheet(name,widths,freeze=3,purple=False):
    ws=book.add_worksheet(name);ws.hide_gridlines(2);ws.set_zoom(85)
    ws.set_tab_color(PURPLE if purple else GREEN);ws.set_landscape();ws.fit_to_pages(1,0);ws.set_paper(8)
    ws.set_footer('&L实飞回放  /  '+name+'&R&P / &N');ws.set_margins(.2,.2,.45,.45)
    for i,w in enumerate(widths):ws.set_column(i,i,w)
    if freeze:ws.freeze_panes(3,freeze);ws.repeat_rows(0,2)
    return ws
def page(ws,last,txt,note):
    ws.set_row(0,34);ws.set_row(1,36)
    ws.merge_range(0,0,0,last,txt,title);ws.merge_range(1,0,1,last,note,cap)
def table(name,txt,note,rows,fields,freeze=3,purple=False):
    ws=sheet(name,[f[2] for f in fields],freeze,purple)
    page(ws,len(fields)-1,txt,note)
    ws.set_row(2,38)
    for j,f in enumerate(fields):ws.write(2,j,f[1],H if purple else head)
    for i,r in enumerate(rows,3):
        ws.set_row(i,22)
        special=r.get('arm',r.get('method','')) in ['F','C0','T0']
        bg=('#E3F4F0' if not purple else '#EAE5FD') if special else ('#F3F7FA' if i%2 else '#FFFFFF')
        for j,f in enumerate(fields):
            k=f[0];val=r[k];kind=f[3] if len(f)>3 else 'txt'
            if val is None or val=='':val='—';kind='txt'
            elif kind!='txt':val=float(val)
            else:val=disp(str(val))
            style=body(bg,kind,special and k in ['arm','method','effective_s','rmse_3','rmse_3s_m'],PURPLE if special and purple else GREEN if special else INK)
            if k in ['upper95_pct','risk_pp'] and isinstance(val,float) and val>1.5:style=warn
            ws.write(i,j,val,style)
    ws.autofilter(2,0,len(rows)+2,len(fields)-1)
    return ws
summary=data('summary_8')
primes=['F','C4-81','C7-81']
refbank=['PAST_OTHER_UAV','SIM_BANK']
main=[r for r in summary if r['bank'] in refbank and r['arm'] in primes]
main.sort(key=lambda x:(x['cadence'],x['panel'],primes.index(x['arm'])))
assert len(main)==12
start=sheet('对照索引',[16,16,16,16,16,16,16,16,16],0)
page(start,8,'实飞轨迹回放   /   两套历史实验对照','AMOVFLY  181 航次 · 17 日　　IDF_DS  18 条日志 · 8 日　　两套协议分开汇总。请按原表名称选用对应的工作表。')
def band(r,t):
    start.merge_range(r,0,r,8,t,bar);start.set_row(r,26)
band(3,'01    如何接到原表')
idx=fmt(font_color='#215B8E',bold=True,underline=True,indent=1,bg_color='#EDF4F9')
note=fmt(text_wrap=True,indent=1,bg_color='#F5F8FB',font_size=10)
for i,(sn,tx) in enumerate([
  ('B5 主对照','与 run02 的 B5 实飞表并列。3.4 秒和 6.7 秒分别比较。主对照沿用 AMOV 过去日跨机、IDF 模拟库。'),
  ('B5 八方法','六种旧期限头与两种新模型。每种新模型每档只跑一遍，在三种库下复用相同结果。'),
  ('v6 中心','与早期 3.5 秒 IMM、CV-KF、无记忆和单源消融的 center.csv 并列。旧行原样保留。'),
  ('v6 期限','与早期 3.5 秒 open_nominal.csv 并列。保留当时的原生 0.05 工作点。'),
  ('核验与口径','查看复跑验收、模型倍率、时延与指标定义。CSV 包附合并表、增量表、逐日数据及复跑脚本。')],4):
    start.set_row(i,32);start.merge_range(i,0,i,1,'',idx)
    start.write_url(i,0,"internal:'"+sn+"'!A1",idx,sn+'  →')
    start.merge_range(i,2,i,8,tx,note)
band(10,'02    同一组实飞日志下，定位间隔会改变三种方法的相对表现')
for j,label in enumerate(['场景','间隔 / s','方法','RMSE / m','夹角 / °','命中 / %','有效 T / s','超期 R / %','上界 / %']):start.write(11,j,label,head)
start.set_row(11,26)
for i,r in enumerate(main,12):
    start.set_row(i,23)
    for j,k in enumerate(['panel','cadence','arm','rmse_3','angle_3','hit_pct_3','effective_s','risk_pp','upper95_pct']):
        val=disp(r[k]) if j in [0,2] else (float(r[k]) if r[k] else '不确定')
        start.write(i,j,val,body('#E0F2EF' if r['arm']=='F' else '#F3F7FA' if i%2 else '#FFFFFF','s' if j==1 else 't',r['arm']=='F'))
start.merge_range(24,0,24,8,'中心指标的预测时距为 3 秒。上界为单侧 95% 上界。零事件保留不确定标记。固定观测实验与多用户 EDF 分表报告。',cap);start.set_row(24,34)
start.fit_to_pages(1,1)
B=[('panel','实飞日志',15),('cadence','定位间隔\ns',11,'s'),('bank','对照库',16)]
ARM=[('arm','方法',16)]
GEOM=[('rmse_3','位置 RMSE\nm ↓',14,'t'),('angle_3','视线夹角\n° ↓',12,'t'),('hit_pct_3','3 dB 命中\n% ↑',13,'t'),('radial_3','径向误差\nm ↓',13,'t')]
TIM=[('mean_L','寿命 L\ns',11,'t'),('mean_d','签发 d\ns',11,'t'),('effective_s','有效 T\ns ↑',12,'four'),('risk_pp','超期 R\n% ↓',12,'pp'),('upper95_pct','单侧上界\n% ↓',13,'pp'),('events','超期\n次数',10,'int'),('n','评分窗',12,'int')]
table('B5 主对照','B5    /    三种整体方案 · 固定观测','沿用 AMOV 过去日跨机库和 IDF 模拟库。预测时距为 3 秒。神经模型只用本机已付费观测，未检索所列的库。上界空白表示无法可靠估计。',main,B+ARM+GEOM+TIM,4)
for a in summary:
    a['status']='不确定' if int(a['uncertain']) else ('高于参考线' if float(a['upper95_pct'])>1.5 else '上界 ≤ 1.5%')
    a['model_bank']='不检索' if a['model_bank']=='FROZEN' else a['model_bank']
table('B5 八方法','B5    /    八种方法 × 两个定位间隔 × 每套日志三种库','六个历史方法在同一设置下的中心完全一致。两种新模型按对照库重复展示，不可当成独立样本。红色标示风险或上界超过 1.5%。',summary,B+ARM+[('model_bank','实际检索库',16)]+GEOM+TIM+[('status','上界判读',17),('scale','冻结倍率',11,'s'),('delay_ms','历史时延\nms',14,'t'),('cell','单元编号',26)],4)
table('B5 期限','B5    /    保持时间分解','T 为 min(d,L) 的平均值。U 为未利用寿命，O 为超出寿命的时间，均按全部合格窗平均。正超期 P95 只统计确实超期的窗口。',summary,B+ARM+TIM[:3]+[('U','U / s',12,'four'),('O','O / s',12,'err'),('p95_positive_O','正超期 P95\ns',14,'four')]+TIM[3:]+[('zero_pct','零签发\n%',12,'pp'),('capped_pct','寿命截尾\n%',12,'pp'),('censored','尾部排除\n窗数',12,'int')],4)
hz=[]
for r in summary:
    for j in [1,2,3,5,7,10]:
        hz.append(dict(r,h=j,**{k:r[k[:-1]+str(j)] for k,*_ in GEOM}))
table('B5 多时距','B5    /    从 1 秒到 10 秒的中心指标','各预测时距都使用同一批具有完整 10 秒真值的起点。可按方法或时距筛选。',hz,B+ARM+[('h','预测时距\ns',12,'int')]+GEOM+[('n','评分窗',12,'int')],4)
metrics={'risk_pp':'超期 R / 百分点','effective_s':'有效 T / s','rmse_3':'3 s RMSE / m','angle_3':'3 s 夹角 / °','hit_pct_3':'3 s 命中 / 百分点','radial_3':'3 s 径向 / m','mean_L':'寿命 L / s','mean_d':'签发 d / s','U':'未用 U / s','O':'超出 O / s'}
cols=[('metric','指标与单位',23),('estimate','差值',14,'four'),('low','95% 下限',14,'four'),('high','95% 上限',14,'four'),('uncertain','不确定',11)]
for bank in [False,True]:
    items=[]
    for r in data('paired_F_banks' if bank else 'paired_F_minus_other'):
        if r['metric'] not in metrics:continue
        r['metric']=metrics[r['metric']];r['uncertain']='是' if int(r['uncertain']) else '否'
        if r['uncertain']=='是':r['low']=r['high']=''
        items.append(r)
    if bank:
        table('B5 换库','B5    /    F 固定方法下的配对换库实验','差值均为左库减右库。6.7 秒时未触发外库候选，三种库的结果相同。区间退化时留空。',items,B[:2]+[('left','左库',17),('right','右库',16)]+cols,4)
    else:
        table('B5 配对差','B5    /    F 减去对照方法','按日配对重抽 10,000 次，双侧 95% 基本法区间。差值小于零表示 F 的数值较小。误差和风险越小越好，命中和有效保持越大越好。',items,B+[('right','对照方法',16)]+cols,4)
laps=[r for r in data('lap') if r['panel']=='IDF']
table('IDF 分段','IDF_DS    /    首段与复访段','段号 1 为首段，2 为复访。沿用原日志的历史连续性，跨缺口不插值，不将两段作为两个独立采集日。',laps,B+ARM+[('lap','段号',9,'int')]+GEOM[:3]+TIM[:4]+TIM[5:],4)
table('B5 单链路','B5    /    轨迹驱动的单链路模拟','仅此页列出模拟交付量。每条链路的输入负载为 40.625 Mbps。失锁率和平均 BLER 按实际发射时长加权。无线数据来自仿真。',summary,B+ARM+[('duration','时长 / s',15,'n'),('delay_ms','时延 / ms',14,'t'),('duty_pct','发射占比 / %',16,'t'),('tx_unlock_pct','传输失锁 / %',16,'four'),('tx_bler_pct','平均 BLER / %',18,'four'),('link_Mbps','模拟交付 / Mbps',19,'four')],4)
for center in [True,False]:
    key='center' if center else 'open_nominal'
    link='rmse_3s_m' if center else 'effective_s'
    z=data('v6_'+key+'_wide')
    m={(r['scene'],r['bank'],r['method']):r for r in data('v6_'+key+'_merged') if r['subgroup']=='all' and r['metric']==link}
    for r in z:
        s=m[r['scene'],r['bank'],r['method']]
        r.update({k:s[k] for k in ['lo95','hi95','arm_minus_main','delta_lo95','delta_hi95']})
    z.sort(key=lambda r:(r['scene'],['past_days_other_uav','sim_bank','past_days_only','LODO'].index(r['bank']),0 if r['method'] in ['C0','T0'] else 1 if r['method'] in primes else 2,r['method']))
    idc=[('scene','日志',14),('bank','对照库',15),('method','方法',22),('n_clusters','采集日',10,'int')]
    ci=[('lo95','95% 下限',13,'t'),('hi95','95% 上限',13,'t'),('arm_minus_main','对照减主方法',17,'t'),('delta_lo95','差值下限',13,'t'),('delta_hi95','差值上限',13,'t')]
    if center:
        table('v6 中心','v6    /    3.5 秒定位间隔 · IMM 与中心消融','先按航次计算，再在日内平均，最后按日等权。区间及差值列对应 3 秒 RMSE，差值为本行减 C0。¹ 留一日可使用其他日期，包括未来日期。',z,idc+[('rmse_3s_m','3 s RMSE\nm',13,'t')]+ci+[('angle_deg_3s','3 s 夹角\n°',13,'t'),('hit_pct_3s','3 s 命中\n%',13,'n'),('geometry_life_s','寿命 L\ns',12,'t'),('rmse_1s_m','1 s RMSE\nm',13,'t'),('rmse_2s_m','2 s RMSE\nm',13,'t'),('p90_3s_m','3 s P90\nm',13,'t')],3,True)
    else:
        table('v6 期限','v6    /    3.5 秒定位间隔 · 原生工作点','区间及差值列对应有效 T，差值为本行减 T0。两神经模型采用各自 0.05 内层校准。¹ 留一日可使用未来日期。',z,idc+[('effective_s','有效 T\ns',13,'four')]+ci+[('mean_hold_s','签发 d\ns',13,'four'),('risk_pct','超期 R\n%',13,'pp'),('U_s','U / s',12,'four'),('O_s','O / s',12,'err')],3,True)
w=sheet('核验与口径',[18,18,18,18,18,18,18,18],0)
page(w,7,'复跑核验    /    论文表格使用说明','按原表的采样间隔、评分窗口、历史库、方法和统计权重匹配。B5 和 v6 的数值只能与各自的原表直接并列。')
checks=data('regression_900');stats=data('old_stats_regression');proofs=data('matched_inputs')
assert len(checks)==900 and all(int(x['event_match'])==int(x['flight_match'])==1 for x in checks)
assert len(stats)==396 and len(proofs)==300
texts=[
('B5 复跑','900 个按日任务全部完成。压缩事件流 SHA-256 和逐航次原始结果全部一致。216 行绝对指标与 180 行配对结果已核对。'),
('B5 输入','每个新方法共 398 次回放，21,736 次观测，20,855 个完整 10 秒窗口。时间、分段、观测哈希、有效掩码与真值均和 F 对齐。'),
('B5 统计','风险与有效时间按合格窗汇总。链路按实际时长加权。按采集日配对重抽 10,000 次，种子 20261213。旧表保留原始小数。'),
('B5 旧方法','F 为解析双源期限头，K 为物理头。SL 只读本机记忆，SE 只读外库。DQ 与 CQR 使用相同的树。六者共享相同的预测中心。'),
('B5 新方法','GRU-81 对应 C4-81，Chronos-81 对应 C7-81（Chronos-2 LoRA）。使用 run03 冻结的 CPU FP32 权重与校准。未用实飞数据训练或调参。'),
('B5 倍率与时延','F、GRU、Chronos 的期限倍率分别为 0.8、1.0、0.9，单链路历史 P95 时延为 12.746、3.829、169.145 ms。几何寿命从观测时刻起算。'),
('v6 复跑','778 个航次与库配置组合，重算 C0、C1、C2、C10、C11 和 T0。原始中心指标最大差为 0，T0 指标最大绝对差小于 10⁻¹³。其余既有行沿用存档。'),
('v6 采样','3.5 秒间隔。AMOV 8,869 窗，IDF 4,571 窗。每航次内先计算 RMSE，日内再对航次平均，采集日等权。配对重抽 4,000 次，种子 12072026。'),
('v6 方法','C0 为双源 IMM，C1 为 CV-KF，C2 为无记忆 IMM，C10 移除外库，C11 移除本机旧圈分支。T0 是 v6 原生期限头。旧 C4、C7 与带 81 后缀的新权重分别列示。'),
('两套库设置','过去日严格排除同日和未来数据。过去日跨机还排除同一架无人机。留一日（LODO）允许使用其他日期。深度方法不随对照库调整。'),
('预测与保持','预测时距 3 秒和定位间隔是两个参数。阵列为 32×32。损失不超过 3 dB 算命中。L 为首次失败前最后通过时刻，最多 10 秒，d 为签发时间。'),
('风险与区间','R 为 d 大于 L 加 10⁻⁸ 秒的比例，零签发也计入分母。零事件的退化区间标为不确定。1.5% 为参考值。各比较均为探索性，未做多重检验校正。'),
('证据范围','真实轨迹驱动带噪定位和链路回放。无线部分仅为仿真。IDF 只有 8 个独立采集日。避免跨协议合并样本或将相同模型在三个库下的结果重复计数。')]
for j,(key,msg) in enumerate(texts,3):
    w.set_row(j,44);w.merge_range(j,0,j,1,key,bar);w.merge_range(j,2,j,7,msg,note)
w.fit_to_pages(1,1)
book.close()
chk=openpyxl.load_workbook(OUTPUT,read_only=True,data_only=True)
assert len(chk.sheetnames)==12 and chk['B5 八方法'].max_row==99 and chk['B5 主对照'].max_row==15
assert abs(chk['B5 主对照']['E4'].value-8.501367587831684)<1e-10
for ws in chk:
    assert not any(c.data_type=='e' for row in ws for c in row)
    print(ws.title,ws.max_row,ws.max_column)
chk.close()
