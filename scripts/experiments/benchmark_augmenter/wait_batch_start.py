#!/usr/bin/env python3
"""Wait for either confirmed batch launch or a terminal gate failure."""
import ctypes
import json
import os
from pathlib import Path
import select
import sys

root, state = map(Path, sys.argv[1:3])
libc = ctypes.CDLL(None, use_errno=True)
fd = libc.inotify_init1(os.O_CLOEXEC)
if fd < 0:
    raise OSError(ctypes.get_errno(), 'inotify setup failed')
for directory in (root, state.parent):
    if libc.inotify_add_watch(fd, os.fsencode(directory), 0x00000008 | 0x00000080) < 0:
        raise OSError(ctypes.get_errno(), 'inotify watch failed')
while True:
    marker = root / 'batch-started.json'
    if marker.is_file():
        print('started ' + marker.read_text(), flush=True)
        break
    status = json.loads(state.read_text())['status']
    if status in ('succeeded', 'failed', 'cancelled'):
        print('gate_terminal ' + status, flush=True)
        break
    select.select([fd], [], [])
    os.read(fd, 65536)
os.close(fd)
