#!/usr/bin/env python3
"""tag_load_check: check where the Google Tag Manager loader sits in the HTML a page actually serves.

A tag that loads late misses the first part of every visit. This reads the served HTML, not the
Tag Manager screen and not the site's source code, and asserts per page:

  - exactly 1 LOADER script for this container (the script whose code holds gtm.js?id= with this
    container id). On a Next.js page a second copy can sit inside the React Server Components data
    (self.__next_f / self.__next_s). The browser never runs that copy as the loader, so it is counted
    as DATA and does not fail the page;
  - the loader sits inside <head>. The report gives its byte offset, how far down the page it is, and
    whether it comes before the first Next.js script (/_next/), when the page has one;
  - the noscript iframe for the container is the first element after the <body ...> tag;
  - no next/script "afterInteractive" injection of the container is left in the page, because that
    strategy adds the loader after the page becomes interactive.

It also lists every GTM- container id it sees in the page, so you can tell which container is live
when your records name more than one.

Usage:
  python tag_load_check.py --container-id GTM-XXXXXXX https://www.example.com/ [URL ...]
  python tag_load_check.py --container-id GTM-XXXXXXX --from-file saved.html [saved2.html ...]

Exit 0 when every page passes, 1 when any check fails, 2 when a fetch fails or the input is refused.
Standard library only. Read only: it sends a plain GET and changes nothing.
"""
import argparse
import re
import sys
import urllib.request

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0 Safari/537.36"
LOADER_RE = re.compile(r"googletagmanager\.com/gtm\.js\?id=")
CONTAINER_ID_RE = re.compile(r"GTM-[A-Z0-9]{4,10}")


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.status, r.read().decode("utf-8", "replace")


def assess(html, cid):
    """Return (findings dict, list of failure reasons). An empty list means the page passes."""
    fails = []
    low = html.lower()
    head_end = low.find("</head>")
    m_body = re.search(r"<body\b[^>]*>", html, re.I)
    loaders, data = [], []
    for m in re.finditer(r"<script\b([^>]*)>(.*?)</script>", html, re.S | re.I):
        body = m.group(2)
        lm = LOADER_RE.search(body)
        # The standard snippet passes the container id as its last argument, a short way after the URL.
        if not lm or cid not in body[lm.start():lm.start() + 400]:
            continue
        stripped = body.lstrip()
        if stripped.startswith("self.__next_f") or stripped.startswith("(self.__next_f") or "__next_s" in stripped[:40]:
            data.append(m.start())
        else:
            loaders.append((m.start(), m.group(1).strip()))
    first_next = re.search(r"<script\b[^>]*src=\"/_next/", html)
    f = {
        "chars": len(html),
        "head_end": head_end,
        "body_at": m_body.start() if m_body else -1,
        "container_ids_seen": sorted(set(CONTAINER_ID_RE.findall(html))),
        "loaders": [],
        "data_copies": len(data),
        "first_next_script": first_next.start() if first_next else None,
        "framework_div_skipped": False,
        "noscript_first": None,
        "after_interactive_near_gtm": 0,
    }
    if len(loaders) != 1:
        fails.append(f"expected exactly 1 loader script element, found {len(loaders)}")
    for pos, attrs in loaders:
        inside = head_end != -1 and pos < head_end
        before_next = first_next is None or pos < first_next.start()
        f["loaders"].append({"byte": pos, "percent_down": round(100.0 * pos / max(len(html), 1), 1),
                             "attrs": attrs, "inside_head": inside, "before_first_next_script": before_next})
        if not inside:
            fails.append("loader outside <head>")
    if m_body:
        after = html[m_body.end():m_body.end() + 400]
        # Next.js emits <div hidden=""><!--$--><!--/$--></div> (its streamed-metadata boundary) as the
        # first child of <body>. The site cannot place anything before it, so it is skipped and reported.
        nx = re.match(r"\s*<div hidden=\"\"><!--\$--><!--/\$--></div>", after)
        if nx:
            f["framework_div_skipped"] = True
            after = after[nx.end():]
        ns_first = re.match(r"\s*<noscript>\s*<iframe[^>]*googletagmanager\.com/ns\.html\?id=" + re.escape(cid),
                            after, re.I)
        f["noscript_first"] = bool(ns_first)
        if not ns_first:
            fails.append("noscript iframe is not the first element after <body>")
    else:
        fails.append("no <body> tag")
    stale = [m.start() for m in re.finditer(r"afterInteractive", html)
             if "gtm" in html[max(0, m.start() - 3000):m.start() + 3000].lower()]
    f["after_interactive_near_gtm"] = len(stale)
    if stale:
        fails.append("an afterInteractive GTM injection is still in the page")
    return f, fails


def report(label, html, cid):
    f, fails = assess(html, cid)
    print(f"[{label}] {f['chars']} chars, </head> at {f['head_end']}, <body> at {f['body_at']}")
    print(f"  container ids seen in the page: {', '.join(f['container_ids_seen']) or 'none'}")
    print(f"  loader script elements: {len(f['loaders'])} | Next.js data copies (inert): {f['data_copies']}")
    for ld in f["loaders"]:
        print(f"  loader at byte {ld['byte']} ({ld['percent_down']} percent down), attrs '{ld['attrs']}', "
              f"inside <head>: {ld['inside_head']}, before first /_next/ script "
              f"(at {f['first_next_script'] if f['first_next_script'] is not None else 'none'}): "
              f"{ld['before_first_next_script']}")
    if f["framework_div_skipped"]:
        print("  Next.js hidden metadata div comes before the noscript (added by the framework, skipped)")
    if f["noscript_first"] is not None:
        print(f"  noscript iframe is the first element after <body>: {f['noscript_first']}")
    print(f"  afterInteractive near a gtm reference: {f['after_interactive_near_gtm']}")
    for reason in fails:
        print("  FAIL:", reason)
    print("  PASS" if not fails else "  FAILED")
    return not fails


def main(argv=None):
    ap = argparse.ArgumentParser(prog="tag_load_check",
                                 description="Check where the Tag Manager loader sits in served HTML.")
    ap.add_argument("--container-id", required=True, help="GTM-XXXXXXX")
    ap.add_argument("--from-file", action="store_true", help="the targets are saved HTML files, not URLs")
    ap.add_argument("targets", nargs="+", help="page URLs, or saved HTML files with --from-file")
    a = ap.parse_args(argv)
    if not CONTAINER_ID_RE.fullmatch(a.container_id):
        print("REFUSED: --container-id must look like GTM-XXXXXXX")
        return 2
    all_ok = True
    for t in a.targets:
        if a.from_file:
            with open(t, encoding="utf-8", errors="replace") as fh:
                html = fh.read()
        else:
            try:
                status, html = fetch(t)
            except Exception as e:
                print(f"[{t}] FETCH FAILED: {e}")
                return 2
            print(f"HTTP {status} {t}")
        all_ok &= report(t, html, a.container_id)
    print("ALL PASS" if all_ok else "SOME FAILED")
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
