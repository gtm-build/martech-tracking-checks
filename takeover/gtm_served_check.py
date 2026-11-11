r"""gtm_served_check.py: check what Google actually SERVES for a Tag Manager container, not what the
Tag Manager screen says. Standard library only. Read only.

It fetches gtm.js for the container id with no-cache headers and counts each expected string (an event
name, a Clarity project id). Every count must be 1 or more. Run it after every publish, BEFORE the
browser render check: it proves Google is serving the new version, so a browser that still shows the
old behaviour is running its own cached gtm.js.

A tag that the container injects (a Clarity or HubSpot snippet in a Custom HTML tag) is never in the
page HTML: it is added at runtime. To check where the container itself loads on a page, use
checks/tag_load_check.py.

Notes
  Written from the checks run during two real takeovers in 2026, made generic: the container id and
  the expected strings are arguments, and --from-file runs the same count on a saved copy (that is how
  the tests run it, with no network). Secrets: none; gtm.js is public.

Usage
  python gtm_served_check.py --container-id GTM-XXXXXXX --expect generate_lead --expect click_phone
  python gtm_served_check.py --container-id GTM-XXXXXXX --expect generate_lead --from-file saved-gtm.js
Exit codes: 0 every expected string found; 1 a string missing or the input refused; 2 fetch failed.
"""
import argparse
import re
import sys
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/128.0 Safari/537.36")
GTM_JS = "https://www.googletagmanager.com/gtm.js?id="


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Cache-Control": "no-cache", "Pragma": "no-cache"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def count_expected(text, expected):
    """Return [(string, count)] in the order given."""
    return [(s, text.count(s)) for s in expected]


def main(argv=None):
    ap = argparse.ArgumentParser(description="Check the served gtm.js for a container.")
    ap.add_argument("--container-id", required=True, help="GTM-XXXXXXX")
    ap.add_argument("--expect", action="append", default=[], required=True,
                    help="a string the served gtm.js must contain (repeat)")
    ap.add_argument("--from-file", help="run on a saved copy instead of fetching")
    a = ap.parse_args(argv)

    if not re.fullmatch(r"GTM-[A-Z0-9]{4,10}", a.container_id):
        print("REFUSED: --container-id must look like GTM-XXXXXXX")
        return 1
    origin = a.from_file or (GTM_JS + a.container_id)
    try:
        if a.from_file:
            with open(a.from_file, encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        else:
            text = fetch(origin)
    except Exception as e:
        print("FETCH FAILED:", origin, e)
        return 2

    print("read", len(text), "chars from", origin)
    missing = 0
    for s, n in count_expected(text, a.expect):
        print(f"  {n:4d}  {s}")
        if n == 0:
            missing += 1
    if missing:
        print(f"{missing} expected string(s) absent. The published version is not what is served yet: "
              "wait a minute and re-run, then read the live version in the Tag Manager screen.")
        return 1
    print("all expected strings served. Now run the browser render check with a forced reload.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
