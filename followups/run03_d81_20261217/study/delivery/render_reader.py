"""Render the audited markdown and its vector figures for offline reading."""
import base64,re,hashlib
from pathlib import Path
import markdown
from lxml import html
import csv
D=Path(__file__).resolve().parent; N=D.parent
def uri(p,mime):
    return 'data:'+mime+';base64,'+base64.b64encode(p.read_bytes()).decode()
def lookup(f):
    with (N/(f+'.csv')).open() as fd:
        return {(x['panel'],x['arm']):x for x in csv.DictReader(fd) if x.get('horizon','3')=='3'}
c,h,e=[lookup(f) for f in ('center_summary','hold_summary','edf_summary')]
head='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>同一航迹库下的三模型配对实验 · WCL 03</title>
<style>
*{box-sizing:border-box}html{scroll-behavior:smooth}body{margin:0;background:#f2f6f8;color:#1a3344;font:16px/1.8 system-ui,"Microsoft YaHei",sans-serif}main{max-width:1210px;background:white;margin:auto;padding:4vw 5vw 6vw}a{color:#046777;text-underline-offset:3px}nav{display:flex;flex-wrap:wrap;gap:5px 20px;padding:10px 0;border-bottom:1px solid #b4c3cc;font-size:14px}nav a{text-decoration:none}h1{font-size:clamp(26px,3.35vw,44px);line-height:1.4;letter-spacing:-.015em}h2{font-size:24px;margin:44px 0 16px;padding-top:10px;border-top:2px solid #194359}h3{color:#036576}p{max-width:92ch}.edition{font-weight:700;letter-spacing:.12em;color:#037980}img{display:block;width:100%;margin:20px auto 0}.scroll{overflow:auto;margin:20px 0 28px;border-bottom:1px solid #b9c7d0}table{border-collapse:collapse;font:14px/1.5 system-ui,sans-serif;font-variant-numeric:tabular-nums;min-width:100%;white-space:nowrap}th{background:#17374a;color:white;text-align:right}td,th{padding:10px 12px}td{text-align:right;border-bottom:1px solid #dde7eb}tr:nth-child(even){background:#f5f9fb}tr:hover{background:#dff1f2}td:first-child,td:nth-child(2),th:first-child,th:nth-child(2){text-align:left}.intro{padding:16px 22px;border-left:4px solid #087d88;background:#f2f8f9;margin-top:20px}.intro p{margin:.4em 0}.note{font-size:14px;color:#496172}strong{color:#183e53}caption{text-align:left;font-weight:700;color:#057687;padding:8px 0}
@media print{body{background:white;font-size:11pt}main{padding:0}nav{display:none}table{font-size:8pt}td,th{padding:4px 3px}table{white-space:normal}.scroll{overflow:visible}img{max-height:85vh;page-break-inside:avoid}h2,h3{break-after:avoid}.scroll{break-inside:avoid}a{text-decoration:none}}
</style><main><div class="edition">WCL　/　RUN 03　　 192 对世界　·　2,304 格实算</div>'''
body=html.fragment_fromstring(markdown.markdown((N/'REPORT.md').read_text(),extensions=['tables']),create_parent='article')
title=body.find('h1');body.remove(title)
top='<h1>'+title.text+'''</h1><div class="intro"><p><strong>GRU-81 的 3 秒中心误差最低，两种场景的 EDF 吞吐最高。</strong> 与 FG-DSRM 相比，它在 R16 多交付 5.98 Mbps，在 M8 多交付 17.73 Mbps。两个配对区间均不含零。三种方法均满足本次风险上限。</p>
<p>在冻结倍率下，FG-DSRM 的有效保持时间在 R16 比 GRU-81 长 61 毫秒，在 M8 短 17 毫秒。将 OPEN 风险固定为 1% 再读曲线，R16 由 GRU-81 领先，M8 由 FG-DSRM 领先。各自时延不同，闭环吞吐还包含计算和调度影响。</p></div>'''
top+='<div class="scroll"><table><caption>主指标速查</caption><thead><tr>'+''.join('<th>'+x+'</th>' for x in ['场景','方案','3 秒 RMSE 米','角度 °','命中 %','签发 秒','有效 秒','EDF Mbps','最低单机 Mbps','EDF 风险 %'])+'</tr></thead><tbody>'
for g in ['R16','M8']:
 for a,name in [('F','FG-DSRM'),('C4-81','GRU-81'),('C7-81','Chronos-2 LoRA-81')]:
    key=g,a
    top+='<tr><td>'+g+'</td><td>'+name+'</td>'+''.join(f'<td>{float(d[key][m]):.3f}</td>' for d,m in [(c,'rmse'),(c,'angle'),(c,'hit_pct'),(h,'mean_d'),(h,'T'),(e,'mbps'),(e,'min_user'),(e,'R_pct')])+'</tr>'
top+='</tbody></table></div>'
links=[]
for i,x in enumerate(body.xpath('.//h2')):
    x.set('id','section'+str(i))
    links.append(f'<a href="#section{i}">{x.text}</a>')
for x in body.xpath('.//img'):
    f=(N/x.get('src')).with_suffix('.svg')
    x.set('src',uri(f,'image/svg+xml'))
for x in body.xpath('.//a'):
    f=N/x.get('href')
    if f.is_file() and f.stat().st_size<1600000:
        mime={'.svg':'image/svg+xml','.pdf':'application/pdf','.csv':'text/csv','.md':'text/markdown'}[f.suffix]
        x.set('download',f.name);x.set('href',uri(f,mime))
    else:
        x.text=x.text+'（见主包 study/'+x.get('href')+'）';x.drop_tag()
for table in body.xpath('.//table'):
    table.addprevious(html.fragment_fromstring('<div class="scroll"></div>'));table.getprevious().append(table)
doc=head+top+'<nav>'+''.join(links)+'</nav>'+html.tostring(body,method='html',encoding='unicode')+'</main></html>'
f=D/'WCL_run03_report.html'
f.write_text(doc,encoding='utf8')
check=html.fromstring(f.read_text())
assert len(check.xpath('//img'))==4 and len(check.xpath('//table'))==1+sum(x.startswith('|---') for x in (N/'REPORT.md').read_text().splitlines())
for x in check.xpath('//img'):assert b'<svg' in base64.b64decode(x.get('src').split(',',1)[1])
assert all(a.startswith(('data:','#')) for a in check.xpath('//a/@href'))
print(len(check.xpath('//table')),f,f.stat().st_size,hashlib.sha256(f.read_bytes()).hexdigest())
