"""Publication figures. Read only finalized summary tables."""
from analyze import *
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator
from matplotlib.lines import Line2D
INK='#173044';GRAY='#526a7b';LINE='#dce6ec'
COL={'F':'#102e46','K':'#8462ac','NM':'#889a40','C4-A':'#75a3c6','C7-A':'#e0a453',
     'C4-81':'#007d93','C7-81':'#c75028',DIAG:'#67717f'}
COL.update({a:COL[a+'-81'] for a in NEURAL})
MARK=dict(zip(list(COL)[:8],['o','D','s','v','<','s','^','X']))
plt.rcParams.update({'font.family':'DejaVu Sans','axes.spines.top':False,'axes.spines.right':False,
  'axes.edgecolor':LINE,'font.size':10,'xtick.color':GRAY,'ytick.color':GRAY,'text.color':INK,
  'axes.labelcolor':INK,'axes.titlecolor':INK,'axes.titleweight':'bold','axes.titlepad':11,
  'xtick.major.size':0,'ytick.major.size':0,'axes.axisbelow':True,'pdf.fonttype':42,
  'svg.fonttype':'path','svg.hashsalt':'FG03','savefig.facecolor':'white'})
def done(f,name):
    target=N/'figures'
    target.mkdir(exist_ok=True)
    for ext,meta in [('svg',{'Date':None}),('pdf',{'CreationDate':None}),('png',{})]:
        f.savefig(target/(name+'.'+ext),dpi=450 if ext=='png' else 160,bbox_inches='tight',pad_inches=.2,metadata=meta)
    plt.close(f)
def layout(number,title,sub,n=2,height=7.3):
    f,axes=plt.subplots(n,2,figsize=(12,height),squeeze=False)
    f.subplots_adjust(left=.10,right=.97,top=1-1.3/height,bottom=.91/height,wspace=.26,hspace=.38)
    f.text(.03,1-.33/height,number,fontsize=12,color='#007d93',weight='bold')
    f.text(.078,1-.33/height,title,fontsize=17,weight='bold')
    f.text(.03,1-.63/height,sub,fontsize=10,color=GRAY)
    for col in range(2):
        axes[0,col].set_title(PANELS[col],loc='left')
    for ax in axes.ravel():ax.grid(axis='y',c=LINE,lw=.75)
    return f,axes
def legend(f,handles):
    f.legend(handles=handles,ncol=len(handles),frameon=False,loc='lower center',bbox_to_anchor=(.5,0),columnspacing=1.6)
def key(a):return Line2D([],[],color=COL[a],marker=MARK.get(a,'o'),ms=6,lw=1.8,label=a)
def bars(ax,x,y,lo,hi,c):
    ax.vlines(x,lo,hi,color=c,lw=1.1)
    for e in (lo,hi):ax.hlines(e,x-.04,x+.04,color=c,lw=1.15)
def coverage():
    d=frame('center_summary');d=d[d.horizon==3]
    f,axs=layout('01','Offline coverage and pointing at 3 s','A is the archived model. R repeats its sampling recipe. G, 8, 32 and 81 share nested training windows. Bars show 95% intervals.')
    for i,g in enumerate(PANELS):
        v=d[d.panel==g].set_index('arm')
        for j,(m,label) in enumerate([('rmse','3D RMSE (m)'),('hit_pct','3 dB hit rate (%)')]):
            ax=axs[j,i];ax.set_ylabel(label)
            ax.set_xticks(np.arange(6),LEVELS)
            ax.axvline(1.5,c=LINE,ls='--')
            ax.axhline(v.loc['F',m],c=INK,lw=1.35,ls=':')
            for a,off,marker in [('C4',-.055,'s'),('C7',.055,'^')]:
                group=v.loc[[a+'-'+x for x in LEVELS]]
                x=np.arange(6)+off;y=group[m].to_numpy()
                bars(ax,x,y,group[m+'_lo95'],group[m+'_hi95'],COL[a])
                ax.plot(x[:2],y[:2],marker=marker,mfc='white',mew=1.4,color=COL[a],ls='',ms=6)
                ax.plot(x[2:],y[2:],marker=marker,color=COL[a],lw=2,ms=6)
            if j:ax.set_xlabel('Training variant')
    legend(f,[Line2D([],[],marker=m,color=COL[a],label=l) for m,a,l in [('s','C4','GRU'),('^','C7','Chronos-2 LoRA')]]+
           [Line2D([],[],c=INK,ls=':',label='FG-DSRM')])
    done(f,'01_coverage')
def frontier():
    d=frame('hold_frontier');point=frame('hold_summary')
    focus=['F','K','NM','C4-81','C7-81',DIAG]
    f,axs=layout('02','Fixed observations and supported risk ranges','Dots trace the nine fixed scales. Large symbols show frozen scales. F-Phys432 uses scale 1 for diagnosis. Bands below mark interpolation support.',height=8.)
    for i,g in enumerate(PANELS):
        ax,band=axs[:,i];d0=d[d.panel==g];p=point[point.panel==g].set_index('arm')
        xmax=max(.025*100,1.04*d0.R_pct.max())
        for a in OP:
            z=d0[d0.arm==a].sort_values('R_pct')
            c=COL[a] if a in focus else '#c2cfd8'
            ok=z[z.non_dominated==1]
            ax.plot(z.R_pct,z['T'],'.',ms=3.5,c=c,zorder=1)
            ax.plot(ok.R_pct,ok['T'],color=c,lw=1.6 if a in focus else .7,zorder=2 if a in focus else 0,ls='--' if a==DIAG else '-')
            if a in focus:ax.plot(p.loc[a,'R_pct'],p.loc[a,'T'],marker=MARK[a],color=c,mec='white',ms=7,zorder=3)
        for sub in [ax,band]:
            sub.set_xlim(0,xmax);sub.xaxis.set_major_locator(MaxNLocator(7))
            for r in RISK:sub.axvline(r,ls=':',lw=1.,color=GRAY,zorder=0)
        ax.set_ylabel('Effective hold (s)');ax.set_xlabel('Overrun risk (%)')
        band.set_yticks(range(len(OP)),OP,fontsize=8.5);band.invert_yaxis()
        for j,a in enumerate(OP):
            z=d0[(d0.arm==a)&(d0.non_dominated==1)]
            band.hlines(j,z.R_pct.min(),z.R_pct.max(),lw=3,color=COL.get(a,COL.get(a[:2],GRAY)))
            band.scatter([z.R_pct.min(),z.R_pct.max()],[j,j],color=COL.get(a,COL.get(a[:2],GRAY)),s=7)
        band.set_xlabel('Supported risk (%)   /   blank areas are unsupported')
    legend(f,[key(a) for a in focus])
    done(f,'02_frontier')
def paired_throughput():
    z=frame('contrasts');z=z[(z.section=='edf')&(z.metric=='mbps')&(z.left=='F')]
    arms=['K','NM','C4-A','C7-A','C4-81','C7-81']
    f,axs=layout('03','Throughput difference from each comparator','F minus comparator, in Mbps. Lines show paired 95% intervals. Hollow markers flag missing risk qualification for at least one arm.',1,5.6)
    graphs=[]
    for i,g in enumerate(PANELS):
        ax=axs[0,i];ax.axvline(0,color=GRAY,ls='--',lw=1)
        ax.set_yticks(range(6),arms);ax.set_ylim(5.5,-.5)
        ax.set_xlabel('Throughput difference (Mbps)')
        for c,col,off,sym in [('HIST',INK,-.13,'o'),('COMMON8',COL['C4'],.13,'s')]:
            p=z[(z.panel==g)&(z.clock==c)].set_index('right').loc[arms]
            y=np.arange(len(p))+off
            ax.hlines(y,p.lo95,p.hi95,color=col,lw=1.8)
            for x in [p.lo95,p.hi95]:ax.vlines(x,y-.045,y+.045,color=col,lw=1.25)
            ax.scatter(p.left_minus_right,y,s=35,marker=sym,facecolors=[col if q==1 else 'white' for q in p.both_risk_ok],edgecolors=col,lw=1.3,zorder=4)
            if not i:graphs.append(Line2D([],[],color=col,marker=sym,label=c))
    lim=np.array([ax.get_xlim() for ax in axs[0]])
    for ax in axs[0]:ax.set_xlim(lim[:,0].min(),lim[:,1].max())
    legend(f,graphs)
    done(f,'03_edf_difference')
def clocks():
    d=frame('edf_summary')
    f,axs=layout('04','Clock sensitivity under autonomous EDF','Each column is a separate timing condition. The dashed line marks 1.5% observed risk. Qualification uses the one-sided upper bound.')
    clocks=['ZERO','COMMON8','HIST','LOCAL95']
    for i,g in enumerate(PANELS):
        for j,(m,label) in enumerate([('mbps','Goodput (Mbps)'),('R_pct','Overrun risk (%)')]):
            ax=axs[j,i];ax.set_ylabel(label)
            if j:ax.axhline(1.5,c=GRAY,ls='--',lw=1)
            ax.set_xticks(np.arange(4),clocks,fontsize=9)
            for k,a in enumerate(CORE):
                z=d[(d.panel==g)&(d.arm==a)].set_index('clock').loc[clocks]
                ax.plot(np.arange(4)+(k-3)*.02,z[m],lw=1.6,color=COL[a],marker=MARK[a],ms=5.5,ls='--' if a.endswith('-A') else '-')
    legend(f,[key(a) for a in CORE])
    done(f,'04_latency')
def main():
    coverage();frontier();paired_throughput();clocks()
if __name__=='__main__':main()
