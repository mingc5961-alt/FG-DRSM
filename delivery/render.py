"""Generate offline report with python 3 and mistune 3."""
import mistune,csv,base64,html,re,datetime
from pathlib import Path
here=Path(__file__).resolve().parent
def read(name):
 with (here/name).open() as f:return list(csv.DictReader(f))
md=(here/'report_template.md').read_text()
comp=read('components.csv')
assert len(comp)==35 and all(int(c['n'])==15282 for c in comp)
table=['另用相同 5,094 条付费定位输入重放三轮，独占单核进行分段计时，新增 106,974 次诊断调用。下表为每次调用的平均毫秒数。检索列包含付费中心构造及候选检索，期限列包含该头自身的计算，Q 包括物理回退准备。总计还包括封装与计时开销。各阶段的 P95 不可直接相加，正式部署仍使用上表的冻结 P95。','','| 路径 | 滤波 | 中心与检索 | 期限 | 孔径选择 | 总计 |','|---|---:|---:|---:|---:|---:|']
for arm in dict.fromkeys(c['path'] for c in comp):
 x=[r for r in comp if r['path']==arm]
 assert len(x)==5
 table.append('| '+arm+' | '+' | '.join(f"{float(r['mean_ms']):.3f}" for r in x)+' |')
md=md.replace('@PROFILE@','\n'.join(table))
rows=read('donor_agreement.csv')
assert len(rows)==96
text=['**事后分歧诊断。** 在前 48 对的 F、OPEN 下重建候选路径。至少两条供体路径有正权重时，若所有正权重路径在签发期限末相对其加权平均指向的阵列损失都不超过 3 dB，则记为低分歧。下表的错误指期限越过真实寿命。该定义仅用于描述，未参与模型或倍率选择。','','| 合成库 | 多供体窗 | 低分歧窗 | 低分歧且超期 | 占低分歧窗 | 全部超期窗 |','|---|---:|---:|---:|---:|---:|']
for key,label in [('FORK_OK96','正确方向'),('FORK_BAD96','错误方向')]:
 def count(k):return sum(int(float(r[k])) for r in rows if r['bank']==key)
 text.append(f"| {label} | {count('multi'):,} | {count('low'):,} | {count('low_and_miss')} | {100*count('low_and_miss')/count('low'):.3f}% | {count('miss_all')} |")
text.extend(['','两个库的多供体窗都符合这一低分歧定义，错向库仍发生 33 次超期。该例说明候选一致可以与共同偏差并存。这里没有高分歧组，无法估计两类窗口的相对风险。样本内零事件不产生安全保证。首次失效时刻与分歧分别见 fork_first.csv 和 donor_agreement.csv。'])
md=md.replace('@FORK@','\n'.join(text))
a=read('aperture_aggregate.csv')
assert len(a)>0
extra=['**孔径时隙抽查。** 每个场景前两个母种子重建 F、K 自适应 EDF 时隙，逐笔对照原始观测签名、中心、期限、阵列和交付。下表为 F 的可用计划时隙按持续时间加权的描述，覆盖指实际损失不超过 3 dB。样本量只适合检查实现。','','| 场景 | 孔径 | 时长覆盖率 | 平均阵列增益，dB | 平均链路余量，dB |','|---|---|---:|---:|---:|']
for x in a:
 if x['arm']=='F':extra.append(f"| {x['panel']} | {x['aperture']} | {100*float(x['covered']):.2f}% | {float(x['gain_db']):.2f} | {float(x['margin_db']):.2f} |")
md=md.replace('### 扰动和合成分叉','\n'.join(extra)+'\n\n### 扰动和合成分叉')
md=md.replace('未授权的重复计数','重复任务键').replace('候选截帽率分母','回退率以全部定位为分母。候选截帽率分母')
(here/'WCL_run02_report.md').write_text(md)
doc=mistune.create_markdown(plugins=['table'])(md)
for name in ['contrasts.png','transfer.png']:
 doc=doc.replace('src="'+name+'"','src="data:image/png;base64,'+base64.b64encode((here/name).read_bytes()).decode()+'"')
menu=[]
def anchor(m):
 k=len(menu)+1
 menu.append(f'<a href="#s{k}">{html.escape(m.group(1).split("　")[-1])}</a>')
 return f'<h2 id="s{k}">{m.group(1)}</h2>'
doc=re.sub(r'<h2>(.*?)</h2>',anchor,doc)
assert len(menu)==7 and doc.count('<table>')>=10 and doc.count('data:image/png')==2
doc=doc.replace('<table>','<div class="grid"><table>').replace('</table>','</table></div>')
doc=doc.replace('<p>图 ','<p class="caption">图 ')
css="""*{box-sizing:border-box}html{scroll-behavior:smooth}body{margin:0;background:#f2f5f6;color:#19304a;font-family:system-ui,'Microsoft YaHei','Noto Sans CJK SC',sans-serif;font-size:16px;line-height:1.9}main{max-width:1080px;margin:0 auto;padding:46px 6%;background:white}header{color:#fff;background:#102e48;border-bottom:6px solid #158579;padding:19px 6%;font:600 14px/1.6 system-ui;letter-spacing:2px}nav{background:#e6f1f0;display:flex;flex-wrap:wrap;padding:12px;gap:8px 18px}nav a{color:#006862;text-decoration:none;font-size:14px}h1,h2,h3{line-height:1.4;letter-spacing:.01em}h1{font-size:clamp(26px,4vw,39px);margin:36px 0 6px}h1+p,.caption{font-size:14px;color:#536e80}h2{margin-top:54px;padding-top:20px;border-top:2px solid #278879;font-size:26px}h3{margin-top:32px;color:#006f69;font-size:20px}p{margin:16px 0}strong{color:#095e59}li{margin:10px 0}code{overflow-wrap:anywhere;font-size:.88em}.grid{overflow:auto;margin:20px 0}table{border-collapse:collapse;width:100%;font-size:14px;font-variant-numeric:tabular-nums}th,td{text-align:right;white-space:nowrap;padding:9px 10px;border-bottom:1px solid #d8e3e8}th{background:#193a56;color:white;font-weight:600}td:first-child,th:first-child{text-align:left}tr:nth-child(even){background:#f1f7f7}img{width:100%;height:auto}footer{padding:24px;text-align:center;color:#5d7286;font-size:13px}@media(max-width:650px){main{padding:18px}body{font-size:15px}table{font-size:13px}h2{font-size:22px}}@media print{nav,header{display:none}body{font-size:10pt;line-height:1.55;background:white}main{padding:0}h2,h3{break-after:avoid}h2{font-size:16pt}table{font-size:8pt}td,th{padding:4px;white-space:normal}tr,img{break-inside:avoid}.grid{overflow:visible}*{print-color-adjust:exact}}"""
out='<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>FG-DSRM · WCL run02 v2 实验报告</title><style>'+css+'</style><body><header>FG-DSRM　 /　 WCL　 /　 RUN 02　 v2</header><main><nav>'+''.join(menu)+'</nav>'+doc+'</main><footer>2026-12-14　·　可离线阅读　·　全部时间按北京时间</footer></body></html>'
(here/'WCL_run02_report.html').write_text(out)
