r"""ga4_admin_setup.py: set a GA4 property's event data retention, key events and event-scoped custom
dimensions through the Admin API, and read each one back after the write.

What it does
  Reads the current retention, key events and custom dimensions. With --execute it sets retention (and
  turns reset-on-new-activity on), creates each missing key event (counted once per event) and each
  missing custom dimension (scope EVENT), then reads all three back. Safe to re-run.

Notes
  - The property, retention value, key events and custom dimensions are arguments.
  - DRY RUN BY DEFAULT (reads and prints the plan); --execute writes.
  - The key path is read from a named variable (default GOOGLE_SA_KEY_PATH). No credential value is printed.
  - A key event or custom dimension only shows data once the container sends that event or parameter.

Usage
  python ga4_admin_setup.py --property properties/<id> --env <path-to-.env>
         [--retention FOURTEEN_MONTHS] [--key-event generate_lead --key-event click_phone ...]
         [--custom-dimension "link_url=Link URL" ...] [--key-var GOOGLE_SA_KEY_PATH] [--execute]
Exit codes: 0 done (or dry run printed); 1 input refused or key missing; 2 HTTP error or a write that
did not read back.
"""
import argparse
import os
import re
import sys


def read_var(env_path, var):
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
    return build("analyticsadmin", "v1alpha", credentials=creds, cache_discovery=False)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Set GA4 retention, key events and custom dimensions (dry run by default).")
    ap.add_argument("--property", required=True, help="properties/<id>")
    ap.add_argument("--env")
    ap.add_argument("--key-var", default="GOOGLE_SA_KEY_PATH")
    ap.add_argument("--retention", default="FOURTEEN_MONTHS", choices=["TWO_MONTHS", "FOURTEEN_MONTHS"],
                    help="the two values this script accepts; check GA4's current options for your property")
    ap.add_argument("--key-event", action="append", default=[])
    ap.add_argument("--custom-dimension", action="append", default=[], help="parameter_name=Display Name")
    ap.add_argument("--execute", action="store_true")
    a = ap.parse_args(argv)

    if not re.fullmatch(r"properties/\d+", a.property):
        print("REFUSED: --property must look like properties/<digits>")
        return 1
    want_cd = []
    for spec in a.custom_dimension:
        if "=" not in spec:
            print(f"REFUSED: custom dimension {spec!r} must be parameter_name=Display Name")
            return 1
        p, d = spec.split("=", 1)
        want_cd.append((p.strip(), d.strip()))
    key_path, source = read_var(a.env, a.key_var)
    if not key_path or not os.path.exists(key_path):
        print(f"FAIL: {a.key_var} not set, or the file it names does not exist (source: {source})")
        return 1

    from googleapiclient.errors import HttpError
    scope = "https://www.googleapis.com/auth/analytics.edit" if a.execute else "https://www.googleapis.com/auth/analytics.readonly"
    ga = get_service(key_path, [scope])
    P = a.property
    dr_name = P + "/dataRetentionSettings"
    try:
        dr = ga.properties().getDataRetentionSettings(name=dr_name).execute()
        have_ke = {k["eventName"] for k in ga.properties().keyEvents().list(parent=P).execute().get("keyEvents", [])}
        have_cd = {d["parameterName"] for d in ga.properties().customDimensions().list(parent=P).execute().get("customDimensions", [])}
        print("retention now :", dr.get("eventDataRetention"), "| reset on new activity:", dr.get("resetUserDataOnNewActivity"))
        print("key events now:", sorted(have_ke))
        print("custom dims now:", sorted(have_cd))
        todo_ke = [e for e in a.key_event if e not in have_ke]
        todo_cd = [(p, d) for p, d in want_cd if p not in have_cd]
        print("plan: retention ->", a.retention, "| add key events", todo_ke, "| add custom dimensions", [p for p, _ in todo_cd])
        if not a.execute:
            print("DRY RUN. Nothing written. Re-run with --execute.")
            return 0
        if dr.get("eventDataRetention") != a.retention:
            ga.properties().updateDataRetentionSettings(
                name=dr_name, updateMask="eventDataRetention,resetUserDataOnNewActivity",
                body={"eventDataRetention": a.retention, "resetUserDataOnNewActivity": True}).execute()
        dr = ga.properties().getDataRetentionSettings(name=dr_name).execute()
        print("retention after :", dr.get("eventDataRetention"), "| reset on new activity:", dr.get("resetUserDataOnNewActivity"))
        for ev in todo_ke:
            ga.properties().keyEvents().create(parent=P, body={"eventName": ev, "countingMethod": "ONCE_PER_EVENT"}).execute()
        have_ke = {k["eventName"] for k in ga.properties().keyEvents().list(parent=P).execute().get("keyEvents", [])}
        print("key events after:", sorted(have_ke))
        for param, disp in todo_cd:
            try:
                ga.properties().customDimensions().create(parent=P, body={"parameterName": param, "displayName": disp, "scope": "EVENT"}).execute()
            except HttpError as e:
                print("  custom dimension", param, "->", e.resp.status, e.content.decode("utf-8", "replace")[:160])
        cds = ga.properties().customDimensions().list(parent=P).execute().get("customDimensions", [])
        print("custom dims after:", sorted(d["parameterName"] for d in cds))
        missing = [e for e in a.key_event if e not in have_ke] + [p for p, _ in want_cd if p not in {d["parameterName"] for d in cds}]
        if dr.get("eventDataRetention") != a.retention or missing:
            print("NOT ALL WRITES READ BACK:", missing or "retention")
            return 2
    except HttpError as e:
        print("HTTP", e.resp.status, e.content.decode("utf-8", "replace")[:600])
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
