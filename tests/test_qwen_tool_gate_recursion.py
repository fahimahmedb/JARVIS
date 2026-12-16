import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from tools import qwen_tool_gate as gate


class DeepMetadataServer:
    def __init__(self):
        self.body = (
            '{"data":[{"id":"jarvis-qwen35-4b","unused":'
            + "[" * 10000 + "0" + "]" * 10000
            + "}]} "
        ).strip().encode("utf-8")
        self.requests = []
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def do_GET(self):
                owner.requests.append(self.path)
                self.send_response(200)
                self.send_header("Content-Length", str(len(owner.body)))
                self.end_headers()
                self.wfile.write(owner.body)

            def do_POST(self):
                owner.requests.append("POST " + self.path)
                self.send_response(500)
                self.end_headers()

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_args):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)


class QwenGateRecursionTests(unittest.TestCase):
    def test_deep_valid_json_returns_structured_block_without_completion(self):
        with tempfile.TemporaryDirectory() as tmp, DeepMetadataServer() as server:
            output = str(Path(tmp) / "run.jsonl")
            with patch.object(gate, "HOST", "127.0.0.1"), \
                 patch.object(gate, "PORT", server.server.server_port), \
                 patch.object(gate, "mem_available", return_value=8 * 1024 * 1024):
                result = gate.run(output)

            rows = [json.loads(line) for line in Path(output).read_text().splitlines()]
            self.assertEqual(result, 2)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["type"], "verdict")
            self.assertEqual(rows[0]["status"], "BLOCK_QWEN_TOOL_CANARY")
            self.assertIn("maximum recursion depth exceeded", rows[0]["reason"])
            self.assertEqual(server.requests, ["/v1/models"])
            self.assertLess(len(server.body), 1024 * 1024)


if __name__ == "__main__":
    unittest.main()
