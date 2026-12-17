from study_config import *
from matrix import grid
data=N/'staging/fit'
training={x['arm'][:2]:x for x in map(read,(N/'staging/probe').glob('*/training.json'))}
assert all(training[x]['steps']==128 for x in ['C4','C7'])
items={}
for a in BASE:
    key=a.split('-')[0]
    group=[]
    for g in PANELS:
        p=read(data/'parallel'/(a+'_'+g+'.json'))
        assert p['future_test'] and not p['retrieval_violations']
        if a in ('C4-A','C7-A','F'):
            s=read(data/'serial'/(a+'_'+g+'.json'))
            for k in ('prefix_hash','centers','life_hash','packed_sha','world','arrivals','effective','mbps','min_user','events','users'):
                assert s[k]==p[k],(a,g,k)
        group.append(p)
    items[key]=dict(single_max_s=max(t['seconds'] for t in group),size=max(t['bytes_stored'] for t in group),pss=max(t['pss_mib'] for t in group),rss=max(t['peak_rss_mib'] for t in group))
rate=read(data/'throughput.json')
assert len(rate['jobs'])==8
workers=8
items['C7']['single_max_s']=max(items['C7']['single_max_s'],rate['elapsed'])
counts=Counter(x[3].split('-')[0] for x in grid())
assert counts['C7']==counts['C4']==6912 and sum(counts.values())==19584
main={'C4':252544,'C7':62976}
diag={'C4':16512,'C7':4096}
train=sum((main[a]+diag[a])*t['step_s'] for a,t in training.items())/3600
testwall=sum(items[a]['single_max_s']*n for a,n in counts.items())/3600/workers
testbytes=sum(items[a]['size']*n for a,n in counts.items())
devrate=sum(items[a]['single_max_s'] for a in ('C4','C7'))/2/3600/workers
timing=sum(items[a]['single_max_s']*(2 if a.startswith('C') else 1) for a in items)*15410/849/3600
extra=256*devrate
low=train+timing+testwall+devrate*5120+extra
high=train+timing+testwall+devrate*15360+extra
table(N/'eta_by_family.csv',[dict(family=k,**z,test_cells=counts[k],cpu_h=counts[k]*z['single_max_s']/3600,probe_ms=training[k]['step_s']*1000 if k in training else '',gpu_peak_MiB=training[k]['peak_mib'] if k in training else '') for k,z in items.items()])
report=f"""# 资源预检与工期

UTC {v.now()}。母种子 9624000 八项回放、冻结签名、704 世界校验均通过。FIT 9623000 的 F、C4-A、C7-A 在 R16 与 M8 的串行与并行 EDF 完整轨迹及压缩事件摘要一致。五个基准臂都通过未来扰动检查。神经服务未调用检索。用 FIT 9623001 至 9623004 的 C7-A 额外实测 8 场混合 OPEN 与 EDF。所有预估只使用 FIT 和临时训练资源数据。

|系列|128 步用时 s|单步 ms|显存峰值 MiB|主训练步数|诊断步数|预计 GPU 小时|
|---|---:|---:|---:|---:|---:|---:|
"""
for a,t in training.items():
    report+=f"|{a}|{t['seconds']:.3f}|{t['step_s']*1000:.2f}|{t['peak_mib']:.1f}|{main[a]}|{diag[a]}|{(main[a]+diag[a])*t['step_s']/3600:.2f}|\n"
report+=f"""
批量 32，FP32，禁用 TF32。临时 D1 探针按冻结训练输入试跑，不保留参数。每步包含初次启动的摊销。计时表中的显存为 PyTorch 分配量，不含 CUDA 上下文及驱动。整机 GPU 训练仅用一张 Quadro RTX 6000。CPU 配额 11.5 核，内存上限 45.96 GiB。单进程 RSS 峰值最高 {max(i['rss'] for i in items.values())/1024:.2f} GiB。单 CPU 进程用一个线程。CPU 回放走 AVX2，保持首世界已验证的计算路径。

C7 的 8 场并行实测 {rate['elapsed']:.1f} 秒，即每小时 {8*3600/rate['elapsed']:.1f} 场。该测量与另一组 FIT 短暂重叠。保守按 8 并发排期，其他系列用两场含初始化的较长耗时推算。单臂单场时长、体积、CPU 小时详见 eta_by_family.csv。实际时长随共享主机的内存带宽和可行倍率而变。

|阶段|实算任务量|预计墙钟小时|
|---|---:|---:|
|离线训练|10 主训练及 2 诊断|{train:.2f}|
|单核计时|7 × 15,282 加预热|{timing:.2f}|
|同计算量 FIT 诊断|256|{extra:.2f}|
|TUNE、CHECK|5,120 至 15,360|{5120*devrate:.1f} 至 {15360*devrate:.1f}|
|TEST|19,584|{testwall:.1f}|
|计算合计|不含恢复、建缓存、校准、审计、统计和打包|{low:.1f} 至 {high:.1f}|

当前数据盘余量 {shutil.disk_usage(N).free/2**30:.2f} GiB。按压缩轨迹、逐笔事件和摘要估算 TEST 约 {testbytes/2**30:.2f} GiB，开发阶段不超过约 {max(items[k]['size'] for k in ('C4','C7'))*15360/2**30:.2f} GiB，D81 约 1.68 GiB。另预留 4 GiB 运行空间和汇报、打包空间。按任务签名及文件校验续跑，训练按 2,500 步及每轮末存盘。以上估计不改变任何实验臂或锁定条件。
"""
write(N/'ETA.md',report.encode())
frozen(L/'fit.json',dict(verified=True,workers=workers,fit=items,gpu_hours=train,estimated_hours=[low,high],
    inputs=signed([N/'verdict.json',N/'anchor_audit.csv',N/'world_inputs.csv',L/'turn.json',C/'D1.json',N/'ETA.md',*data.rglob('*.json'),*(N/'staging/probe').glob('*/training.json')])))
print(report)
