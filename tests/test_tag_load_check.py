"""Tests for checks/tag_load_check.py on invented served-HTML fixtures. No network."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _support  # noqa: E402

tlc = _support.load("checks/tag_load_check.py")
CID = "GTM-EXAMPLE"


def html(name):
    with open(_support.fixture(name), encoding="utf-8") as fh:
        return fh.read()


class Assess(unittest.TestCase):
    def test_loader_in_head_passes(self):
        f, fails = tlc.assess(html("served-head-ok.html"), CID)
        self.assertEqual(fails, [])
        self.assertEqual(len(f["loaders"]), 1)
        self.assertTrue(f["loaders"][0]["inside_head"])
        self.assertTrue(f["noscript_first"])
        self.assertEqual(f["container_ids_seen"], [CID])

    def test_loader_at_end_of_body_fails(self):
        f, fails = tlc.assess(html("served-body-late.html"), CID)
        self.assertEqual(fails, ["loader outside <head>"])
        self.assertGreater(f["loaders"][0]["percent_down"], 50)

    def test_nextjs_page_with_inert_data_copy_passes(self):
        f, fails = tlc.assess(html("served-next-ok.html"), CID)
        self.assertEqual(fails, [])
        self.assertEqual(f["data_copies"], 1)
        self.assertTrue(f["framework_div_skipped"])
        self.assertTrue(f["loaders"][0]["before_first_next_script"])

    def test_after_interactive_injection_fails(self):
        f, fails = tlc.assess(html("served-next-after-interactive.html"), CID)
        self.assertIn("expected exactly 1 loader script element, found 0", fails)
        self.assertIn("an afterInteractive GTM injection is still in the page", fails)
        self.assertIn("noscript iframe is not the first element after <body>", fails)
        self.assertEqual(f["data_copies"], 1)

    def test_noscript_after_navigation_fails(self):
        _, fails = tlc.assess(html("served-noscript-late.html"), CID)
        self.assertEqual(fails, ["noscript iframe is not the first element after <body>"])

    def test_wrong_container_id_finds_no_loader_but_lists_the_live_one(self):
        f, fails = tlc.assess(html("served-head-ok.html"), "GTM-OTHER01")
        self.assertIn("expected exactly 1 loader script element, found 0", fails)
        self.assertEqual(f["container_ids_seen"], [CID])

    def test_two_loaders_fail(self):
        page = html("served-head-ok.html")
        start = page.index("<script>")
        end = page.index("</script>") + len("</script>")
        doubled = page[:end] + page[start:end] + page[end:]
        _, fails = tlc.assess(doubled, CID)
        self.assertIn("expected exactly 1 loader script element, found 2", fails)

    def test_no_body_tag(self):
        page = html("served-head-ok.html")
        page = page[:page.index("<body")]
        _, fails = tlc.assess(page, CID)
        self.assertIn("no <body> tag", fails)


class Cli(unittest.TestCase):
    def test_all_pass(self):
        rc, out = _support.run(tlc, ["--container-id", CID, "--from-file",
                                     _support.fixture("served-head-ok.html"), _support.fixture("served-next-ok.html")])
        self.assertEqual(rc, 0, out)
        self.assertIn("ALL PASS", out)

    def test_one_fails(self):
        rc, out = _support.run(tlc, ["--container-id", CID, "--from-file",
                                     _support.fixture("served-head-ok.html"), _support.fixture("served-body-late.html")])
        self.assertEqual(rc, 1)
        self.assertIn("FAIL: loader outside <head>", out)
        self.assertIn("SOME FAILED", out)

    def test_bad_container_id_refused(self):
        rc, out = _support.run(tlc, ["--container-id", "UA-12345", "--from-file", _support.fixture("served-head-ok.html")])
        self.assertEqual(rc, 2)
        self.assertIn("REFUSED", out)

    def test_url_mode_fails_cleanly_when_offline(self):
        rc, out = _support.run(tlc, ["--container-id", CID, "https://www.example.com/"])
        self.assertEqual(rc, 2)
        self.assertIn("FETCH FAILED", out)


if __name__ == "__main__":
    unittest.main()
