#!/usr/bin/env python3
"""Wait for a long-jobs state update using filesystem events."""
import ctypes
import json
import os
from pathlib import Path
import select
import sys

state = Path(sys.argv[1])
libc = ctypes.CDLL(None, use_errno=True)
fd = libc.inotify_init1(os.O_CLOEXEC)
if fd < 0 or libc.inotify_add_watch(fd, os.fsencode(state.parent), 0x00000008 | 0x00000080) < 0:
    raise OSError(ctypes.get_errno(), 'inotify setup failed')
while True:
    result = json.loads(state.read_text())
    if result['status'] in ('succeeded', 'failed', 'cancelled'):
        print(result['status'], flush=True)
        break
    select.select([fd], [], [])
    os.read(fd, 65536)
os.close(fd)
