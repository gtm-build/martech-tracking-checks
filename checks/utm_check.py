#!/usr/bin/env python3
"""utm_check: check campaign links against a UTM convention, or build a link that passes it.

Usage:
  python utm_check.py --host www.example.com URL [URL ...]
  python utm_check.py --host www.example.com --file links.txt
        (one URL per line; blank lines and lines starting with # are skipped)
  python utm_check.py --host www.example.com --build --source linkedin --medium social
        --campaign 202611_webinar_all_post1 [--content carousel] [--term t] [--path /events]
  python utm_check.py --rules my-rules.json URL [URL ...]
        (the host list and the vocabulary come from a JSON file; see utm-rules.example.json)

Prints one line per URL: "OK <url>" or "FAIL <reason> <url>". Exit 0 when every URL passes,
1 when any fails, 2 on a usage error. Standard library only.

The written rule is docs/utm-convention.md. This file enforces it, so change the two together.
"""
import argparse
import json
import re
import sys
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

REQUIRED = ("utm_source", "utm_medium", "utm_campaign")
OPTIONAL = ("utm_content", "utm_term")
TOKEN = re.compile(r"^[a-z0-9]+(?:_[a-z0-9]+)*$")
# A run of 7 or more digits reads as a phone number. It also catches ad-platform IDs, which do not
# belong in a UTM value either.
PHONE_LIKE = re.compile(r"[0-9]{7,}")

# yyyymm_programme_audience_variant, for example 202611_webinar_all_a
DEFAULT_CAMPAIGN_PATTERN = r"^(20[2-9][0-9])(0[1-9]|1[0-2])_[a-z0-9]+_[a-z0-9]+_[a-z0-9]+$"

# (source, medium) -> the GA4 default channel group the pair lands in. GA4 picks the channel from
# source and medium together, and the paid social and paid search rules only fire when the source is on
# Google's own source list. See docs/utm-convention.md for the pages this table was read from, and when.
DEFAULT_PAIRS = {
    ("lemlist", "email"): "Email",
    ("newsletter", "email"): "Email",
    ("linkedin", "social"): "Organic Social",
    ("linkedin", "paid_social"): "Paid Social",
    ("facebook", "social"): "Organic Social",
    ("facebook", "paid_social"): "Paid Social",
    ("instagram", "social"): "Organic Social",
    ("instagram", "paid_social"): "Paid Social",
    ("tiktok", "paid_social"): "Paid Social",
    ("google", "cpc"): "Paid Search",
    ("bing", "cpc"): "Paid Search",
    ("google", "display"): "Display",
    ("google", "organic"): "Organic Search",
    ("partner", "referral"): "Referral",
    ("whatsapp", "whatsapp"): "Organic Social",
    ("sms", "sms"): "SMS",
    ("print", "qr"): "Unassigned",
    ("print", "print"): "Unassigned",
}
DEFAULT_REJECTED_SOURCES = {
    "meta": "use facebook or instagram (meta is not on Google's source list, so it lands in Paid Other)",
}


class Rules:
    """The convention in one object: allowed hosts, allowed pairs, rejected sources, campaign pattern."""

    def __init__(self, hosts=(), pairs=None, rejected_sources=None, campaign_pattern=DEFAULT_CAMPAIGN_PATTERN):
        self.hosts = [h for h in hosts if h]
        self.pairs = dict(DEFAULT_PAIRS if pairs is None else pairs)
        self.rejected = dict(DEFAULT_REJECTED_SOURCES if rejected_sources is None else rejected_sources)
        self.campaign = re.compile(campaign_pattern)
        self.sources = sorted({s for s, _ in self.pairs})
        self.mediums = sorted({m for _, m in self.pairs})

    @classmethod
    def from_file(cls, path):
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        pairs = None
        if "pairs" in data:
            pairs = {}
            for row in data["pairs"]:
                if len(row) != 3:
                    raise ValueError("each pair is [source, medium, channel group]")
                pairs[(row[0], row[1])] = row[2]
        return cls(hosts=data.get("hosts", []), pairs=pairs,
                   rejected_sources=data.get("rejected_sources"),
                   campaign_pattern=data.get("campaign_pattern", DEFAULT_CAMPAIGN_PATTERN))

    def channel(self, source, medium):
        return self.pairs.get((source, medium))


def check(url, rules):
    """Return "" when the link passes, else the first reason it fails."""
    if url != url.strip() or any(c.isspace() for c in url):
        return "whitespace in url"
    parts = urlsplit(url)
    if parts.scheme != "https":
        return f"scheme is {parts.scheme or 'missing'}, need https"
    if parts.netloc not in rules.hosts:
        return f"host is {parts.netloc or 'missing'}, need {' or '.join(rules.hosts)}"
    pairs = parse_qsl(parts.query, keep_blank_values=True)
    keys = [k for k, _ in pairs]
    if len(keys) != len(set(keys)):
        return "duplicate parameter"
    params = dict(pairs)
    for k in REQUIRED:
        if k not in params:
            return f"missing {k}"
    for k in keys:
        if k.startswith("utm_") and k not in REQUIRED + OPTIONAL:
            return f"unknown parameter {k}"
    for k in REQUIRED + OPTIONAL:
        v = params.get(k)
        if v is None:
            continue
        if v == "":
            return f"empty {k}"
        if "@" in v:
            return f"{k} contains @ (no personal data in a parameter)"
        if PHONE_LIKE.search(v):
            return f"{k} contains a digit string that looks like a phone number"
        if v != v.lower():
            return f"upper-case in {k}"
        if " " in v:
            return f"space in {k}"
        if "-" in v:
            return f"hyphen in {k}, join tokens with _"
        if not TOKEN.match(v):
            return f"{k} is not lower-case tokens joined by _"
    src, med, camp = params["utm_source"], params["utm_medium"], params["utm_campaign"]
    if src in rules.rejected:
        return f"utm_source {src} is rejected: {rules.rejected[src]}"
    if src not in rules.sources:
        return f"utm_source {src} not in vocabulary ({', '.join(rules.sources)})"
    if med not in rules.mediums:
        return f"utm_medium {med} not in vocabulary ({', '.join(rules.mediums)})"
    if (src, med) not in rules.pairs:
        allowed = ", ".join(m for s, m in rules.pairs if s == src)
        return f"utm_medium {med} not allowed with utm_source {src} (allowed: {allowed})"
    if not rules.campaign.match(camp):
        return "utm_campaign does not match yyyymm_programme_audience_variant"
    return ""


def build(host, source, medium, campaign, content=None, term=None, path="/"):
    """Build a tagged link. The caller still runs check() on it: build never trusts its own output."""
    if not path.startswith("/"):
        path = "/" + path
    q = [("utm_source", source), ("utm_medium", medium), ("utm_campaign", campaign)]
    if content:
        q.append(("utm_content", content))
    if term:
        q.append(("utm_term", term))
    return urlunsplit(("https", host, path, urlencode(q), ""))


def main(argv):
    ap = argparse.ArgumentParser(prog="utm_check", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("urls", nargs="*")
    ap.add_argument("--host", action="append", default=[],
                    help="the only host a campaign link may point at (repeat for more than one)")
    ap.add_argument("--rules", help="JSON file with hosts, pairs, rejected_sources and campaign_pattern")
    ap.add_argument("--file", help="a text file with one URL per line")
    ap.add_argument("--build", action="store_true", help="build one link from the parts below, then check it")
    ap.add_argument("--source")
    ap.add_argument("--medium")
    ap.add_argument("--campaign")
    ap.add_argument("--content")
    ap.add_argument("--term")
    ap.add_argument("--path", default="/")
    a = ap.parse_args(argv)

    try:
        rules = Rules.from_file(a.rules) if a.rules else Rules()
    except (OSError, ValueError) as e:
        ap.error(f"could not read --rules: {e}")
    if a.host:
        rules.hosts = list(a.host)
    if not rules.hosts:
        ap.error("give --host, or a --rules file with a hosts list")

    if a.build:
        if not (a.source and a.medium and a.campaign):
            ap.error("--build needs --source, --medium and --campaign")
        url = build(rules.hosts[0], a.source, a.medium, a.campaign, a.content, a.term, a.path)
        reason = check(url, rules)
        if reason:
            print(f"FAIL {reason} {url}")
            return 1
        print(url)
        return 0

    urls = list(a.urls)
    if a.file:
        with open(a.file, encoding="utf-8") as fh:
            urls += [ln.strip() for ln in fh if ln.strip() and not ln.lstrip().startswith("#")]
    if not urls:
        ap.error("give one or more URLs, or --file, or --build")
    failed = 0
    for url in urls:
        reason = check(url, rules)
        if reason:
            failed += 1
            print(f"FAIL {reason} {url}")
        else:
            print(f"OK {url}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
