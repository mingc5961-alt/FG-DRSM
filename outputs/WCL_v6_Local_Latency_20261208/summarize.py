"""Aggregate the nine serial worker traces after the two freeze checks."""
import json
import os
from pathlib import Path
for name in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[name]='1'
import numpy as np
import pandas as pd
from benchmark import HERE, OUT, ARMS

def main():
    env=json.loads((HERE/'runtime_env.json').read_bytes())
    assert len(env['order'])==9 and 'after' in env
    hashes = []
    for label in ('before','after'):
        raw=(HERE/f'hash_{label}.txt').read_bytes()
        encoding='utf-16' if raw.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig'
        lines=raw.decode(encoding).splitlines()
        assert lines==['formal_freeze.sha256: ok=49, bad=0, missing=0','formal_freeze_v6.sha256: ok=128, bad=0, missing=0']
        hashes.append(lines)
    data=pd.concat(pd.read_csv(HERE/f"r{r['iteration']}-{r['arm']}.csv") for r in env['order'])
    assert len(data)==45846 and not data.isna().any().any()
    assert (data.groupby(['arm','round','scene','seed']).size()==849).all()
    assert len(data.drop_duplicates(['arm','round','scene','seed','receipt']))==len(data)
    metrics=('total_ms','center_ms','kf_ms','head_ms','tube_with_kf_ms')
    rows=[]
    for arm in ARMS:
        df=data[data.arm==arm]
        for n in (1,2,3,'all'):
            by_round=df if n=='all' else df[df['round']==n]
            for scene in ('R16','M8','all'):
                sub=by_round if scene=='all' else by_round[by_round.scene==scene]
                for metric in metrics:
                    s=sub[metric]
                    rows.append(dict(arm=arm,round=n,scene=scene,component=metric,n=len(s),mean_ms=s.mean(),
                                     p50_ms=s.median(),p95_ms=s.quantile(.95),p99_ms=s.quantile(.99),max_ms=s.max(),
                                     count_gt20ms=int((s>20).sum()),pct_gt20ms=100*(s>20).mean(),
                                     rss_median_MiB=sub.rss_MiB.median(),rss_peak_sampled_MiB=sub.rss_MiB.max()))
    stats=pd.DataFrame(rows)
    assert len(stats)==180
    stats.to_csv(HERE/'summary.csv',index=False)
    def find(arm,met='total_ms',rd='all',sc='all'):
        return stats[(stats.arm==arm)&(stats['round']==rd)&(stats.scene==sc)&(stats.component==met)].iloc[0]
    hist=env['historical_chronos_total']
    h=float(hist['p95_ms'])
    report=['# WCL v6 本机单核付费更新延迟','',
            '## Table V · 单笔更新耗时','',
            '| 服务 | 计时笔数 | Mean (ms) | P50 (ms) | P95 (ms) | P99 (ms) | >20 ms | RSS 中位 (MiB) |',
            '|---|---:|---:|---:|---:|---:|---:|---:|']
    for arm in ARMS:
        r=find(arm)
        report.append(f'| {arm} | {r.n:,} | {r.mean_ms:.2f} | {r.p50_ms:.2f} | **{r.p95_ms:.2f}** | {r.p99_ms:.2f} | {r.count_gt20ms:,} ({r.pct_gt20ms:.2f}%) | {r.rss_median_MiB:,.0f} |')
    report+= [f"| v5 加冻结 Chronos-2 第四候选（历史） | 1,056 | {float(hist['mean_ms']):.2f} | {float(hist['p50_ms']):.2f} | **{h:.2f}** | — | — | {float(hist['rss_median_MiB']):,.0f} |",'']
    r=find(ARMS[0])
    report+=[f'在相同的 5,094 笔 EDF 输入上，每个入口测量三轮。主方案整次更新的 P95 为 {r.p95_ms:.2f} ms，相比 Old-PS 的差值为 {r.p95_ms-find(ARMS[1]).p95_ms:+.2f} ms，相比自然宽度基线为 {r.p95_ms-find(ARMS[2]).p95_ms:+.2f} ms。主方案超过 20 ms 的更新共 {r.count_gt20ms} 笔，最慢 {r.max_ms:.2f} ms。','',
              f'历史 Chronos-2 整次更新 P95 与本次主方案 P95 的比值为 {h/r.p95_ms:.1f}。历史计时同机同核，使用两场轮询、每场略去前 32 笔、共 1,056 笔，原报告记录了并发诊断作业。542.55 ms 包含第四候选预测、门控及签发；历史 CSV 中 Chronos 前向所在分项 P95 为 528.46 ms。论文宜注明 workload 和负载差异，仅把这一行作为同平台量级参考。[历史计时](../WCL_v5_PreUnseal_Check_20261208/cpu_latency.csv)','',
              '## 分项与跨轮波动','',
              '| 服务 | R16 / M8 总 P95 (ms) | 第 1 / 2 / 3 轮总 P95 (ms) | 中心 P95 (ms) | KF P95 (ms) | 期限头 P95 (ms) | KF 加期限头 P95 (ms) | 逐笔 RSS 峰值 (MiB) |',
              '|---|---:|---:|---:|---:|---:|---:|---:|']
    for arm in ARMS:
        rd=' / '.join(f'{find(arm,rd=i).p95_ms:.2f}' for i in (1,2,3))
        sc=' / '.join(f'{find(arm,sc=i).p95_ms:.2f}' for i in ('R16','M8'))
        parts=' | '.join(f'{find(arm,m).p95_ms:.3f}' for m in metrics[1:])
        report.append(f'| {arm} | {sc} | {rd} | {parts} | {find(arm).rss_peak_sampled_MiB:,.0f} |')
    pres=[w['pre_samples'][-1] for w in env['order']]
    ready=sum(x['system_pct']<=15 and x['by_core_pct'][env['logical_cpu']]<=15 for x in pres)
    peak=max(w['process_peak_working_set_MiB'] for w in env['order'])
    report+= ['', '## 复现与测量边界','',
              f"- {env['cpu']['Name']}，Windows 逻辑核 {env['logical_cpu']}，平衡电源计划，系统报告频率 {env['cpu']['CurrentClockSpeed']} MHz。各进程绑同一核，BLAS 与 OpenMP 线程池均验证为 1。默认 GC 开启。整批测前与测后系统利用率为 {env['before']['system_pct']:.1f}%、{env['after']['system_pct']:.1f}%。每次最多采 12 个一秒窗口；{ready}/9 次在系统与所绑核利用率均 ≤15% 的窗口启动。Windows 未独占，采样间仍可能有后台波动。",
              '- 顺序轮换，每个入口每轮独立进程。以首场前 256 笔预热并丢弃状态，再从首笔计时。世界间新建服务与全部飞机跟踪状态，公共静态航迹库保持热态。观测准备、建服务、采 RSS、签发结果校验均在逐笔计时区外。每轮均为相同的六个世界、5,094 笔；三轮合并的 15,282 次更新含三次重复测量。',
              '- 限定 819974、819975、819976 的 R16/M8 验证世界。在计时区外按冻结 EDF 回执重建选机、预约和带噪观测。三个入口逐笔对账前缀及中心；冻结入口同时核对签发期限。九次重放的六组输入指纹一致。Old-PS 与自然宽度头沿用同一批观测，因此这里只衡量服务开销。',
              '- total 为整次 buy() 的墙钟时间。center 为 Track.paid（含公共中心与来源特征）；kf 为增量 CV-KF 更新，Old-PS 此项为零，IMM 更新已计入 center。head 为 sign 或 v5 deadlines。tube_with_kf 先逐笔相加再计算分位数。total 含调度到各函数和封装回执的开销。自然宽度调用阶段 2 相同的中心与来源准备以及冻结宽度倍率。各段分位数分别统计。',
              f'- RSS 每次 buy 后读取，含航迹库映射页；表中是计时笔的中位数／最大值。Windows 自进程启动以来的工作集峰值另见 runtime_env.json，各进程最高达 {peak:,.0f} MiB。',
              '- 逐轮／合并统计见 [summary.csv](summary.csv)，九个运行的 CPU、内存、线程池与输入指纹见 [runtime_env.json](runtime_env.json)。','',
              '## 冻结校验与本次新增文件','',
              '测前与测后均通过 v5 49/49、v6 128/128，bad=0、missing=0。[测前输出](hash_before.txt) · [测后输出](hash_after.txt)','',
              '| 新增文件 | 用途 |','|---|---|','| benchmark.py、summarize.py | 单核计时与汇总 |',
              '| cpu.json、power.txt、runtime_env.json | 环境、绑核和负载审计 |','| r1/r2/r3 开头的 CSV 与 JSON | 各入口逐笔计时、RSS 与每次运行审计 |',
              '| hash_before.txt、hash_after.txt | 原冻结验证器的输出 |','| summary.csv、REPORT.md | 完整统计及 Table V |']
    (HERE/'REPORT.md').write_text('\n'.join(report)+'\n',encoding='utf8')
    print('\n'.join(report[:13]))
if __name__=='__main__':
    main()
