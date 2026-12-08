"""Render the completed real flight comparison, retaining the scope of each metric."""
import csv
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

HERE=Path(__file__).resolve().parent
OUT=HERE.parents[1]/'outputs'/'实飞规律航迹迁移'
BACKBONES={'raw':'未微调','tuned':'微调'}
CENTERS={'native':'原中心','external':'加外库','local':'加本机','full':'外库＋本机'}
HEADS={'G':'几何','E':'几何＋外库','L':'几何＋本机','EL':'几何＋两者'}


def read(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))


def figure(overall):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import numpy as np
    plt.rcParams['font.family']='Microsoft YaHei'
    plt.rcParams['axes.unicode_minus']=False
    fig,axs=plt.subplots(1,3,figsize=(13,4.25),layout='constrained')
    for ax,metric,title,label in zip(axs,('position_m','life_s','unsafe_issues_pct'),
                                    ('预测位置误差','波束连续可用时间','冻结门槛的实际过期率'),
                                    ('米，越小越好','秒，越大越好','签发次数占比（%）')):
        use_heads=metric=='unsafe_issues_pct'
        order=list(HEADS if use_heads else CENTERS)
        x=np.arange(len(order))
        for j,(b,name) in enumerate(BACKBONES.items()):
            vals=[float(overall[(b,'full',k) if use_heads else (b,k,'G')][metric]) for k in order]
            ax.bar(x+(j-.5)*.37,vals,width=.34,label=name,color=('#47748B','#BF6A3C')[j])
        ax.set_xticks(x,['几何','加外库','加本机','两者合用'] if use_heads else ['原中心','加外库','加本机','两者合用'])
        ax.tick_params(axis='x',labelsize=9)
        ax.set_title(title,loc='left',fontsize=13,weight='bold')
        ax.set_ylabel(label,fontsize=10)
        ax.set_axisbelow(True)
        ax.yaxis.grid(True,alpha=.2)
        ax.spines[['right','top']].set_visible(False)
        ax.set_xlabel('固定双记忆中心，更换时限算法' if use_heads else '各方法预测自己的中心',fontsize=10)
        if use_heads:
            ax.axhline(1.,color='#7A3441',ls='--',lw=1,label='1% 目标')
        ax.legend(fontsize=9,loc='best',frameon=False)
    fig.savefig(OUT/'实飞结果.png',dpi=175,bbox_inches='tight')
    plt.close(fig)


def report():
    table=read(OUT/'总体与航线均值.csv')
    overall={(r['backbone'],r['center'],r['head']):r for r in table if r['scope']=='overall'}
    assert len(overall)==14 and all(int(r['total_issues'])==2891 for r in overall.values())
    figure(overall)
    doc=[
        '# 180 秒实飞规律航迹上的 Chronos 迁移检验',
        '',
        '**迁移结果取决于骨干和指标。** 两路记忆加入未微调 Chronos 后，平均位置误差减少 9.28%，连续几何寿命增加 0.719 秒。加入微调 Chronos 后，位置误差增加 15.69%，连续寿命减少 1.180 秒。只给微调中心加本机记忆，位置误差最小，为 4.430 米。时限上，两路证据合用没有重现仿真规律组在相同风险下节省可用时间的结果。',
        '',
        '本机 CPU 在 AMOVFLY 的 59 个已记录航次上重跑预测。两个模型、两套中心修正权重、外库及主要时限门槛均来自此前的仿真实验。本报告先比较预测中心本身，再固定中心比较时限签发。统计先在每个航次求均值，再对航次等权。按日期整组重抽的探索性 95% 区间见配对差表。',
        '',
        '## 航迹与信息边界',
        '',
        '项目此前筛出的固定高度变速规律航次中，20 个沿三角线路，39 个沿四边线路，覆盖同一场地的 3 架飞机、13 个飞行日。原始 CSV 的摘要及航次身份按发布记录逐项核对。每航次从已筛选航段起点冷启动 180 秒，每 3.5 秒定位一次，保留后续 10 秒完整的 49 次签发，共 2,891 次。航点指令仅用于离线筛选规律航段。三维参考位置来自实飞经纬度转换的东西、南北位移，以及机载记录的相对高度。稀疏基站定位采用项目原观测模型，测距、方位、俯仰、径向速度的噪声标准差分别为 1 米、0.1°、0.1°、0.2 米/秒。每条实飞轨迹只使用一个共享噪声实现。 [AMOVFLY 作者说明及字段字典](https://github.com/YujiaoHu/AMOVFLY-Dataset/blob/67069ed00ddbebd62b71aa9bb1272415e9b15ff8/README.md)',
        '',
        '沿用场地坐标东 −100 米、北 0 米、高 5 米的虚拟基站，32×32 阵列相对理想指向首次损失超过 3 dB 时终止，最多记 10 秒。机载遥测间隔中位约 0.2 秒，20 毫秒评分网格采用位置插值。波束时长、角度与阵列增益均按这个物理几何计算，数据集没有同步无线链路记录。59 个航次已用于项目早期实飞评估；本轮没有使用它们训练 Chronos、位置记忆权重或主要时限模型。16,384 航次外库全部来自既有仿真，本机记忆仅从对应飞机此前已付费的实飞观测中写入。',
        '',
        '## 中心预测与实际几何可用时间',
        '',
        '位置和视线角误差对签发后 2、3、5 秒取平均。三列按时距报告的位置误差均为米。阵列通过率是上述三处中损失不超过 3 dB 的比例。连续寿命 T 取首次越界之前的最后一个探针。',
        '',
        '| 骨干 | 修正中心 | 位置均值 m | 2 / 3 / 5 秒位置 m | 角误差 ° | 平均损失 dB | 通过率 | 连续寿命 s |',
        '|---|---|---:|---:|---:|---:|---:|---:|',
    ]
    for b,name in BACKBONES.items():
        for c,label in CENTERS.items():
            r=overall[b,c,'G']
            horizons=' / '.join(f"{float(r[f'position_m_{h}s']):.2f}" for h in (2,3,5))
            doc.append(f"| {name} | {label} | {float(r['position_m']):.3f} | {horizons} | {float(r['angle_deg']):.3f} | {float(r['loss_db']):.3f} | {float(r['beam_pass_pct']):.2f}% | {float(r['life_s']):.3f} |")
    doc += [
        '',
        '## 固定同一双记忆中心，直接迁移仿真门槛',
        '',
        'H 表示签发时限。提前浪费为 max(T−H,0)，多放行失效秒数为 max(H−T,0)，过期率为 H>T 的签发比例。两种秒数都以全部签发次数作分母。时限平均绝对误差为上述两项秒数之和。每种时限头沿用原仿真规律组独立校准时选好的倍率，不用实飞标签改门槛。',
        '',
        '| 骨干 | 时限方案 | 签发 s | 时限 MAE s | 提前浪费 s | 过期率 | 多放行失效 s |',
        '|---|---|---:|---:|---:|---:|---:|',
    ]
    for b,name in BACKBONES.items():
        for h,label in HEADS.items():
            r=overall[b,'full',h]
            doc.append(f"| {name} | {label} | {float(r['issued_s']):.3f} | {float(r['deadline_mae_s']):.3f} | {float(r['missed_s']):.3f} | {float(r['unsafe_issues_pct']):.2f}% | {float(r['unsafe_s']):.4f} |")
    doc+=['','## 精确对齐实飞过期风险后，各方案少浪费多少','',
          '在同一骨干、同一双记忆中心下，同时对齐过期率 1.00% 及每次签发平均过期秒数，后者须不超过 0.02 秒。采用预定的固定倍率集合，以整场为单位对策略作混合；在两项约束下使浪费最少。这一列使用本批实飞标签选择工作点，仅用于比较方法在相同风险上的潜力。曲线表另给每条路线各自的结果。','',
          '| 骨干 | 时限方案 | 共同过期毫秒/次 | 实际签发 s | 提前浪费 s | 相对几何少浪费 s | 改善比例 |',
          '|---|---|---:|---:|---:|---:|---:|']
    risk=read(OUT/'实飞等风险曲线.csv')
    for r in risk:
        if r['subset']=='all' and r['comparison']=='matched_on_real':
            if r['status']=='evaluated':
                doc.append(f"| {BACKBONES[r['backbone']]} | {HEADS[r['head']]} | {float(r['over_s'])*1000:.3f} | {float(r['issued_s']):.3f} | {float(r['miss_s']):.3f} | {float(r['saved_s']):+.3f} | {float(r['saved_pct']):+.2f}% |")
            else:
                doc.append(f"| {BACKBONES[r['backbone']]} | {HEADS[r['head']]} | {r['status']} | — | — | — | — |")
    doc+=['','## 哪些结果可以迁移','']
    pairs=read(OUT/'配对差与改善航次数.csv')
    for b,name in BACKBONES.items():
        ctr=[r for r in pairs if r['scope']=='overall' and r['contrast']==b+'_position_memory']
        by={r['metric']:r for r in ctr}
        pos,ang,life=(by[m] for m in ('position_m','angle_deg','life_s'))
        doc.append(f"{name}中心加入两路位置记忆，三维位置误差变化 {float(pos['delta_candidate_minus_reference']):+.3f} 米，视线角误差变化 {float(ang['delta_candidate_minus_reference']):+.3f}°，连续波束寿命变化 {float(life['delta_candidate_minus_reference']):+.3f} 秒。位置在 {pos['favorable_flights']}/59 个航次改善。按飞行日整组重抽的位置差区间为 [{float(pos['day_cluster_ci95_lo']):+.3f}, {float(pos['day_cluster_ci95_hi']):+.3f}] 米。")
        doc.append('')
    doc+=['微调中心只加本机分支，位置误差减少 2.65%，按日聚类的差区间为 −0.195 至 −0.044 米。连续几何寿命只多 0.018 秒，差区间为 −0.180 至 +0.228 秒。本机位置分支含短期时间近邻与同向复访，因此这个增量不能完全归于跨圈残差。外库单用更新微调中心时，在修正幅度大于 1 毫米的 2、3、5 秒时距点中，仅 32.0% 的位置变准；52.6% 的修正与真实所需位移的内积小于等于零。其余 15.4% 朝有利方向移动，但最终误差仍未下降。用实飞历史替换仿真外库、以及增强保留微调中心的门控，是两项可以直接用配对实验区分的改动。',
          '',
          '0.02 秒是插值探针间隔。独立使用原始约 0.2 秒的不规则遥测时刻判定，未微调中心加双记忆的连续寿命仍增加 0.667 秒，微调中心仍减少 1.200 秒；冻结联合时限的过期率则分别由约 1.00%、0.14% 变为 1.83%、0.55%。因此应按两种采样分辨率共同解读精确风险门槛。前文等风险表均按 0.02 秒插值定义。在 1% 风险下各头都签发正时限，签发时长仅为该骨干连续几何寿命均值的 17%～20%。',
          '',
          '仿真时限开发样本的非首笔付费定位距离为 235.17～429.89 米，实飞为 73.44～147.21 米。视线角速度中位数从 0.40°/秒变为 0.60°/秒。距离的取值范围完全分离，意味着冻结几何时限模型在做外推。外库也是仿真来源；目前的对照无法将运动形状、速度和站位引起的差异逐一归因。',
          '']
    chron=read(OUT/'时间留出风险校准.csv')
    doc+=['## 少量实飞标签能否校准时限','',
          '把日期按时间顺序分开。前四个飞行日的 15 航次均来自四边航线，仅用于选择时限倍率。后九个飞行日的 44 航次含三角航线 20 个、四边航线 24 个，保持中心、特征和时限模型权重冻结。这个附加检验允许少量目标域标签，属于另一种部署条件。','',
          '| 骨干 | 时限 | 仿真原门槛过期率 | 实飞前四日校准后的过期率 | 校准后提前浪费 s | 校准后过期秒数/次 |',
          '|---|---|---:|---:|---:|---:|']
    test={(r['backbone'],r['head'],r['calibration']):r for r in chron if r['split']=='later_test' and r['subset']=='ALL'}
    for b,label in BACKBONES.items():
        for a in ('G','EL'):
            x,y=test[b,a,'sim_zero_shot'],test[b,a,'real_cal']
            doc.append(f"| {label} | {HEADS[a]} | {float(x['unsafe_issues_pct']):.2f}% | {float(y['unsafe_issues_pct']):.2f}% | {float(y['missed_s']):.3f} | {float(y['unsafe_s']):.4f} |")
    doc+=['','## 如何核验','',
          '逐航次指标.csv 保留每个航次的 14 个模型组合。总体与航线均值.csv 给出总体和分航线指标。配对差与改善航次数.csv 同时给出按飞行日聚类的区间及各比较的获益航次数。三种统计方法分别处理航次权重、配对及同日相关性。多模型、多指标结果用于判断迁移方向。外推至新场地、其他基站摆位及实际射频服务仍需新的数据。',
          '']
    (OUT/'迁移检验报告.md').write_text('\n'.join(doc),encoding='utf-8')


def package():
    with ZipFile(OUT/'实飞逐笔输出与分析代码.zip','w',compression=ZIP_DEFLATED,compresslevel=2,strict_timestamps=False) as z:
        for pat in ('*.py','amov_windows.json','chronological_factors.json','source_audit.csv','support_maturity.csv','results/*.csv','events/*.npz','audit/*.csv','audit/*.json'):
            for path in HERE.glob(pat):
                if '_partial' not in path.stem and '_pilot' not in path.stem:
                    z.write(path,'work/real_transfer/'+path.relative_to(HERE).as_posix())
        for extension in ('*.csv','*.md'):
            for path in OUT.glob(extension):
                z.write(path,'outputs/'+path.name)
        z.writestr('复核说明.txt','events 含每笔时间、付费前缀摘要、实测后续位置、各模型三维中心、几何寿命及签发分位。配合原项目代码，可独立核验中心/寿命及选择倍率后的签发。重跑 Chronos 需要原始权重、独立外库、原项目环境和 AMOVFLY 原航次。\n')
    with ZipFile(OUT/'实飞逐笔输出与分析代码.zip') as z:
        assert z.testzip() is None


if __name__=='__main__':
    report()
    package()
