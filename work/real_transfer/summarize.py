"""Summarize fixed-duration real-flight replays with one paired vote per flight."""
import argparse
import csv
import json
import math
import random
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from statistics import mean


HERE = Path(__file__).resolve().parent
DEFAULT_RESULTS = HERE / 'results'
DEFAULT_OUT = HERE.parents[1] / 'outputs' / '实飞规律航迹迁移'
METADATA = {'flight_id', 'route', 'date', 'backbone', 'center', 'head'}
POLICY = ('backbone', 'center', 'head')
HEADS = ('G', 'E', 'L', 'EL')


def read_rows(folder):
    rows = []
    for file in sorted(folder.glob('*.csv')):
        with file.open(encoding='utf-8-sig', newline='') as f:
            reader = csv.DictReader(f)
            if not METADATA.issubset(reader.fieldnames or ()):
                raise ValueError(f'Missing required columns in {file}')
            part = list(reader)
            if not part or len({r['flight_id'] for r in part}) != 1:
                raise ValueError(f'Expected one flight per input file: {file}')
            rows.extend(part)
    if not rows:
        raise ValueError(f'No per-flight results found in {folder}')
    keys = [(r['flight_id'], *(r[k] for k in POLICY)) for r in rows]
    if len(keys) != len(set(keys)):
        raise ValueError('A flight/policy occurs more than once')
    return rows


def number(raw):
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def columns(rows):
    keys = dict.fromkeys(k for r in rows for k in r)
    return [k for k in keys if k not in METADATA
            and any(number(r.get(k)) is not None for r in rows)
            and all(number(r.get(k)) is not None or r.get(k) in ('',None,'nan','NaN') for r in rows)]


def write(path, rows):
    if not rows:
        raise ValueError(f'Nothing to write to {path}')
    headers = dict.fromkeys(k for row in rows for k in row)
    with path.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(headers))
        writer.writeheader()
        writer.writerows(rows)


def direction(metric):
    if metric.startswith(('position_m', 'angle_deg', 'loss_db', 'loss9_s', 'missed_s', 'unsafe_s',
                          'unsafe_issues_pct', 'deadline_mae_s','mse','p90','p95')):
        return -1
    if metric.startswith(('life_s','beam_pass_pct','survived_')):
        return 1
    return None


def means(rows, metrics):
    groups = defaultdict(list)
    for row in rows:
        for cohort in [('overall','ALL'),('route',row['route'])]:
            groups[(*cohort, *(row[k] for k in POLICY))].append(row)
    result = []
    for (scope, subset, b, c, h), records in sorted(groups.items()):
        item = dict(scope=scope, subset=subset, backbone=b, center=c, head=h,
                    flights=len(records), days=len({r['date'] for r in records}))
        if all(number(r.get('issues')) is not None for r in records):
            item['total_issues'] = int(sum(float(r['issues']) for r in records))
        for name in metrics:
            values = [v for r in records if (v:=number(r.get(name))) is not None]
            item[name] = mean(values) if values else None
        result.append(item)
    return result


def comparisons():
    for b in ('raw', 'tuned'):
        yield f'{b}_position_memory', (b,'native','G'), (b,'full','G')
        for c in ('external','local'):
            yield f'{b}_position_{c}', (b,'native','G'), (b,c,'G')
            yield f'{b}_full_vs_{c}', (b,c,'G'), (b,'full','G')
        for h in HEADS[1:]:
            yield f'{b}_full_{h}_vs_G', (b,'full','G'), (b,'full',h)
        yield f'{b}_full_EL_vs_native_G', (b,'native','G'), (b,'full','EL')
    for c,h in [('native','G'), *(('full',h) for h in HEADS)]:
        yield f'tuning_{c}_{h}', ('raw',c,h), ('tuned',c,h)


@lru_cache(maxsize=24)
def bootstrap_weights(day_sizes):
    """Sample entire recording days with replacement, retaining flight weights."""
    days = len(day_sizes)
    rng = random.Random(20261130)
    weights = []
    for _ in range(2000):
        sample = rng.choices(range(days), k=days)
        counts = [sample.count(i)*size for i,size in enumerate(day_sizes)]
        n = sum(counts)
        weights.append([count/n for count in counts])
    return weights


def interval(by_day):
    if len(by_day)<2:
        return None,None
    groups = [by_day[day] for day in sorted(by_day)]
    means = list(map(mean,groups))
    if max(means)-min(means)<1e-12:
        return min(means),max(means)
    weights = bootstrap_weights(tuple(map(len,groups)))
    draw = sorted(sum(x*w for x,w in zip(means,draw)) for draw in weights)
    return draw[49],draw[1949]


def paired(rows, metrics):
    lookup = defaultdict(dict)
    for row in rows:
        lookup[tuple(row[k] for k in POLICY)][row['flight_id']] = row
    result = []
    for contrast, ref, action in comparisons():
        before, after = lookup[ref], lookup[action]
        if not before or not after:
            continue
        if before.keys()!=after.keys():
            raise ValueError(f'Unmatched flights for {contrast}')
        subsets = defaultdict(list)
        for flight in sorted(before):
            a,b = before[flight],after[flight]
            if any(a[k]!=b[k] for k in ('route','date','issues')):
                raise ValueError(f'Unmatched cohort or issue count: {contrast}, {flight}')
            for cohort in [('overall','ALL'),('route',a['route'])]:
                subsets[cohort].append((a,b))
        for (scope,subset), records in sorted(subsets.items()):
            for name in metrics:
                pairs = [(a['date'],x,y) for a,b in records
                         if (x:=number(a.get(name))) is not None and (y:=number(b.get(name))) is not None]
                if not pairs:
                    continue
                by_day = defaultdict(list)
                for day,x,y in pairs:
                    by_day[day].append(y-x)
                xmean = mean(x for _,x,y in pairs)
                ymean = mean(y for _,x,y in pairs)
                delta = ymean-xmean
                sign = direction(name)
                tolerance = 1e-9
                gain = None if sign is None else sign*delta
                # Estimate uncertainty of the primary equal-flight paired mean.
                # Stage 1 resamples calendar days, not overlapping queries.
                lower,upper = interval(by_day) if sign is not None or name=='issued_s' else (None,None)
                result.append(dict(scope=scope, subset=subset, contrast=contrast,
                                   reference='/'.join(ref), candidate='/'.join(action), metric=name,
                                   flights=len(pairs), days=len(by_day), reference_mean=xmean,
                                   candidate_mean=ymean, delta_candidate_minus_reference=delta,
                                   day_equal_delta=mean(map(mean,by_day.values())),
                                   day_cluster_ci95_lo=lower,day_cluster_ci95_hi=upper,
                                   favorable_change=gain,
                                   favorable_pct=(100*gain/abs(xmean) if gain is not None and abs(xmean)>1e-12 else None),
                                   positive_delta_flights=sum(y-x>tolerance for _,x,y in pairs),
                                   tied_flights=sum(abs(y-x)<=tolerance for _,x,y in pairs),
                                   favorable_flights=(sum(sign*(y-x)>tolerance for _,x,y in pairs)
                                                      if sign is not None else None)))
    return result


def main(src=DEFAULT_RESULTS,out=DEFAULT_OUT):
    rows = read_rows(src)
    if out.resolve()==DEFAULT_OUT.resolve():
        expected = {r['flight_id'] for r in json.loads((HERE/'amov_windows.json').read_bytes())['records']}
        actual = {r['flight_id'] for r in rows}
        if actual!=expected:
            raise ValueError(f'Expected all {len(expected)} archived flights, found {len(actual)}')
    metrics = columns(rows)
    out.mkdir(parents=True,exist_ok=True)
    write(out/'逐航次指标.csv',rows)
    write(out/'总体与航线均值.csv',means(rows,metrics))
    contrasts = paired(rows,[k for k in metrics if k!='issues'])
    write(out/'配对差与改善航次数.csv',contrasts)
    print(f'{len(set(r["flight_id"] for r in rows))} flights, {len(rows)} policies by flight, {len(contrasts)} paired summaries.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results',type=Path,default=DEFAULT_RESULTS)
    parser.add_argument('--out',type=Path,default=DEFAULT_OUT)
    args=parser.parse_args()
    main(args.results,args.out)
