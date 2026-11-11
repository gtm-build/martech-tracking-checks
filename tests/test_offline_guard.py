"""Proves the test network block fires, so a passing suite cannot hide a live call."""
import os
import socket
import sys
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _support  # noqa: E402


class OfflineGuard(unittest.TestCase):
    def test_socket_connection_is_blocked(self):
        with self.assertRaises(_support.LiveCallBlocked):
            socket.create_connection(("www.example.com", 443), timeout=1)

    def test_urlopen_is_blocked(self):
        with self.assertRaises((_support.LiveCallBlocked, urllib.error.URLError)) as ctx:
            urllib.request.urlopen("https://www.example.com/", timeout=1)
        self.assertIn("blocked", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
