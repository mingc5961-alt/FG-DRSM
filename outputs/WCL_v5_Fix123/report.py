"""Summarize frozen development and validation outcomes without suppressing failed gates."""
from analyze import *
from scipy.optimize import linprog


def sparse_development_envelope():
    """What the already evaluated policies can reach in development at <=5% risk."""
    d=data(DEV)
    d=d[(d.budget==433)&(~d.calibration.isin(['dense','strict_dense']))]
    p=d.pivot_table(index='policy',columns='scene',values=['risk_pct','load_650_mbps'])
    out=[]
    for scene in p.risk_pct.columns:
        risk=p.risk_pct[scene].to_numpy()
        rates=p.load_650_mbps[scene].to_numpy()
        sol=linprog(-rates,A_ub=risk[None,:],b_ub=[5],A_eq=[np.ones(len(p))],b_eq=[1])
        if not sol.success:raise RuntimeError(sol.message)
        out.append(dict(scene=scene,dev_grid_best_mbps=-sol.fun,dev_risk_pct=risk@sol.x))
    return pd.DataFrame(out)

def table(df):
    def fmt(v):
        if isinstance(v,(bool,np.bool_)):return '是' if v else '否'
        if isinstance(v,(float,np.floating)):return '无共同支撑' if not np.isfinite(v) else f'{v:.3f}'
        return str(v)
    return '\n'.join(['| '+' | '.join(df.columns)+' |','|'+'---|'*len(df.columns)]+['| '+' | '.join(fmt(c) for c in r)+' |' for r in df.itertuples(index=False,name=None)])
def main():
    cfg=json.loads((OUT/'locked.json').read_text(encoding='utf8'));d=data(TEST)
    pa=pd.read_csv(OUT/'risk_contrasts.csv');pr=pd.read_csv(OUT/'risk_points.csv')
    sparse=pd.read_csv(OUT/'433_validation.csv');x=d[d.budget==433];rows=[]
    for arm in ['old-ps-0.05-1-strict_dense','old-ps-0.05-1-dense','old-ps-0.05-1-mixed',cfg['sparse_policy']]:
        for scene,sub in x[x.policy==arm].groupby('scene'):
            out={k:v for k,v in sub[['load_650_mbps','risk_pct','zero','local_only','full_fallback']].mean().items()}
            rows.append(dict(scene=scene,arm=arm,**out))
    sr=pd.DataFrame(rows).drop_duplicates()
    sr.to_csv(OUT/'sparse_comparison.csv',index=False)
    by=[]
    for seed in TEST:
        for scene in SCENES:
            p=f'{scene}-{seed}-433.csv.gz'
            arm=cfg['sparse_policy'];folder='worlds' if arm.endswith('mixed') else 'sparse_extra'
            tr=pd.read_csv(OUT/folder/p);tr=tr[tr.policy==arm].dropna(subset=['life_s'])
            for source,g in tr.groupby('source'):
                by.append(dict(seed=seed,scene=scene,source=int(source),n=len(g),over=int((g.hold>g.life_s+1e-8).sum())))
    by=pd.DataFrame(by).groupby(['scene','source'])[['n','over']].sum().reset_index();by['risk_pct']=100*by.over/by.n;by.to_csv(OUT/'433_risk_by_source.csv',index=False)
    local=by[by.source.eq(2)].set_index('scene')
    over=by.groupby('scene').over.sum()
    detail='；'.join(f'{s} 有 {int(local.loc[s,"over"])}/{int(over[s])} 次超期来自仅本机来源层（该层自身超期率 {local.loc[s,"risk_pct"]:.2f}%）' for s in SCENES)
    matched=pr[pr.analysis=='dev_edges'].pivot(index=['scene','target'],columns='method',values='net_mbps').reset_index()
    primary=pa[(pa.analysis=='dev_edges')&(pa.ref=='old/blind')]
    pairs=pa[pa.analysis=='dev_edges'].copy()
    pairs.loc[pairs.delta.isna(),['lo','hi']]=np.nan
    wide=pa[(pa.analysis=='wide_edges')&(pa.ref=='old/blind')]
    val=pa[(pa.analysis=='validation_frontier')&(pa.ref=='old/blind')]
    ok=bool(primary[primary.target==1].positive_lower.all())
    audits=json.loads((OUT/'center_audit.json').read_text(encoding='utf8'))
    lines=['# WCL v5 开封前修补验证',
        f'**Fix1**：以 1.0% 实测前缀超期率为主，开发集冻结的相邻前沿端点在两组相对 PhysBlind 均达到配对区间下界大于零：{("是" if ok else "否")}。**Fix2**：433 笔两组均同时达到 320 Mbps 和 5%：{("是" if sparse.pass_both.all() else "否")}。**Fix3**：已锁定旧 IMM 无平滑中心，冻结 Chronos 默认关闭。以上是开发验证，未开启正式封存集。',
        '## Fix3　部署入口与一致性','旧 IMM 双记忆使用位置反馈，在原生、本机修正、外库修正中三选一。历史实现参数 h*=0。本报告记录开发版本，849 使用 5% 点，433 使用[开发配置](locked.json)选出的 alloc01。12 月 8 日起两个预算的正式入口统一使用 mixed，见[正式冻结协议](FORMAL_PROTOCOL.md)。平滑版只在诊断策略中实例化；既往 AMOV 的“平滑中心 + Chronos”结果不转记到现主中心。',
        table(pd.DataFrame(audits)),
        '平滑中心沿用另一个已有门控实现，门控依据与候选构造也有差异。其结果用于比较两个完整中心版本，不能把差额单独归因于是否平滑。部署入口与批量回放另以 [开发版本逐笔核对记录](development_deployment_audit.json) 对账。','## Fix1　849 笔真实 EDF 等风险归因',
        '三种期限头在相同的付费前缀上必须签发相同中心；开始选机后按各自买来的历史独立推进。每个头均重新进行 EDF 回放，网络业务到达、单价、购买时刻、累计 2.6319 秒实付保持一致。主结果取 650 Mbps 外生业务的实际交付。风险是完整十秒标签可评分签发中 d>L 的比例。Fix1 只把期限头之间的差额计入路线收益。',
        'd 是系统签给这次定位的可用秒数；L 用事后真值每 0.02 秒检查一次，取指向损失首次超过 3 dB 前的最后一个安全时刻，上限 10 秒。例如签 3.0 秒、实际连续可用 2.4 秒，就计 1 笔超期，超出 0.6 秒。每场 849 笔中有 803 笔能观察完整十秒，433 笔中为 410 笔。超期率按笔计数；传输中失准和净交付各自由实际无线时隙另算。',
        '每个场景先在两个开发种子确定两端的真实闭环策略；在五个验证母种子上重新读取端点风险，只有目标被包围时才线性混合。混合是以一定概率在整场开始时选择端点策略，匹配的是期望实测风险。两个端点均高于目标或均低于目标时留空。主表的 95% 区间按母种子配对，4,000 次均重新计算风险混合权重。valid_boot_pct 是抽样后两种方法仍共同覆盖目标的百分比；不足 100% 时，区间只描述可以配平的抽样，不能按本轮规则判定通过。',
        table(matched),'下表均为旧中心路线期限头减去对应对手，单位 Mbps。old/blind 为合并校准纯物理头；old/strat 获得同样的来源分层；smooth/ps 是平滑中心搭配同类型路线期限头。',table(pairs[['scene','target','ref','delta','lo','hi','valid_boot_pct','positive_lower']]),
        '扩大开发端点风险间隔后的预设敏感性分析，以下均相对合并校准纯物理头。',table(wide[['scene','target','delta','lo','hi','valid_boot_pct','positive_lower']]),
        '以下是用所有验证点直接画出的描述性前沿。此处端点也由验证集选取；不能取代冻结开发端点的检验。[宽括号与全部对手](risk_contrasts.csv) · [冻结开发混合权重原样迁移](dev_policy_transfer.csv)',
        table(val[['scene','target','delta','lo','hi','valid_boot_pct']]),'![实测风险与交付吞吐](fix1_frontier.png)',
        '## Fix2　稀疏校准与同模型回退',
        '密集与稀疏校准分别使用两个独立母种子，两类场景均覆盖。每架飞机的入选标签窗口至少间隔十秒，以付费前缀指纹去重。每个中心有 1,440 个校准前缀。仅本机一层从前版 1 个增至 423 个。四层权重根据时窗去重后的支持数计算；同一世界的样本仍然相关，不能把 1,440 笔当作独立世界。校准日历的选机规则为轮询，随后的 EDF 自主选机也是迁移来源。',
        '取 k=ceil((n+1)(1−α)) 阶；若层内有限秩不足则完全使用同中心合并物理头。可估计时在 n_rank=ceil(1/α−1) 至 n_min=max(100,2n_rank) 之间按样本支持线性过渡；充分支持时使用本层。对 (1−w)q₀²S_phys+wq_g²S_group 求方向图的首个越界时刻，定位噪声单独投影，不乘动态倍率。四来源不再切三个时距。保留外库越界门控，关闭本机删失乘子、逐机/全局 ACI、非中心位移。倍率作用于该头已签发的秒数，截断 0 至 10 秒并在 20 毫秒格下取整。',
        '依次列出仅密集校准严格分层、仅密集校准同框架回退、混合校准 5% 冻结默认，以及开发集选定策略。zero 是每场零签发笔数，full_fallback 统计 w=0 的物理回退；strict_dense 无回退路径，缺秩的影响体现在 zero。',table(sr),
        '冻结后的 433 笔净交付和超期率，按世界重采样给出 95% 区间。worlds_at_both 是 5 个母种子中实际同时达标的场次数；pass_both 检查本场景的均值是否同时达标。',table(sparse[['scene','load_650_mbps','load_650_mbps_lo','load_650_mbps_hi','risk_pct','risk_pct_lo','risk_pct_hi','worlds_at_both','pass_both']]),
        '在开发集上另问每组各自能达到哪里。允许每场开始时随机选择网格中的整场策略，要求该组平均超期率 ≤5%，求最大平均交付。这只是已测试的 19 种候选在两个开发种子上的上沿，用于定位瓶颈；未用其替换冻结策略。',table(sparse_development_envelope()),
        '按实际已签前缀追溯风险，source 0/1/2/3 表示无／仅外库／仅本机／双源。',table(by),detail+'。这定位了超期集中发生在哪一层。现有对照不能进一步区分原因是层内机动差异，还是轮询校准与 EDF 自主选机带来的样本差异。433 验证到此结束。',
        '## 数据与复现','[协议与种子划分](protocol.md) · [支持数](support.csv) · [逐世界账本指标](all_runs.csv) · [实测网格](validation_grid.csv) · [主中心控制开关](locked.json)',
        '运行顺序为 calibrate.py、closed_grid.py dev、closed_grid.py dev --extra433、verify_center.py、sparse_start.py、analyze.py freeze、closed_grid.py test、analyze.py summarize、verify_service.py、report.py。逐笔收据位于 worlds 与 sparse_extra。']
    (OUT/'REPORT.md').write_text('\n\n'.join(lines)+'\n',encoding='utf8')
if __name__=='__main__':main()
