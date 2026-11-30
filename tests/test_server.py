"""The local server only answers its own page: not other websites (cross-site requests, DNS rebinding).
Run from the repo root: python3 -m unittest discover -s tests"""
import http.client
import json
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import core  # noqa: E402
import server  # noqa: E402


class ServerTest(unittest.TestCase):
    def setUp(self):
        tmp = Path(tempfile.mkdtemp())
        for name, value in {"DATA": tmp, "LESSONS": tmp / "lessons", "DB_PATH": tmp / "t.db", "AUDIO": tmp / "audio",
                            "CONFIG_PATH": tmp / "config.json", "LOCK": tmp / "lock"}.items():
            p = mock.patch.object(core, name, value); p.start(); self.addCleanup(p.stop)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        self.port = self.httpd.server_address[1]
        core.CONFIG_PATH.write_text(json.dumps({"port": self.port}))
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.addCleanup(self.httpd.server_close)
        self.addCleanup(self.httpd.shutdown)

    def request(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        h = {"Host": f"localhost:{self.port}"}
        h.update(headers or {})
        c.request(method, path, body=body, headers=h)
        r = c.getresponse()
        r.read()
        return r.status

    def test_own_page_works(self):
        self.assertEqual(self.request("GET", "/"), 200)
        self.assertEqual(self.request("GET", "/api/words"), 200)
        self.assertEqual(self.request("POST", "/api/known", json.dumps({"id": 1, "known": 1}),
                                      {"Content-Type": "application/json", "Origin": f"http://localhost:{self.port}"}), 200)

    def test_other_websites_are_refused(self):
        evil = {"Origin": "https://example.com"}
        self.assertEqual(self.request("GET", "/api/words", headers=evil), 403)
        self.assertEqual(self.request("POST", "/api/another", "{}", {"Content-Type": "application/json", **evil}), 403)
        # a plain form-style POST (no CORS preflight) is refused even without an Origin header
        self.assertEqual(self.request("POST", "/api/another", "{}", {"Content-Type": "text/plain"}), 403)
        # DNS rebinding: a request arriving under another host name
        self.assertEqual(self.request("GET", "/api/words", headers={"Host": f"evil.example:{self.port}"}), 403)


if __name__ == "__main__":
    unittest.main()
