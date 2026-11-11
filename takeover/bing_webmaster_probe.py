r"""bing_webmaster_probe.py: prove a Bing Webmaster Tools API key works and list the sites it can see, with
each site's verified flag. Read only. Standard library only.

What it does
  Reads the key from a NAMED variable (default BING_WEBMASTER_API_KEY), from the environment or from the
  env file passed with --env, calls GetUserSites and prints each site URL with IsVerified. A site
  verified by importing it from Search Console has NO file on the site and no DNS record, so this API
  read is the check. On-site probes only show which verification method was used.

Notes
  The key goes in the request URL, so it is never printed: errors show the exception class and HTTP code
  only. The key is read from the env file inside the script and never put on a command line.

Usage
  python bing_webmaster_probe.py --env <path-to-.env> [--key-var BING_WEBMASTER_API_KEY]
Exit codes: 0 the read worked and at least one site is verified; 1 key missing; 2 HTTP or parse error;
3 the key works but no site is verified.
"""
import argparse
import json
import os
import sys
import urllib.parse
import urllib.request

ENDPOINT = "https://ssl.bing.com/webmaster/api.svc/json/GetUserSites"


def read_var(env_path, var):
    if os.environ.get(var, "").strip():
        return os.environ[var].strip(), "environment"
    if env_path and os.path.exists(env_path):
        with open(env_path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if line.startswith(var + "="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'"), "env file"
    return "", None


def main(argv=None):
    ap = argparse.ArgumentParser(description="List the sites a Bing Webmaster API key can see.")
    ap.add_argument("--env")
    ap.add_argument("--key-var", default="BING_WEBMASTER_API_KEY")
    a = ap.parse_args(argv)

    key, source = read_var(a.env, a.key_var)
    if not key:
        print(f"FAIL: {a.key_var} is empty or absent (source: {source})")
        return 1
    print(f"key read from {a.key_var} ({source}), length {len(key)}; value not printed")
    url = ENDPOINT + "?" + urllib.parse.urlencode({"apikey": key})
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
            status = r.status
            data = json.loads(r.read().decode("utf-8", "replace"))
    except Exception as e:
        print("request failed:", e.__class__.__name__, "HTTP", getattr(e, "code", None))
        return 2
    sites = data.get("d", []) or []
    print("HTTP", status, "| sites visible to the key:", [(s.get("Url"), s.get("IsVerified")) for s in sites])
    if not any(s.get("IsVerified") for s in sites):
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
