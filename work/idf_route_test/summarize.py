"""Aggregate paired receipts within each acquisition date, then weight dates equally."""
import json
from pathlib import Path
import numpy as np
import pandas as pd
from prepare_data import OUT

METRICS={'beam_pass_pct':'3dB通过率(%)','angle_deg':'指向角误差(度)','position_m':'三维误差(米)',
         'position_m_3s':'3秒三维误差(米)','loss_db':'阵列损耗(dB)','life_s':'几何寿命(秒)'}
NAMES={'generic_k':'通用历史（逐笔匹配候选数）','revisit_k':'加同向复访（逐笔匹配候选数，外库候选相同）',
       'joint_route_k':'再加旧圈进度重排（逐笔匹配候选数）','native':'原生，无记忆',
       'dual':'实际部署完整双窗、双来源','generic':'通用历史（自然候选数）','local':'直接本机时间＋复访',
       'external7':'直接外库短窗','external40':'直接外库长窗','external7_nophase':'直接外库短窗，无旧圈重排',
       'hard9':'前9笔外库、其后本机','legacy_full':'旧版串联融合','dual_no_revisit':'完整去本机复访残差，保留进度',
       'dual_no_phase':'完整去旧圈进度重排','dual_no_temporal':'完整去本机时间近邻','dual_no_external':'完整去外库',
       'dual_no_local':'完整去本机残差，保留进度','dual_no_veto':'完整去原生保留门','single7':'只用短窗',
       'single40':'只用长窗','wrong_external':'打乱外库候选权重与后续走向对应','wrong_own':'错配本机旧段残差',
       'time_only_routed':'仅本机时间近邻＋门控','temporal':'直接本机时间近邻','visit':'直接本机同向复访',
       'strict':'直接本机严格跨圈','time_strict':'直接本机时间＋严格跨圈'}


def main():
    spec=json.loads((OUT/'manifest.json').read_text())
    parts=OUT/'sorties'
    logs=[x['log'] for x in spec['cohort']]
    data=pd.concat([pd.read_csv(parts/(i+'.csv.gz')) for i in logs],ignore_index=True)
    diag=pd.concat([pd.read_csv(parts/(i+'-checks.csv.gz')) for i in logs],ignore_index=True)
    assert set(data.arm)==set(NAMES) and data.date.nunique()==len(logs)
    idx=['log','date','lap','t']
    ref=data.query("arm=='generic_k' and backbone=='raw'").set_index(idx).sort_index()
    for _,sub in data.groupby(['backbone','arm']):
        s=sub.set_index(idx).sort_index()
        assert not s.index.has_duplicates and s.index.equals(ref.index)
        np.testing.assert_array_equal(s.revisit,ref.revisit)
    assert np.isfinite(data[list(METRICS)]).all().all()
    frames=[data.assign(panel='全程'),data[data.revisit].assign(panel='复访区段')]
    tab=pd.concat(frames)
    daily=tab.groupby(['date','panel','backbone','arm'])[list(METRICS)].mean()
    daily.to_csv(OUT/'按日指标.csv',encoding='utf-8-sig')
    rows=[];comparisons=[]
    for b in ('raw','tuned'):
        for name in NAMES:
            row={'骨干':{'raw':'未微调','tuned':'微调'}[b],'方案':NAMES[name],'代码名':name}
            for panel in ('全程','复访区段'):
                sub=tab[(tab.backbone==b)&(tab.arm==name)&(tab.panel==panel)]
                daily_sub=daily.xs((panel,b,name),level=['panel','backbone','arm'])
                row[panel+'签发起点数']=len(sub)
                row[panel+'采集日数']=len(daily_sub)
                for k,cn in METRICS.items(): row[panel+cn]=daily_sub[k].mean()
            rows.append(row)
        for panel in ('全程','复访区段'):
            sub=daily.xs((panel,b),level=['panel','backbone'])
            for cand,other in [('revisit_k','generic_k'),('joint_route_k','generic_k'),('dual','generic'),
                               ('dual','native'),('dual','wrong_own'),('dual','dual_no_revisit')]:
                a=sub.xs(cand,level='arm'); o=sub.xs(other,level='arm')
                d=a-o
                draws=np.random.default_rng(20261202).integers(0,len(d),(20000,len(d)))
                for j,k in enumerate(METRICS):
                    sign=-1 if k in ('angle_deg','position_m','position_m_3s','loss_db') else 1
                    arr=sign*d[k].to_numpy()
                    lo,hi=np.quantile(arr[draws].mean(1),[.025,.975])
                    leave_one_out=(arr.sum()-arr)/(len(arr)-1) if len(arr)>1 else np.array([np.nan])
                    comparisons.append(dict(panel=panel,backbone=b,method=cand,reference=other,metric=k,
                        improvement=arr.mean(),relative_pct=100*arr.mean()/o[k].mean(),lo95=lo,hi95=hi,
                        positive_days=int(sum(arr>1e-10)),negative_days=int(sum(arr< -1e-10)),days=len(arr),
                        leave_one_out_low=leave_one_out.min(),leave_one_out_high=leave_one_out.max()))
    table=pd.DataFrame(rows)
    table.to_csv(OUT/'全部中心消融总表.csv',encoding='utf-8-sig',index=False,float_format='%.8f')
    pd.DataFrame(comparisons).to_csv(OUT/'配对改善与区间.csv',encoding='utf-8-sig',index=False)
    evidence=ref.reset_index().merge(diag[diag.backbone=='raw'],on=['log','t'],validate='one_to_one')
    evidence['trim']=evidence.temporal_count!=evidence.combined_count
    cov=evidence.groupby(['log','date','lap']).agg(起点=('t','size'),复访=('revisit','sum'),改中心=('change_k','sum'),
             同向供体可用=('spatial_support',lambda x:(x>0).sum()),限额实际收紧=('trim','sum')).reset_index()
    cov.to_csv(OUT/'逐圈覆盖.csv',index=False,encoding='utf-8-sig')
    coverage=[]
    for panel,mask in [('全程',np.ones(len(evidence),bool)),('复访区段',evidence.revisit)]:
        e=evidence[mask]
        coverage.append(dict(panel=panel,issues=len(e),paid_history_has_revisit=int((e.spatial_support>0).sum()),
           external_phase=int(e.phase.sum()),center_changed=int(e.change_k.sum()),
           matched_local_positive=int((e.matched_local_count>0).sum()),local_capped=int(e.trim.sum()),
           external_long_count_min=int(e.ext_long.min()),external_long_count_max=int(e.ext_long.max())))
    pd.DataFrame(coverage).to_csv(OUT/'参与度核验.csv',index=False,encoding='utf-8-sig')
    # Keep a conventional 180 s cold-start panel without calling a first encounter a repeat.
    early=data[(data.lap==1)&(data.t+10<=180)&(data.arm.isin(['native','generic_k','revisit_k','dual']))]
    early_days=early.groupby(['backbone','arm','date'])[list(METRICS)].mean()
    early_days.groupby(['backbone','arm']).mean().join(
        early.groupby(['backbone','arm']).agg(issues=('t','size'),revisit=('revisit','sum'))
    ).to_csv(OUT/'首180秒冷启动诊断.csv',encoding='utf-8-sig')
    display_columns=['骨干','方案']+[p+METRICS[k] for p in ('全程','复访区段') for k in ('beam_pass_pct','angle_deg','position_m')]
    view=table[display_columns].copy()
    for k in display_columns[2:]: view[k]=view[k].map(lambda n:f'{n:.3f}')
    page=['# IDF_DS 独立实飞的全部中心消融','',
          f'共 {len(logs)} 份飞控日志、{len(logs)} 个采集日、{2*len(logs)} 圈。全程 {len(ref):,} 个可评分定位起点，同向复访 {int(ref.revisit.sum()):,} 个。每个起点评 2、3、5 秒，日期等权。',
          '','3 dB 通过率越高越好，角误差和三维误差越低越好。每种骨干的前两行是本次预设的等候选主对照；原生行保留绝对误差。','',
          '| '+' | '.join(display_columns)+' |','|'+'|'.join(['---']*len(display_columns))+'|']
    page.extend('| '+' | '.join(r)+' |' for r in view.itertuples(index=False,name=None))
    (OUT/'全部中心消融对照.md').write_text('\n'.join(page)+'\n',encoding='utf8')
    print(table.query("代码名 in ['generic_k','revisit_k','joint_route_k','native','dual']").to_string(index=False))
    print('issues',len(ref),'revisits',int(ref.revisit.sum()),'receipts',len(diag)//2)


if __name__=='__main__': main()
