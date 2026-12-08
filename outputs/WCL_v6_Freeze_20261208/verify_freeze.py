"""Read-only SHA-256 check. Execute from any working directory with Python 3.11+."""
from pathlib import Path
import hashlib
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
def verify(manifest):
    ok=bad=missing=0
    paths=set()
    for line in manifest.read_text(encoding='utf-8-sig').splitlines():
        expected,name=line.split(maxsplit=1)
        path=(ROOT/name).resolve()
        if not path.is_relative_to(ROOT) or name in paths:raise ValueError(name)
        paths.add(name)
        if not path.is_file():
            missing+=1;print('missing',name)
            continue
        with path.open('rb') as f:actual=hashlib.file_digest(f,'sha256').hexdigest()
        if actual==expected:ok+=1
        else:bad+=1;print('mismatch',name)
    print(f'{manifest.name}: ok={ok}, bad={bad}, missing={missing}')
    if not ok or bad or missing:raise SystemExit(1)
    return ok
if __name__=='__main__':
    assert verify(HERE.parent/'WCL_v5_Fix123/formal_freeze.sha256')==49
    verify(HERE/'formal_freeze_v6.sha256')

