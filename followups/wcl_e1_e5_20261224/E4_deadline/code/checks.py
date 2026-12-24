"""Run in isolation. Do not write test data to the study tables."""
from analyze import choose,passrisk,pd,np,interval,plan,grid,read,sha,cfg,Path
def check():
    table=pd.DataFrame([dict(panel=g,alpha=k,T_s=t,R_pct=r,G_loaded=90-k*40)
                          for g in ['R16','M8'] for k,t,r in [(.1,1,.5),(.2,1.1,1.1),(.3,1.3,1.25)]])
    assert choose(table,1.5)==.2 and choose(table,1.)==.1
    table.loc[(table.panel=='M8')&(table.alpha==.2),'R_pct']=1.21
    assert choose(table,1.5)==.1
    table['R_pct']=1.3
    assert choose(table,1.5) is None
    table['R_pct']=1.;table['T_s']=1.
    assert choose(table,1.5)==.1
    table.loc[table.alpha==.2,'R_pct']=.9
    assert choose(table,1.5)==.2
    assert passrisk(dict(R_pct=.7,R_pct_upper=1.5,R_pct_uncertain=False),1.5)
    for top,u in [(1.51,False),(np.nan,True),(1.4,True)]:
        assert not passrisk(dict(R_pct=.7,R_pct_upper=top,R_pct_uncertain=u),1.5)
    assert interval(np.zeros(10001))['uncertain']
    for group in ['first','K']:
        parent=Path('config/'+group+'-TUNE.json')
        if not parent.exists():continue
        lock=read(parent)
        assert lock['design']==sha('config/design.json') and lock['protocol']==sha('config/plan.json')
        z=pd.read_csv(f'results/{group}_grid.csv')
        for r in lock['rows']:
            q=z[(z.budget==r['budget'])&(z.arm==r['arm'])]
            assert set(q.alpha)==set(grid)
            q=q.assign(valid=q.events*100<=r['target']*plan['tune_fraction']*q.N)
            ranked=[]
            for k,y in q.groupby('alpha'):
                if y.valid.all():
                    ranked.append((-sum(y['T']/y.N),max(y.events/y.N),k))
            assert r['alpha']==(min(ranked)[-1] if ranked else None)
    print('Selection, adverse-panel, tie-break, uncertainty and independent grid checks passed.')
if __name__=='__main__':check()
