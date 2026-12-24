from metrics5 import *
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
plt.rcParams.update({'font.family':'DejaVu Serif','font.size':8,'axes.linewidth':.6,'pdf.fonttype':42,'svg.fonttype':'none','lines.linewidth':1.1})
styles=dict(zip(['F','CQR','SE','SL','K','C4-81','C7-81'],zip(['#a51d31','#123e75','#008461','#bb6900','#656565','#774998','#376d75'],['-','-','--','-.',':','--',':'],['o','s','^','v','p','D','x'])))
def finish(fig,name):
 labels={}
 for ax in fig.axes:
  ax.grid(alpha=.21,lw=.45);ax.set_axisbelow(True)
  h,l=ax.get_legend_handles_labels();labels.update(zip(l,h))
 if labels:fig.legend(labels.values(),labels.keys(),loc='lower center',ncol=min(7,len(labels)),frameon=False,handlelength=1.6,columnspacing=1.1)
 fig.tight_layout(rect=(0,.32/fig.get_figheight(),1,1))
 for fmt in ('pdf','svg','png'):fig.savefig('figures/'+name+'.'+fmt,dpi=600)
 plt.close(fig)
def curves(ax,y,title,metric):
 ax.axvline(1.5,ls='--',lw=.75,c='.4')
 for a,(c,ls,m) in styles.items():
  q=y[y.arm==a].sort_values(['R',metric],ascending=[True,False])
  if not len(q):continue
  ax.scatter(q.R,q[metric],s=5,c=c,alpha=.28,linewidths=0)
  q=q[q[metric]>q[metric].cummax().shift(fill_value=-1)]
  ax.plot(q.R,q[metric],ls=ls,c=c,marker=m,ms=3,markevery=max(1,len(q)//8),label=a,mfc='white',mew=.8)
 ax.set(title=title,xlabel='Overrun risk (%)',ylabel='Effective hold (s)' if metric=='T_s' else 'Throughput (Mb/s)',xlim=(0,None),ylim=(0,None))
def flightfig(f):
 fig,axs=plt.subplots(1,2,figsize=(7.1,2.75))
 for ax,g in zip(axs,['AMOV','IDF']):curves(ax,f[f.panel==g],g+' · shared full buffer','G_full')
 finish(fig,'Flight-exploratory')
def charts(f,t,o,test,sh):
 for n,b in [(1,849),(2,433),(3,0)]:
  fig,axs=plt.subplots(1 if n==2 else 2,2,figsize=(7.15,2.85 if n==2 else 5.15))
  for i,ax in enumerate(axs.flat):
   g=['R16','M8','AMOV','IDF'][i] if n!=3 else ['R16','M8'][i%2]
   bb=b or (849 if i<2 else 433)
   y=o if n==3 else t
   if n==1 and i>=2:curves(ax,f[f.panel==g],g+' · flight, shared full','G_full')
   else:curves(ax,y[(y.panel==g)&(y.budget==bb)],g+f' · {bb} TUNE '+('OPEN' if n==3 else 'EDF'),'T_s' if n==3 else 'G_loaded')
  finish(fig,'E5-'+str(n))
 for n,task,metric in [(4,'G_loaded','G_loaded'),(5,'min_loaded','R'),(6,None,'R')]:
  fig,axs=plt.subplots(2,2,figsize=(7.1,5.1))
  for ax,(b,g) in zip(axs.flat,[(849,'R16'),(849,'M8'),(433,'R16'),(433,'M8')]):
   ax.set_title(f'{g} · {b} TEST')
   if n==6:
    q=sh[(sh.panel==g)&(sh.budget==b)&(sh.split=='TEST')]
    for j,(a,r) in enumerate(q.groupby('arm')):
     for _,u in r.iterrows():ax.plot([j,j],[u.R,u.R_upper],color='.5',lw=.8);ax.plot(j,u.R,styles[a][2],c=styles[a][0])
    ax.set_xticks(range(q.arm.nunique()),sorted(q.arm.unique()));ax.axhline(1.5,c='.4',ls='--');ax.set_ylabel('Frozen risk (%)');ax.set_ylim(bottom=0);continue
   q=test[(test.panel==g)&(test.budget==b)&(test.task==task)&(test['mode']=='EDF')]
   for a,r in q.groupby('arm'):
    c,ls,m=styles[a]
    for ok,u in r.groupby('all_pass'):
     ax.scatter(u.target,u[metric],s=16,marker=m,edgecolors=c,facecolors=c if ok else 'none',label=a)
   if n==4:ax.axvline(1.5,ls='--',c='.4')
   if q.empty:ax.text(.5,.5,'No eligible points',transform=ax.transAxes,ha='center')
   ax.set(xlabel='Risk ceiling (%)' if n==4 else 'Service target (Mb/s)',ylabel='Loaded (Mb/s)' if n==4 else 'Overrun risk (%)',ylim=(0,None))
  finish(fig,'E5-'+str(n))
if __name__=='__main__':flightfig(pd.read_csv('results/flight_shared_frontier.csv'))
