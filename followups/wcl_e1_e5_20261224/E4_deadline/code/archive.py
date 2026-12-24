"""Assemble a validated publication package, or a clearly marked historical subset."""
from pathlib import Path
from e5base import sha,write,read
import pandas as pd
import os,zipfile,hashlib,shutil,sys,re
import numpy as np
def make_report():
    import subprocess
    subprocess.run([sys.executable,'-B','code/audit_inputs.py'],check=True)
    tab=pd.read_csv('results/final_TEST.csv')
    pairs=pd.read_csv('results/final_pairs.csv')
    assert len(tab)==180 and len(pairs)==144
    s=tab[tab.target==1.5]
    x=pairs[(pairs.target==1.5)&(pairs.other=='CQR')].sort_values(['panel','budget'])
    assert len(x)==18
    for name in ['preview','partial','anchor']:
        prev=pd.read_csv('results/'+name+'_pairs.csv')
        cols=['budget','panel','target','other']
        q=prev.merge(pairs,on=cols,validate='one_to_one',suffixes=('_old','_new'))
        assert len(q)==len(prev) and (q.comparable_old==q.comparable_new).all()
        for k in ['F_alpha','other_alpha','F_upper','other_upper','F_T_s','other_T_s','delta_ms']:
            np.testing.assert_allclose(q[k+'_old'],q[k+'_new'],rtol=0,atol=1e-7,equal_nan=True)
    lines=['# 定位预算与波束有效复用期限','',
           '**在 1.5% 越期风险上限下，双源策略的增益取决于定位预算和对照方法。** 在 609、705、801、849、945 次定位条件下，F 在 R16 和 M8 的有效期限都长于两种单源策略。与 CQR 比较时，F 仅在 321 次定位时于两场景均显示出明确的正向差异。不能把这一结果推及所有稀疏定位设置。','',
           '五种方法均按固定轮询观测下的有效复用时间选择倍率。下表的差值均为 FG-DSRM 减相应对照。仅当双方都通过两个场景的风险复核与测试时，才报告配对差。数据来自此前使用过的仿真世界，以下区间为补充性逐项区间。','',
           '![九预算期限与越期风险](figures/final_main.png)','',
           '## 1.5% 风险上限下的工作点','',
           '|方法|通过测试的预算数 / 9|复核未通过|测试风险未通过|无可行倍率|',
           '|---|---:|---|---|---|']
    for a in ['F','CQR','SE','SL','K']:
        u=s[(s.panel=='R16')&(s.arm==a)]
        def failed(which):return '、'.join(str(b) for b in u[u.status==which].budget) or '无'
        lines.append(f'|{a}|{u.qualified.sum()}|{failed("CHECK_failed")}|{failed("TEST_failed")}|{failed("infeasible")}|')
    lines+=['','## 同一指向下的期限策略对照','',
            '表中为平均有效期限差，单位为毫秒。SE 只读外库，SL 只读本机历史，K 为物理模型。正值表示 F 的有效时间更长。未通过复核或测试的工作点用缺口表示。','',
            '|定位次数|R16 对 SE|M8 对 SE|R16 对 SL|M8 对 SL|R16 对 K|M8 对 K|',
            '|---:|---:|---:|---:|---:|---:|---:|']
    for b in sorted(s.budget.unique()):
        vals=[]
        for a in ['SE','SL','K']:
            for g in ['R16','M8']:
                z=pairs[(pairs.target==1.5)&(pairs.budget==b)&(pairs.other==a)&(pairs.panel==g)]
                assert len(z)==1
                v=z.delta_ms.item()
                vals.append('—' if pd.isna(v) else '0.0' if abs(v)<1e-9 else f'{v:+.1f}')
        lines.append('|'+str(b)+'|'+'|'.join(vals)+'|')
    lines+=['','在 225 次定位时，F 与 SE、SL 在每个测试世界中的有效时间总和及越期事件数一致。321 次时，F 和 SL 仍一致。这些配对差的重采样分布退化，表中的零不代表一般性的等效结论。433 次时，F 相对 SL 在两场景仅延长约 1 ms。','',
            '609 次时，F 相对两种单源策略的期限更长，实际越期率亦更低。其他预算下风险与时长的变化方向不完全相同。例如 945 次时，M8 中 F 相对 SE 延长 226.3 ms，越期率增加 0.383 个百分点。相同风险上限不能解释为相同实际风险。','',
            '## F 与 CQR 的期限差与实际越期率','',
            '|场景|定位次数|F 期限（s）|CQR 期限（s）|期限差及 95% 区间（ms）|F / CQR 风险（%）|',
            '|---|---:|---:|---:|---:|---:|']
    def fmt(v):return f'{v:.3f}' if pd.notna(v) else '—'
    for r in x.itertuples():
        effect=(f'{r.delta_ms:+.1f} [{r.delta_ms_lo:+.1f}, {r.delta_ms_hi:+.1f}]' if r.comparable else '未满足比较条件')
        lines.append(f'|{r.panel}|{r.budget}|{fmt(r.F_T_s)}|{fmt(r.other_T_s)}|{effect}|{fmt(r.F_R_pct)} / {fmt(r.other_R_pct)}|')
    lines+=['','225 次时，两场景的配对区间均跨零。321 次时，F 在 R16 和 M8 分别长 127.8 和 150.7 ms。433 次时 CQR 的 R16 复核风险点估计为 1.322%，但单侧 95% 上界为 1.646%，故两场景均不参与合格排名。513 次及以上的六个预算点均为 CQR 的期限更长。九个离散预算不能确定精确的交叉位置。']
    strict=tab[(tab.target==1.)&(tab.panel=='R16')]
    lines+=['','## 1.0% 风险上限敏感性分析','',
            '在较严格的风险条件下，各方法通过复核和测试的预算数如下。','',
            '|方法|通过预算数 / 9|未通过的定位次数|','|---|---:|---|']
    for a in ['F','CQR','SE','SL','K']:
        y=strict[strict.arm==a]
        missing='、'.join(str(u) for u in y[~y.qualified].budget) or '无'
        lines.append(f'|{a}|{y.qualified.sum()}|{missing}|')
    lines+=['','![较严上限](figures/final_strict.png)','',
            '空心点表示测试未通过，缺失处没有合格复核值。风险误差棒为单侧 95% 上界。期限与利用率误差棒为双侧 95% 区间。不同风险上限各自选点。','',
            '[实验方法](README.md) · [全部测试表](results/final_TEST.csv) · [全部配对表](results/final_pairs.csv) · [历史与消融证据](EVIDENCE_CN.md)']
    counts=pd.read_csv('results/final_sources.csv').groupby('split')[['E4','E5','replay']].sum()
    lines+=['','## 逐条核对的数据来源','',
            '每条记录对应一次分区、方法、场景、定位预算、种子和倍率的组合。两档风险上限选到相同倍率时只计一条。下表统计记录数，并非独立样本数或运行时长。E4 包含原 CPU 队列并行生成的固定观测记录，E5 提供 433 和 849 两档数据。补算只覆盖所需倍率缺失的部分。','',
            '|阶段|复用 E4|复用 E5|期限实验补算|复用占比|','|---|---:|---:|---:|---:|']
    for stage in ['TUNE','CHECK','TEST']:
        r=counts.loc[stage]
        ratio=(r.E4+r.E5)/r.sum()
        lines.append(f'|{stage}|{r.E4:,}|{r.E5:,}|{r.replay:,}|{ratio:.1%}|')
    lines+=['','[按方法与预算拆分的来源表](results/final_sources.csv)。复核和测试逐条校验记录摘要、窗口数、事件数、签发时长、真实寿命和有效时长。开发集逐组重算期限和风险，核对完整倍率网格。']
    Path('REPORT_CN.md').write_text('\n'.join(lines)+'\n')
def selected(history):
    paths=[Path('EVIDENCE_CN.md')]
    for k in ['historical_849','historical_849_pairs','recalibrated_pairs','original_joint_tests','mechanism_fixed','flight','flight_pairs','previous_four_gate_pairs']:
        paths.append(Path('results/'+k+'.csv'))
    for n in ['mechanisms','flight']+([] if history else ['final_main','final_strict']):
        paths.extend(Path(f'figures/{n}.{ext}') for ext in ['png','pdf','svg'])
    if not history:
        paths.extend(Path(f) for f in ['README.md','REPORT_CN.md','run.sh','env.sh','config/analysis.sha256','config/upstream.sha256'])
        paths.extend(Path('code').glob('*.py'))
        paths.extend(Path('config').glob('*.json'))
        for pattern in ['first_*','K_*','final_*']:paths.extend(Path('results').glob(pattern))
    return sorted(set(paths))
def package(history):
    if not history:make_report()
    paths=selected(history)
    assert all(p.is_file() and not p.is_symlink() and p.stat().st_size>0 for p in paths)
    manifest=''.join(f'{sha(p)}  {p}\n' for p in paths)
    if not history:Path('SHA256SUMS').write_text(manifest)
    name='E4_evidence.zip' if history else 'E4_deadline.zip'
    tmp=Path(name+'.tmp')
    with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as z:
        for p in paths:z.write(p)
        z.writestr('SHA256SUMS',manifest)
    with zipfile.ZipFile(tmp) as z:
        assert z.testzip() is None
        for line in manifest.splitlines():
            h,f=line.split('  ',1)
            assert h==hashlib.sha256(z.read(f)).hexdigest()
    tmp.replace(name)
    dest=Path('/mnt/data')
    if dest.is_dir():
        for f in ([name,'figures/mechanisms.pdf','figures/flight.pdf'] if history else [name,'REPORT_CN.md','figures/final_main.pdf','results/final_pairs.csv']):
            file=Path(f).name
            if not file.startswith('E4_'):file='E4_'+file
            shutil.copyfile(f,dest/(file+'.tmp'))
            (dest/(file+'.tmp')).replace(dest/file)
    print(name,len(paths),'members plus verified manifest')
if __name__=='__main__':package('--historical' in sys.argv)
