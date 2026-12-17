#!/usr/bin/env python3
"""Run one public original test using the already verified B/F builds."""
import argparse
import json
import socket

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('id', help='test ID from request.json public_tests')
parser.add_argument('--side', choices=('B', 'F', 'both'), default='both')
args = parser.parse_args()
with socket.socket(socket.AF_UNIX) as client:
    client.connect('/workspace/draw-generator-preview.sock')
    client.sendall(json.dumps({'public_original': {'id': args.id, 'side': args.side}}).encode() + b'\n')
    with client.makefile('r', encoding='utf-8') as stream:
        response = json.loads(stream.readline(4 * 1024 * 1024))
print(json.dumps(response, ensure_ascii=False, indent=2))
raise SystemExit('error' in response)
