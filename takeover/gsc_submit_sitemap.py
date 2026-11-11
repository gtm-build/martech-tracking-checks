r"""gsc_submit_sitemap.py: fetch a sitemap, count its entries, submit it to a Search Console property
through the API, and list the property's sitemaps after.

What it does
  Fetches the sitemap (it must return 200 with at least one <url> or <sitemap> entry). With --execute it
  submits the sitemap and lists the property's sitemaps with last-submitted time and pending flag. The
  submit counts only once the sitemap shows in that list.

Notes
  - The property and the sitemap URL are arguments.
  - DRY RUN BY DEFAULT (fetch, count and list only); --execute submits.
  - The key path is read from a named variable (default GOOGLE_SA_KEY_PATH). No credential value is printed.

Usage
  python gsc_submit_sitemap.py --site sc-domain:example.com --sitemap https://www.example.com/sitemap.xml
                               --env <path-to-.env> [--key-var GOOGLE_SA_KEY_PATH] [--execute]
Exit codes: 0 submitted and listed (or dry run printed); 1 input refused, key missing, or the sitemap
did not return 200 with entries; 2 HTTP error from the API, or the sitemap did not read back.
"""
import argparse
import os
import sys
import urllib.request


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
    return build("searchconsole", "v1", credentials=creds, cache_discovery=False)


def count_entries(text):
    return text.count("<url>") + text.count("<sitemap>")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Submit a sitemap to Search Console (dry run by default).")
    ap.add_argument("--site", required=True, help="sc-domain:example.com or https://www.example.com/")
    ap.add_argument("--sitemap", required=True)
    ap.add_argument("--env")
    ap.add_argument("--key-var", default="GOOGLE_SA_KEY_PATH")
    ap.add_argument("--execute", action="store_true")
    a = ap.parse_args(argv)

    if not (a.site.startswith("sc-domain:") or a.site.startswith("https://") or a.site.startswith("http://")):
        print("REFUSED: --site is a Search Console property: sc-domain:<domain> or a URL prefix")
        return 1
    try:
        req = urllib.request.Request(a.sitemap, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as r:
            status, text = r.status, r.read().decode("utf-8", "replace")
    except Exception as e:
        print("sitemap fetch failed:", e)
        return 1
    n = count_entries(text)
    print("sitemap fetch:", status, "| <url> or <sitemap> entries:", n)
    if status != 200 or n == 0:
        print("REFUSED: the sitemap must return 200 with at least one entry before it is submitted")
        return 1

    key_path, source = read_var(a.env, a.key_var)
    if not key_path or not os.path.exists(key_path):
        print(f"FAIL: {a.key_var} not set, or the file it names does not exist (source: {source})")
        return 1
    from googleapiclient.errors import HttpError
    scope = "https://www.googleapis.com/auth/webmasters" if a.execute else "https://www.googleapis.com/auth/webmasters.readonly"
    sc = get_service(key_path, [scope])
    try:
        before = sc.sitemaps().list(siteUrl=a.site).execute().get("sitemap", [])
        print("sitemaps before:", [(x.get("path"), x.get("lastSubmitted", "")[:19]) for x in before] or "NONE")
        if not a.execute:
            print("DRY RUN. Nothing submitted. Re-run with --execute.")
            return 0
        sc.sitemaps().submit(siteUrl=a.site, feedpath=a.sitemap).execute()
        after = sc.sitemaps().list(siteUrl=a.site).execute().get("sitemap", [])
        print("sitemaps after :", [(x.get("path"), x.get("lastSubmitted", "")[:19], x.get("isPending")) for x in after])
        if not any(x.get("path") == a.sitemap for x in after):
            print("NOT READ BACK: the submitted sitemap is not in the list")
            return 2
    except HttpError as e:
        print("HTTP", e.resp.status, e.content.decode("utf-8", "replace")[:600])
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
