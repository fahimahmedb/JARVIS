import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from tools import qwen_tool_gate as gate


def response(message, finish):
    return {"model": gate.MODEL, "choices": [{"index": 0, "message": message, "finish_reason": finish}]}


class FixtureServer:
    def __init__(self, mode="nominal"):
        self.mode, self.gets, self.posts = mode, [], []
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args): pass
            def send(self, value, raw=None):
                body = raw if raw is not None else json.dumps(value).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            def do_GET(self):
                owner.gets.append(self.path)
                if self.path == "/v1/models":
                    if owner.mode == "bad_models": self.send({"data": [7]})
                    elif owner.mode == "bad_alias": self.send({"data": [{"id": "wrong-model"}]})
                    elif owner.mode == "duplicate_json": self.send(None, b'{"data":[],"data":[{"id":"jarvis-qwen35-4b"}]}')
                    else: self.send({"data": [{"id": gate.MODEL}]})
                elif self.path == "/slots":
                    self.send([7] if owner.mode == "bad_slots" else [{"n_ctx": 65536}])
                else: self.send_error(404)
            def do_POST(self):
                payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                owner.posts.append(payload)
                n = len(owner.posts)
                messages = payload["messages"]
                if n == 1:
                    result = response({"role": "assistant", "content": None, "tool_calls": [{"id": "A", "type": "function", "function": {"name": "lookup_receipt", "arguments": '{"lot":"LOT-A"}'}}]}, "tool_calls")
                elif n == 2:
                    assert messages[-1]["tool_call_id"] == "A"
                    result = response({"role": "assistant", "content": "PASS:" + gate.SHA}, "stop")
                elif n == 3:
                    result = response({"role": "assistant", "content": "PARK"}, "stop")
                elif n == 4:
                    result = response({"role": "assistant", "content": None, "tool_calls": [{"id": "C", "type": "function", "function": {"name": "lookup_receipt", "arguments": '{"lot":"LOT-C"}'}}]}, "tool_calls")
                elif n == 5:
                    assert messages[-1]["tool_call_id"] == "C"
                    result = response({"role": "assistant", "content": "BLOCK"}, "stop")
                else: raise AssertionError("unexpected extra request")
                self.send(result)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
    def __enter__(self):
        self.thread.start()
        return self
    def __exit__(self, *_args):
        self.server.shutdown(); self.server.server_close(); self.thread.join(timeout=2)


class QwenGateRunTests(unittest.TestCase):
    def run_gate(self, server, output):
        with patch.object(gate, "HOST", "127.0.0.1"), patch.object(gate, "PORT", server.server.server_port), patch.object(gate, "mem_available", return_value=8 * 1024 * 1024):
            return gate.run(output)

    def verdict(self, output):
        rows = [json.loads(line) for line in Path(output).read_text().splitlines()]
        return [r for r in rows if r.get("type") == "verdict"][0]

    def test_three_case_flow_uses_five_completions(self):
        with tempfile.TemporaryDirectory() as tmp, FixtureServer() as server:
            output = str(Path(tmp) / "run.jsonl")
            self.assertEqual(self.run_gate(server, output), 0)
            self.assertEqual(server.gets, ["/v1/models", "/slots"])
            self.assertEqual(len(server.posts), 5)
            self.assertEqual(self.verdict(output)["status"], "PASS_QWEN_TOOL_CANARY")

    def test_malformed_model_entry_returns_block_record(self):
        with tempfile.TemporaryDirectory() as tmp, FixtureServer("bad_models") as server:
            output = str(Path(tmp) / "run.jsonl")
            self.assertEqual(self.run_gate(server, output), 2)
            self.assertEqual(server.gets, ["/v1/models"])
            self.assertEqual(server.posts, [])
            self.assertEqual(self.verdict(output)["reason"], "MODEL_LIST_SHAPE")

    def test_malformed_slot_entry_returns_block_record(self):
        with tempfile.TemporaryDirectory() as tmp, FixtureServer("bad_slots") as server:
            output = str(Path(tmp) / "run.jsonl")
            self.assertEqual(self.run_gate(server, output), 2)
            self.assertEqual(server.gets, ["/v1/models", "/slots"])
            self.assertEqual(server.posts, [])
            self.assertEqual(self.verdict(output)["reason"], "SLOT_ENTRY")

    def test_wrong_model_alias_blocks_before_slots(self):
        with tempfile.TemporaryDirectory() as tmp, FixtureServer("bad_alias") as server:
            output = str(Path(tmp) / "run.jsonl")
            self.assertEqual(self.run_gate(server, output), 2)
            self.assertEqual(server.gets, ["/v1/models"])
            self.assertEqual(server.posts, [])
            self.assertEqual(self.verdict(output)["reason"], "MODEL_ALIAS")

    def test_duplicate_model_json_blocks_before_slots(self):
        with tempfile.TemporaryDirectory() as tmp, FixtureServer("duplicate_json") as server:
            output = str(Path(tmp) / "run.jsonl")
            self.assertEqual(self.run_gate(server, output), 2)
            self.assertEqual(server.gets, ["/v1/models"])
            self.assertEqual(server.posts, [])
            self.assertEqual(self.verdict(output)["reason"], "DUPLICATE_JSON_KEY")

    def test_existing_output_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp, FixtureServer() as server:
            output = Path(tmp) / "run.jsonl"
            output.write_text("owner data\n")
            before = output.read_bytes()
            with self.assertRaises(FileExistsError): self.run_gate(server, str(output))
            self.assertEqual(output.read_bytes(), before)
            self.assertEqual(server.gets, [])
            self.assertEqual(server.posts, [])


if __name__ == "__main__": unittest.main()
