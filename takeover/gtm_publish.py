r"""gtm_publish.py: create a container version from one Tag Manager workspace, publish it, and read the
live version back.

What it does
  Prints the workspace's pending changes and merge conflicts. With --execute it creates the version
  (name and notes from the arguments), stops on a compiler error, publishes it, then reads the LIVE
  version back and prints its id, name and tag, trigger, variable and built-in counts. The notes must
  name the rollback version.

Why it is built this way
  - The credential carries tagmanager.readonly beside the publish scopes. In a real run the publish
    worked and the live read straight after it failed with 403 "Request had insufficient
    authentication scopes", because the publish credential had no read scope.
  - Notes that do not contain the word "rollback" are refused, so every version says how to undo it.
  - A pause before every request (--throttle, default 4.3 seconds) keeps it under the per-minute limit.

Notes
  DRY RUN BY DEFAULT (prints the workspace status only); --execute publishes. The key path is read
  from a named variable (default GOOGLE_SA_KEY_PATH). No credential value is printed.

Usage
  python gtm_publish.py --workspace accounts/<a>/containers/<c>/workspaces/<w> --version-name "<name>"
                        --notes "<what changed>. Rollback: publish version <n>."
                        [--env <path-to-.env>] [--key-var GOOGLE_SA_KEY_PATH] [--throttle 4.3] [--execute]
Exit codes: 0 dry run printed, or published and read back; 1 input refused or key missing; 2 compiler
error or HTTP error; 4 merge conflicts in the workspace (resolve them in the Tag Manager screen first).
"""
import argparse
import os
import re
import sys
import time

SCOPES = ["https://www.googleapis.com/auth/tagmanager.edit.containerversions",
          "https://www.googleapis.com/auth/tagmanager.publish",
          "https://www.googleapis.com/auth/tagmanager.readonly"]


def read_var(env_path, var):
    if os.environ.get(var, "").strip():
        return os.environ[var].strip(), "environment"
    if env_path and os.path.exists(env_path):
        with open(env_path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if line.startswith(var + "="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'"), "env file"
    return "", None


def install_throttle(seconds):
    if seconds <= 0:
        return
    from googleapiclient.http import HttpRequest
    original = HttpRequest.execute

    def slow(self, *args, **kwargs):
        time.sleep(seconds)
        return original(self, *args, **kwargs)

    HttpRequest.execute = slow


def get_service(key_path, scopes):
    from google.oauth2 import service_account
    from googleapiclient.discovery import build
    creds = service_account.Credentials.from_service_account_file(key_path, scopes=scopes)
    return build("tagmanager", "v2", credentials=creds, cache_discovery=False)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Create a GTM version from a workspace and publish it (dry run by default).")
    ap.add_argument("--workspace", required=True, help="accounts/<a>/containers/<c>/workspaces/<w>")
    ap.add_argument("--version-name", required=True)
    ap.add_argument("--notes", required=True, help="what changed, and the version to publish to roll back")
    ap.add_argument("--env")
    ap.add_argument("--key-var", default="GOOGLE_SA_KEY_PATH")
    ap.add_argument("--throttle", type=float, default=4.3)
    ap.add_argument("--execute", action="store_true")
    a = ap.parse_args(argv)

    m = re.fullmatch(r"(accounts/\d+/containers/\d+)/workspaces/\d+", a.workspace)
    if not m:
        print("REFUSED: --workspace must look like accounts/<digits>/containers/<digits>/workspaces/<digits>")
        return 1
    if "rollback" not in a.notes.lower():
        print("REFUSED: --notes must name the rollback, for example 'Rollback: publish version 4.'")
        return 1
    container = m.group(1)
    key_path, source = read_var(a.env, a.key_var)
    if not key_path or not os.path.exists(key_path):
        print(f"FAIL: {a.key_var} not set, or the file it names does not exist (source: {source})")
        return 1

    from googleapiclient.errors import HttpError
    install_throttle(a.throttle)
    tm = get_service(key_path, SCOPES)
    ws_api = tm.accounts().containers().workspaces()
    try:
        st = ws_api.getStatus(path=a.workspace).execute()
        changes = st.get("workspaceChange", [])
        conflicts = st.get("mergeConflict", [])
        print("workspace:", a.workspace, "| changes vs live:", len(changes), "| merge conflicts:", len(conflicts))
        live = tm.accounts().containers().versions().live(parent=container).execute()
        print("live now :", live.get("containerVersionId"), "|", live.get("name"))
        if conflicts:
            print("STOP: resolve the merge conflicts in the Tag Manager screen, then re-run.")
            return 4
        if not a.execute:
            print("DRY RUN. Nothing created or published. Re-run with --execute.")
            return 0
        r = ws_api.create_version(path=a.workspace, body={"name": a.version_name, "notes": a.notes}).execute()
        if r.get("compilerError"):
            print("COMPILER ERROR, nothing published:", r)
            return 2
        v = r["containerVersion"]
        print("version created:", v["containerVersionId"], v["name"])
        time.sleep(5)
        tm.accounts().containers().versions().publish(path=v["path"]).execute()
        time.sleep(5)
        live = tm.accounts().containers().versions().live(parent=container).execute()
        print("LIVE now:", live["containerVersionId"], "|", live["name"],
              "| tags", len(live.get("tag", [])), "| triggers", len(live.get("trigger", [])),
              "| variables", len(live.get("variable", [])), "| builtins", len(live.get("builtInVariable", [])))
        if live["containerVersionId"] != v["containerVersionId"]:
            print("MISMATCH: the live version is not the one just published. Read the container in the Tag Manager screen.")
            return 2
    except HttpError as e:
        print("HTTP", e.resp.status, e.content.decode("utf-8", "replace")[:600])
        return 2
    print("Next: gtm_served_check.py on the served gtm.js, then the browser render check (docs/playbook-tracking-takeover.md).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
