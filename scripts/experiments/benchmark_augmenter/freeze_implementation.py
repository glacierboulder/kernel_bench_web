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
