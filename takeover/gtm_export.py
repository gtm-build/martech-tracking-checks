r"""gtm_export.py: export a Tag Manager container's live version and every workspace to local JSON. Read only.

It writes live-version.json, one workspace-<id>-<name>.json per workspace (tags, triggers, variables,
folders, templates, clients, transformations) and summary.json into --out, then prints the live
version's tag, trigger, variable and built-in counts. Run it BEFORE any change: the export is the
record of what was live, and rollback is publishing that version.

Notes
  The container path and the output folder are arguments. The key path is read from a named variable
  (default GOOGLE_SA_KEY_PATH) from the environment or from --env. A pause before every API request
  (--throttle, default 4.3 seconds) keeps a multi-workspace export under the Tag Manager per-minute
  query limit, which a build script hit in practice. No credential value is printed.

Usage
  python gtm_export.py --env <path-to-.env> --container accounts/<account-id>/containers/<container-id>
                       --out <archive-folder> [--key-var GOOGLE_SA_KEY_PATH] [--throttle 4.3]
Exit codes: 0 exported; 1 input refused or key path missing; 2 HTTP error.
"""
import argparse
import datetime
import json
import os
import re
import sys
import time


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
    """Pause before every Google API request, to stay under the Tag Manager per-minute query limit."""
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
    ap = argparse.ArgumentParser(description="Export a GTM container (live version and workspaces) to JSON files.")
    ap.add_argument("--env")
    ap.add_argument("--key-var", default="GOOGLE_SA_KEY_PATH")
    ap.add_argument("--container", required=True, help="accounts/<account-id>/containers/<container-id>")
    ap.add_argument("--out", required=True)
    ap.add_argument("--throttle", type=float, default=4.3)
    a = ap.parse_args(argv)

    if not re.fullmatch(r"accounts/\d+/containers/\d+", a.container):
        print("FAIL: --container must look like accounts/<digits>/containers/<digits>")
        return 1
    key_path, source = read_var(a.env, a.key_var)
    if not key_path or not os.path.exists(key_path):
        print(f"FAIL: {a.key_var} not set, or the file it names does not exist (source: {source})")
        return 1

    from googleapiclient.errors import HttpError
    install_throttle(a.throttle)
    tm = get_service(key_path, ["https://www.googleapis.com/auth/tagmanager.readonly"])
    os.makedirs(a.out, exist_ok=True)
    try:
        live = tm.accounts().containers().versions().live(parent=a.container).execute()
        with open(os.path.join(a.out, "live-version.json"), "w", encoding="utf-8") as fh:
            json.dump(live, fh, indent=1)
        ws = tm.accounts().containers().workspaces().list(parent=a.container).execute().get("workspace", [])
        summary = {"exportedAt": datetime.datetime.now().isoformat(timespec="seconds"),
                   "container": a.container,
                   "liveVersion": {"versionId": live.get("containerVersionId"), "name": live.get("name"),
                                   "fingerprint": live.get("fingerprint")},
                   "workspaces": [(w["name"], w["workspaceId"]) for w in ws]}
        for w in ws:
            ent = {}
            for kind in ("tags", "triggers", "variables", "folders", "templates", "clients", "transformations"):
                try:
                    ent[kind] = getattr(tm.accounts().containers().workspaces(), kind)().list(parent=w["path"]).execute()
                except Exception as e:  # a web container has no clients or transformations; record and continue
                    ent[kind] = {"error": str(e)[:200]}
            slug = re.sub(r"[^a-z0-9]+", "-", w["name"].lower()).strip("-")
            with open(os.path.join(a.out, f"workspace-{w['workspaceId']}-{slug}.json"), "w", encoding="utf-8") as fh:
                json.dump(ent, fh, indent=1)
        with open(os.path.join(a.out, "summary.json"), "w", encoding="utf-8") as fh:
            json.dump(summary, fh, indent=1)
    except HttpError as e:
        print("HTTP", e.resp.status, e.content.decode("utf-8", "replace")[:600])
        return 2

    def names(k):
        return [t.get("name") for t in live.get(k, [])]

    print("LIVE VERSION:", live.get("containerVersionId"), "|", live.get("name"))
    print("tags     :", len(live.get("tag", [])), names("tag"))
    print("triggers :", len(live.get("trigger", [])), names("trigger"))
    print("variables:", len(live.get("variable", [])), names("variable"))
    print("builtin  :", len(live.get("builtInVariable", [])), [v.get("type") for v in live.get("builtInVariable", [])])
    print("workspaces:", summary["workspaces"])
    print("written to", a.out, "->", sorted(os.listdir(a.out)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
