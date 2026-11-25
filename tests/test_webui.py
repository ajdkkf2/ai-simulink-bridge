"""Web console tests: the HTTP layer, without MATLAB."""
import json
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer

from aibridge import webui


class ConsoleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.console = webui.Console()
        webui.Handler.console = cls.console
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), webui.Handler)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def get(self, path):
        with urllib.request.urlopen("http://127.0.0.1:%d%s" % (self.port, path), timeout=10) as r:
            return r.status, r.read()

    def post(self, path, payload):
        data = json.dumps(payload).encode()
        req = urllib.request.Request("http://127.0.0.1:%d%s" % (self.port, path), data=data,
                                     headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read())

    def test_page_loads(self):
        status, body = self.get("/")
        self.assertEqual(status, 200)
        text = body.decode("utf-8")
        self.assertIn("AI 仿真控制台", text)
        self.assertIn("run.case", text)

    def test_status_without_matlab(self):
        status, body = self.get("/api/status")
        payload = json.loads(body)
        self.assertEqual(status, 200)
        self.assertFalse(payload["session"]["engineStarted"])
        self.assertIn("resultsDir", payload)

    def test_call_tool(self):
        out = self.post("/api/call", {"op": "theory", "args": {"alpha": 90}})
        self.assertTrue(out["ok"])
        self.assertAlmostEqual(out["result"]["theoryUd"], 68.97, places=1)

    def test_unknown_op_rejected(self):
        out = self.post("/api/call", {"op": "nope", "args": {}})
        self.assertFalse(out["ok"])
        self.assertIn("unknown operation", out["error"])

    def test_trace_endpoint(self):
        status, body = self.get("/api/trace?n=5")
        self.assertEqual(status, 200)
        self.assertIn("records", json.loads(body))


if __name__ == "__main__":
    unittest.main()
