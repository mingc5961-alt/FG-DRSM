"""Atomic UTF-8 snapshots for the formal run; reads only checkpoint markers."""
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import json,time,sys
D=Path(__file__).resolve().parent
F=D/'module1_closed_loop';P=D/'module2_fixed_prefix';R=D/'module3_real_flight';L=D/'module4_latency'
dest=D/'实时入口.txt'
def pool_size(script, busy=False):
    for path in Path('/proc').glob('[0-9]*/cmdline'):
        try:
            cmd=path.read_bytes().split(b'\0')
            if len(cmd)>2 and cmd[1:3]==[b'-B',script.encode()]:
                children=(path.parent/'task'/path.parent.name/'children').read_text().split()
                if children:
                    if busy:
                        return sum((Path('/proc')/pid/'wchan').read_text().strip() not in ('futex_wait_queue','pipe_read') for pid in children)
                    return len(children)
        except (OSError,ValueError):pass
    return 0
def live():
    after=(D/'hash_after.txt').is_file() and (D/'hash_after.txt').read_bytes()==(D/'hash_before.txt').read_bytes()
    final=after and all((D/n).is_file() for n in ['REPORT.md','paper_tables.json','array_index.json','result_audit.json'])
    t=datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y-%m-%d %H:%M:%S %Z')
    s=['WCL v6 正式确认实验 · 实时入口',f'更新时间　{t}（北京时间，每 5 秒更新，完成后保留最终快照）',
       '当前状态　'+('四模块、统计汇总、前后验签与论文报告均已完成' if final else '正式执行中'),'', '阶段                              总数   已完成   运行中   排队/待运行   单位']
    mins=(time.time()-(D/'hash_before.txt').stat().st_mtime)/60
    eta='总历时约 %.1f 分钟（自启动前验签完成计）。'%mins if final else '19:40 时估计交付时间 19:45–19:49（北京时间），以末次验签与 REPORT.md 为准。'
    s.insert(3,eta)
    s.insert(4,'并行配置　CPU 配额相当于 48 核，闭环 40 个单线程工作进程；M8 分群复核最多 12 个；延迟审计单进程单逻辑核。')
    def row(title,total,done,active,unit):
        active=min(max(0,active),total-done)
        s.append(f'{title}    {total:>5}    {done:>5}    {active:>5}    {total-done-active:>5}    {unit}')
    closed_workers=pool_size('module1.py')
    c433=len(list(F.glob('*-433.csv')));c849=len(list(F.glob('*-849.csv')))
    # Every worker executes 433 first and then 849 in the same world.
    a849=min(closed_workers,c433-c849);a433=min(max(0,closed_workers-a849),96-c433)
    row('1A　849 笔闭环                   ',4320,45*c849,45*a849,'策略运行，同世界 45 个工作点整批保存')
    row('1B　433 笔闭环                   ',384,4*c433,4*a433,'策略运行，同世界 4 个策略整批保存')
    subgroup_done=len(list(F.glob('*.subgroups.csv')))
    row('1　M8 分群吞吐复核（后处理）     ',96,subgroup_done,pool_size('subgroups.py',True),'预算分片；运行中按工作进程即时采样')
    n2=sum((P/f'{g}-{k}.npz').exists() for k in range(821100,821148) for g in ('R16','M8'))
    row('2　固定前缀，中心与期限共用面板   ',96,n2,0,'种子×场景面板，每面板 144 个共同前缀')
    for mode,title,total in [('LODO','3A　AMOVFLY 留一日',181),('past_days_only','3A　AMOVFLY 仅更早日',181),('sim_bank','3A　历史面板回归补表',59)]:
        row(title+'              ',total,len(list(R.glob(f'AMOVFLY-*-{mode}.npz'))),0,'航次×供体协议')
    row('3B　IDF 第二圈                   ',18,len(list(R.glob('IDF-*.npz'))),0,'日志；8 日主表的 8 份已包括在这 18 份内')
    p=json.loads((L/'progress.json').read_bytes()) if (L/'progress.json').exists() else {}
    done=3 if (L/'summary.csv').exists() else len(p.get('completed',[]))
    row('4　单核延迟                      ',3,done,int(bool(p.get('current'))),'方案；每方案预热 256，正式计时 5,094 次')
    if p.get('current'):s.append(f"    正在计时 {p['current']}，已记录 {p['measured']}/5094 笔（每个世界结束时更新）。")
    s+=['','共同设计　48 个母种子（821100–821147），每个种子配对 R16/M8。每世界 180 秒，650 Mbps，固定预约、EDF。','849 对照　主方案 KF-PS-Centered、KF-Base-Blind、KF-Base-Strat、自然宽度 KF、Old-PS 各 9 点，共 4,320 次。','433 对照　主方案 mixed / strict_dense、KF-Base-Blind、自然宽度 KF，共 384 次。两预算合计 4,704 次闭环策略运行。','固定前缀　4 个位置中心、8 个期限方法。共 13,824 个不同的世界内评分起点；每种方法共享这些起点。','实飞　AMOVFLY 筛查 270，纳入 181（原 59 + 新增任务 111 + 手动随机 11）。各供体协议共享航次；IDF 按 8 日等权。','统计　配对母种子或采集日聚类，4,000 次 bootstrap。重复抽样数不计作新的独立实验。','','交付进度']
    s.append(f'  闭环世界分片                 {c433+c849}/192')
    s.append(f"  M8 分群吞吐复核               {len(list(F.glob('*.subgroups.csv')))}/96 个预算分片（复用已签发回执）")
    for name,file in [('闭环配对结果',F/'nominal_paired.csv'),('实飞汇总',R/'geometry.csv'),('固定前缀汇总',P/'center_metrics.csv'),('单核耗时与运行环境',D/'runtime_env.json'),('最终一致性审计',D/'result_audit.json'),('末次冻结验签',D/'hash_after.txt'),('论文总控报告',D/'REPORT.md')]:
        s.append('  '+name+'　'+('已完成' if (after if name=='末次冻结验签' else file.is_file()) else '待完成'))
    if final:s.append('  最终结果与未达标项请见 REPORT.md。')
    s+=['','结果入口（与本文件同目录）','  REPORT.md                         论文总控报告','  module1_closed_loop/               闭环回执、分组与配对吞吐','  module2_fixed_prefix/              中心、期限与外部基线','  module3_real_flight/screening.csv   270 航次逐项筛选','  module4_latency/                   每次更新和单核分位数','  figures/                           论文草图 PNG 和 PDF','  hash_before.txt / hash_after.txt    冻结清单前后验签','  paper_tables.json                  各论文表统一 JSON','',
        '计数说明　已完成以每项原始结果成功落盘为准。闭环的工作点共享分片，分片内单点不能单独计作已完成。排队含须等待前置任务的方案。各行单位不同，不相加为独立样本数。']
    tmp=dest.with_suffix('.tmp');tmp.write_text('\n'.join(s)+'\n');tmp.replace(dest)
    return final
if __name__=='__main__':
    while not live() and '--once' not in sys.argv:time.sleep(5)
