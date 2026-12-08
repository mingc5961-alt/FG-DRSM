"""Describe tails using matched event IDs, thread CPU time and GC callbacks."""

from pathlib import Path
import json
import pandas as pd

A = Path(__file__).resolve().parent
D = A.parent
arm = "KF-PS-Centered"
events = pd.read_csv(A / "latency_events.csv.gz")
raw = pd.read_csv(D / "module4_latency/updates.csv.gz")
stats = pd.read_csv(A / "latency_recheck.csv")
env = json.loads((A / "latency_environment.json").read_text())
cpu = json.loads((A / "latency_affinity.json").read_text())
hardware = json.loads((A / "latency_hardware.json").read_text())
before = env["runs"][0]
after = env["runs"][-1]
lines = []


def paragraph(s):
    lines.extend([s, ""])


def table(header, rows):
    for row in [header, ["---"] * len(header), *rows]:
        lines.append("| " + " | ".join(str(v) for v in row) + " |")
    lines.append("")


def load_str(values):
    return " / ".join(f"{x:.2f}" for x in values)


paragraph("# 单逻辑核延迟复核")
paragraph(
    "同一台 AMD EPYC 7A23 服务器。重放母种子 821100–821102 在 R16/M8 的冻结 EDF 轨迹，每世界 849 笔，每入口每轮 5,094 笔。依次执行主方案、Old-PS、自然宽度，前三轮启用 GC，第 4 轮在计时区关闭 GC。每个入口每轮预热 256 笔，每个世界重置状态，逐笔核对主方案期限与归档记录。计时从调用 buy 到返回，观测准备、日志写盘、资源计数器读取和预热均在区间外。"
)
paragraph(
    f"按允许核及其 SMT 同胞在 3 秒内的最低空闲比例选核，taskset 绑定逻辑核 {cpu['cpu']}。测试前该核约 {100*cpu['idle_fraction']:.1f}% 空闲，同胞空闲率为 {', '.join(f'CPU {k} {v*100:.1f}%' for k,v in cpu['sibling_idle'].items())}。测试进程状态为 {hardware['status']['Threads']} 个线程；OMP_NUM_THREADS、OPENBLAS_NUM_THREADS、MKL_NUM_THREADS 均为 1，数值线程池也均为 1。主机无独占预留，属于相对空闲核实测。"
)
paragraph(
    f"第一笔测试前与最后一组结束后的系统 loadavg（1/5/15 分钟）分别为 {load_str(before['load_before'])} 和 {load_str(after['load_after'])}。计时组从 {before['start_utc']} 到 {after['end_utc']}（UTC）。每组起止的 loadavg 和软件版本另存。"
)
paragraph(
    "原始与复核记录的 Python 版本、两套 OpenBLAS 动态库路径、版本和单线程设置逐项相同。复核进程直接读取的 NumPy / pandas 版本为 2.5.4 / 3.1.1；正式报告通过已安装发行包的枚举记录为 1.26.4 / 3.0.1。归档未直接保存当时导入模块的版本，不能据此确认 NumPy / pandas 版本完全相同。[原环境](../runtime_env.json)"
)
table(
    ["轮次 / GC", "入口", "笔数", "Mean ms", "P50", "P95", "P99", "Max", ">20 ms"],
    [
        [
            f"{r.round} / {r.gc}",
            r.arm,
            r.n,
            *[f"{v:.3f}" for v in (r.mean, r.p50, r.p95, r.p99, r.maximum)],
            r.over20,
        ]
        for r in stats.query("scene=='all' and metric=='total_ms'").itertuples()
    ],
)
main = events[events.arm == arm]
hist = raw[raw.arm == arm]
keys = ["scene", "seed", "receipt", "uid"]
paired = main.merge(
    hist[keys + ["total_ms"]].rename(columns={"total_ms": "archived_ms"}),
    on=keys,
    validate="many_to_one",
)
assert len(paired) == 4 * 5094 and len(paired[paired.archived_ms > 20]) == 4 * 47
orig = hist.loc[hist.total_ms.idxmax()]
paragraph(
    f"正式记录为合并 P99 {hist.total_ms.quantile(.99):.3f} ms，R16 P99 {hist[hist.scene=='R16'].total_ms.quantile(.99):.3f} ms。总体最大 {orig.total_ms:.3f} ms 实际出现在 {orig.scene}（种子 {orig.seed}，回执 {orig.receipt}），当笔中心阶段占 {orig.center_ms:.3f} ms。"
)
table(
    [
        "主方案轮次",
        "R16 P99 / Max (ms)",
        "M8 P99 / Max (ms)",
        "原 47 笔中再超 20 ms",
        "原最大回执本轮 ms",
    ],
    [
        [
            rep,
            *[
                f"{x.total_ms.quantile(.99):.3f} / {x.total_ms.max():.3f}"
                for x in [v[v.scene == s] for s in ("R16", "M8")]
            ],
            int(((v.archived_ms > 20) & (v.total_ms > 20)).sum()),
            f'{v.loc[v.archived_ms.idxmax(),"total_ms"]:.3f}',
        ]
        for rep, v in paired.groupby("round")
    ],
)
paragraph(
    "下表只看主方案本轮墙钟总时长超过 20 ms 的回执。离核估计取墙钟时长减线程 CPU 时长，下限截为 0。CPU ≤20 ms 表示该笔只计线程 CPU 即回到阈值内。GC 时长为回调记录的回收期间墙钟时间，可能同时包含离核；各列可重叠。"
)
rows = []
for rep, v in main.groupby("round"):
    slow = v[v.total_ms > 20]
    rows.append(
        [
            rep,
            len(slow),
            int((slow.offcpu_ms >= 1).sum()),
            int((slow.cpu_ms <= 20).sum()),
            int((slow.involuntary > 0).sum()),
            int((slow.gc_events > 0).sum()),
            int((slow.gc_ms >= 1).sum()),
            int((slow.total_ms - slow.gc_ms <= 20).sum()),
            int((slow.major_faults > 0).sum()),
        ]
    )
table(
    [
        "轮",
        ">20 ms",
        "离核 ≥1 ms",
        "CPU ≤20 ms",
        "有非自愿切换",
        "有 GC",
        "GC ≥1 ms",
        "减 GC 后 ≤20 ms",
        "有主缺页",
    ],
    rows,
)
on = main[(main["round"] < 4) & (main.total_ms > 20)]
off = main[(main["round"] == 4) & (main.total_ms > 20)]
paragraph(
    f"启用 GC 的三轮共 {len(on)} 笔超时，其中 {int((on.gc_events>0).sum())} 笔落入 GC 回调，{int((on.cpu_ms<=20).sum())} 笔的线程 CPU 时间在 20 ms 以内，{int((on.cpu_ms>20).sum())} 笔在线程上实际执行已超过 20 ms。关闭 GC 的一轮仍有 {len(off)} 笔超时。连续轮次共用输入，但主机负载、缓存和 CPU 频率随时间变化，轮次差本身不能量化 GC 的因果效应。"
)
slow = main[main.total_ms > 20]
fast = main[main.total_ms <= 20]
paragraph(
    f"本次四轮主方案端到端 P95 和 P99 均超过 20 ms。合并仅作时长分解，在 {len(slow):,} 笔超时上，平均 center / head 为 {slow.center_ms.mean():.2f} / {slow.head_ms.mean():.2f} ms；其余回执对应 {fast.center_ms.mean():.2f} / {fast.head_ms.mean():.2f} ms。复测尾部的主要耗时位于中心计算，且签发阶段也同时变慢。GC 及可观测的线程离核等待均不足以单独解释多数超时；核间资源争用、频率及虚拟化调度的贡献本次未分别测量。"
)
paragraph(
    "正式归档的 47 笔只保存服务及分段墙钟，缺少线程 CPU、调度事件及 GC 回调。原始峰值可定位到中心更新，能否归于多租户抢占或 GC，凭该次记录无法判定。复测的非自愿切换和离核时长可说明调度参与；同机其他租户、内核活动、配额限流等来源无法仅据这些计数区分。"
)
paragraph(
    "完整 CSV 分列 all、R16、M8，五项时长各带 Mean、P50、P95、P99、Max 及 >20 ms 笔数。center_ms 为 Track.paid，kf_ms 为 OnlineTrack.update_kf，head_ms 为 sign 或 deadlines，tube_with_kf_ms 为逐笔 kf_ms + head_ms。分位数分别计算。"
)
paragraph(
    "[完整分项](latency_recheck.csv) · [逐笔配对和系统观测](latency_events.csv.gz) · [选核采样](latency_affinity.json) · [硬件和亲和性](latency_hardware.json) · [每组负载和软件](latency_environment.json) · [计时代码](latency_run.py) · [原始模块 4](../module4_latency/summary.csv)"
)
(A / "latency_recheck.md").write_text("\n".join(lines).rstrip() + "\n")
