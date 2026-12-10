"""Refresh on demand or once per minute during the patch run."""
from pathlib import Path
from datetime import datetime
import json,shutil,time,sys
root=Path(__file__).resolve().parent
def update():
    cache=root/'cache'
    dev=list((cache/'development').glob('*.json'))
    fixed=[json.loads(f.read_bytes()) for f in (cache/'fixed_v2').glob('*.json')]
    blind=sum(len(d) for d in fixed if d[0]['seed']>=822000)
    nominal=sum(len(d) for d in fixed if d[0]['seed']<822000)
    specs=[('开发闭环（世界×配置）',len(dev),288),('新种子盲测（世界×固定配置×延迟账本）',blind,216),('跨域固定部署（航次或日志×协议，各含三臂）',len(list((cache/'cross').glob('*.json'))),380),('Zhang 细网格（世界或航次或日志×协议，各含两中心和 T0）',len(list((cache/'prefix').glob('*/*/*.csv.gz'))),494),('原名义延迟账本（世界×方法×延迟）',nominal,2016),('M8 新工作点（世界×配置）',len(list((cache/'fine').glob('*.json'))),240),('实飞共享重放（航次或日志×协议×间隔，各含 15 个方法）',len(list((cache/'real_v2').glob('*/*/*/*.json'))),760)]
    usage=shutil.disk_usage(root)
    text=[f'投稿前独立复验进度　{datetime.now():%Y-%m-%d %H:%M:%S}（本机时间）','每行计量单位见括号。已完成按原子分片计数。最后一列包括在算和待算分片。','项目 | 已完成 | 计划 | 剩余']
    text.extend(f'{name} | {done} | {total} | {total-done}' for name,done,total in specs)
    text.append(f'实验分片/账本合计 | {sum(r[1] for r in specs)} | {sum(r[2] for r in specs)} | {sum(r[2]-r[1] for r in specs)}')
    text.append(f'磁盘可用 {usage.free/2**30:.1f} GiB，共 {usage.total/2**30:.1f} GiB。')
    if (root/'PATCH_REPORT.md').exists() and (root/'queue_conservation_audit.json').exists():
        audit=json.loads((root/'queue_conservation_audit.json').read_bytes())
        count=audit['scope']['real_L7_CPU_reconstruction']['rows_failing_archive_bits_or_unlock']
        text.append(f'全部计算、汇总、出图与结束验签已完成。实飞 L7 有 {count} 行未通过原账本复现；投稿验收结果见 PATCH_REPORT.md。' if count else '全部计算、汇总、出图与结束验签已完成。')
    else:text.append('统计汇总、出图、验签和推送单独验收。')
    temp=root/'实时进度.txt.tmp';temp.write_text('\n'.join(text)+'\n');temp.replace(root/'实时进度.txt')
if __name__=='__main__':
    update()
    while '--watch' in sys.argv and not (root/'PATCH_REPORT.md').exists():
        time.sleep(60);update()
