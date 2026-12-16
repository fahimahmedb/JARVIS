#!/usr/bin/env python3
"""PR95 candidate challenge: deeply nested but valid JSON must yield structured BLOCK."""
import argparse
import contextlib
import hashlib
import importlib.util
import io
import json
import py_compile
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

EXPECTED = "91402a43d730c80a4c4a4aa6f157898a72b75329"
OLD = "except (OSError,ValueError,TypeError,KeyError,StopIteration,IndexError,http.client.HTTPException) as e:"
NEW = "except (OSError,ValueError,TypeError,KeyError,StopIteration,IndexError,RecursionError,http.client.HTTPException) as e:"
DEPTH = 10000

def blob_sha(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()

def load(path, name, pin=False):
    data = path.read_bytes()
    blob = blob_sha(data)
    if pin and blob != EXPECTED:
        raise AssertionError(f"wrong PR95 candidate blob: {blob}")
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module, blob, hashlib.sha256(data).hexdigest()

class Fixture:
    def __init__(self, body):
        self.body, self.requests = body, []
        owner = self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_): pass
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
    def __exit__(self, *_):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

def run(module, output, fixture):
    stdout = io.StringIO()
    with patch.object(module, "HOST", "127.0.0.1"), \
         patch.object(module, "PORT", fixture.server.server_port), \
         patch.object(module, "mem_available", return_value=8*1024*1024), \
         contextlib.redirect_stdout(stdout):
        rc = module.run(str(output))
    rows = [json.loads(x) for x in output.read_text().splitlines()]
    return rc, rows, stdout.getvalue()

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--candidate", required=True, type=Path)
    a = p.parse_args()
    candidate, source_blob, source_sha = load(a.candidate, "candidate", pin=True)
    source = a.candidate.read_text()
    if source.count(OLD) != 1:
        raise AssertionError("exception boundary pin not found")
    nested = "["*DEPTH + "0" + "]"*DEPTH
    body = ('{"data":[{"id":"jarvis-qwen35-4b","unused":' + nested + "}]}").encode()
    if len(body) >= 1024*1024:
        raise AssertionError("fixture exceeds existing response cap")

    with tempfile.TemporaryDirectory() as td, Fixture(body) as f:
        out = Path(td)/"red.jsonl"
        try:
            run(candidate, out, f)
            raise AssertionError("candidate returned instead of raising")
        except RecursionError as e:
            red = {"result":"UNCAUGHT_RECURSION_ERROR","exception":type(e).__name__,
                   "message":str(e),"requests":f.requests,"output_bytes":out.stat().st_size}
        assert red["requests"] == ["/v1/models"] and red["output_bytes"] == 0

    fixed = source.replace(OLD, NEW)
    with tempfile.TemporaryDirectory() as td:
        fixed_path = Path(td)/"candidate_with_recursion_guard.py"
        fixed_path.write_text(fixed)
        py_compile.compile(str(fixed_path), doraise=True)
        corrected, fixed_blob, fixed_sha = load(fixed_path, "corrected")
        with tempfile.TemporaryDirectory() as od, Fixture(body) as f:
            out = Path(od)/"green.jsonl"
            rc, rows, _ = run(corrected, out, f)
            assert rc == 2 and len(rows) == 1
            assert rows[0]["status"] == "BLOCK_QWEN_TOOL_CANARY"
            assert f.requests == ["/v1/models"]
            green = {"result":"STRUCTURED_BLOCK","exit_code":rc,"verdict":rows[0],
                     "requests":f.requests,"output_bytes":out.stat().st_size}

    print(json.dumps({
        "candidate_git_blob":source_blob,"candidate_sha256":source_sha,
        "fixture_depth":DEPTH,"fixture_bytes":len(body),
        "fixture_sha256":hashlib.sha256(body).hexdigest(),
        "red":red,
        "scratch_only_change":"add RecursionError to run() exception tuple",
        "scratch_git_blob":fixed_blob,"scratch_sha256":fixed_sha,
        "green":green,"assertions":"PASS 2/2",
        "scope":"loopback synthetic metadata; no model, Hermes, Oracle, Quant, C2 or external HTTP"
    },sort_keys=True,indent=2))

if __name__ == "__main__":
    main()
