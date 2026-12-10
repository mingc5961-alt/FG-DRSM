"""Render the expansion ledger as a UTF-8 text file beside the resume entry point."""
import csv
import hashlib
import json
import os
import re
import shutil
import tempfile
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from resources import workers

HERE = Path(__file__).resolve().parent
STATE = HERE / "state"
# A row counts stage-specific method packages. A package covers every required
# panel, operating point and model variant for that method in that stage.
GROUPS = {
    "E1 物理中心": ["C0", "C1", "C2", "C3", "C10", "C11"],
    "E1 期限头": ["T0", "T1", "T2", "T3", "T4", "T5a", "T5b", "T6", "T7", "T8", "T9"],
    "E1 中心与期限联合消融": ["C10+T7", "C11+T8"],
    "E2 深度与基础模型": [f"C{i}" for i in range(4, 10)],
    "E3A 仿真闭环": [f"L{i}" for i in range(2, 11)],
    "E3B 实飞链路": [f"L{i}" for i in range(11)],
    "E4 定位预算扫描": ["L0", "L2", "L3", "L5", "L6"],
    "E5 单核延迟与内存": [f"D{i}" for i in range(7)],
}


def render():
    ledger = json.loads((STATE/"progress.json").read_text())
    checks = ledger["archive_checks"]
    checked = []
    for key in ("sim", "loop", "real"):
        path = STATE/f"smoke_{key}.json"
        if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == checks.get(key):
            checked.append(key)
    # Future stage runners can publish one status per complete method package.
    states = ledger.get("method_status", {})
    total = [0]*5
    rows = []
    for group, methods in GROUPS.items():
        statuses = [states.get(group, {}).get(method, "未启动") for method in methods]
        counts = [statuses.count(s) for s in ("完成", "运行中", "排队", "未启动")]
        if sum(counts) != len(methods):
            raise ValueError(f"未知任务状态 {group}")
        values = [len(methods), *counts]
        total = [a+b for a,b in zip(total, values)]
        rows.append(" ｜ ".join([group, *(str(v) for v in values), "、".join(methods)]))
    with (STATE/"fixed_prefix_inventory.csv").open() as stream:
        panels = list(csv.DictReader(stream))
    prefixes = sum(int(row["scored_prefixes"]) for row in panels)
    disk = shutil.disk_usage(HERE)
    stamp = datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(timespec="seconds")
    start=(HERE/'hashes/hash_before_E0.txt').stat().st_mtime
    elapsed=(time.time()-start)/60.
    eta=ledger.get('active_job_eta_min')
    timing=f"自 E0 开始历时 {elapsed:.1f} 分钟。"
    if eta is not None:timing+=f" 当前任务按已完成分片平均速度估计剩余 {eta:.1f} 分钟。"
    timing+=" 全矩阵 ETA 待各阶段有实测速度后估计。" if 'E6' not in ledger['completed_stages'] else ""
    lines = [
        "FG-DRSM 全量扩展补跑实施进度", f"更新时间　{stamp}（北京时间）",
        f"当前阶段　{ledger['stage']}　{ledger['status']}", timing,
        f"阶段验收　{len(ledger['completed_stages'])}/7（E0 至 E6）",
        "", f"正式实验合计　计划 {total[0]} 个方法包，已完成 {total[1]}，尚未完成 {total[0]-total[1]}。",
        f"未完成明细　运行中 {total[2]}，已进入执行队列 {total[3]}，未启动且未入队 {total[4]}。",
        "计数单位　同一阶段、同一方案编号计一包。该包须跑齐所需面板、种子或航次、子版本及工作点。",
        "E0 验收和 E6 统计交付单列。历史正式结果只作参照，本轮计数只含本轮工作。",
        "", "实验类型 ｜ 计划 ｜ 完成 ｜ 运行中 ｜ 排队 ｜ 未启动 ｜ 包含方案",
        *rows, "", "范围与运行规模",
        "• 修订增量：M8 849 有 4 × 48 = 192 个预注册闭环工作点。延迟生效涵盖 7 个实现（L2 两种），每种有 2 场景 × 48 种子 × 2 个实测耗时分位数，共 1,344 个非零延迟对照。",
        "• AMOVFLY 增加 past_days_other_uav，181 航次均检查日期和机号。阶段 E1 的 874 个单元已包含此协议。",
        "• E1 和 E2 共用 4 个面板。R16、M8 各 48 个种子，AMOVFLY 181 航次，IDF_DS 18 日志；IDF 的 8 日主表与日志敏感性表有重叠。",
        "• E1 的 C3 含两个时钟。T5a 和 T5b 单列，两种中心口径、风险档与分层作为包内结果。",
        "• E3A 同一编号下的中心、期限头和调度变体合计一包。L7 的两套账本与 L0 同台扣时延对照在 L7 包内验收。",
        "• 两份规范并集另含总清单待补的 E3A L8 稀缺预算、E3B L6 单机周期对照各一包，已计入上表。",
        "• E4 有 5 种系统 × 6 档预算 × 2 场景。按 24 或 48 个种子，每个工作点有 1,440 或 2,880 个组合，含可复用组合。",
        "• E5 有 7 类、12 个具名模型或配置。每个快速配置测 5,094 笔，每个重型配置至少测 512 笔。",
        f"• 已清点归档的 {len(panels):,} 个种子场景或航次/日志，合计 {prefixes:,} 个评分前缀（各外库口径共用的前缀只计一次）。",
        f"• E2 六模型在这些前缀上各评一次，即 {prefixes*6:,} 个模型×前缀评分。历史日训练、跨域对照及闭环另计。",
        "• 基础覆盖量（方法包×评估单元，闭环另乘预算，每种预算只计一个工作点）",
        f"  E1 {19*len(panels):,}，E2 {6*len(panels):,}，E3A 1,536，E3B 4,378，E4 1,440–2,880。",
        "  E1–E4 合计约 1.47 万–1.62 万个覆盖组合，含历史结果重叠项与可共享计算；数量含不同方法共享的评估单元。",
        "  E3A 按七个双预算方案、两个单预算方案 × 48 种子 × 2 场景；E3B 按 11 个方案 × 199 条航次/日志 × 2 档稀疏度。",
        "• E5 按 9 个快速配置和 3 个重型配置估算，至少 47,382 笔单核计时（另计预热）。",
        "", f"E0 归档冒烟与验收　已有归档 {len(checked)}/3 项通过；实飞 L0 按已确认口径在 E3B 首测。",
    ]
    for key, name in (("sim","仿真 C0/T0，R16 种子 821100，144 个前缀"),
                      ("loop","仿真 L0，同种子 849 笔闭环回执"),
                      ("real","实飞 C0/T0，past_days_only，49 个前缀")):
        lines.append(("已核验　" if key in checked else "待核验　")+name)
    bench = STATE/"progress_write_benchmark.json"
    if bench.is_file():
        cost = json.loads(bench.read_text())
        lines.append(f"本机进度刷新　{cost['samples']} 次热缓存实测，账本和文本合计 P50 {cost['p50_ms']:.2f} ms，P95 {cost['p95_ms']:.2f} ms。")
        lines.append("协调进程在分片边界更新进度，中文文本常规刷新间隔至少 10 秒，阶段结束立即刷新。")
    fit=HERE/'E1/calibration_v2/gbdt_v6.json'
    if fit.exists():
        data=json.loads(fit.read_bytes())
        lines.append(f"v6 主表　{data['features']} 维动态特征，Direct 拟合 {data['train_direct']} 笔，CQR 训练 {data['train_cqr']} 笔、独立后校准 {data['calibrate_cqr']} 笔。")
    lines.extend(["锁定的实际任务清单（不同单位分开计数）",
                  "E1 固定重放 874 个面板单元，另有 295 个双时钟单元及 874 个 ACI 单元。",
                  "E2 去重复用后共有 3,459 个模型预测分片。C4/C5/C7 各 665，C6/C8 各 295，C9 共 874。",
                  "E3A 常规矩阵 21,696 个逐种子配置；M8 另加 192。E3B 共 1,556 个航次/协议/间隔组合，L7 跨协议共享。",
                  "E4 首 24 个配对种子 × 两场景 × 六档预算 × 五种系统 × 八个工作点，共 11,520 项，允许复用相同配置。",
                  "E5 含 L1 和 L2 Natural 独立计时在内，合计 57,570 笔正式计时，另计预热。"])
    lines += ["验收口径　实飞 L0 在 E3B 首测。E0 按已有归档对齐。",
              "E6 交付状态见阶段验收行；提交与远端回读记录在 state/published.json。",
              "", "资源与换机安排",
              f"当前 CPU 阶段默认上限 {workers()} 个工作进程，每个进程的数值库单线程。可用 WCL_WORKERS 下调上限。",
              "E2 训练与固定前缀推理、E3 的 L7 推理使用单 GPU 进程。独立种子、航次和 CPU 链路重放可分片并行。",
              "无 GPU 服务器接手需携带权重和 wireless/ 下的 L7_ideal.npz 与 JSON。E5 后逐笔验证延迟 EDF 选机，一致的场景可在 CPU 上复用 GPU 预测，出现分歧的场景需 GPU。",
              "迁移时携带新实验目录、模型缓存和同版本仓库及只读数据。在目标机配好数值环境，再执行 bash resume_expansion.sh --check-transfer。",
              "E5 全部模型在同一台服务器屏蔽 GPU 后单核顺序计时，使用该机 D0、D5 的 P50 结算对应闭环时延。",
              "", "运行空间（实验输出与模型缓存共用 /data 分区）",
              f"可用 {disk.free/2**30:.2f} GiB（{disk.free/10**9:.2f} GB），总容量 {disk.total/2**30:.2f} GiB，已用 {disk.used/2**30:.2f} GiB。",
              "空间随其他进程写入变化。刷新本文件可在本目录执行 python3 -B progress_report.py。"]
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", suffix=".tmp", dir=HERE, delete=False) as tmp:
        tmp.write("\n".join(lines)+"\n")
    os.chmod(tmp.name, 0o644)
    os.replace(tmp.name, HERE/"实时进度.txt")


class ProgressDisplay:
    """Rate-limit display writes in the coordinator. Receipts remain independent."""
    def __init__(self, interval_s=10):
        self.interval_s = interval_s
        self.last_update = None

    def update(self, *, force=False):
        now = time.monotonic()
        if force or self.last_update is None or now - self.last_update >= self.interval_s:
            render()
            self.last_update = now


if __name__ == "__main__":
    render()
