"""Tests for checks/utm_check.py. Every link is invented and points at a reserved example domain."""
import json
import os
import re
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _support  # noqa: E402

utm = _support.load("checks/utm_check.py")
HOST = "www.example.com"
RULES = utm.Rules(hosts=[HOST])
BASE = "https://www.example.com/events?"


def q(**params):
    return BASE + "&".join(f"{k}={v}" for k, v in params.items())


GOOD = dict(utm_source="linkedin", utm_medium="social", utm_campaign="202611_webinar_all_post1")


class PassingLinks(unittest.TestCase):
    def test_organic_social(self):
        self.assertEqual(utm.check(q(**GOOD), RULES), "")

    def test_paid_search_with_content_and_term(self):
        url = ("https://www.example.com/pricing?utm_source=google&utm_medium=cpc&utm_campaign=202612_demo_finance_a"
               "&utm_content=sitelink1&utm_term=plant_maintenance_software")
        self.assertEqual(utm.check(url, RULES), "")

    def test_email_sequence(self):
        url = "https://www.example.com/guide?utm_source=lemlist&utm_medium=email&utm_campaign=202611_guide_retail_b"
        self.assertEqual(utm.check(url, RULES), "")

    def test_second_allowed_host(self):
        rules = utm.Rules(hosts=[HOST, "shop.example.com"])
        url = "https://shop.example.com/?utm_source=newsletter&utm_medium=email&utm_campaign=202611_newsletter_all_issue1"
        self.assertEqual(utm.check(url, rules), "")


class OneFailurePerReason(unittest.TestCase):
    """Each link breaks exactly one rule and must fail for that rule."""

    CASES = [
        (q(**GOOD) + " ", "whitespace in url"),
        (q(**GOOD).replace("https://", "http://"), "scheme is http, need https"),
        (q(**GOOD).replace("www.example.com", "example.com"), "host is example.com, need www.example.com"),
        (q(**GOOD) + "&utm_source=linkedin", "duplicate parameter"),
        (q(utm_source="linkedin", utm_medium="social"), "missing utm_campaign"),
        (q(**GOOD, utm_id="abc"), "unknown parameter utm_id"),
        (q(**GOOD, utm_content=""), "empty utm_content"),
        (q(**GOOD, utm_content="person@example.com"), "utm_content contains @"),
        (q(**GOOD, utm_content="5550123456"), "utm_content contains a digit string that looks like a phone number"),
        (q(utm_source="LinkedIn", utm_medium="social", utm_campaign="202611_webinar_all_post1"), "upper-case in utm_source"),
        (q(**GOOD, utm_content="two%20words"), "space in utm_content"),
        (q(utm_source="linkedin", utm_medium="social", utm_campaign="202611-webinar-all-post1"), "hyphen in utm_campaign"),
        (q(**GOOD, utm_content="a.b"), "utm_content is not lower-case tokens joined by _"),
        (q(utm_source="meta", utm_medium="paid_social", utm_campaign="202611_retarget_all_a"), "utm_source meta is rejected"),
        (q(utm_source="reddit", utm_medium="social", utm_campaign="202611_webinar_all_a"), "utm_source reddit not in vocabulary"),
        (q(utm_source="linkedin", utm_medium="newsletter", utm_campaign="202611_webinar_all_a"), "utm_medium newsletter not in vocabulary"),
        (q(utm_source="google", utm_medium="social", utm_campaign="202611_webinar_all_a"), "utm_medium social not allowed with utm_source google"),
        (q(utm_source="linkedin", utm_medium="social", utm_campaign="webinar_all"), "utm_campaign does not match"),
        (q(utm_source="linkedin", utm_medium="social", utm_campaign="202613_webinar_all_a"), "utm_campaign does not match"),
    ]

    def test_each_reason(self):
        for url, expected in self.CASES:
            with self.subTest(expected=expected):
                reason = utm.check(url, RULES)
                self.assertTrue(reason.startswith(expected), f"got {reason!r} for {url}")


class Build(unittest.TestCase):
    def test_build_then_check(self):
        url = utm.build(HOST, "google", "cpc", "202612_demo_finance_a", content="sitelink1", path="pricing")
        self.assertEqual(url, "https://www.example.com/pricing?utm_source=google&utm_medium=cpc"
                              "&utm_campaign=202612_demo_finance_a&utm_content=sitelink1")
        self.assertEqual(utm.check(url, RULES), "")

    def test_cli_build_prints_link(self):
        rc, out = _support.run(utm, ["--host", HOST, "--build", "--source", "linkedin", "--medium", "social",
                                     "--campaign", "202611_webinar_all_post1", "--path", "events"])
        self.assertEqual(rc, 0)
        self.assertEqual(out.strip(), q(**GOOD))

    def test_cli_build_refuses_a_bad_link(self):
        rc, out = _support.run(utm, ["--host", HOST, "--build", "--source", "meta", "--medium", "paid_social",
                                     "--campaign", "202611_retarget_all_a"])
        self.assertEqual(rc, 1)
        self.assertTrue(out.startswith("FAIL utm_source meta is rejected"))


class Cli(unittest.TestCase):
    def test_file_mode(self):
        rc, out = _support.run(utm, ["--host", HOST, "--file", _support.fixture("links.txt")])
        lines = out.strip().splitlines()
        self.assertEqual(rc, 1)
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[0].startswith("OK "))
        self.assertTrue(lines[1].startswith("FAIL upper-case in utm_source"))

    def test_no_host_is_a_usage_error(self):
        rc, _ = _support.run(utm, [q(**GOOD)])
        self.assertEqual(rc, 2)

    def test_rules_file(self):
        rc, out = _support.run(utm, ["--rules", os.path.join(_support.REPO, "checks", "utm-rules.example.json"), q(**GOOD)])
        self.assertEqual(rc, 0, out)

    def test_host_flag_overrides_rules_file(self):
        rc, out = _support.run(utm, ["--rules", os.path.join(_support.REPO, "checks", "utm-rules.example.json"),
                                     "--host", "go.example.org", q(**GOOD)])
        self.assertEqual(rc, 1)
        self.assertIn("need go.example.org", out)

    def test_bad_rules_file_is_a_usage_error(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "rules.json")
            with open(p, "w", encoding="utf-8") as fh:
                json.dump({"hosts": [HOST], "pairs": [["linkedin", "social"]]}, fh)
            rc, _ = _support.run(utm, ["--rules", p, q(**GOOD)])
        self.assertEqual(rc, 2)

    def test_custom_vocabulary(self):
        rules = utm.Rules(hosts=[HOST], pairs={("podcast", "audio"): "Audio"}, rejected_sources={})
        url = q(utm_source="podcast", utm_medium="audio", utm_campaign="202611_webinar_all_ep2")
        self.assertEqual(utm.check(url, rules), "")
        self.assertTrue(utm.check(q(**GOOD), rules).startswith("utm_source linkedin not in vocabulary"))


class CodeAndDocsAgree(unittest.TestCase):
    """The example rules file, the built-in table and docs/utm-convention.md must say the same thing."""

    def test_example_rules_match_builtin_table(self):
        r = utm.Rules.from_file(os.path.join(_support.REPO, "checks", "utm-rules.example.json"))
        self.assertEqual(r.pairs, utm.DEFAULT_PAIRS)
        self.assertEqual(r.rejected, utm.DEFAULT_REJECTED_SOURCES)
        self.assertEqual(r.campaign.pattern, utm.DEFAULT_CAMPAIGN_PATTERN)

    def _doc(self):
        with open(os.path.join(_support.REPO, "docs", "utm-convention.md"), encoding="utf-8") as fh:
            return fh.read()

    def test_doc_table_matches_builtin_table(self):
        rows = re.findall(r"^\| `([a-z_]+)` \| `([a-z_]+)` \| ([A-Za-z ]+?) \|", self._doc(), re.M)
        self.assertEqual({(s, m): c for s, m, c in rows}, utm.DEFAULT_PAIRS)

    def test_doc_sample_run_reproduces(self):
        """Every OK and FAIL line in the doc's sample run is what the checker says today."""
        seen = 0
        for line in self._doc().splitlines():
            if line.startswith("OK https://"):
                self.assertEqual(utm.check(line[3:], RULES), "", line)
                seen += 1
            elif line.startswith("FAIL "):
                url = line.rsplit(" ", 1)[1]
                self.assertEqual("FAIL " + utm.check(url, RULES) + " " + url, line)
                seen += 1
        self.assertGreaterEqual(seen, 5, "the doc's sample run was not found")


if __name__ == "__main__":
    unittest.main()
