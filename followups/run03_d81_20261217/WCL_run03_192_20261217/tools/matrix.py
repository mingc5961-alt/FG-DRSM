"""Generate the fixed TEST grid or verify a fresh result index. Does not simulate."""
import argparse, csv, gzip, math, io
from pathlib import Path
from check_run02 import require, SEED, PANELS

FAMILY=['C4','C7']
LEVELS=['A','R','G','8','32','81']
ALL=['F','K','NM']+[f'{a}-{d}' for a in FAMILY for d in LEVELS]
CORE=['F','K','NM','C4-A','C7-A','C4-81','C7-81']
HIST_MS={'F':12.7457885,'K':11.05094745,'NM':3.0630533,'C4':3.828773,'C7':169.1446135}
FIELDS='stage,mode,clock,arm,panel,seed,delay_ms'.split(',')
def grid():
    for mode,clock,arms in [('OPEN','NA',ALL),('EDF','HIST',ALL),('EDF','ZERO',CORE),
                            ('EDF','COMMON8',CORE),('EDF','LOCAL95',CORE)]:
        for a in arms:
            delay={'NA':0,'ZERO':0,'COMMON8':8,'LOCAL95':'LOCK','HIST':HIST_MS[a.split('-')[0]]}[clock]
            for p in PANELS:
                for s in range(SEED,SEED+192):
                    yield ['TEST',mode,clock,a,p,str(s),str(delay)]
def export(path):
    with path.open('xb') as o, gzip.GzipFile(filename='',mode='wb',fileobj=o,mtime=0) as z:
        with io.TextIOWrapper(z,encoding='utf-8',newline='') as f:
            w=csv.writer(f,lineterminator='\n')
            w.writerow(FIELDS)
            w.writerows(grid())
def verify(path):
    expected={tuple(r[:-1]):r[-1] for r in grid()}
    require(len(expected)==19584,'internal grid')
    seen=set();opens={};delays={};scales={};worlds={};same={}
    with path.open(encoding='utf-8-sig',newline='') as f:
        for r in csv.DictReader(f):
            key=tuple(r[k] for k in FIELDS[:-1]);_,m,c,a,p,s=key
            require(key in expected and key not in seen,key)
            seen.add(key)
            v=float(r['delay_ms'])
            if c=='LOCAL95':
                require(v>0 and math.isfinite(v) and delays.setdefault(a,v)==v,key)
            else:require(abs(v-float(expected[key]))<1e-8,key)
            require(r['status']=='OK' and int(r['opportunities'])==849 and int(r['censored'])==46,key)
            require(int(r['issued'])==int(r['eligible'])==803 and 0<=int(r['events'])<=803,key)
            require(0<=float(r['effective'])<=8030,key)
            require(float(r['scale'])>0 and scales.setdefault(a,r['scale'])==r['scale'],key)
            require(len(r['world'])==64 and worlds.setdefault((p,s),r['world'])==r['world'],key)
            for f in ['centers','prefix_hash']:require(len(r[f])==64,key)
            if m=='OPEN':
                require(opens.setdefault((p,s),r['prefix_hash'])==r['prefix_hash'],('unequal observation history',key))
                if a in ('F','K'):
                    for column in ('centers','life_hash'):
                        require(len(r[column])==64 and same.setdefault((p,s,column),r[column])==r[column],key)
            else:
                require(0<=float(r['min_user'])<=float(r['mbps'])+1e-8 and math.isfinite(float(r['mbps'])),key)
    require(len(seen)==len(expected),('incomplete',len(expected)-len(seen)))
    print('PASS: 19584 unique logical TEST cells, clock / coverage / shared OPEN invariants. Check raw receipts separately.')
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--export',type=Path);group.add_argument('--verify',type=Path)
    args=parser.parse_args()
    if args.export:export(args.export)
    else:verify(args.verify)
