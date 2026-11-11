"""Offline tests for the takeover scripts: dry runs, input refusals and key handling.

None of these calls Google or Microsoft. They cover the parts that run before any API call: what each
script refuses, what a dry run prints, and that a missing key stops the script without a request.
The live API paths are not tested here; see the README's Limits section.
"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _support  # noqa: E402

build = _support.load("takeover/gtm_build_tracking_layer.py")
publish = _support.load("takeover/gtm_publish.py")
add_tag = _support.load("takeover/gtm_add_html_tag.py")
served = _support.load("takeover/gtm_served_check.py")
probe = _support.load("takeover/gtm_probe.py")
export = _support.load("takeover/gtm_export.py")
ga4_probe = _support.load("takeover/ga4_gsc_probe.py")
ga4_setup = _support.load("takeover/ga4_admin_setup.py")
sitemap = _support.load("takeover/gsc_submit_sitemap.py")
bing = _support.load("takeover/bing_webmaster_probe.py")

CONTAINER = "accounts/1000001/containers/2000002"
NO_ENV = os.path.join(tempfile.gettempdir(), "mtc-no-such-env-file")
KEY_VARS = ("GOOGLE_SA_KEY_PATH", "BING_WEBMASTER_API_KEY")


class NoKeysInEnvironment(unittest.TestCase):
    """Remove the key variables for each test, so a developer's own shell cannot change the result."""

    def setUp(self):
        self._saved = {k: os.environ.pop(k) for k in KEY_VARS if k in os.environ}

    def tearDown(self):
        for k in KEY_VARS:
            os.environ.pop(k, None)
        os.environ.update(self._saved)


class BuildTrackingLayer(NoKeysInEnvironment):
    ARGS = ["--container", CONTAINER, "--ga4-id", "G-EXAMPLE123", "--site-domain", "example.com"]

    def test_dry_run_needs_no_key_and_prints_the_plan(self):
        rc, out = _support.run(build, self.ARGS)
        self.assertEqual(rc, 0, out)
        self.assertIn("DRY RUN. No API call is made.", out)
        self.assertIn("names with a colon: 0 | variables 5 | triggers 7 | tags 7", out)

    def test_colon_in_workspace_name_refused(self):
        rc, out = _support.run(build, self.ARGS + ["--workspace-name", "Build: November"])
        self.assertEqual(rc, 1)
        self.assertIn("colon", out)

    def test_input_shapes_refused(self):
        bad = [
            ["--container", "accounts/x/containers/2", "--ga4-id", "G-EXAMPLE123", "--site-domain", "example.com"],
            ["--container", CONTAINER, "--ga4-id", "UA-1234-1", "--site-domain", "example.com"],
            ["--container", CONTAINER, "--ga4-id", "G-EXAMPLE123", "--site-domain", "https://example.com"],
            self.ARGS + ["--lead-event", "Generate Lead"],
        ]
        for argv in bad:
            with self.subTest(argv=argv):
                rc, out = _support.run(build, argv)
                self.assertEqual(rc, 1, out)
                self.assertIn("REFUSED", out)

    def test_execute_without_key_stops_before_any_request(self):
        rc, out = _support.run(build, self.ARGS + ["--env", NO_ENV, "--execute"])
        self.assertEqual(rc, 1)
        self.assertIn("GOOGLE_SA_KEY_PATH not set", out)

    def test_data_layer_variables_are_integer_typed(self):
        variables, _, _ = build.plan("G-EXAMPLE123", "example.com", "generate_lead", "form_error")
        dlvs = [v for v in variables if v["type"] == "v"]
        self.assertEqual(len(dlvs), 2)
        for v in dlvs:
            version = [p for p in v["parameter"] if p["key"] == "dataLayerVersion"][0]
            self.assertEqual((version["type"], version["value"]), ("integer", "2"))

    def test_builtin_names_use_the_api_enum(self):
        self.assertIn("scrollDepthDirection", build.BUILTINS)
        for wrong in ("scrollDirection", "newHistoryUrl", "oldHistoryUrl"):
            self.assertNotIn(wrong, build.BUILTINS)

    def test_default_names_hold_no_colon(self):
        variables, triggers, tags = build.plan("G-EXAMPLE123", "example.com", "generate_lead", "form_error")
        self.assertEqual(build.colon_names("Tracking build", variables, triggers, tags), [])


class Publish(NoKeysInEnvironment):
    WS = CONTAINER + "/workspaces/3"

    def test_notes_must_name_the_rollback(self):
        rc, out = _support.run(publish, ["--workspace", self.WS, "--version-name", "v2", "--notes", "Added scroll tags."])
        self.assertEqual(rc, 1)
        self.assertIn("must name the rollback", out)

    def test_bad_workspace_path(self):
        rc, _ = _support.run(publish, ["--workspace", CONTAINER, "--version-name", "v2", "--notes", "Rollback: publish version 1."])
        self.assertEqual(rc, 1)

    def test_missing_key_stops(self):
        rc, out = _support.run(publish, ["--workspace", self.WS, "--version-name", "v2",
                                         "--notes", "Added scroll tags. Rollback: publish version 1.", "--env", NO_ENV])
        self.assertEqual(rc, 1)
        self.assertIn("GOOGLE_SA_KEY_PATH not set", out)

    def test_scopes_include_read_beside_publish(self):
        self.assertIn("https://www.googleapis.com/auth/tagmanager.readonly", publish.SCOPES)
        self.assertIn("https://www.googleapis.com/auth/tagmanager.publish", publish.SCOPES)


class AddHtmlTag(NoKeysInEnvironment):
    def args(self, **over):
        a = {"--container": CONTAINER, "--workspace-name": "Vendor snippet", "--tag-name": "Vendor - session recording",
             "--html-file": _support.fixture("vendor-snippet.html")}
        a.update(over)
        return [x for kv in a.items() for x in kv]

    def test_dry_run(self):
        rc, out = _support.run(add_tag, self.args())
        self.assertEqual(rc, 0, out)
        self.assertIn("DRY RUN", out)
        self.assertIn("trigger 2147479553", out)

    def test_colon_in_tag_name_refused(self):
        rc, out = _support.run(add_tag, self.args(**{"--tag-name": "Vendor: recording"}))
        self.assertEqual(rc, 1)
        self.assertIn("colon", out)

    def test_snippet_without_script_refused(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "snippet.html")
            with open(p, "w", encoding="utf-8") as fh:
                fh.write("<div>not a script</div>")
            rc, out = _support.run(add_tag, self.args(**{"--html-file": p}))
        self.assertEqual(rc, 1)
        self.assertIn("no <script", out)


class ServedCheck(unittest.TestCase):
    def test_expected_strings_found_in_saved_copy(self):
        rc, out = _support.run(served, ["--container-id", "GTM-EXAMPLE", "--expect", "generate_lead",
                                        "--expect", "click_phone", "--from-file", _support.fixture("gtm-js-sample.js")])
        self.assertEqual(rc, 0, out)
        self.assertEqual(served.count_expected("a click_phone b click_phone_footer", ["click_phone"]), [("click_phone", 2)])

    def test_missing_string_fails(self):
        rc, out = _support.run(served, ["--container-id", "GTM-EXAMPLE", "--expect", "click_email",
                                        "--from-file", _support.fixture("gtm-js-sample.js")])
        self.assertEqual(rc, 1)
        self.assertIn("1 expected string(s) absent", out)

    def test_bad_container_id(self):
        rc, _ = _support.run(served, ["--container-id", "G-EXAMPLE123", "--expect", "x",
                                      "--from-file", _support.fixture("gtm-js-sample.js")])
        self.assertEqual(rc, 1)

    def test_live_fetch_fails_cleanly_when_offline(self):
        rc, out = _support.run(served, ["--container-id", "GTM-EXAMPLE", "--expect", "generate_lead"])
        self.assertEqual(rc, 2)
        self.assertIn("FETCH FAILED", out)


class ReadOnlyProbes(NoKeysInEnvironment):
    def test_missing_key_stops_each_probe(self):
        for mod, argv in ((probe, ["--env", NO_ENV]),
                          (export, ["--env", NO_ENV, "--container", CONTAINER, "--out", tempfile.gettempdir()]),
                          (ga4_probe, ["--env", NO_ENV])):
            with self.subTest(script=mod.__name__):
                rc, out = _support.run(mod, argv)
                self.assertEqual(rc, 1)
                self.assertIn("GOOGLE_SA_KEY_PATH not set", out)

    def test_export_refuses_a_bad_container_path(self):
        rc, _ = _support.run(export, ["--container", "GTM-EXAMPLE", "--out", tempfile.gettempdir()])
        self.assertEqual(rc, 1)

    def test_read_var_prefers_the_environment(self):
        with tempfile.TemporaryDirectory() as d:
            env = os.path.join(d, "test.env")
            with open(env, "w", encoding="utf-8") as fh:
                fh.write('OTHER=1\nGOOGLE_SA_KEY_PATH="/keys/from-file.json"\n')
            self.assertEqual(probe.read_var(env, "GOOGLE_SA_KEY_PATH"), ("/keys/from-file.json", "env file"))
            os.environ["GOOGLE_SA_KEY_PATH"] = "/keys/from-environment.json"
            self.assertEqual(probe.read_var(env, "GOOGLE_SA_KEY_PATH"), ("/keys/from-environment.json", "environment"))


class Ga4AdminSetup(NoKeysInEnvironment):
    def test_bad_property(self):
        rc, _ = _support.run(ga4_setup, ["--property", "G-EXAMPLE123"])
        self.assertEqual(rc, 1)

    def test_bad_custom_dimension(self):
        rc, out = _support.run(ga4_setup, ["--property", "properties/123456", "--custom-dimension", "link_url"])
        self.assertEqual(rc, 1)
        self.assertIn("parameter_name=Display Name", out)

    def test_missing_key(self):
        rc, out = _support.run(ga4_setup, ["--property", "properties/123456", "--env", NO_ENV])
        self.assertEqual(rc, 1)
        self.assertIn("GOOGLE_SA_KEY_PATH not set", out)


class SitemapSubmit(NoKeysInEnvironment):
    def test_bad_site(self):
        rc, out = _support.run(sitemap, ["--site", "example.com", "--sitemap", "https://www.example.com/sitemap.xml"])
        self.assertEqual(rc, 1)
        self.assertIn("REFUSED", out)

    def test_count_entries(self):
        xml = "<urlset><url><loc>a</loc></url><url><loc>b</loc></url></urlset>"
        self.assertEqual(sitemap.count_entries(xml), 2)
        self.assertEqual(sitemap.count_entries("<sitemapindex><sitemap><loc>a</loc></sitemap></sitemapindex>"), 1)

    def test_sitemap_fetch_fails_cleanly_when_offline(self):
        rc, out = _support.run(sitemap, ["--site", "sc-domain:example.com", "--sitemap", "https://www.example.com/sitemap.xml"])
        self.assertEqual(rc, 1)
        self.assertIn("sitemap fetch failed", out)


class BingProbe(NoKeysInEnvironment):
    def test_missing_key(self):
        rc, out = _support.run(bing, ["--env", NO_ENV])
        self.assertEqual(rc, 1)
        self.assertIn("BING_WEBMASTER_API_KEY is empty or absent", out)

    def test_key_is_never_printed_even_on_error(self):
        fake = "not-a-real-key-for-tests-only"
        with tempfile.TemporaryDirectory() as d:
            env = os.path.join(d, "test.env")
            with open(env, "w", encoding="utf-8") as fh:
                fh.write("BING_WEBMASTER_API_KEY=" + fake + "\n")
            rc, out = _support.run(bing, ["--env", env])
        self.assertEqual(rc, 2)
        self.assertIn("length %d; value not printed" % len(fake), out)
        self.assertNotIn(fake, out)


if __name__ == "__main__":
    unittest.main()
