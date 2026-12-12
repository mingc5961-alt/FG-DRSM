from pathlib import Path
import datetime,time,os,csv,hashlib,fcntl,traceback
from collections import Counter
B=Path(__file__).resolve().parent;D=B.parent
M=Path('/mnt/data');M.mkdir(exist_ok=True,parents=True)
def sha(n):
    f=D/n
    return hashlib.sha256(f.read_bytes()).hexdigest() if f.exists() else 'pending'
def alive(pid):
    try:return Path('/proc',str(pid),'stat').read_text().split()[2] not in ('X','Z')
    except (OSError,IndexError):return False
def write(f,s):
    tmp=f.with_name('.'+f.name+'.tmp');tmp.write_text(s,encoding='utf8');tmp.replace(f)
rows=list(csv.DictReader(open(D/'plan/matrix.csv',encoding='utf-8-sig')))
inventory=list(csv.DictReader(open(D/'experiment_inventory.csv',encoding='utf-8-sig')))[:-1]
block={r['cell_id']:r['block'] for r in rows}
method_order=['F','Q','K','KS','DQ','CQR','CM','ZB','NM']
def report():
    running={};failed=set()
    for f in (B/'active').iterdir():
        if not f.name.isdigit() or not alive(f.name):continue
        try:
            stage,key,t=f.read_text().split()
            running[stage,key]=(f.name,max(0,int(time.time()-float(t))))
        except (ValueError,OSError):pass
    for f in (B/'errors').iterdir():
        st,k=f.name.split('_',1);failed.add((st,k))
    done=set()
    for st,lock in [('tune','tune_lock.json'),('calcheck','calibration_lock.json')]:
        folder=D/st/sha(lock)
        if folder.exists():done.update((st,f.stem) for f in folder.glob('*.json'))
    root=D/'shards'/sha('freeze.json')
    if root.exists():
        for sub in os.scandir(root):
            if sub.name in block:done.update(('test',f.name[:-5]) for f in os.scandir(sub.path) if f.name.endswith('.json'))
    for f in (D/'world_cache').glob('physical-v1-9614*-*.npz'):
        seed,g=f.stem.split('-')[-2:];done.add(('prepare',seed+'_'+g))
    active=set(running)-done
    failed=failed-done-active
    def tag(stage,k):
        if stage=='test':return block[k[:5]]
        if stage=='prepare':return 'prepare'
        return stage+'_'+k.split('_')[3]
    counts=[Counter(tag(*k) for k in group) for group in (done,active,failed)]
    def stat(keys,n):
        d,r,e=[sum(c[k] for k in keys) for c in counts]
        return [n,d,r,n-d-r-e,e]
    tune={m:128*({'Q':5,'F':2,'K':2,'CQR':2}.get(m,1)) for m in method_order}
    check={m:128*(4 if m in ('F','Q','K','CQR') else 1) for m in method_order}
    groups=[(i['实验块'],i['类型'],int(i['任务数'])) for i in inventory]
    tab=[('调参',stat(['tune_'+m for m in method_order],2048)),('独立校准核查',stat(['calcheck_'+m for m in method_order],2688)),('测试世界准备',stat(['prepare'],384)),('正式矩阵',stat(set(block.values()),56222))]
    completed=(B/'completed').exists()
    live=alive((D/'pipeline.pid').read_text().strip())
    phase=('全部结束' if completed else '进程已停止，请查看 pipeline.log' if not live else
           '开发调参，正式实验尚未开始' if tab[0][1][1]<2048 else
           '独立校准核查，正式实验尚未开始' if tab[1][1][1]<2688 else
           '准备世界与冻结配置，正式矩阵尚未开始' if not (D/'freeze.json').exists() else
           '正式矩阵运行中，尚未汇总' if tab[3][1][1]<56222 else '完整性核验与汇总中')
    dt=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8)))
    text=['WCL 服务器实验进度 | 40 核 | 每 5 秒自动刷新','北京时间 '+dt.strftime('%Y-%m-%d %H:%M:%S'),'当前阶段：'+phase,
          '已完成：Release 恢复及冻结清单核验、历史回放及 16 项锚点、种子排重、64 个拟合世界、九臂计时、六档预算计时、64 项开发探测。',
          '正式矩阵共 14 类、1,140 个配置。正式任务与开发分片分开统计。','',
          '阶段                    总数    已完成    运行中      排队      失败']
    def nums(z):return ''.join(f'{n:10,d}' for n in z)
    for label,z in tab:text.append(label+' '*(20-2*len(label))+nums(z))
    text+=['','正式实验分类            总数    已完成    运行中      排队      失败    实验内容']
    for k,name,n in groups:text.append(f'{k:<20}'+nums(stat([k],n))+'    '+name)
    text.append(f'{"TOTAL":<20}'+nums(tab[-1][1]))
    for key,caption,grid in [('tune','调参',tune),('calcheck','独立校准核查',check)]:
        text+=['',caption+'分片按方法统计','方法                    总数    已完成    运行中      排队      失败']
        for m in method_order:text.append(f'{m:<20}'+nums(stat([key+'_'+m],grid[m])))
    text+=['','说明：总数 = 已完成 + 运行中 + 排队 + 失败。排队包含等待前置阶段的任务。','调参每片含一套固定历史和九个倍率的 EDF，校准核查每片含一套固定历史和一个 EDF。','统计按已提交文件及当前工作进程的任务标记计算。启动、加载、汇总时，运行数可能低于 40。','这里只显示任务状态，不读取正式效果。下载副本是快照，服务器原文件持续更新。','服务器文件：'+str(D/'LIVE.txt'),'终端查看：watch -n 5 -t cat '+str(D/'LIVE.txt'),'','当前工作进程   阶段        已用秒数    任务键']
    for s,k in sorted(active):
        pid,t=running[s,k];text.append(f'{pid:>10}     {s:<12}{t:>7}    {k}')
    for f in [D/'LIVE.txt',M/'LIVE.txt']:write(f,'\n'.join(text)+'\n')
    return completed
if __name__=='__main__':
    with (B/'live.lock').open('w') as f:
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        while True:
            try:
                if report():break
            except Exception:traceback.print_exc()
            time.sleep(5)
