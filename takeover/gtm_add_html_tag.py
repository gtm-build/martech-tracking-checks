r"""gtm_add_html_tag.py: add one Custom HTML tag (a vendor's tracking snippet) to a NEW Tag Manager
workspace, firing on All Pages. Nothing goes live: publish with gtm_publish.py.

What it does
  Creates a workspace, creates one Custom HTML tag from the snippet file, and prints the tag id and its
  firing trigger. Use it for any vendor snippet you are told to paste "in the head of every page"
  (Microsoft Clarity, the HubSpot tracking script), so the snippet runs through the container and never
  through the site's theme or code.

Notes
  - The snippet is a FILE (--html-file), so a vendor's project id never sits on a command line or in
    this repo.
  - DRY RUN BY DEFAULT; --execute creates the workspace and the tag.
  - It does not publish. Run gtm_publish.py next, so every publish goes through one script and one
    read-back.
  - The firing trigger is an argument. Its default, 2147479553, is the built-in All Pages trigger id as
    it appeared in a container export. Confirm it in your own export (gtm_export.py, the
    firingTriggerId of an existing All Pages tag) before --execute.
  - Refuses a tag or workspace name with a colon; pauses before every request (--throttle, default 4.3 s).
  - The key path is read from a named variable (default GOOGLE_SA_KEY_PATH). No credential value is printed.

Usage
  python gtm_add_html_tag.py --container accounts/<a>/containers/<c> --workspace-name "<name>"
         --tag-name "<Vendor - what it is>" --html-file <snippet.html> [--trigger-id 2147479553]
         [--env <path-to-.env>] [--key-var GOOGLE_SA_KEY_PATH] [--throttle 4.3] [--execute]
Exit codes: 0 dry run printed or tag created; 1 input refused or key missing; 2 HTTP error.
"""
import argparse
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


def tag_body(tag_name, html, trigger_id):
    return {"name": tag_name, "type": "html",
            "parameter": [{"type": "template", "key": "html", "value": html},
                          {"type": "boolean", "key": "supportDocumentWrite", "value": "false"}],
            "firingTriggerId": [trigger_id]}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Add a vendor snippet as a Custom HTML tag in a new GTM workspace (dry run by default).")
    ap.add_argument("--container", required=True, help="accounts/<account-id>/containers/<container-id>")
    ap.add_argument("--workspace-name", required=True)
    ap.add_argument("--tag-name", required=True)
    ap.add_argument("--html-file", required=True, help="the vendor's snippet, saved as a file")
    ap.add_argument("--trigger-id", default="2147479553")
    ap.add_argument("--env")
    ap.add_argument("--key-var", default="GOOGLE_SA_KEY_PATH")
    ap.add_argument("--throttle", type=float, default=4.3)
    ap.add_argument("--execute", action="store_true")
    a = ap.parse_args(argv)

    if not re.fullmatch(r"accounts/\d+/containers/\d+", a.container):
        print("REFUSED: --container must look like accounts/<digits>/containers/<digits>")
        return 1
    for n in (a.workspace_name, a.tag_name):
        if ":" in n:
            print(f"REFUSED: {n!r} contains a colon, which the Tag Manager API rejects in entity names")
            return 1
    with open(a.html_file, encoding="utf-8") as fh:
        html = fh.read().strip()
    if "<script" not in html.lower():
        print("REFUSED: the snippet file holds no <script element")
        return 1
    body = tag_body(a.tag_name, html, a.trigger_id)
    print("tag:", a.tag_name, "| type html | trigger", a.trigger_id, "| snippet", len(html), "chars")
    if not a.execute:
        print("DRY RUN. No API call is made. Re-run with --execute, then publish with gtm_publish.py.")
        return 0

    key_path, source = read_var(a.env, a.key_var)
    if not key_path or not os.path.exists(key_path):
        print(f"FAIL: {a.key_var} not set, or the file it names does not exist (source: {source})")
        return 1
    from googleapiclient.errors import HttpError
    install_throttle(a.throttle)
    tm = get_service(key_path, ["https://www.googleapis.com/auth/tagmanager.edit.containers"])
    ws_api = tm.accounts().containers().workspaces()
    try:
        ws = ws_api.create(parent=a.container, body={"name": a.workspace_name, "description": a.tag_name}).execute()
        tag = ws_api.tags().create(parent=ws["path"], body=body).execute()
    except HttpError as e:
        print("HTTP", e.resp.status, e.content.decode("utf-8", "replace")[:600])
        return 2
    print("workspace:", ws["path"])
    print("tag created:", tag["tagId"], tag["name"], "firing on", tag["firingTriggerId"])
    print("Next: gtm_publish.py --workspace", ws["path"], "--version-name ... --notes '... Rollback: publish version <n>.'")
    return 0


if __name__ == "__main__":
    sys.exit(main())
