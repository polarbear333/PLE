"""One-shot Linux child. Inputs arrive as bytes. No task or protocol objects."""
import base64
import ctypes
import errno
import io
import json
import math
import os
import resource
import socket
import sys


def confine():
    # Allow computation, anonymous memory and I/O on the existing pipes only.
    # No filesystem opens, sockets, new threads, signalling, tracing or exec.
    from ctypes import c_char_p, c_int, c_uint32, c_void_p
    sec = ctypes.CDLL("libseccomp.so.2")
    sec.seccomp_init.argtypes = (c_uint32,)
    sec.seccomp_init.restype = c_void_p
    sec.seccomp_syscall_resolve_name.argtypes = (c_char_p,)
    sec.seccomp_rule_add.argtypes = (c_void_p,c_uint32,c_int,c_uint32)
    sec.seccomp_load.argtypes = (c_void_p,)
    if len(os.listdir("/proc/self/task")) != 1:
        raise RuntimeError("worker must be single threaded")
    ctx = sec.seccomp_init(0x00050000 | errno.EPERM)
    if not ctx:
        raise RuntimeError("seccomp unavailable")
    for name in ("read write close fstat lseek brk mmap munmap mprotect mremap madvise "
                 "futex clock_gettime clock_nanosleep gettimeofday getrusage getpid gettid "
                 "getrandom rt_sigaction rt_sigprocmask rt_sigreturn sigaltstack "
                 "sched_yield exit exit_group").split():
        call = sec.seccomp_syscall_resolve_name(name.encode())
        if call < 0 or sec.seccomp_rule_add(ctx, 0x7fff0000, call, 0):
            raise RuntimeError("cannot install rule")
    for fd in os.listdir("/proc/self/fd"):
        if int(fd) > 2:
            try:
                os.close(int(fd))
            except OSError:
                pass
    if sec.seccomp_load(ctx):
        raise RuntimeError("kernel refused filter")
    try:
        os.open("/dev/null", os.O_RDONLY)
    except PermissionError:
        return
    raise RuntimeError("failed guard check")


def main():
    resource.setrlimit(resource.RLIMIT_CPU,(8,9))
    resource.setrlimit(resource.RLIMIT_AS,(1400*1024**2,)*2)
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    resource.setrlimit(resource.RLIMIT_FSIZE,(0,0))
    scope = dict(math=math, io=io, json=json)
    if sys.argv[1] == "E3":
        import numpy as np
        from scipy import optimize
        from xlsxwriter import Workbook
        # Load lazy writers and the codec before closing the filesystem.
        buf = io.BytesIO()
        book = Workbook(buf, {"in_memory":True})
        book.add_worksheet().write("A1",9)
        book.close()
        scope.update(np=np,optimize=optimize,Workbook=Workbook)
    request = json.load(sys.stdin)
    scope["inputs"] = {k:base64.b64decode(v,validate=True) for k,v in request["inputs"].items()}
    confine()
    # The worker may lie about its results. The parent treats all output as data.
    exec(compile(request["code"],"<calculation>","exec"),scope)
    out = scope.get("artifact",b"")
    if not isinstance(out,bytes) or len(out)>9_000_000:
        raise ValueError("artifact size")
    print(json.dumps({"artifact":base64.b64encode(out).decode(),
                      "result":scope.get("result")}, allow_nan=False),flush=True)


if __name__ == "__main__":
    main()
