"""Shared test helpers: load a script by path, run its main() with captured output, and block the network.

Every test runs offline. block_network() makes any socket connection raise, so a test that would reach
a live site or a vendor API fails loudly instead of passing by accident. A test in test_offline_guard.py
proves the block fires.
"""
import contextlib
import importlib.util
import io
import os
import socket

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(REPO, "tests", "fixtures")


class LiveCallBlocked(RuntimeError):
    pass


def _refuse(*args, **kwargs):
    raise LiveCallBlocked("live network call blocked in tests")


def block_network():
    socket.socket.connect = _refuse
    socket.socket.connect_ex = _refuse
    socket.create_connection = _refuse
    socket.getaddrinfo = _refuse


def load(relpath, name=None):
    """Import a script from the repo by its path, whatever its file name."""
    path = os.path.join(REPO, relpath)
    name = name or "mtc_" + os.path.splitext(os.path.basename(path))[0]
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run(mod, argv):
    """Call mod.main(argv) and return (exit code, printed text). argparse exits become exit codes."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            rc = mod.main(argv)
        except SystemExit as e:
            if isinstance(e.code, int):
                rc = e.code
            else:
                rc = 1
                if e.code:  # SystemExit("message") prints its message and exits 1; keep that text
                    out.write(str(e.code) + "\n")
    return rc, out.getvalue()


def fixture(name):
    return os.path.join(FIXTURES, name)


block_network()
