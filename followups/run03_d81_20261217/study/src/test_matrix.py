"""Never choose a model on TEST. Follow the supplied grid and block on integrity errors."""
from audit import *
import check_run02 as ck
def locked():
    lock=read(N/'test_lock.json')
    version=sha(N/'test_lock.json')
    assert (L/'test_lock.sha256').read_text().strip()==version
    for p,h in {**lock['dev']['files'],**lock['files']}.items():assert sha(p)==h,p
    assert lock['grid']==GRID and lock['hist']==CLOCKS and lock['stage_1']==48 and lock['total']==19584
    return lock,version
def plan(lock,version):
    jobs=[select('TEST',arm,g,s,mode,clock,lock['scales'][arm],version,lock['local'].get(arm)) for arm,g,s,mode,clock in testgrid()]
    assert len(jobs)==19584 and len({location(j)[0] for j in jobs})==19584
    return jobs
def index_row(job,lock,verify=False):
    r=receipt(job,verify);a=r['summary'];f,e,c=location(job)
    out={k:job[k] for k in ['stage','mode','clock','arm','panel','seed']}
    out['delay_ms']=job['seconds']*1000
    out.update(status='OK',scale=job['scale'],**lock['qualified'][job['arm']])
    for k in 'opportunities censored issued eligible events effective world prefix_hash centers life_hash mbps min_user physical arrivals'.split():out[k]=a.get(k)
    out.update(version=job['version'],receipt=str(f.relative_to(N)),events_file=str(e.relative_to(N)),trajectory=str(c.relative_to(N)),
               event_sha=r['event_sha'],trajectory_sha=r['trajectory_sha'],receipt_sha=sha(f),cpu_s=r['cpu_s'],wall_s=r['wall_s'],
               peak_rss_mib=r['peak_rss_mib'],size=r['size'])
    return out
def history(idx,filename):
    _,archive_rows=ck.ref_files(E)
    original={(r['arm'],r['panel'],int(r['seed'])):r for r in archive_rows}
    compare=[]
    for z in idx:
        if z['clock']!='HIST' or z['arm'] not in BASE:continue
        arm=z['arm'].split('-')[0]
        ref=original[arm,z['panel'],z['seed']]
        new=dict(z,arm=arm,budget='849',delay_s=z['delay_ms']/1000.)
        diff=ck.test_values(new,ref,ref.keys())
        compare.append(dict(arm=z['arm'],panel=z['panel'],seed=z['seed'],archive_task=ref['task_id'],matched=int(not diff),
                            mismatch=','.join(diff),**{k+'_match':int(str(new[k])==ref[k]) for k in ('prefix_hash','centers','world','events','issued','eligible')},
                             **{k+'_delta':float(new[k])-float(ref[k]) for k in ('scale','delay_s','effective','mbps','min_user')}))
    table(filename,compare)
    assert len(compare)==len(idx)//51*5 and all(x['matched'] for x in compare),filename
def phase(jobs,lock,ver,name):
    assert all(j['version']==ver for j in jobs)
    for clock in ('NA','HIST','ZERO','COMMON8','LOCAL95'):
        for family in ['classic','C4','C7']:
            part=[j for j in jobs if j['clock']==clock and (j['arm'][:2] if j['arm'].startswith('C') else 'classic')==family]
            dispatch(part,f'{name} {clock} {family}')
    audit_batch(jobs)
    idx=[index_row(j,lock) for j in jobs]
    table(R/(name+'_index.csv'),idx)
    history(idx,R/(name+'_regression.csv'))
    return idx
def main():
    lock,version=locked()
    jobs=plan(lock,version)
    first=[j for j in jobs if j['seed']<9624048]
    assert len(first)==48*2*51
    # The only release criterion is complete signed, auditable data and historical fidelity.
    phase(first,lock,version,'first48')
    frozen(L/'first48.json',dict(version=version,n=len(first),index_sha=sha(R/'first48_index.csv'),regression_sha=sha(R/'first48_regression.csv')))
    locked()
    phase([j for j in jobs if j['seed']>=9624048],lock,version,'remaining144')
    idx=[index_row(j,lock,True) for j in jobs]
    table(R/'test_index.csv',idx)
    history(idx,N/'history_regression.csv')
    for path in [ [KIT/'tools/matrix.py','--verify',R/'test_index.csv'],[KIT/'tools/check_run02.py',E,'--full-index',R/'test_index.csv'] ]:
        subprocess.run([sys.executable,'-B',*path],check=True)
    frozen(L/'test_complete.json',dict(version=version,history=sha(N/'history_regression.csv'),index=sha(R/'test_index.csv'),n=len(idx)))
if __name__=='__main__':main()
