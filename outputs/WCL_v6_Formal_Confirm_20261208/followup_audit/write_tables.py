"""Extract manuscript tables directly from the archived statistical analyses and CPU audit."""

from pathlib import Path
import pandas as pd

A = Path(__file__).resolve().parent
D = A.parent
M1, M2, M3, M4 = (
    D / name
    for name in (
        "module1_closed_loop",
        "module2_fixed_prefix",
        "module3_real_flight",
        "module4_latency",
    )
)
PS = "KF-PS-Centered"
NAT = "KF_plan_width_natural"
ARMS = [PS, "KF-Base-Blind", "KF-Base-Strat", NAT, "Old-PS"]
SCENES = ["R16", "M8"]
out = []


def read(directory, name):
    return pd.read_csv(directory / (name + ".csv"))


def number(x, digits=2):
    if pd.isna(x):
        return "无支撑"
    if abs(x) == float("inf"):
        return "−∞" if x < 0 else "+∞"
    return f"{x:.{digits}f}"


def interval(row, digits=2, keys=("estimate", "lo95", "hi95")):
    e, l, h = (number(row[key], digits) for key in keys)
    return f"{e} [{l}, {h}]"


def table(headers, rows):
    for row in [headers, ["---"] * len(headers), *rows]:
        assert len(row) == len(headers)
        out.append("| " + " | ".join(map(str, row)) + " |")
    out.append("")


def para(s):
    out.extend([s, ""])


def sparse_breakdown():
    # Original EDF receipts, scored only when the archived full future is present.
    frames = []
    for path in sorted(M1.glob("M8-*-433.receipts.csv.gz")):
        df = pd.read_csv(path)
        df = df[df.policy.str.contains(PS)].copy()
        df["scored"] = df.life_s.notna()
        df["issued"] = (df.hold > 0) & df.scored
        df["late"] = df.hold > df.life_s + 1e-8
        df["rank_zero"] = df.zero_reason.eq("rank_collapse")
        frames.append(df)
    assert len(frames) == 48
    z = pd.concat(frames)
    z = (
        z.groupby(["policy", "group", "source"])
        .agg(
            receipts=("uid", "size"),
            scored=("scored", "sum"),
            scored_positive=("issued", "sum"),
            rank_zero=("rank_zero", "sum"),
            exceeded=("late", "sum"),
        )
        .reset_index()
    )
    z.to_csv(A / "m8_sparse_sources.csv", index=False)
    return z


def table_one():
    para("## Table I　849 次购买预算下的闭环净交付")
    para(
        "每格为场景总体的等经验风险净交付（Mbps）及母种子聚类 95% CI。名义 3% 和 5% 两列依次列出实测超期率（%）、净交付（Mbps）和平均签发期限（s）。Natural KF 即 KF_plan_width_natural。"
    )
    eq = read(M1, "equal_risk").query("group=='all'").set_index(["scene", "method", "target_pct"])
    nom = read(M1, "nominal").query("group=='all'").set_index(["scene", "arm", "alpha", "metric"])
    rows = []
    for s in SCENES:
        for arm in ARMS:
            pts = [interval(eq.loc[s, arm, r]) for r in (1, 1.5, 2)]
            noms = [
                " / ".join(
                    number(nom.loc[(s, arm, a, m), "estimate"])
                    for m in ("risk_pct", "load_650_mbps", "mean_hold_s")
                )
                for a in (0.03, 0.05)
            ]
            rows.append([s, arm, *pts, *noms])
    table(["场景", "方案", "1%", "1.5%", "2%", "名义 3%", "名义 5%"], rows)
    rows = [
        [
            s,
            ref,
            *[
                interval(
                    eq.loc[s, ref, r],
                    2,
                    ("main_minus_estimate", "main_minus_lo95", "main_minus_hi95"),
                )
                for r in (1, 1.5)
            ],
        ]
        for s in SCENES
        for ref in [ARMS[1], NAT]
    ]
    table(["场景", "主方案减对手，Mbps", "1% 配对差 [95% CI]", "1.5% 配对差 [95% CI]"], rows)
    para(
        "受控风险下两场景均取得正增益。M8-U 名义 5% 时，主方案与 Blind 的实测风险为 4.09% 与 0.79%，配对差 +3.30 个百分点 [3.05, 3.57]。[全部配对差与支撑率](../module1_closed_loop/equal_risk.csv) · [图 1](../figures_ieee/fig1_849_pareto.pdf)"
    )


def table_two():
    para("## Table II　433 次购买预算下的四臂安全性")
    para(
        "风险为有完整未来真值的回执超期率，每个母种子等权。零签发原因按全部购买笔数计数。Δ 为该行方案减同组 strict_dense 的配对净交付差（Mbps）。Natural KF 不使用共形秩。"
    )
    z = read(M1, "sparse")
    rows = []
    for s, grp in [("R16", "all"), ("M8", "all"), ("M8", "R"), ("M8", "U")]:
        for arm, cal in [(PS, "mixed"), (PS, "strict_dense"), (ARMS[1], "mixed"), (NAT, "mixed")]:
            r = z[(z.scene == s) & (z.group == grp) & (z.arm == arm) & (z.calibration == cal)].iloc[
                0
            ]
            rows.append(
                [
                    s if grp == "all" else s + "-" + grp,
                    arm + " / " + cal,
                    interval(r, 2, ("risk_pct", "risk_lo", "risk_hi")),
                    number(r.hold_s),
                    f"{r.zero}/{r.receipts}",
                    r.rank_collapse if arm != NAT else "—",
                    f"{r.geometric_20ms} ({r.geometric_20ms_pct:.2f}%)" if arm != NAT else "—",
                    number(r.net_mbps),
                    (
                        "参考"
                        if (arm, cal) == (PS, "strict_dense")
                        else interval(r, 2, ("delta_mbps", "delta_lo", "delta_hi"))
                    ),
                ]
            )
    table(
        [
            "场景",
            "方案 / 校准",
            "超期 % [95% CI]",
            "签发 s",
            "零 / 总笔数",
            "秩零",
            "20 ms 拒签",
            "Mbps",
            "Δ [95% CI]",
        ],
        rows,
    )
    b = sparse_breakdown()
    for group in ["R", "U"]:
        r = b[(b.policy.str.endswith("strict_dense")) & (b.group == group)]
        c = r[r.scored_positive > 0]
        counts = "、".join(
            f"来源 {i.source} 有 {i.exceeded}/{i.scored_positive} 笔" for i in c.itertuples()
        )
        para(
            f'M8-{group} 的 strict_dense 在 {r.scored.sum():,} 笔可评分回执中超期 {r.exceeded.sum():,} 笔。正签发回执中，{counts}超期。来源 2（仅本机）的 {r.loc[r.source==2,"receipts"].sum():,} 笔购买中有 {r.loc[r.source==2,"rank_zero"].sum():,} 笔秩坍缩。'
        )
    para(
        "M8-U 的 23.04% 来自正签发后实际几何寿命短于所发期限。冻结系数显示，在仅本机来源（2），strict_dense 的条件分位数为空且权重为 1，触发秩零；在无供体来源（0），条件分位系数从 mixed 的 5.074 降至 0.869，缩小不确定性管并容许更长的签发期限。零期限本身不会超期。strict_dense 在 U 子组的平均期限为 1.53 s，mixed 为 0.83 s。闭环 EDF 的后续购买也随策略改变，来源分解不能单独识别校准与调度各自的因果贡献。只有主方案 mixed 在 R16、M8 两个总体的风险点估计均低于 5% 且无秩坍缩。M8 相对 strict_dense 的净交付差为 +3.92 [−0.54, 8.50] Mbps，吞吐判据未通过。[来源计数](m8_sparse_sources.csv) · [图 2](../figures_ieee/fig2_433_sparse_safety.pdf)"
    )


def table_three():
    para("## Table III　相同稀疏前缀下的几何有效期限与名义风险")
    para(
        "各场景 6,912 个前缀，共用 48 个配对母种子。四个等风险列单位为秒，均按原始前沿支撑域插值。最后两列为名义 5% 时的实测结果。外部三臂沿用正式确认前已经确定的参数。"
    )
    eq = read(M2, "equal_risk").set_index(["subgroup", "method", "target_pct"])
    nom = read(M2, "nominal").set_index(["subgroup", "method", "metric"])
    rows = []
    for s in SCENES:
        for arm in ARMS + ["Direct Quantile GBDT", "Cheng Margin", "Zhang BAB-AR"]:
            rows.append(
                [
                    s,
                    arm,
                    *[number(eq.loc[(s, arm, t), "estimate"], 3) for t in [1, 1.5, 2, 5]],
                    interval(nom.loc[s, arm, "risk_pct"]),
                    number(nom.loc[(s, arm, "effective_s"), "estimate"], 3),
                ]
            )
    table(["场景", "方案", "1%", "1.5%", "2%", "5%", "名义超期 % [95% CI]", "名义有效 s"], rows)
    para(
        "Direct Quantile GBDT 的名义超期率在 R16/M8 分别为 9.58%/13.63%。同一名义阈值下的期限长短须结合实际风险解读。按真实转角 >59.3° 分层时，双记忆 IMM 相对无记忆 IMM 的 3 dB 命中率增加 20.4/19.1 个百分点。异步 1 Hz 参考的正式值及相位敏感性另列。[等风险配对差、CI 和支撑率](../module2_fixed_prefix/equal_risk.csv) · [1 Hz 审计](1hz_imm_audit.md) · [图 3](../figures_ieee/fig3_turn_stratified.pdf)"
    )


def table_four():
    para("## Table IV　真实航迹上的几何有效期限")
    para(
        "AMOVFLY 共筛选 270 航次，纳入 181 航次、17 天。供体仅来自更早日期。各格为目标风险下的有效几何期限（s）及采集日聚类 95% CI。"
    )
    eq = (
        read(M3, "equal_risk")
        .query("mode=='past_days_only'")
        .set_index(["subgroup", "method", "target_pct"])
    )
    groups = ["original59", "new_task", "manual", "all"]
    table(
        ["方案", "original59，1.5%", "new_task (111)，1.5%", "manual (11)，5%", "all (181)，1.5%"],
        [
            [arm, *[interval(eq.loc[g, arm, 5 if g == "manual" else 1.5], 3) for g in groups]]
            for arm in ARMS
        ],
    )
    geo = read(M3, "geometry").query("mode=='past_days_only'").set_index(["subgroup", "metric"])
    nom = read(M3, "nominal")
    fn = nom.query("mode=='past_days_only'").set_index(["subgroup", "method", "metric"])
    table(
        ["主方案组", "航次 / 日", "3 s 位置误差 m", "3 dB 命中 %", "名义 5% 超期 % [95% CI]"],
        [
            [
                g,
                f"{geo.loc[(g,'position_m_3s'),'flights']} / {geo.loc[(g,'position_m_3s'),'days']}",
                number(geo.loc[(g, "position_m_3s"), "estimate"]),
                number(geo.loc[(g, "beam_pass_pct_3s"), "estimate"]),
                interval(fn.loc[g, PS, "risk_pct"]),
            ]
            for g in groups
        ],
    )
    para(
        "手动组的名义风险为 6.12%，且只有 5 个采集日。等风险对比与名义风险回答不同问题。原 59 航次沿用历史仿真供体时，主方案相对自然宽度在四个等风险点的配对区间均包含零。"
    )
    idf = nom[nom.method == "Full minus No-local"].set_index(["subgroup", "metric"])
    table(
        [
            "IDF 第 2 圈，Full − No-local",
            "有效期限差 s [95% CI]",
            "几何寿命差 s",
            "指向误差差 °",
            "有效期限正增益天数",
        ],
        [
            [
                g,
                interval(idf.loc[k, "delta_effective_s"], 3),
                interval(idf.loc[k, "delta_life_s"], 3),
                interval(idf.loc[k, "delta_angle_deg"], 3),
                "8/8",
            ]
            for k, g in [("cohort", "8 日首份合格日志"), ("eligible_logs", "8 日全部 18 份日志")]
        ],
    )
    para(
        "每份日志冷启动，在两圈之间保留在线状态；各日等权，18 日志与 8 日主表共用采集日。有效期限取签发期限与真实几何波束寿命的较小者。[逐日配对](../module3_real_flight/idf_day_pairs.csv) · [图 4](../figures_ieee/fig4_real_flight.pdf)"
    )


def table_five():
    para("## Table V　单核服务端到端更新耗时")
    orig = read(M4, "summary").query("scene=='all' and component=='total_ms'")
    raw = pd.read_csv(M4 / "updates.csv.gz")
    new = read(A, "latency_recheck").query("scene=='all' and metric=='total_ms'")
    rows = []
    for arm in [PS, "Old-PS", NAT]:
        r = orig[orig.arm == arm].iloc[0]
        rows.append(
            [
                arm,
                "正式",
                r.n,
                *[number(r[k], 3) for k in ["mean", "p50", "p95", "p99", "maximum"]],
                ((raw.arm == arm) & (raw.total_ms > 20)).sum(),
            ]
        )
        for r in new[new.arm == arm].itertuples():
            rows.append(
                [
                    arm,
                    f"{r.round} / {r.gc}",
                    r.n,
                    *[number(v, 3) for v in [r.mean, r.p50, r.p95, r.p99, r.maximum]],
                    r.over20,
                ]
            )
    table(["入口", "轮次 / GC", "笔数", "Mean ms", "P50", "P95", "P99", "Max", ">20 ms"], rows)
    para(
        "每行含 6 个世界。各轮固定相同输入，延迟观测共享主机。四轮计时分别保留；场景 P99、GC 与失调度诊断见复核报告。[五项分解](latency_recheck.csv) · [延迟归因与环境](latency_recheck.md)"
    )


if __name__ == "__main__":
    para("# WCL v6 正文备表")
    para(
        "模拟推断单位为母种子，实飞推断单位为采集日。正式分析采用 4,000 次配对 bootstrap（种子 12072026），给出逐项双侧 95% CI；多个风险点和对手共用样本。以下所有等风险点、名义值和区间均取自已封存的统计表。"
    )
    for fn in (table_one, table_two, table_three, table_four, table_five):
        fn()
    (A / "paper_ready_summary.md").write_text("\n".join(out).rstrip() + "\n")
