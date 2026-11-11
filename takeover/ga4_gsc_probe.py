r"""ga4_gsc_probe.py: prove the service account's GA4 and Search Console grants, and read the GA4
property's settings before anything is changed. Read only.

What it reads
  GA4: every account and property the key can read, each property's web streams (measurement id, URL)
  and key events. With --property, also that property's enhanced measurement switches, time zone,
  currency, event data retention, Google Ads links and custom dimensions. Read these first, because the
  container should add only what enhanced measurement does not already send.
  Search Console: every site and its permission level, and for sites matching --site-filter the top 5
  queries over the 28 days ending 3 days ago, and the submitted sitemaps.

Notes
  The site filter and the property are arguments. Data retention is read with
  properties().getDataRetentionSettings. The key path is read from a named variable (default
  GOOGLE_SA_KEY_PATH). No credential value is printed.

Usage
  python ga4_gsc_probe.py --env <path-to-.env> [--property properties/<id>] [--site-filter <domain part>]
                          [--key-var GOOGLE_SA_KEY_PATH]
Exit codes: 0 both reads ran (an empty list is still printed and named); 1 key missing; 2 an HTTP error.
"""
import argparse
import datetime
import json
import os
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


def get_service(key_path, scopes, api, version):
    from google.oauth2 import service_account
    from googleapiclient.discovery import build
    creds = service_account.Credentials.from_service_account_file(key_path, scopes=scopes)
    return build(api, version, credentials=creds, cache_discovery=False)


SCOPES = ["https://www.googleapis.com/auth/analytics.readonly",
          "https://www.googleapis.com/auth/webmasters.readonly"]


def main(argv=None):
    ap = argparse.ArgumentParser(description="Read-only probe of GA4 and Search Console through a service account.")
    ap.add_argument("--env")
    ap.add_argument("--key-var", default="GOOGLE_SA_KEY_PATH")
    ap.add_argument("--property", help="properties/<id>, for the detailed settings read")
    ap.add_argument("--site-filter", default="", help="query data and sitemaps only for sites containing this text")
    a = ap.parse_args(argv)

    key_path, source = read_var(a.env, a.key_var)
    if not key_path or not os.path.exists(key_path):
        print(f"FAIL: {a.key_var} not set, or the file it names does not exist (source: {source})")
        return 1
    from googleapiclient.errors import HttpError
    rc = 0

    print("== GA4 Admin API ==")
    try:
        ga = get_service(key_path, SCOPES, "analyticsadmin", "v1beta")
        summ = ga.accountSummaries().list().execute().get("accountSummaries", [])
        for acct in summ:
            print(" account:", acct.get("displayName"), acct.get("account"))
            for p in acct.get("propertySummaries", []):
                print("   property:", p.get("displayName"), p.get("property"))
                streams = ga.properties().dataStreams().list(parent=p["property"]).execute().get("dataStreams", [])
                for s in streams:
                    w = s.get("webStreamData", {})
                    print("     stream:", s.get("displayName"), "| measurementId", w.get("measurementId"), "| url", w.get("defaultUri"))
                kev = ga.properties().keyEvents().list(parent=p["property"]).execute().get("keyEvents", [])
                print("     key events:", [k.get("eventName") for k in kev])
        if not summ:
            print(" NO GA4 accounts visible to this key (grant missing or not spread yet)")
    except HttpError as e:
        print(" HTTP", e.resp.status, e.content.decode("utf-8", "replace")[:300])
        rc = 2

    if a.property:
        print("== GA4 property settings:", a.property, "==")
        try:
            gx = get_service(key_path, SCOPES, "analyticsadmin", "v1alpha")
            prop = gx.properties().get(name=a.property).execute()
            print(" time zone", prop.get("timeZone"), "| currency", prop.get("currencyCode"), "| industry", prop.get("industryCategory"))
            dr = gx.properties().getDataRetentionSettings(name=a.property + "/dataRetentionSettings").execute()
            print(" event data retention:", dr.get("eventDataRetention"), "| reset on new activity:", dr.get("resetUserDataOnNewActivity"))
            for s in gx.properties().dataStreams().list(parent=a.property).execute().get("dataStreams", []):
                em = gx.properties().dataStreams().getEnhancedMeasurementSettings(name=s["name"] + "/enhancedMeasurementSettings").execute()
                print(" enhanced measurement on", s["name"], ":", json.dumps({k: v for k, v in em.items() if k != "name"}))
            ads = gx.properties().googleAdsLinks().list(parent=a.property).execute().get("googleAdsLinks", [])
            print(" Google Ads links:", len(ads))
            cds = gx.properties().customDimensions().list(parent=a.property).execute().get("customDimensions", [])
            print(" custom dimensions:", [(d["parameterName"], d["scope"]) for d in cds])
        except HttpError as e:
            print(" HTTP", e.resp.status, e.content.decode("utf-8", "replace")[:300])
            rc = 2

    print("== Search Console API ==")
    try:
        sc = get_service(key_path, SCOPES, "searchconsole", "v1")
        sites = sc.sites().list().execute().get("siteEntry", [])
        for s in sites:
            print(" site:", s.get("siteUrl"), "| permission:", s.get("permissionLevel"))
        if not sites:
            print(" NO Search Console sites visible to this key")
        for s in sites:
            if a.site_filter and a.site_filter not in s["siteUrl"]:
                continue
            end = datetime.date.today() - datetime.timedelta(days=3)
            start = end - datetime.timedelta(days=28)
            r = sc.searchanalytics().query(siteUrl=s["siteUrl"], body={"startDate": str(start), "endDate": str(end),
                                           "dimensions": ["query"], "rowLimit": 5}).execute()
            rows = r.get("rows", [])
            print(f"  {s['siteUrl']} top queries {start} to {end}: {len(rows)} rows")
            for row in rows:
                print("   ", row["keys"][0], "| clicks", row["clicks"], "| impressions", row["impressions"], "| position", round(row["position"], 1))
            sm = sc.sitemaps().list(siteUrl=s["siteUrl"]).execute().get("sitemap", [])
            print("  sitemaps:", [(x.get("path"), x.get("lastSubmitted", "")[:10]) for x in sm] or "NONE submitted")
    except HttpError as e:
        print(" HTTP", e.resp.status, e.content.decode("utf-8", "replace")[:300])
        rc = 2
    return rc


if __name__ == "__main__":
    sys.exit(main())
