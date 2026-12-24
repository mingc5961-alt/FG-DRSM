"""Pointwise intervals only. Gaps are ineligible operating points, never zero."""
import sys,os,shutil
from pathlib import Path
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from e5base import read
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':8,'pdf.fonttype':42,'svg.fonttype':'none',
                     'axes.spines.right':False,'axes.spines.top':False,'axes.labelcolor':'#293e52',
                     'xtick.color':'#3b4856','ytick.color':'#3b4856','text.color':'#172b40',
                     'axes.edgecolor':'#bcc7d4','axes.titleweight':'bold'})
styles={'F':('#a81c49','o','-'),'CQR':('#18578c','s','-'),'SE':('#008371','^','--'),
        'SL':('#b56a05','v','-.'),'K':('#555760','D',':')}
labels={'F':'FG-DSRM','C4-81':'GRU','C7-81':'Chronos-2'}
def get(name):return pd.read_csv('results/'+name+'.csv')
def store(fig,tag):
    root=Path('figures');root.mkdir(exist_ok=True)
    for ext in ['png','svg','pdf']:
        fig.savefig(root/(tag+'.'+ext),dpi=260,bbox_inches='tight',pad_inches=.12)
    plt.close(fig)
def evidence():
    h=get('historical_849_pairs')
    r=get('recalibrated_pairs')
    fig,axs=plt.subplots(1,2,figsize=(8.25,3.25))
    fig.subplots_adjust(wspace=.43,top=.79,bottom=.24,left=.11,right=.98)
    fig.suptitle('Effective reuse time at 849 localization updates',fontsize=13,fontweight='bold',y=.99)
    for j,(ax,order,title) in enumerate(zip(axs,[['K','SE','SL','CQR','C4-81','C7-81'],['SEL','NOE','COV','MEAN']],['Historical baselines','Recalibrated ablations'])):
        ax.axvline(0,color='#8995a2',lw=.9,ls='--')
        for i,(g,c,m) in enumerate([('R16','#15568a','o'),('M8','#bd5026','s')]):
            if not j:
                q=h[h.panel==g].set_index('other').loc[order]
                z=q[['T_ms_value','T_ms_lo','T_ms_hi']].to_numpy()
            else:
                q=r[(r.panel==g)&(r.metric=='T_s')].set_index('right').loc[order]
                z=q[['value','lo95','hi95']].to_numpy()*1000
            y=np.arange(len(order))+(.15 if i else -.15)
            ax.hlines(y,0,z[:,0],color=c,lw=.8,alpha=.4)
            ax.errorbar(z[:,0],y,xerr=[z[:,0]-z[:,1],z[:,2]-z[:,0]],color=c,
                        marker=m,ls='none',ms=4,capsize=2,lw=1.1,label=g)
        ax.set_yticks(range(len(order)),[labels.get(a,a) for a in order])
        ax.set_ylim(len(order)-.55,-.45);ax.set_title(title,pad=8)
        ax.grid(axis='x',alpha=.17)
        ax.set_xlabel('FG-DSRM minus comparator (ms)')
        ax.set_xlim((-560,420) if not j else (-22,234))
    fig.legend(*axs[0].get_legend_handles_labels(),loc='lower center',frameon=False,ncol=2,bbox_to_anchor=(.5,-.012))
    store(fig,'mechanisms')
    f=get('flight')
    fig,axs=plt.subplots(2,2,figsize=(7.55,4.75),sharey=True)
    order=['F','SE','SL','K','CQR','C4-81','C7-81']
    for j,(g,t) in enumerate([('AMOV','AMOVFLY · 17 days'),('IDF','IDF_DS · 8 days')]):
        for i,(key,label) in enumerate([('T_s','Effective reuse time (s)'),('R_pct','Overrun risk (%)')]):
            ax=axs[j,i];q=f[(f.panel==g)&(f.metric==key)].set_index('arm').loc[order]
            y=np.arange(len(order))
            ax.hlines(y,q.low,q.high,color='#477395',lw=1.3)
            ax.scatter(q.estimate,y,s=16,c=['#a81c49']+['#15568a']*6,zorder=4)
            ax.set_yticks(y,[labels.get(a,a) for a in order])
            ax.set_ylim(6.6,-.6)
            ax.set_xlabel(label);ax.grid(axis='x',alpha=.19)
            ax.set_title(t if not i else ' ',loc='left')
            if i:ax.axvline(1.5,color='#b45a24',ls='--',lw=1)
    fig.tight_layout();store(fig,'flight')
def budgets(kind):
    q=get(kind+'_TEST')
    x=read('config/design.json')['budgets']
    methods=[a for a in styles if a in set(q.arm)]
    for t in sorted(set(q.target),reverse=True):
        fig,axes=plt.subplots(3,2,figsize=(8.35,7),sharex=True,sharey='row')
        fig.subplots_adjust(top=.84,bottom=.13,left=.102,right=.98,wspace=.09,hspace=.17)
        title={'preview':'F and CQR · interim','partial':'Four methods · interim','final':'Five methods'}[kind]
        fig.suptitle(f'{title}    |    {t:.1f}% overrun limit',fontsize=13,fontweight='bold',y=.99)
        for j,g in enumerate(['R16','M8']):
            axes[0,j].set_title(g)
            for a in methods:
                y=q[(q.target==t)&(q.arm==a)&(q.panel==g)].set_index('budget').loc[x]
                c,m,ls=styles[a]
                ok=y.qualified.astype(bool)
                for i,(key,label) in enumerate([('T_s','Effective time (s)'),('R_pct','Overrun risk (%)'),('util_pct','Lifetime used (%)')]):
                    ax=axes[i,j];v=y[key]
                    ax.plot(x,v.where(ok),color=c,marker=m,ls=ls,ms=4,lw=1.5 if a=='F' else 1.1,label=labels.get(a,a))
                    bad=~ok&v.notna()
                    ax.scatter(y.index[bad],v[bad],marker=m,s=17,edgecolors=c,facecolors='white',zorder=4)
                    ax.vlines(x,v if i==1 else y[key+'_lo'],y[key+'_upper'] if i==1 else y[key+'_hi'],lw=1,color=c,alpha=.65)
                    if j==0:ax.set_ylabel(label)
            axes[1,j].axhline(t,color='#7a8088',lw=.9,ls='--')
            axes[2,j].set_xticks(x);axes[2,j].tick_params(axis='x',rotation=42)
            axes[2,j].set_xlabel('Localization updates in 180 s')
            for ax in axes[:,j]:
                ax.grid(alpha=.16);ax.set_ylim(bottom=0)
        handles,names=axes[0,0].get_legend_handles_labels()
        fig.legend(handles,names,loc='upper center',bbox_to_anchor=(.5,.952),frameon=False,ncol=5)
        fig.text(.5,.013,'Hollow: risk check failed on TEST.   Gap: no qualified estimate.   Risk bars show one-sided 95% upper bounds.',ha='center',fontsize=7.4)
        store(fig,kind+('_main' if t==1.5 else '_strict'))
    if kind=='preview' and Path('/mnt/data').is_dir():
        for p in [Path('figures/preview_main.pdf'),Path('results/preview_pairs.csv')]:
            shutil.copyfile(p,Path('/mnt/data')/('E4_'+p.name))
if __name__=='__main__':
    stage=sys.argv[1]
    if stage in ('evidence','final'):evidence()
    if stage!='evidence':budgets(stage)
