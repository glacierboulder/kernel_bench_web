#!/usr/bin/env python3
"""Measure a C++ candidate on the paired reference builds."""
import argparse
import json
from pathlib import Path
import socket

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('source', type=Path, nargs='?')
parser.add_argument('--check', type=Path, metavar='RESULT_JSON', help='check a draft submission without running it')
args = parser.parse_args()
if (args.source is None) == (args.check is None):
    parser.error('provide a C++ source or --check RESULT_JSON')
payload = {'submit': json.loads(args.check.read_text())} if args.check else {'cpp': {'source': args.source.read_text()}}
with socket.socket(socket.AF_UNIX) as client:
    client.connect('/workspace/draw-generator-preview.sock')
    client.sendall(json.dumps(payload).encode() + b'\n')
    with client.makefile('r') as response:
        result = json.loads(response.readline(4 * 1024 * 1024))
print(json.dumps(result, indent=2))
raise SystemExit('error' in result)
