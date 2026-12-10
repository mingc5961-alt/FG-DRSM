"""Independent release checks and the patch-only paper tables narrative."""
from common_patch import *
import subprocess
import pandas as pd
from progress_patch import update
BASE=PROTOCOL['archive_commit']

def old_blobs():
    repo=HERE.parents[1]
    files=subprocess.check_output(['git','ls-tree','-r','-z',BASE],cwd=repo)
    checked=0
    for record in files.split(b'\0'):
        if not record:continue
        info,name=record.split(b'\t',1);rel=os.fsdecode(name)
        if not (rel.endswith(('.csv','.csv.gz')) or Path(rel).name=='REPORT.md'):continue
        path=repo/rel;h=hashlib.sha1()
        h.update(f'blob {path.stat().st_size}\0'.encode())
        with path.open('rb') as f:
            for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
        if h.hexdigest()!=info.split()[2].decode():raise ValueError(rel)
        checked+=1
    return checked

def read(name):return pd.read_csv(ROOT/name,float_precision='round_trip')

def table(frame,col,labels=None):
    def fmt(x):
        if pd.isna(x):return '—'
        return format(x,'.4f').rstrip('0').rstrip('.') if isinstance(x,(float,np.floating)) else str(x)
    lines=['| '+' | '.join(labels or col)+' |','| '+' | '.join('---' for _ in col)+' |']
    for row in frame[col].itertuples(index=False,name=None):lines.append('| '+' | '.join(map(fmt,row))+' |')
    return '\n'.join(lines)

def main():
    update()
    assert len(json.loads((ROOT/'dev_selection_audit.json').read_bytes())['world_trials'])==288
    worlds=read('blind_worlds.csv');assert len(worlds)==216
    nominal=read('archived_delay_dual_denominators.csv.gz');assert len(nominal)==2016
    r=read('real_link_dual_denominator_units.csv.gz')
    assert len(r)==760*15*2
    cross=read('cross_domain_units.csv.gz');assert len(cross)==380*3
    base=read('blind_fixed_deployment.csv');zz=read('zhang_fine_by_order.csv');m8=read('m8_fixed_configurations_extended.csv')
    assert set(zz.order)=={'all','order==1','order==2','order>=3'}
    assert len(read('m8_additional_worlds.csv'))==240
    assert len(list((CACHE/'prefix').glob('*/*/*.csv.gz')))==494 or (ROOT/'zhang_fine_equal_risk.csv').exists()
    result=read('real_link_shared_slot.csv')
    from real_patch import figure
    figure(result)
    for ext in ['png','pdf']:assert (ROOT/f'real_link_shared_slot.{ext}').stat().st_size>1000
    old=r[r.ledger=='unshared'];recon=old[old.method=='L7'];det=old[old.method!='L7']
    metrics=['archive_unshared_error_bits','archive_unshared_unlock_error_pp','archive_unshared_air_error_s','archive_unshared_bler_error']
    mism=(recon[metrics[:2]].max(axis=1)>1e-9)
    scope={'blind':dict(rows=len(worlds),queue_max_error_bits=worlds.queue_error_bits.max()),
           'archived_delay':dict(rows=len(nominal),queue_max_error_bits=nominal.queue_error_bits.max(),archive_max_error_bits=nominal.archive_error_bits.max(),archive_unlock_max_error_pp=nominal.archive_unlock_error_pp.max()),
           'real_shared_and_unshared':dict(rows=len(r),queue_max_error_bits=r.queue_error_bits.max(),unshared_independent_replay_max_error_bits=r.replay_error_bits.max()),
           'real_deterministic_archived':dict(rows=len(det),**det[metrics].max().to_dict()),
           'real_L7_CPU_reconstruction':dict(rows=len(recon),n_distinct_flight_cadence_pairs=len(recon.drop_duplicates(['scene','unit','cadence_s'])),rows_failing_archive_bits_or_unlock=int(mism.sum()),**recon[metrics].max().to_dict())}
    strict=not mism.any()
    assert max(worlds.queue_error_bits.max(),nominal.queue_error_bits.max(),nominal.archive_error_bits.max(),nominal.archive_unlock_error_pp.max(),r.queue_error_bits.max(),r.replay_error_bits.max(),det.archive_unshared_error_bits.max(),det.archive_unshared_unlock_error_pp.max())<=1e-9
    if not strict:p.csvwrite(ROOT/'l7_archive_discrepancies.csv',recon.loc[mism,['scene','unit','protocol','cadence_s',*metrics]])
    freeze=old_blobs()
    audit=dict(scope=scope,absolute_tolerance_bits=1e-9,archive_unlock_tolerance_percentage_points=1e-9,all_archived_ledgers_agree=strict,
               rate_only_archives='Old JSON and CSV store binary64 Mbps. Compare (replayed rate - round-trip archived rate) times duration times 1e6. The independent slot ledger also checks cumulative bits directly, prior to rate conversion.',
               real_l7='The original E3B executable stored aggregate radio results only. CPU BF16 reissuance is labeled separately. Matching aggregate values alone do not establish identity of original plans.',
               denominator='Fraction of permitted duration in >3 dB loss; active duration uses queued, successfully serviceable payload divided by interval service rate. At zero service rate a permitted cell with a nonempty queue counts in full.',
               protected_csv_and_report_blobs_checked=freeze)
    p.jsonwrite(ROOT/'queue_conservation_audit.json',audit)
    result['original_e3b_plan_verified']=result.method!='L7'
    p.csvwrite(ROOT/'real_link_shared_slot.csv',result)
    p.csvwrite(ROOT/'real_link_shared_slot_l7_cpu_sensitivity.csv',result[result.method=='L7'])
    verify('after')
    lock=json.loads((ROOT/'dev_selection_audit.json').read_bytes())
    selected=pd.DataFrame([dict(deployment=g,method=m,**c) for g,arms in lock['selected'].items() for m,c in arms.items()])
    summary=base.pivot(index=['deployment','scene','ledger','method'],columns='metric',values='mean').reset_index()
    diff=base[(base.metric=='load_650_mbps')&(base.method!='L0')]
    cross_summary=read('cross_domain_fixed_deployment.csv').pivot(index=['scene','protocol','method'],columns='metric',values='mean').reset_index()
    z=zz[(zz.order=='all')&(zz.method!='T0')&(zz.target_pct==1.5)]
    best=m8[m8.row_type!='fixed_configuration']
    real_direct=result[(result.metric=='full_buffer_goodput_mbps')&(result.method.isin(['L0','L5_Direct','L5_CQR','L7']))]
    qualified=result[~result.method.isin(['L0','L7']) & (result.metric=='full_buffer_goodput_mbps')]
    rival_win=int((qualified.delta_lo95>0).sum());main_win=int((qualified.delta_hi95<0).sum())
    unresolved=int(((qualified.delta_lo95<=0)&(qualified.delta_hi95>=0)).sum())
    txt=['# WCL v6 投稿前 CPU 定稿复验','归档基点 `37dba1c`。一次付费定位后，预测指向计划按时隙更新指向角。几何超期按签发前缀计，链路失准按时长计，净交付采用冻结的 CQI/BLER 和业务模型。',
         '## 1　同预算固定部署','三个方法各评估 12 个预定义倍率、4 个开发种子和 2 个场景，共 288 个闭环。两场景等权的 1.5% 配置原样迁移至实飞；另在 M8 单独选取 ≤1% 配置。区间为固定种子 12072026 的 4,000 次聚类配对重采样。各航次先汇总至采集日，各日等权。完整开发世界、候选与选择见 [开发审计](dev_selection_audit.json)。',
         table(selected,['deployment','method','alpha','scale','risk_pct','net_mbps']), '### 12 个新母种子','849 笔、650 Mbps，P95 延迟为 L0 9.503 ms、Direct 10.46 ms、CQR 10.48 ms；过渡期旧计划沿原期限生效。所有值为固定配置实测均值。',
         '1.5% 开发目标下，P95 账本中 L0 在 R16 比两棵树交付更少；在 M8 高于 CQR、低于 Direct。三臂在 M8 的盲测几何超期率均超过开发筛选上限。M8 单独用 1% 目标冻结配置后，L0 同时超过两棵树的交付量。具体风险、差值和置信区间如下。',
         table(summary,['deployment','scene','ledger','method','risk_pct','effective_s','load_650_mbps','permitted_window_unlock_pct','active_tx_unlock_pct']),
         '吞吐差方向为 L0 减对手。负值表示对手交付更多，跨零区间保留。五项指标的绝对值与差值区间见 [盲测表](blind_fixed_deployment.csv)。',
         table(diff,['deployment','scene','ledger','method','L0_minus_arm','L0_minus_arm_lo95','L0_minus_arm_hi95']),
         '### 跨域风险','1.5% 为开发配置的筛选约束。以过往日期历史为外库时，L0 在 AMOVFLY 的日均风险低于该值，在 IDF 双圈主队列超过该值。户外实测按对应航迹库协议单列；IDF 双圈主队列与全部 18 日志分列。',table(cross_summary,['scene','protocol','method','risk_pct','effective_s']),
         '## 2　Zhang 移动波束适配版','60 个几何间隔细宽度与原网格取并集；全部重合宽度逐前缀复核。首笔沿用 Natural KF，第二笔用一阶角速度，第三笔起使用角加速度。表中秒数为上凸前沿在实测风险支持范围内的有效保持期。差值方向为 Zhang 减 T0。无支撑估计与无法给出有限秩界的区间端点留空。',
         table(z,['scene','protocol','method','target_pct','mean','arm_minus_main','delta_lo95','delta_hi95']),
         '四档目标和逐 order 结果、Bootstrap 可用比例见 [全体表](zhang_fine_equal_risk.csv) 和 [分层表](zhang_fine_by_order.csv)。',
         '## 3　双分母与共享时隙','可发分母覆盖所有获准时段。实际承载分母按队列需求与区间容量计算占用比例。速率为零但有积压数据的可发区间全计；提前清空的区间只计有数据的部分。该量对应冻结流体业务账本里的有效承载时长。归档本身没有单包 PHY 发射尝试记录。',
         f'盲测 {len(worlds)} 行，原名义延迟 {len(nominal)} 行，实飞双账本 {len(r)} 行。在同一签发计划上，与原累计服务公式的最大交付误差为 {max(worlds.queue_error_bits.max(),nominal.queue_error_bits.max(),r.queue_error_bits.max()):.6g} bit。原 E3B 只保存了 L7 汇总，CPU BF16 重建的 {int(mism.sum())}/{len(recon)} 个协议×航次×间隔账本未同时通过原交付量和可发失准率复核。L7 共享时隙数值作为 CPU 重建敏感性结果单列。详见 [守恒与归档误差](queue_conservation_audit.json)。',
         '每段从第一个量子开始每 16 个冻结 TDMA 量子分配一个给该机，保留原 20 ms 信道积分值并精确切开共享边界。满缓冲吞吐采用全部可服务容量；业务账本连续注入 40.625 Mbps，带队列跨覆盖段结转。effective_duty_pct 按覆盖墙钟时间计算。以下为满缓冲 Mbps，差值为各臂减 L0。全体方案、加载业务与失准率见 [共享时隙表](real_link_shared_slot.csv)。',
         f'满缓冲配对差按场景、协议、间隔与确定性方法统计，{rival_win} 项的 95% 区间完全高于 L0，{main_win} 项完全低于 L0，{unresolved} 项包含零。完整 CSV 保留全部区间。',
         table(real_direct,['scene','protocol','cadence_s','method','mean','arm_minus_main','delta_lo95','delta_hi95']),
         '![共享时隙链路净吞吐](real_link_shared_slot.png)',
         '## 4　M8 的 1% 工作点','新增 5 个配置各测 48 个母种子，共 240 个闭环。与冻结网格合并后按配置对种子取均值。第一行对应可部署的单一配置；第二行是在 1% 风险处的上凸前沿插值。',table(best,['row_type','alpha','scale','risk_pct','net_mbps']),
         f'归档验签为 49/49、128/128；逐个比对 {freeze} 个既有 CSV、CSV.GZ 与 REPORT.md 的 Git blob。见 [开始验签](hashes/before.log) 和 [结束验签](hashes/after.log)。']
    txt.insert(1,f"**验收状态**　全部实验已计算。实飞 L7 的 {int(mism.sum())}/{len(recon)} 行 CPU 重建结果未通过原归档复现，最大交付差 {recon.archive_unshared_error_bits.max():,.3f} bit，最大可发时段失准率差 {recon.archive_unshared_unlock_error_pp.max():.6f} 个百分点。其余 14 个实飞方法的 {len(det):,} 行与原账本一致。")
    tmp=ROOT/'PATCH_REPORT.md.tmp';tmp.write_text('\n\n'.join(txt)+'\n');tmp.replace(ROOT/'PATCH_REPORT.md')
    update()
    if not strict:
        raise AssertionError(f'Original real L7 archive fails the 1e-9 bit / pp gate in {int(mism.sum())} of {len(recon)} protocol records. See queue_conservation_audit.json. All available results and the freeze receipt were written.')
if __name__=='__main__':main()
