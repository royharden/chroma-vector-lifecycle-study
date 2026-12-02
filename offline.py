"""Linux-only process-local offline gate; run with python3 -S offline.py."""
import ctypes
import ctypes.util
import errno
import os
from pathlib import Path
import socket
import subprocess
import sys


def restrict():
    lib = ctypes.CDLL(ctypes.util.find_library("seccomp"), use_errno=True)
    lib.seccomp_init.argtypes = [ctypes.c_uint32]
    lib.seccomp_init.restype = ctypes.c_void_p
    lib.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    lib.seccomp_syscall_resolve_name.restype = ctypes.c_int
    lib.seccomp_rule_add.argtypes = [ctypes.c_void_p, ctypes.c_uint32,
                                   ctypes.c_int, ctypes.c_uint]
    lib.seccomp_load.argtypes = [ctypes.c_void_p]
    lib.seccomp_release.argtypes = [ctypes.c_void_p]
    ctx = lib.seccomp_init(0x7FFF0000)  # SCMP_ACT_ALLOW
    if not ctx:
        raise RuntimeError("seccomp_init failed")
    try:
        # No network sends, listeners, or asynchronous syscall bypass.
        for name in ("connect", "bind", "listen", "accept", "accept4", "sendto",
                     "sendmsg", "sendmmsg", "io_uring_setup"):
            number = lib.seccomp_syscall_resolve_name(name.encode())
            if number < 0 or lib.seccomp_rule_add(ctx, 0x00050000 | errno.EPERM,
                                                number, 0) != 0:
                raise RuntimeError("cannot deny " + name)
        if lib.seccomp_load(ctx) != 0:
            raise RuntimeError("seccomp_load failed")
    finally:
        lib.seccomp_release(ctx)


def probe():
    results = []
    for family, address in ((socket.AF_INET, ("127.0.0.1", 9)),
                            (socket.AF_INET6, ("::1", 9))):
        for operation in ("connect", "bind"):
            with socket.socket(family) as sock:
                try:
                    getattr(sock, operation)(address)
                except OSError as error:
                    assert error.errno == errno.EPERM, (operation, error)
                    results.append(f"{family.name}/{operation}=EPERM")
                else:
                    raise AssertionError("offline policy not enforced")
    print(", ".join(results), flush=True)


def main():
    if "--inherited-probe" in sys.argv:
        probe()  # Deliberately do not install a new filter in this child.
        return
    root = Path(__file__).resolve().parent
    runtime = root / ".runtime"
    runtime.mkdir(exist_ok=True)
    # Allowlist rather than logging, copying, or pattern-filtering credentials.
    os.environ.clear()
    os.environ.update(PATH=os.defpath, HOME=str(runtime),
                      XDG_CACHE_HOME=str(runtime / "cache"),
                      XDG_CONFIG_HOME=str(runtime / "config"),
                      XDG_DATA_HOME=str(runtime / "data"),
                      TMPDIR=str(runtime), ANONYMIZED_TELEMETRY="False",
                      CHROMA_OTEL_GRANULARITY="none", OTEL_SDK_DISABLED="true",
                      OTEL_TRACES_EXPORTER="none", OTEL_METRICS_EXPORTER="none",
                      OTEL_LOGS_EXPORTER="none", TOKENIZERS_PARALLELISM="false")
    restrict()  # Before third-party imports, threads, or children.
    probe()
    subprocess.run([sys.executable, "-S", str(root / "offline.py"), "--inherited-probe"],
                   check=True, close_fds=True)
    if "--gate-only" in sys.argv:
        return
    sys.path.insert(0, str(root / ".deps"))
    import unittest
    suite = unittest.defaultTestLoader.discover(str(root), pattern="test_lifecycle.py")
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():
        raise SystemExit(1)


if __name__ == "__main__":
    main()
