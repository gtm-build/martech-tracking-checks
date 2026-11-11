r"""gtm_probe.py: list the Tag Manager accounts and containers a service account can read. Read only.

It proves a Tag Manager grant. The target container must appear in the list. An empty list means the
grant is missing or has not spread yet; it says nothing about any human user's access.

Notes
  The key path is read from a NAMED variable (default GOOGLE_SA_KEY_PATH), first from the process
  environment, then from an env file passed with --env. No credential value is ever printed: only the
  variable name and whether the key file exists.

Usage
  python gtm_probe.py --env <path-to-.env> [--key-var GOOGLE_SA_KEY_PATH]
Needs google-api-python-client and google-auth (see requirements.txt).
Exit codes: 0 the read worked (the list may still be empty); 1 key path missing; 2 HTTP error from the API.
"""
import argparse
import os
import sys


def read_var(env_path, var):
    """Return (value, source) for var: the process environment first, then the env file."""
    if os.environ.get(var, "").strip():
        return os.environ[var].strip(), "environment"
    if env_path and os.path.exists(env_path):
        with open(env_path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if line.startswith(var + "="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'"), "env file"
    return "", None


def get_service(key_path, scopes):
    from google.oauth2 import service_account
    from googleapiclient.discovery import build
    creds = service_account.Credentials.from_service_account_file(key_path, scopes=scopes)
    return build("tagmanager", "v2", credentials=creds, cache_discovery=False)


def main(argv=None):
    ap = argparse.ArgumentParser(description="List Tag Manager accounts and containers visible to a service account.")
    ap.add_argument("--env", help="env file holding the key-path variable")
    ap.add_argument("--key-var", default="GOOGLE_SA_KEY_PATH")
    a = ap.parse_args(argv)

    key_path, source = read_var(a.env, a.key_var)
    if not key_path or not os.path.exists(key_path):
        print(f"FAIL: {a.key_var} not set, or the file it names does not exist (source: {source})")
        return 1
    print(f"key path read from {a.key_var} ({source}); file exists: yes")

    from googleapiclient.errors import HttpError
    tm = get_service(key_path, ["https://www.googleapis.com/auth/tagmanager.readonly"])
    try:
        accts = tm.accounts().list().execute().get("account", [])
    except HttpError as e:
        print("HTTP", e.resp.status, e.reason)
        print(e.content.decode("utf-8", "replace")[:600])
        return 2
    print("accounts visible:", [(x["name"], x["accountId"]) for x in accts])
    for acct in accts:
        conts = tm.accounts().containers().list(parent=acct["path"]).execute().get("container", [])
        for c in conts:
            print("  container:", c["name"], c["publicId"], c["path"])
    if not accts:
        print("NO accounts visible: grant missing or not spread yet. This is not evidence about a human user's access.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
