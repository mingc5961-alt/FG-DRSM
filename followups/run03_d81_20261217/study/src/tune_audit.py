"""Independent readback of completed TUNE decisions using CPU capacity between model trainings."""
from main_study import *
def examine(j):
    checked=audit_job(j)
    record=receipt(j,False)
    raw,_=unpacked(location(j)[1].read_bytes(),location(j)[2].read_bytes())
    life=np.asarray([e['L'] for e in raw if 'L' in e])
    h=np.asarray([e['raw'] for e in raw[:803]])
    result=[]
    for x in record['scores']:
        y=score(h,life,x['scale'])
        assert all(y[k]==x[k] for k in y)
        result.append(dict(arm=j['arm'],source='new',seed=j['seed'],panel=j['panel'],mode=j['mode'],**x,version=j['version']))
    return result
def verify(arm):
    mark=read(L/('selected_'+arm+'.json'))
    ver=sha(L/('tune_inputs_'+arm+'.json'))
    assert ver==mark['version']
    data=rows(R/f'tune_{arm}.csv')
    assert mark['data']==sha(R/f'tune_{arm}.csv')
    scales=sorted(set(float(x['scale']) for x in data if x['mode']=='EDF'))
    jobs=dev.jobs_for('TUNE',arm,'OPEN',1.,ver)
    for scale in scales:jobs+=dev.jobs_for('TUNE',arm,'EDF',scale,ver)
    with ProcessPoolExecutor(10,mp_context=mp.get_context('fork')) as pool:
        checks=[r for task in pool.map(examine,jobs,chunksize=2) for r in task]
    assert dev.decision(checks)==mark['choice']
    assert sorted([sorted((k,str(v)) for k,v in q.items()) for q in checks])==sorted([sorted(x.items()) for x in data])
    save(R/('readback_'+arm+'.json'),dict(utc=v.now(),version=ver,worlds=len(jobs),scores=len(checks),scale=mark['choice']['scale'],stage='TUNE'))
    print(v.now(),'PASS',len(jobs),len(checks),arm)
if __name__=='__main__':verify(sys.argv[1])
