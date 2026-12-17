#!/usr/bin/env python3
"""Start the batch only after the selected pilot has actually passed its checks."""
import json
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
root = Path(sys.argv[1]).resolve()
pilot_state = Path(sys.argv[2]).resolve()
subprocess.run([sys.executable, str(HERE / 'wait_job.py'), str(pilot_state)], check=True)
state = json.loads(pilot_state.read_text())
if state['status'] != 'succeeded':
    raise SystemExit('pilot did not complete; inspect its state and evidence before batch launch')
selected = json.loads((root / 'preflight.json').read_text())['selected']
issue = selected[0]['issue']
case = root / 'cases' / issue
summary = json.loads((case / 'summary.json').read_text())
if not summary.get('paired_replay_count'):
    raise SystemExit('pilot did not execute an independent paired replay')
if not summary.get('candidate_count'):
    raise SystemExit('pilot produced no independently replayed candidate')
subprocess.run([sys.executable, str(HERE / 'export_standard.py'), str(root), issue], check=True)
subprocess.run([sys.executable, str(HERE / 'verify_standard.py'), str(root), issue], check=True)
subprocess.run([sys.executable, str(HERE / 'duplicate_check.py'), str(root), issue], check=True)
subprocess.run([sys.executable, str(HERE / 'freeze_implementation.py'), str(root)], check=True)
process = subprocess.Popen([sys.executable, str(HERE / 'batch.py'), str(root)], cwd=HERE.parents[2])
(root / 'batch-started.json').write_text(json.dumps({'pid': process.pid, 'started_at': time.time(),
                                                    'pilot': issue}, indent=2) + '\n')
print('BATCH_STARTED', flush=True)
raise SystemExit(process.wait())
