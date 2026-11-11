r"""secret_file_route.py: move a secret from a capture file into an env file, generate one, or compare one,
without the value ever reaching a screen, a chat or a command line. Standard library only.

The route
  The browser step that reveals or creates a secret (an API key page, a token page) saves it INTO A FILE
  instead of showing it. With the Playwright MCP server, that is browser_evaluate with a filename. This
  script moves the value from that file into the named line of the env file, and the capture file leaves
  the project folder. Only lengths, shapes and true or false are ever printed.

Subcommands
  set       capture file -> NAME=value in the env file. --shape is a regex the value must fully match.
            --must-change refuses a value equal to the current one, for a rotation.
  generate  a new random secret straight into the env file (secrets.token_urlsafe).
  compare   is the value in a capture file (for example a read-back from a vendor's form) equal to
            the env line?

Notes
  - The env file is backed up to --backup-dir before any write. Keep that folder outside the project.
  - A replaced line keeps its own line ending (CRLF or LF); an appended line takes the ending of the
    file's last line, so a mixed file is not rewritten.
  - A capture that fails its shape check is printed only if it holds a space (most likely an error
    message from the page). Otherwise only its length is printed.

Usage
  python secret_file_route.py set --capture <file> --env <env file> --var NAME --shape <regex>
         --backup-dir <dir outside the project> --move-capture-to <dir outside the project> [--must-change]
  python secret_file_route.py generate --env <env file> --var NAME --backup-dir <dir> [--bytes 32] [--force]
  python secret_file_route.py compare --env <env file> --var NAME --capture <file> [--move-capture-to <dir>]
Exit codes: 0 done; 1 refused (shape, unchanged value, empty value, missing file); 2 the write did not
read back.
"""
import argparse
import os
import re
import secrets
import shutil
import sys
import time


def clean_capture(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        raw = fh.read().strip()
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "\"'":
        raw = raw[1:-1]
    return raw.strip()


def describe(value):
    if " " in value:
        return "page said: " + re.sub(r"[^\x20-\x7e]", "?", value)[:160]
    return f"length {len(value)}, not printed"


def env_get(env_bytes, var):
    m = re.search(rb"^" + re.escape(var.encode()) + rb"=([^\r\n]*)", env_bytes, re.M)
    return m.group(1).decode("utf-8", "replace").strip() if m else None


def env_set(env_path, var, value, backup_dir):
    """Replace or append NAME=value. Back up first. Keep the replaced line's own ending."""
    with open(env_path, "rb") as fh:
        b = fh.read()
    os.makedirs(backup_dir, exist_ok=True)
    backup = os.path.join(backup_dir, os.path.basename(env_path) + time.strftime(".bak-%Y%m%d-%H%M%S"))
    with open(backup, "wb") as fh:
        fh.write(b)
    line_re = re.compile(rb"^" + re.escape(var.encode()) + rb"=[^\r\n]*", re.M)
    new_line = var.encode() + b"=" + value.encode("utf-8")
    hits = len(line_re.findall(b))
    if hits > 1:
        raise SystemExit(f"REFUSED: {var} appears {hits} times in the env file; fix that by hand first")
    if hits == 1:
        b2 = line_re.sub(lambda m: new_line, b, count=1)
    else:
        last_nl = b.rfind(b"\n")
        ending = b"\r\n" if last_nl > 0 and b[last_nl - 1:last_nl] == b"\r" else b"\n"
        if b and not b.endswith(b"\n"):
            b += ending
        b2 = b + new_line + ending
    with open(env_path, "wb") as fh:
        fh.write(b2)
    with open(env_path, "rb") as fh:
        back = fh.read()
    ok = len(re.findall(rb"^" + re.escape(new_line) + rb"(\r?\n|$)", back, re.M)) == 1
    crlf = back.count(b"\r\n")
    return ok, backup, crlf, back.count(b"\n") - crlf


def move_out(path, dest_dir):
    os.makedirs(dest_dir, exist_ok=True)
    dest = os.path.join(dest_dir, time.strftime("%Y%m%d-%H%M%S-") + os.path.basename(path))
    shutil.move(path, dest)
    return not os.path.exists(path)


def cmd_set(a):
    raw = clean_capture(a.capture)
    if not raw:
        print("REFUSED: the capture file is empty")
        return 1
    if not re.fullmatch(a.shape, raw):
        print("REFUSED: capture does not match --shape;", describe(raw))
        return 1
    with open(a.env, "rb") as fh:
        current = env_get(fh.read(), a.var)
    if a.must_change and current == raw:
        print(f"REFUSED: {a.var} already holds this value; a rotation must change it")
        return 1
    ok, backup, crlf, lf = env_set(a.env, a.var, raw, a.backup_dir)
    print(f"captured value: shape ok, length {len(raw)} | {a.var} {'replaced' if current is not None else 'appended'} | read back: {ok}")
    print(f"env file endings after write: CRLF {crlf}, LF {lf} | backup: {backup}")
    moved = move_out(a.capture, a.move_capture_to)
    print("capture file moved out of the project:", moved)
    return 0 if ok and moved else 2


def cmd_generate(a):
    with open(a.env, "rb") as fh:
        current = env_get(fh.read(), a.var)
    if current and not a.force:
        print(f"REFUSED: {a.var} already has a value (length {len(current)}); pass --force to replace it")
        return 1
    value = secrets.token_urlsafe(a.bytes)
    ok, backup, crlf, lf = env_set(a.env, a.var, value, a.backup_dir)
    print(f"generated {a.var}: length {len(value)}, not printed | read back: {ok} | backup: {backup}")
    return 0 if ok else 2


def cmd_compare(a):
    raw = clean_capture(a.capture)
    with open(a.env, "rb") as fh:
        current = env_get(fh.read(), a.var)
    equal = current is not None and raw == current
    print(f"{a.var} in env file equals the capture: {equal} | capture length {len(raw)} | env length {len(current or '')}")
    if a.move_capture_to:
        print("capture file moved out of the project:", move_out(a.capture, a.move_capture_to))
    return 0 if equal else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="File secrets without printing them.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("set")
    s.add_argument("--capture", required=True)
    s.add_argument("--env", required=True)
    s.add_argument("--var", required=True)
    s.add_argument("--shape", required=True, help=r"regex the value must fully match, for example [A-Za-z0-9_-]{32}")
    s.add_argument("--backup-dir", required=True)
    s.add_argument("--move-capture-to", required=True)
    s.add_argument("--must-change", action="store_true")
    g = sub.add_parser("generate")
    g.add_argument("--env", required=True)
    g.add_argument("--var", required=True)
    g.add_argument("--backup-dir", required=True)
    g.add_argument("--bytes", type=int, default=32)
    g.add_argument("--force", action="store_true")
    c = sub.add_parser("compare")
    c.add_argument("--env", required=True)
    c.add_argument("--var", required=True)
    c.add_argument("--capture", required=True)
    c.add_argument("--move-capture-to")
    a = ap.parse_args(argv)
    if not re.fullmatch(r"[A-Z][A-Z0-9_]*", a.var):
        print("REFUSED: --var is an upper-case variable name")
        return 1
    return {"set": cmd_set, "generate": cmd_generate, "compare": cmd_compare}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
