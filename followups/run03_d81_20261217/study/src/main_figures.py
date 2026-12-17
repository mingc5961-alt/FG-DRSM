"""Three-arm primary comparison. Dimensions, units and paired directions are explicit."""
from figures import *
from PIL import Image
import xml.etree.ElementTree as ET
from matplotlib.ticker import MaxNLocator
ARMS=['F','C4-81','C7-81']
TITLES={'F':'FG-DSRM','C4-81':'GRU-81','C7-81':'Chronos-2 LoRA-81'}
def handles():
    return [Line2D([],[],label=TITLES[a],color=COL[a],marker=MARK[a],lw=1.7,ms=6) for a in ARMS]
def horizons():
    data=frame('center_summary')
    f,axs=layout('02','Pointing accuracy with a shared observation history','Curves use identical observation times. Shading gives 95% mother-seed intervals. The dashed guide marks the prespecified 3 s horizon.',3,9.)
    for i,p in enumerate(PANELS):
        for j,(m,label) in enumerate([('rmse','3D RMSE (m)'),('angle','Line-of-sight angle (deg)'),('hit_pct','3 dB hit rate (%)')]):
            ax=axs[j,i]
            ax.set_ylabel(label);ax.axvline(3,color=GRAY,lw=1,ls='--',zorder=0)
            for a in ARMS:
                d=data[(data.panel==p)&(data.arm==a)].sort_values('horizon')
                ax.fill_between(d.horizon,d[m+'_lo95'],d[m+'_hi95'],color=COL[a],alpha=.14,lw=0)
                ax.plot(d.horizon,d[m],color=COL[a],marker=MARK[a],lw=1.9,ms=5)
            ax.set_xticks([1,2,3,5,7,10]);ax.yaxis.set_major_locator(MaxNLocator(5))
            if j==2:ax.set_xlabel('Forecast horizon (s)')
    legend(f,handles());done(f,'01_pointing')
def risk():
    data=frame('hold_frontier');pos=frame('hold_summary')
    f,axs=layout('03','Beam holding time and overrun risk','Upper panels show frozen settings. Lower panels show the nine evaluated scales and supported interpolation only. Large symbols mark the frozen settings.',2,7.7)
    for i,p in enumerate(PANELS):
        top,ax=axs[:,i]
        top.set_ylabel('Duration (s)')
        top.set_xticks(range(3),['Geometric life L','Issued duration d','Effective time T'])
        top.set_ylim(bottom=0)
        for k,a in enumerate(ARMS):
            row=pos[(pos.panel==p)&(pos.arm==a)].iloc[0];m=['mean_L','mean_d','T']
            x=np.arange(3)+(k-1)*.24
            top.bar(x,[row[z] for z in m],width=.218,color=COL[a])
            bars(top,x,None,[row[z+'_lo95'] for z in m],[row[z+'_hi95'] for z in m],INK)
            z=data[(data.panel==p)&(data.arm==a)].sort_values('R_pct')
            nd=z[z.non_dominated==1]
            ax.scatter(z.R_pct,z['T'],c=COL[a],s=13)
            ax.plot(nd.R_pct,nd['T'],c=COL[a],lw=1.8)
            ax.scatter(row.R_pct,row['T'],marker=MARK[a],c=COL[a],s=64,edgecolors='white',lw=.8,zorder=4)
        ymin,ymax=top.get_ylim()
        top.set_ylim(0,max(pos[pos.panel==p].mean_L.max(),pos[pos.panel==p].mean_d.max())*1.15)
        for r in [1,1.5,2]:ax.axvline(r,c=GRAY,lw=1.,ls=':',zorder=0)
        ax.set_xlim(left=0);ax.set_xlabel('Overrun risk (%)');ax.set_ylabel('Effective time (s)')
    legend(f,handles());done(f,'02_duration')
def network():
    data=frame('edf_summary')
    f,axs=layout('04','Independent EDF schedules on historical clocks','Each method chooses its own next aircraft. Bars show means across paired worlds. Whiskers show 95% intervals. Risk uses the 803 eligible updates.',3,8.8)
    for i,p in enumerate(PANELS):
        for j,(m,label) in enumerate([('mbps','Goodput (Mbps)'),('min_user','Worst-user goodput (Mbps)'),('R_pct','Overrun risk (%)')]):
            ax=axs[j,i]
            z=data[data.panel==p].set_index('arm').loc[ARMS]
            x=np.arange(3)
            ax.bar(x,z[m],color=[COL[a] for a in ARMS],width=.53)
            bars(ax,x,None,z[m+'_lo95'].to_numpy(),z[m+'_hi95'].to_numpy(),INK)
            upper=max(z[m+'_hi95'].fillna(z[m]).max()*1.31,1.64 if m=='R_pct' else 0.01)
            if m=='R_pct':ax.axhline(1.5,color=GRAY,ls='--',lw=.9,zorder=0)
            for k,a in enumerate(ARMS):
                y=z.loc[a,m+'_hi95'];y=z.loc[a,m] if not np.isfinite(y) else y
                ax.text(k,y+.035*upper,f'{z.loc[a,m]:.3f}' if j==2 else f'{z.loc[a,m]:.2f}',ha='center',fontsize=9,weight='bold')
            ax.set_ylim(0,upper);ax.set_ylabel(label);ax.set_xticks(x,['FG-DSRM','GRU-81','LoRA-81'])
            ax.yaxis.set_major_locator(MaxNLocator(5))
    legend(f,handles());done(f,'03_edf')
def differences():
    d=frame('contrasts');d=d[(d.left=='F')&d.right.isin(ARMS[1:])]
    f,axs=layout('01','Paired effects of FG-DSRM against each neural model','Each point subtracts the named comparator from FG-DSRM. Lines give 95% paired intervals. Positive values favor FG-DSRM for all four measures.',4,9.9)
    for i,p in enumerate(PANELS):
        for j,(sec,m,label) in enumerate([('center','rmse','3 s RMSE reduction (%)'),('center','hit_pct','3 dB hit difference (pp)'),
                ('hold','T','Effective time difference (s)'),('edf','mbps','Goodput difference (Mbps)')]):
            ax=axs[j,i];ax.grid(False);ax.axvline(0,c=GRAY,ls=':',lw=1)
            z=d[(d.section==sec)&(d.panel==p)&(d.metric==m)]
            if sec=='center':z=z[z.horizon==3]
            z=z.set_index('right').loc[ARMS[1:]]
            vals,low,high=('relative_gain_pct','rel_lo95','rel_hi95') if m=='rmse' else ('left_minus_right','lo95','hi95')
            for k,a in enumerate(ARMS[1:]):
                row=z.loc[a]
                ax.hlines(k,row[low],row[high],color=COL[a],lw=2.)
                ax.vlines([row[low],row[high]],k-.08,k+.08,color=COL[a],lw=1.25)
                ax.scatter(row[vals],k,marker=MARK[a],s=35,c=COL[a],zorder=4)
                note=f"{row[vals]:+.3f}   [{row[low]:+.3f}, {row[high]:+.3f}]" if np.isfinite(row[low]) else f"{row[vals]:+.3f}   [NA]"
                ax.text(.5,k+.3,note,ha='center',fontsize=8.8,transform=ax.get_yaxis_transform())
            ax.set_yticks([0,1],['GRU-81','LoRA-81']);ax.set_ylim(1.5,-.3);ax.set_xlabel(label)
            ax.margins(x=.13);ax.xaxis.set_major_locator(MaxNLocator(6))
    f.subplots_adjust(hspace=.75)
    done(f,'04_paired')
def main():
    horizons();risk();network();differences()
    for p in ['01_pointing','02_duration','03_edf','04_paired']:
        file=N/'figures'/p
        assert not any(x.tag.endswith('}image') for x in ET.parse(file.with_suffix('.svg')).iter())
        assert file.with_suffix('.pdf').read_bytes()[:4]==b'%PDF'
        with Image.open(file.with_suffix('.png')) as im:
            assert im.width>=4000 and im.height>1800
            im.verify()
    print(v.now(),'Four vector figures and PNGs OK')
if __name__=='__main__':main()
