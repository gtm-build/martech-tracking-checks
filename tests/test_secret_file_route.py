"""Tests for takeover/secret_file_route.py. All files live in a temporary folder; every value is invented."""
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _support  # noqa: E402

route = _support.load("takeover/secret_file_route.py")
VALUE = "testvalue_" + "x" * 22          # invented, 32 characters
SHAPE = r"[a-z_]{32}"


class Route(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.project = os.path.join(self.d, "project")
        self.backups = os.path.join(self.d, "backups")
        self.moved = os.path.join(self.d, "moved-out")
        os.makedirs(self.project)
        self.env = os.path.join(self.project, "test.env")
        self.capture = os.path.join(self.project, "capture.txt")

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def write(self, path, data, mode="w"):
        # newline="" keeps "\n" as written, so the tests mean the same bytes on Windows and elsewhere.
        kwargs = {} if "b" in mode else {"encoding": "utf-8", "newline": ""}
        with open(path, mode, **kwargs) as fh:
            fh.write(data)

    def read_bytes(self, path):
        with open(path, "rb") as fh:
            return fh.read()

    def set_args(self, *extra):
        return ["set", "--capture", self.capture, "--env", self.env, "--var", "VENDOR_API_KEY", "--shape", SHAPE,
                "--backup-dir", self.backups, "--move-capture-to", self.moved, *extra]

    def test_set_appends_backs_up_moves_capture_and_never_prints_the_value(self):
        self.write(self.env, "OTHER=1\n")
        self.write(self.capture, '"' + VALUE + '"\n')
        rc, out = _support.run(route, self.set_args())
        self.assertEqual(rc, 0, out)
        self.assertNotIn(VALUE, out)
        self.assertEqual(self.read_bytes(self.env), b"OTHER=1\nVENDOR_API_KEY=" + VALUE.encode() + b"\n")
        self.assertFalse(os.path.exists(self.capture))
        self.assertEqual(len(os.listdir(self.moved)), 1)
        self.assertEqual(len(os.listdir(self.backups)), 1)

    def test_shape_mismatch_refused_without_printing(self):
        self.write(self.env, "OTHER=1\n")
        self.write(self.capture, "SHORTVALUE")
        rc, out = _support.run(route, self.set_args())
        self.assertEqual(rc, 1)
        self.assertNotIn("SHORTVALUE", out)
        self.assertIn("length 10, not printed", out)
        self.assertEqual(self.read_bytes(self.env), b"OTHER=1\n")

    def test_error_text_from_a_page_is_shown(self):
        self.write(self.env, "OTHER=1\n")
        self.write(self.capture, "Token not found on page")
        rc, out = _support.run(route, self.set_args())
        self.assertEqual(rc, 1)
        self.assertIn("page said: Token not found on page", out)

    def test_rotation_must_change_the_value(self):
        self.write(self.env, "VENDOR_API_KEY=" + VALUE + "\n")
        self.write(self.capture, VALUE)
        rc, out = _support.run(route, self.set_args("--must-change"))
        self.assertEqual(rc, 1)
        self.assertIn("a rotation must change it", out)

    def test_replace_keeps_each_line_ending_in_a_mixed_file(self):
        self.write(self.env, b"A=1\r\nVENDOR_API_KEY=old\r\nB=2\n", "wb")
        self.write(self.capture, VALUE)
        rc, out = _support.run(route, self.set_args())
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.read_bytes(self.env), b"A=1\r\nVENDOR_API_KEY=" + VALUE.encode() + b"\r\nB=2\n")

    def test_duplicate_variable_refused(self):
        self.write(self.env, "VENDOR_API_KEY=a\nVENDOR_API_KEY=b\n")
        self.write(self.capture, VALUE)
        rc, out = _support.run(route, self.set_args())
        self.assertNotEqual(rc, 0)
        self.assertIn("appears 2 times", out)

    def test_generate(self):
        self.write(self.env, "OTHER=1\n")
        args = ["generate", "--env", self.env, "--var", "WEBHOOK_SECRET", "--backup-dir", self.backups]
        rc, out = _support.run(route, args)
        self.assertEqual(rc, 0, out)
        written = route.env_get(self.read_bytes(self.env), "WEBHOOK_SECRET")
        self.assertTrue(written)
        self.assertNotIn(written, out)
        rc, out = _support.run(route, args)
        self.assertEqual(rc, 1)
        self.assertIn("pass --force", out)

    def test_compare(self):
        self.write(self.env, "VENDOR_API_KEY=" + VALUE + "\n")
        self.write(self.capture, VALUE)
        rc, out = _support.run(route, ["compare", "--env", self.env, "--var", "VENDOR_API_KEY", "--capture", self.capture])
        self.assertEqual(rc, 0)
        self.assertIn("equals the capture: True", out)
        self.write(self.capture, "different")
        rc, out = _support.run(route, ["compare", "--env", self.env, "--var", "VENDOR_API_KEY", "--capture", self.capture])
        self.assertEqual(rc, 1)
        self.assertNotIn(VALUE, out)

    def test_variable_name_must_be_upper_case(self):
        self.write(self.env, "")
        rc, out = _support.run(route, ["generate", "--env", self.env, "--var", "lower", "--backup-dir", self.backups])
        self.assertEqual(rc, 1)
        self.assertIn("upper-case variable name", out)


if __name__ == "__main__":
    unittest.main()
