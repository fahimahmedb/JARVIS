"""M04 DEV: consume one simulated dispatch with the optimized RG05 per path.
Seven synthetic sources, not T03. No SDK, real model, network or credentials.
Do not replay historic unit/differential suites; exercise the new composition.
"""
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
PINS = {
    "jarvis/core.py": "76fe599561f0851e8a6d5b000351993bc285b878",
    "jarvis/model.py": "1f5a3400e000b6f82f0b2fe34ac5795327ada287",
    "jarvis/memory.py": "2d42abdd3ebac3e59a817337751dfb36531f7a57",
    "jarvis/hermes_document.py": "74d914a9a3125c47a93474c9669c4edb102737c4",
    "m04_observed_projection.py": "c5054c6f9e2048b4387854b7a1f8b8bce423cd7f",
    "m04_observed_page_coverage.py": "cd78e6fa0250172d90ce626ea52a37f2189ac063",
    "exchange_capture.py": "497adf4b73ad20d3642852bb8eac51aceecca74b",
    "dispatch_observer.py": "a3bdbe837599dd09eb229519d859eedadd8275ce",
    "native_dispatch_excerpt.py": "8ced7ba83a657d057d3f40a364617d0640922d6d",
    "chat_completion_headers.py": "7bf461aac85dafe9b743c96157568a451cd95cf9",
    "sdk_bypass_excerpt.py": "ec541fecea508c261ba271b3acb97d60d5e299ac",
}


def blob(raw):
    return hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def wire(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


assert sys.flags.isolated and sys.dont_write_bytecode and __debug__
for name, pin in PINS.items():
    data = (ROOT / name).read_bytes()
    assert blob(data) == pin, name
    compile(data, name, "exec")
    print("PIN", name, pin, flush=True)
sys.path.insert(0, str(ROOT))
import httpx
from jarvis.memory import DocumentGrant, pinned_document_from_bytes
from jarvis.hermes_document import TOOL_NAME, document_result, _checked_projection
from native_dispatch_excerpt import _dispatch_nonstreaming_api_request
from dispatch_observer import dispatch_with_observation
from m04_observed_page_coverage import observed_page_coverage
import m04_observed_projection as observer

URL = "http://127.0.0.1:8080/v1/chat/completions"  # MockTransport only
LIMIT = 4 * 1024 * 1024
OK = "COMPLETE_PINNED_BYTES_IN_OBSERVED_FINAL_BATCH"


class SDKCompletionDouble:
    def __init__(self, http, result):
        self.http = http
        self.result = result
        self.calls = 0

    def create(self, **kwargs):
        self.calls += 1
        self.http.post(URL, json=kwargs).raise_for_status()
        return self.result


class Multipath(unittest.TestCase):
    def test_one_dispatch_seven_path_local_coverage(self):
        sources = {"fixture/long.md": (b"a" * 16383 + "€".encode()) * 11 + b"TAIL"}
        sources.update({f"fixture/short-{i}.md": f"SYNTHETIC_{i}".encode() for i in range(6)})
        grant = DocumentGrant("fixture", "1" * 40, tuple((p, blob(raw)) for p, raw in sources.items()))
        docs = {p: pinned_document_from_bytes(grant, p, blob(raw), raw) for p, raw in sources.items()}
        exchange = ("synthetic", "run", "attempt", "scope", "transition")
        groups, reads = {}, []

        def reader(g, p):
            self.assertEqual(g, grant)
            reads.append(p)
            return docs[p]

        # Controller-side fixture receipts and pins exist before the outbound body.
        for path, doc in docs.items():
            rows = []
            for i in range(len(doc.segments)):
                args = dict(path=path, commit=grant.commit, index=i)
                result = document_result(grant, args, reader, lambda: True)
                receipt = _checked_projection(grant, args, result).encode()
                rows.append(dict(args=args, call_id=f"{len(groups)}-{i}", receipt=receipt,
                                 receipt_sha256=digest(receipt), receipt_exchange=exchange,
                                 provenance_confirmed=True))  # synthetic association only
            groups[path] = rows
        self.assertEqual([len(x) for x in groups.values()], [12, 1, 1, 1, 1, 1, 1])
        long_path = next(iter(sources))
        short_paths = list(sources)[1:]
        # Mix source paths and reverse long-page execution order within one final batch.
        items = []
        for i, item in enumerate(reversed(groups[long_path])):
            items.append(item)
            if i < len(short_paths):
                items.extend(groups[short_paths[i]])
        self.assertEqual(len(items), 18)
        messages = [{"role": "user", "content": ""},
                    {"role": "assistant", "tool_calls": [
                         {"id": r["call_id"], "type": "function", "function": {
                              "name": TOOL_NAME, "arguments": wire(r["args"])}}
                         for r in items]},
                    *[{"role": "tool", "tool_call_id": r["call_id"],
                       "content": r["receipt"].decode()} for r in items]]
        kwargs = {"model": "fixture", "stream": False, "messages": messages}
        # Exact observation limit on synthetic padding only; no extra documents.
        pad = LIMIT - len(wire(kwargs).encode())
        self.assertGreaterEqual(pad, 0)
        messages[0]["content"] = "z" * pad
        self.assertEqual(len(wire(kwargs).encode()), LIMIT)

        observations, factories = [], []

        def handle(request):
            # Independently pin actual request bytes within this synthetic fixture.
            self.assertEqual(len(request.content), LIMIT)
            observations.append((exchange, digest(request.content)))
            return httpx.Response(200, json={"fixture": True})

        marker = object()
        with httpx.Client(transport=httpx.MockTransport(handle), trust_env=False) as http:
            completion = SDKCompletionDouble(http, marker)
            sdk = SimpleNamespace(_client=http, chat=SimpleNamespace(completions=completion))
            agent = SimpleNamespace(api_mode="chat_completions", provider="custom")
            original_hooks = {k: list(v) for k, v in http.event_hooks.items()}

            def factory(*args, **kw):
                factories.append((args, kw))
                return sdk

            result, capture = dispatch_with_observation(
                _dispatch_nonstreaming_api_request, agent, kwargs,
                make_client=factory, endpoint=URL, dedicated=True)
            self.assertIs(result, marker)
            self.assertEqual(capture["status"], "OBSERVED_BUFFERED_REQUEST_AFTER_RESPONSE")
            self.assertEqual(factories, [(('chat_completion_request',), {})])
            self.assertEqual(completion.calls, 1)
            self.assertEqual(len(observations), 1)
            self.assertEqual(http.event_hooks, original_hooks)
            self.assertFalse(http.is_closed)
            self.assertEqual(len(reads), 18)
            observed_exchange, independently_pinned_body = observations[0]
            self.assertEqual(capture["body_sha256"], independently_pinned_body)
            body = capture["body"]
            body_text = body.decode()
            opts = dict(grant=grant, body=body, body_sha256=independently_pinned_body,
                        expected_exchange=exchange, body_exchange=observed_exchange,
                        body_provenance_confirmed=True)
            # Count real hash and strict JSON calls only in the seven RG05 invocations.
            # No shared cache between paths and no previous-version test replay.
            real_hash = hashlib.sha256
            real_parse = observer.strict_json
            receipts = [r["receipt"] for r in items]
            receipt_texts = {r.decode() for r in receipts}
            argument_texts = {wire(r["args"]) for r in items}
            counters = dict(body_hash=0, body_hash_bytes=0, body_parse=0,
                            receipt_hash=0, receipt_parse=0, argument_parse=0)

            def counted_hash(data=b"", *args, **kw):
                if data is body:
                    counters["body_hash"] += 1
                    counters["body_hash_bytes"] += len(data)
                if any(data is r for r in receipts):
                    counters["receipt_hash"] += 1
                return real_hash(data, *args, **kw)

            def counted_parse(value):
                if value == body_text:
                    counters["body_parse"] += 1
                elif value in receipt_texts:
                    counters["receipt_parse"] += 1
                elif value in argument_texts:
                    counters["argument_parse"] += 1
                return real_parse(value)

            with patch.object(hashlib, "sha256", counted_hash), patch.object(observer, "strict_json", counted_parse):
                for path, rows in groups.items():
                    verdict = observed_page_coverage(**opts, path=path, receipts=rows)
                    self.assertEqual(verdict, {"status": OK, "page_count": len(rows),
                         "source_bytes": len(sources[path]), "source_blob": blob(sources[path]),
                         "delivery": "UNKNOWN", "interpretation": "UNKNOWN", "authority_granted": False})
            self.assertEqual(counters, dict(body_hash=7, body_hash_bytes=7 * LIMIT, body_parse=7,
                                          receipt_hash=18, receipt_parse=18, argument_parse=7 * 18))
            print("MEASURED", "body_bytes=" + str(len(body)), "paths=7 pages=18",
                  json.dumps(counters, sort_keys=True), flush=True)
            # Distinct path-local proof: a missing independent receipt for one path
            # cannot acquire coverage from a valid other path or from the capture.
            path = short_paths[0]
            missing = [dict(groups[path][0], provenance_confirmed=False)]
            bad = observed_page_coverage(**opts, path=path, receipts=missing)
            self.assertEqual(bad["status"], "UNKNOWN")
            self.assertEqual(bad["reason"], "PAGE_OBSERVATION_UNKNOWN")
            self.assertEqual(observed_page_coverage(**opts, path=short_paths[1],
                             receipts=groups[short_paths[1]])["status"], OK)
            # Whole batch must remain in the original grant. Narrowing it to a
            # single path does not make the other calls disappear.
            restricted = DocumentGrant(grant.project, grant.commit, ((path, blob(sources[path])),))
            narrow = observed_page_coverage(**dict(opts, grant=restricted), path=path, receipts=groups[path])
            self.assertEqual(narrow["status"], "UNKNOWN")
            self.assertEqual(narrow["reason"], "PAGE_OBSERVATION_UNKNOWN")
            self.assertEqual(len(observations), 1)
            self.assertEqual(completion.calls, 1)
            self.assertEqual(len(factories), 1)
            self.assertEqual(len(reads), 18)
            print("PASS_MULTIPATH_LOCAL_REFUSAL_AND_FULL_BATCH_GRANT_NO_EXTRA_POST", flush=True)
            del capture, opts
        print("PASS_SCOPE_OPTIMIZED_CALLER_MULTIPATH_MOCK_ONLY delivery=UNKNOWN interpretation=UNKNOWN", flush=True)


if __name__ == "__main__":
    print("PRIMARY_PID", os.getpid(), "PYTHON", sys.version.split()[0], "HTTPX", httpx.__version__, flush=True)
    try:
        print("SDK_METADATA", importlib.metadata.version("openai"), flush=True)
    except importlib.metadata.PackageNotFoundError:
        print("SDK_METADATA_NOT_INSTALLED", flush=True)
    unittest.main(verbosity=2)
