r"""gtm_build_tracking_layer.py: build a GA4 event tracking layer in a NEW Tag Manager workspace.
Nothing goes live: no version is created and nothing is published (gtm_publish.py does that).

What it does
  Creates or reuses (by name) one workspace. Enables the click, scroll, form, history and page built-in
  variables ONE AT A TIME and lists any the container rejects. Creates 5 variables, 7 triggers and 7
  GA4 event tags, then reads the workspace back and prints it. It is safe to re-run: an entity whose
  name already exists is skipped, so a run stopped by the rate limit is simply run again.
  Events: scroll_depth at 25, 50 and 75 percent, click_phone (tel:), click_email (mailto:),
  internal_link_click, button_click, and the two custom events the site pushes (default generate_lead
  and form_error), each carrying page_path and the link or form parameters.

Why it is built this way (each point is a failure seen in a real run)
  - Built-in variables are enabled one at a time, because a batch fails whole on one bad name.
  - Every request waits --throttle seconds (default 4.3), because the Tag Manager API has a per-minute
    query limit per user and an unthrottled build stopped half-way.
  - Entity names with a colon are refused before the first request: the API answers 400 "The name
    contains invalid character" for a trigger name such as "Link Click - tel:".
  - Data Layer Variables use an INTEGER dataLayerVersion. Typed as text, the variable sent the value
    false to GA4 on a live site.
  - It warns when the workspace holds no Google tag (type googtag): the event tags then have no
    page_view beside them.

Notes
  DRY RUN BY DEFAULT: it prints every planned body, makes no API call and needs no key. --execute
  builds. The key path is read from a named variable (default GOOGLE_SA_KEY_PATH). No credential value
  is printed.

Usage
  python gtm_build_tracking_layer.py --container accounts/<a>/containers/<c> --ga4-id G-XXXXXXXXXX
         --site-domain example.com [--workspace-name "Tracking build <date>"]
         [--lead-event generate_lead] [--error-event form_error]
         [--env <path-to-.env>] [--key-var GOOGLE_SA_KEY_PATH] [--throttle 4.3] [--execute]
Exit codes: 0 dry run printed or build finished; 1 input refused; 2 HTTP error; 3 built, but one or
more built-in variables were rejected (400 = a name this container type does not support, fix the list;
429 = the per-minute limit, wait one minute and re-run).
"""
import argparse
import json
import os
import re
import sys
import time

# Exact API enum names. Two guessed names failed in practice: "scrollDirection" is
# "scrollDepthDirection", and "newHistoryUrl" and "oldHistoryUrl" are not supported in a web container
# (400), so they are left out. pagePath, pageUrl, pageHostname, referrer and event are on by default in
# a web container and are skipped when already enabled.
BUILTINS = ["clickElement", "clickClasses", "clickId", "clickTarget", "clickUrl", "clickText",
            "scrollDepthThreshold", "scrollDepthUnits", "scrollDepthDirection",
            "formElement", "formClasses", "formId", "formTarget", "formUrl", "formText",
            "historySource", "newHistoryFragment", "oldHistoryFragment", "newHistoryState", "oldHistoryState",
            "pagePath", "pageUrl", "pageHostname", "referrer", "event", "containerId", "containerVersion",
            "debugMode"]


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


def T(key, value):
    return {"type": "template", "key": key, "value": value}


def B(key, value):
    return {"type": "boolean", "key": key, "value": "true" if value else "false"}


def flt(kind, a0, a1):
    return {"type": kind, "parameter": [T("arg0", a0), T("arg1", a1)]}


def dlv(name):
    # dataLayerVersion must be an INTEGER parameter. Typed as a template (text), the variable resolved
    # to false on a live site.
    return {"name": "DLV - " + name, "type": "v",
            "parameter": [{"type": "integer", "key": "dataLayerVersion", "value": "2"},
                          {"type": "boolean", "key": "setDefaultValue", "value": "false"},
                          T("name", name)]}


def plan(ga4_id, site_domain, lead_event, error_event):
    variables = [
        {"name": "Const - GA4 Measurement ID", "type": "c", "parameter": [T("value", ga4_id)]},
        {"name": "JS - Click Text Trimmed", "type": "jsm", "parameter": [T("javascript",
            "function(){var t={{Click Text}}||'';t=String(t).replace(/\\s+/g,' ').trim();return t.length>100?t.slice(0,100):t;}")]},
        {"name": "JS - Click Link Hostname", "type": "jsm", "parameter": [T("javascript",
            "function(){try{var u={{Click URL}};if(!u)return '';return new URL(u,document.baseURI).hostname;}catch(e){return '';}}")]},
        dlv("form_name"),
        dlv("form_location"),
    ]
    triggers = [
        {"name": "Scroll - 25/50/75", "type": "scrollDepth", "parameter": [
            B("verticalThresholdOn", True), T("verticalThresholdUnits", "PERCENT"), T("verticalThresholdsPercent", "25,50,75"),
            B("horizontalThresholdOn", False), T("triggerStartOption", "WINDOW_LOAD")]},
        {"name": "Link Click - tel", "type": "linkClick", "filter": [flt("startsWith", "{{Click URL}}", "tel:")]},
        {"name": "Link Click - mailto", "type": "linkClick", "filter": [flt("startsWith", "{{Click URL}}", "mailto:")]},
        {"name": "Link Click - internal", "type": "linkClick",
         "filter": [flt("contains", "{{Click URL}}", site_domain), flt("startsWith", "{{Click URL}}", "http")]},
        {"name": "Click - button", "type": "click",
         "filter": [flt("cssSelector", "{{Click Element}}", "button, button *, [role=button], [role=button] *")]},
        {"name": "CE - " + lead_event, "type": "customEvent", "customEventFilter": [flt("equals", "{{_event}}", lead_event)]},
        {"name": "CE - " + error_event, "type": "customEvent", "customEventFilter": [flt("equals", "{{_event}}", error_event)]},
    ]
    common = [("page_path", "{{Page Path}}"), ("link_text", "{{JS - Click Text Trimmed}}"),
              ("link_url", "{{Click URL}}"), ("link_domain", "{{JS - Click Link Hostname}}")]
    tags = [
        ("GA4 - scroll_depth", "scroll_depth", [("percent_scrolled", "{{Scroll Depth Threshold}}"), ("page_path", "{{Page Path}}")], ["Scroll - 25/50/75"]),
        ("GA4 - click_phone", "click_phone", common, ["Link Click - tel"]),
        ("GA4 - click_email", "click_email", common, ["Link Click - mailto"]),
        ("GA4 - internal_link_click", "internal_link_click", common, ["Link Click - internal"]),
        ("GA4 - button_click", "button_click", common, ["Click - button"]),
        ("GA4 - " + lead_event, lead_event, [("form_name", "{{DLV - form_name}}"), ("form_location", "{{DLV - form_location}}"), ("page_path", "{{Page Path}}")], ["CE - " + lead_event]),
        ("GA4 - " + error_event, error_event, [("form_name", "{{DLV - form_name}}"), ("page_path", "{{Page Path}}")], ["CE - " + error_event]),
    ]
    return variables, triggers, tags


def ga4_event_body(name, event_name, params, trigger_ids):
    rows = [{"type": "map", "map": [T("parameter", k), T("parameterValue", v)]} for k, v in params]
    return {"name": name, "type": "gaawe",
            "parameter": [B("sendEcommerceData", False), T("eventName", event_name),
                          T("measurementIdOverride", "{{Const - GA4 Measurement ID}}"),
                          {"type": "list", "key": "eventSettingsTable", "list": rows}],
            "firingTriggerId": trigger_ids}


def colon_names(workspace_name, variables, triggers, tags):
    names = [workspace_name] + [v["name"] for v in variables] + [t["name"] for t in triggers] + [t[0] for t in tags]
    return [n for n in names if ":" in n]


def main(argv=None):
    ap = argparse.ArgumentParser(description="Build a GA4 tracking layer in a new GTM workspace (dry run by default).")
    ap.add_argument("--container", required=True, help="accounts/<account-id>/containers/<container-id>")
    ap.add_argument("--ga4-id", required=True, help="GA4 measurement ID, G-XXXXXXXXXX")
    ap.add_argument("--site-domain", required=True, help="the site's own domain, no scheme, used for the internal-link trigger")
    ap.add_argument("--workspace-name", default="Tracking build " + time.strftime("%Y-%m-%d"))
    ap.add_argument("--lead-event", default="generate_lead")
    ap.add_argument("--error-event", default="form_error")
    ap.add_argument("--env")
    ap.add_argument("--key-var", default="GOOGLE_SA_KEY_PATH")
    ap.add_argument("--throttle", type=float, default=4.3)
    ap.add_argument("--execute", action="store_true")
    a = ap.parse_args(argv)

    if not re.fullmatch(r"accounts/\d+/containers/\d+", a.container):
        print("REFUSED: --container must look like accounts/<digits>/containers/<digits>")
        return 1
    if not re.fullmatch(r"G-[A-Z0-9]{6,12}", a.ga4_id):
        print("REFUSED: --ga4-id must look like G-XXXXXXXXXX")
        return 1
    if "://" in a.site_domain or "/" in a.site_domain:
        print("REFUSED: --site-domain is a bare domain such as example.com, no scheme and no path")
        return 1
    for ev in (a.lead_event, a.error_event):
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,39}", ev):
            print(f"REFUSED: event name {ev!r} must be lower case letters, digits and underscores")
            return 1

    variables, triggers, tags = plan(a.ga4_id, a.site_domain, a.lead_event, a.error_event)
    bad = colon_names(a.workspace_name, variables, triggers, tags)
    if bad:
        print("REFUSED: a colon in an entity name is rejected by the Tag Manager API (400). Rename:", bad)
        return 1

    if not a.execute:
        print("DRY RUN. No API call is made. Re-run with --execute to build.")
        print("container :", a.container)
        print("workspace :", a.workspace_name, "(created if absent, reused by name if present)")
        print("built-ins :", len(BUILTINS), "candidates, enabled one at a time:", BUILTINS)
        print("variables :", json.dumps(variables, indent=1))
        print("triggers  :", json.dumps(triggers, indent=1))
        for name, ev, params, trig in tags:
            print("tag       :", json.dumps(ga4_event_body(name, ev, params, ["<id of " + t + ">" for t in trig]), indent=1))
        print("names with a colon: 0 | variables %d | triggers %d | tags %d" % (len(variables), len(triggers), len(tags)))
        return 0

    key_path, source = read_var(a.env, a.key_var)
    if not key_path or not os.path.exists(key_path):
        print(f"FAIL: {a.key_var} not set, or the file it names does not exist (source: {source})")
        return 1

    from googleapiclient.errors import HttpError
    install_throttle(a.throttle)
    tm = get_service(key_path, ["https://www.googleapis.com/auth/tagmanager.edit.containers"])
    ws_api = tm.accounts().containers().workspaces()
    rejected = []
    try:
        existing = ws_api.list(parent=a.container).execute().get("workspace", [])
        ws = next((w for w in existing if w["name"] == a.workspace_name), None)
        if not ws:
            ws = ws_api.create(parent=a.container, body={"name": a.workspace_name,
                               "description": "Tracking layer built via API. Review before publishing."}).execute()
            print("workspace created:", ws["workspaceId"])
        else:
            print("workspace reused:", ws["workspaceId"])
        P = ws["path"]

        def existing_names(kind):
            return {e["name"]: e for e in getattr(ws_api, kind)().list(parent=P).execute().get(kind[:-1], [])}

        have = {b["type"] for b in ws_api.built_in_variables().list(parent=P).execute().get("builtInVariable", [])}
        need = [b for b in BUILTINS if b not in have]
        ok = []
        for b in need:
            try:
                ws_api.built_in_variables().create(parent=P, type=[b]).execute()
                ok.append(b)
            except HttpError as e:
                rejected.append((b, e.resp.status))
        print("built-ins enabled:", len(ok), "new; rejected:", rejected, "; total", len(have) + len(ok))

        vars_have = existing_names("variables")
        for v in variables:
            if v["name"] not in vars_have:
                ws_api.variables().create(parent=P, body=v).execute()
        trig_have = existing_names("triggers")
        trig_ids = {}
        for t in triggers:
            if t["name"] in trig_have:
                trig_ids[t["name"]] = trig_have[t["name"]]["triggerId"]
                continue
            trig_ids[t["name"]] = ws_api.triggers().create(parent=P, body=t).execute()["triggerId"]
        tag_have = existing_names("tags")
        for name, ev, params, trig in tags:
            if name not in tag_have:
                ws_api.tags().create(parent=P, body=ga4_event_body(name, ev, params, [trig_ids[x] for x in trig])).execute()

        st = ws_api.getStatus(path=P).execute()
        print("\nWORKSPACE CHANGES (vs live):", len(st.get("workspaceChange", [])), "| merge conflicts:", len(st.get("mergeConflict", [])))
        google_tags = 0
        for kind, k in (("tags", "tag"), ("triggers", "trigger"), ("variables", "variable")):
            items = getattr(ws_api, kind)().list(parent=P).execute().get(k, [])
            print(f"{kind}: {len(items)}")
            for it in items:
                extra = " -> triggers " + str(it.get("firingTriggerId")) if k == "tag" else ""
                print("   ", it["name"], "|", it["type"], extra)
                if k == "tag" and it.get("type") == "googtag":
                    google_tags += 1
        if google_tags == 0:
            print("WARNING: no Google tag (type googtag) in this workspace. The event tags send events, but "
                  "page_view needs the Google tag for this measurement ID. Add it before publishing.")
    except HttpError as e:
        print("HTTP", e.resp.status, e.content.decode("utf-8", "replace")[:600])
        return 2
    return 3 if rejected else 0


if __name__ == "__main__":
    sys.exit(main())
