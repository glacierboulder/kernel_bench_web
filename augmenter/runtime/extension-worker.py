"""Load one extension, then seal OS capabilities before executing its code."""
import ctypes
import errno
import json
import resource
import math
import random
import re
import statistics
import csv
import io
import socket
import sys

request = json.loads(sys.stdin.readline())
code = compile(request['code'], '<extension>', 'exec')
limits = request['limits']
resource.setrlimit(resource.RLIMIT_AS, (limits['memory_bytes'], limits['memory_bytes']))
resource.setrlimit(resource.RLIMIT_CPU, (limits['cpu_seconds'], limits['cpu_seconds']))
resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
# Kernel-enforced restrictions also apply to ctypes and imported native modules.
lib = ctypes.CDLL('libseccomp.so.2')
lib.seccomp_init.argtypes = [ctypes.c_uint32]
lib.seccomp_init.restype = ctypes.c_void_p
lib.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
lib.seccomp_rule_add.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_uint]
lib.seccomp_load.argtypes = [ctypes.c_void_p]
lib.seccomp_release.argtypes = [ctypes.c_void_p]
ctx = lib.seccomp_init(0x7fff0000)
if not ctx:
    raise RuntimeError('seccomp initialization failed')
for name in ('open', 'openat', 'openat2', 'creat', 'socket', 'socketpair', 'connect',
             'clone', 'clone3', 'fork', 'vfork', 'execve', 'execveat', 'ptrace',
             'process_vm_readv', 'process_vm_writev', 'kill', 'tkill', 'tgkill',
             'mount', 'umount2', 'unshare', 'setns', 'io_uring_setup',
             'link', 'linkat', 'symlink', 'symlinkat', 'unlink', 'unlinkat',
             'rename', 'renameat', 'renameat2', 'mkdir', 'mkdirat', 'rmdir'):
    nr = lib.seccomp_syscall_resolve_name(name.encode())
    if nr >= 0 and lib.seccomp_rule_add(ctx, 0x50000 | errno.EPERM, nr, 0) != 0:
        raise RuntimeError('seccomp rule failed: ' + name)
if lib.seccomp_load(ctx) != 0:
    raise RuntimeError('seccomp loading failed')
lib.seccomp_release(ctx)


def host(interface, parameters):
    print(json.dumps({'host': interface, 'parameters': parameters}), flush=True)
    reply = json.loads(sys.stdin.readline())
    if 'error' in reply:
        raise RuntimeError(reply['error'])
    return reply['result']


namespace = {'host': host, 'json': json, 'templates': request.get('templates', {})}
exec(code, namespace)
result = namespace['run'](request['input'])
print(json.dumps({'result': result}), flush=True)
