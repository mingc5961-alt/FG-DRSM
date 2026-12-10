"""Coordinator; durable stage acceptance and file receipts survive host restarts."""
import json
import os
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent
def accepted():
    ledger=HERE/'state/progress.json'
    return json.loads(ledger.read_bytes()).get('completed_stages',[]) if ledger.exists() else []


def run(script,gpu=False):
    env=dict(os.environ,PYTHONPATH=str(HERE/'state/numeric_runtime'),
             CUDA_VISIBLE_DEVICES='0' if gpu else '',HF_HUB_OFFLINE='1',TABPFN_DISABLE_TELEMETRY='1')
    subprocess.run([sys.executable,'-B',HERE/script],env=env,check=True)


def main():
    if 'E0' not in accepted():
        run('preflight.py')
    if 'E1' not in accepted():
        ledger=json.loads((HERE/'state/progress.json').read_bytes())
        # The fixed replay validates SHA receipts on re-entry, then the clock/ACI
        # runner validates its own subshards before table generation.
        run('stage_e1.py')
        run('e1_finish.py')
    if not (HERE/'state/joint_source.json').is_file():run('joint_branch.py')
    if 'E2' not in accepted():
        run('stage_e2.py',gpu=True)
    for stage in ('E3','E4','E5'):
        if stage not in accepted():
            env=dict(os.environ,PYTHONPATH=str(HERE/'state/numeric_runtime'),CUDA_VISIBLE_DEVICES='',HF_HUB_OFFLINE='1')
            subprocess.run([sys.executable,'-B',HERE/'stage_wireless.py',stage],env=env,check=True)

    if not (HERE/'state/delay_complete.json').is_file():
        subprocess.run([sys.executable,'-B',HERE/'stage_wireless.py','delay'],env=dict(os.environ,PYTHONPATH=str(HERE/'state/numeric_runtime'),CUDA_VISIBLE_DEVICES=''),check=True)
    if 'E6' not in accepted():
        if not (HERE/'state/feature_alignment.json').exists():run('feature_audit.py')
        run('publication.py')
    run('publish_branch.py')


if __name__=='__main__':
    try:
        main()
    except Exception as exc:
        # Keep an actionable final state when a command fails during detached execution.
        from progress_report import render
        import tempfile
        ledger=HERE/'state/progress.json'
        state=json.loads(ledger.read_bytes())
        state['status']=f"执行中断，保留已落盘分片。{type(exc).__name__}: {exc}"
        with tempfile.NamedTemporaryFile('w',dir=ledger.parent,suffix='.tmp',delete=False) as stream:
            json.dump(state,stream,indent=2,ensure_ascii=False)
        os.replace(stream.name,ledger);render()
        raise
