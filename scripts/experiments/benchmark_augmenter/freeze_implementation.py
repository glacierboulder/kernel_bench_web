#!/usr/bin/env python3
"""Record the experiment-specific scripts used by the unattended batch."""
import hashlib
import json
from pathlib import Path
import sys

SCRIPT_DIR = Path(__file__).resolve().parent
files = sorted([*SCRIPT_DIR.glob('*.py'), *SCRIPT_DIR.glob('*.mjs'), *SCRIPT_DIR.glob('*.tcl')])
value = {str(file): hashlib.sha256(file.read_bytes()).hexdigest() for file in files}
root = Path(sys.argv[1]).resolve()
with (root / 'implementation.json').open('x') as output:
    json.dump(value, output, indent=2)
    output.write('\n')

bundle_record = root / 'bundle-sha256.json'
if bundle_record.exists():
    identity = {'implementation_sha256': hashlib.sha256((root / 'implementation.json').read_bytes()).hexdigest(),
                'dependencies_sha256': hashlib.sha256((root / 'dependencies.json').read_bytes()).hexdigest(),
                'bundle_sha256': json.loads(bundle_record.read_text())['sha256']}
    identity['identity_sha256'] = hashlib.sha256(json.dumps(identity, separators=(',', ':')).encode()).hexdigest()
    with (root / 'implementation-identity.json').open('x') as output:
        json.dump(identity, output, indent=2)
        output.write('\n')
