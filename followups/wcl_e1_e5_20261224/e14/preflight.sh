#!/usr/bin/env bash
# Check files, metadata, and checksums only. No package installation or inference.
set -eo pipefail
mode=$1
case "$mode" in sim|flight-cache|flight|all) ;; *)
  echo 'Usage: bash preflight.sh sim|flight-cache|flight|all' >&2
  exit 2
esac
: "${FG_HOME:?Set FG_HOME first}" "${FG_REPO:?Set FG_REPO first}"
export FG_HOME="$(cd "$FG_HOME" && pwd -P)"
export FG_REPO="$(cd "$FG_REPO" && pwd -P)"
export KIT="$FG_REPO/followups/run03_d81_20261217/WCL_run03_192_20261217"
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES=''
unset PYTHONOPTIMIZE PYTHONPATH
for c in git flock sha256sum realpath; do command -v "$c" >/dev/null; done
test "$(git -C "$FG_REPO" rev-parse HEAD)" = 272d56198d6597d7172faafcd3a8f345f0b0e4ec || {
  echo 'Wrong FG_REPO revision' >&2; exit 1
}
if [ "$mode" = sim ]; then
  source "$FG_HOME/restored/env"
else
  source "$FG_HOME/new/flight_d81/env.sh"
fi
set -u
test -x "$PY"
test "$(git -C "$FG_ROOT" rev-parse HEAD)" = 7442228dea195529ba0b2984bee2bf831d4e8eca || {
  echo 'Wrong v6 revision' >&2; exit 1
}
"$PY" -I -B - "$mode" <<'PY'
import csv, hashlib, json, os, sys
from importlib.metadata import version
from pathlib import Path
assert sys.version_info[:2] == (3,12),sys.version
mode = sys.argv[1]
h,repo,root,v6,out = [Path(os.environ[k]) for k in ('FG_HOME','FG_REPO','ROOT','FG_ROOT','OUT')]
assert root.resolve() == (h/'restored').resolve(), 'restored/env refers to another server'
deep = os.environ.get('DEEP_HASH','0') == '1'
def req(p):
    if not p.is_file():
        raise FileNotFoundError(p)
    return p
def verify(p,*valid):
    with req(p).open('rb') as f:
        digest=hashlib.file_digest(f,'sha256').hexdigest()
    if digest not in valid:
        raise ValueError(f'Unexpected SHA-256 {digest} at {p}')
def data(p):
    return json.loads(req(p).read_bytes())
core=data(repo/'run02/core.json')
for name in ('final_lock.json','choices.json','environment.txt','latency.csv',
             'code/heads.py','code/simulation.py','code/v2_common.py'):
    p=out/name
    verify(p,core[str(p.relative_to(root))])
verify(out/'code/fit/trees.joblib',core[str((out/'historic/fit/trees.joblib').relative_to(root))])
req(out/'locked_plan/design.json')
for item in (out/'environment.txt').read_text().splitlines():
    name,pin=item.split('==')
    assert version(name)==pin,item
print('run02 metadata + tree SHA OK',root,sys.version.split()[0])
assets=data(v6/'server-files.json')
def asset(name,always=False):
    p=req(v6/name)
    expected=assets[name]
    assert p.stat().st_size==expected['size'],p
    if always or deep:
        verify(p,expected['sha256'])
asset('work/raw180/public_bank/coordinates.npy')
if mode in ('all','sim'):
    for name in ('evaluation.csv','tune_scores.csv'):
        verify(out/name,core[str((out/name).relative_to(root))])
    for panel in ('R16','M8'):
        for seed,budget in [(819970,849),(819971,849),(819972,433),(819973,433)]:
            asset(f'work/local_dec02_engine/world_cache/physical-v1-{seed}-{panel}.npz',True)
            asset(f'outputs/WCL_v5_Fix123/cal/{seed}-{panel}-{budget}.csv',True)
            asset(f'outputs/WCL_v5_PreUnseal_Check_20261208/panels/cal-{panel}-{seed}-{budget}.npz',True)
    with (repo/'followups/run03_d81_20261217/study/world_inputs.csv').open() as stream:
        worlds=[r for r in csv.DictReader(stream) if r['split']!='timing']
    assert len({r['name'] for r in worlds})==704
    for r in worlds:
        f=req(out/'code/world_cache'/r['name'])
        if data(f.with_suffix('.json'))['sha']!=r['world']:
            raise ValueError(f'Unexpected old world receipt: {f}')
        if deep:
            verify(f,r['world'])
    print('24 calibration files SHA OK. 704 worlds:', 'SHA OK' if deep else 'presence only')
if mode!='sim':
    study=h/'new/study'
    flight=h/'new/flight_d81'
    edf=h/'src-edf/followups/run02_edf_20261215'
    req(Path(os.environ['KIT'])/'tools/check_run02.py')
    for name in ('C6_C4/results/test_lock.json','C7/results/test_lock.json','C7/audit/development_inputs.json'):
        req(edf/name)
    for name in ('anchor_audit.csv','check.json','verdict.json','inputs.json','world_inputs.csv','src/run03_service.py'):
        req(study/name)
    for name in ('d81_flights.py','baseline.py','manifest.json','results/summary_8.csv','results/by_day_views.csv'):
        req(flight/name)
    verify(study/'test_lock.json','fc237082aa80e31a3174677a64e3cceb7722defb7b7257befee7a2e491f23e98',
           'ea6378bbb2fff2ca74c2e2e30882d6b2662a6f39639a6067bdff4f367d384dcf')
    assert data(study/'test_lock.json')['scales']=={'F':.8,'C4-81':1.,'C7-81':.9}
    weights={'C4-81':'8cb753cc56be9c3743d48f2fefe43b340aec4bd76002bdca5542b436f2e6d699',
             'C7-81':'8ada6c0971dd1583b6750d418667b6c85700ff26bc84f224eb020d4fd4cc88e3'}
    for arm,digest in weights.items():
        m=study/'models'/arm
        verify(m/'model.safetensors',digest)
        z=data(m/'training.json')
        inner=data(m/'inner.json')
        assert z['arm']==arm and z['external']==1327104 and inner['n']==432,arm
        assert z['weight_sha256']==inner['weight_sha256']==digest,arm
    print('D81 lock and trained C4-81/C7-81 weights SHA OK. Replay cache requires E2 check.')
    if mode!='flight-cache':
        model=h/'assets/weights/run02_edf_20261215/C7/models/amazon/chronos-2'
        rev='29ec3766d36d6f73f0696f85560a422f50e8498c'
        assert list(model.glob('*/model.safetensors'))==[model/rev/'model.safetensors'],model
        verify(model/rev/'model.safetensors','ddcda3c7508bf2528087723e98a20707cc04b7f370ae275a9fd88078ddba4f42')
        verify(model/rev/'config.json',hashlib.sha256((edf/'C7/models/amazon/chronos-2'/rev/'config.json').read_bytes()).hexdigest())
print('Coordinate bank:', 'SHA OK' if deep else 'size only')
PY
if [[ "$mode" = flight || "$mode" = all ]]; then
  grep -qw avx2 /proc/cpuinfo || { echo 'AVX2 required for archived CPU inference' >&2; exit 1; }
  test -x "$CPU" || { echo "Missing $CPU" >&2; exit 1; }
  "$CPU" -I -B - "$FG_HOME/new/study/cpu_freeze.txt" <<'PY'
from importlib.metadata import version
from pathlib import Path
import sys
assert sys.version_info[:2]==(3,12),sys.version
for item in Path(sys.argv[1]).read_text().splitlines():
    if item.strip():
        name,pin=item.split('==')
        assert version(name)==pin,item
print('Frozen inference CPU metadata OK',sys.version.split()[0])
PY
fi
echo 'Static preflight complete. No replay, training, or model import performed.'
