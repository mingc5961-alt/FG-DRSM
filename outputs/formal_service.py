"""Common entry point for the active WCL deployment in this workspace."""
import hashlib
import importlib.util
import json
from pathlib import Path

def load_service(budget=849):
    outputs = Path(__file__).resolve().parent
    active = json.loads((outputs / 'formal_active.json').read_bytes())
    manifest = outputs / active['manifest']
    if hashlib.sha256(manifest.read_bytes()).hexdigest() != active['manifest_sha256']:
        raise ValueError('Active release manifest fingerprint mismatch')
    checksums = dict(line.split(maxsplit=1)[::-1] for line in manifest.read_text(encoding='utf8').splitlines())
    lock = outputs / active['lock']
    def checked(path):
        expected = checksums[path.relative_to(outputs.parent).as_posix()]
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f'Frozen file changed: {path.name}')
    checked(lock)
    cfg = json.loads(lock.read_bytes())
    entry = lock.parent / cfg['entrypoint']['file']
    checked(entry)
    spec = importlib.util.spec_from_file_location('wcl_frozen_deployment', entry)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return getattr(module, cfg['entrypoint']['class'])(budget)

