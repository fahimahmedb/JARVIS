"""One DEV composition at the existing dispatcher seam; no live SDK/model/network.

Uses already-qualified RG05 as a consumer, not a replay of its unit suite.
Transport and independent association are explicitly synthetic. No runtime gate.
"""
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parent
PINS = {
    "jarvis/core.py": "76fe599561f0851e8a6d5b000351993bc285b878",
    "jarvis/model.py": "1f5a3400e000b6f82f0b2fe34ac5795327ada287",
    "jarvis/memory.py": "2d42abdd3ebac3e59a817337751dfb36531f7a57",
    "jarvis/hermes_document.py": "74d914a9a3125c47a93474c9669c4edb102737c4",
    "m04_observed_projection.py": "16d4dc4dd3a00b47b361453022b4a320cc9e8cc4",
    "m04_observed_page_coverage.py": "d45fd97ad6ada4e782e596aa4b218535e93b525c",
    "exchange_capture.py": "497adf4b73ad20d3642852bb8eac51aceecca74b",
    "dispatch_observer.py": "a3bdbe837599dd09eb229519d859eedadd8275ce",
    "native_dispatch_excerpt.py": "8ced7ba83a657d057d3f40a364617d0640922d6d",
    "chat_completion_headers.py": "7bf461aac85dafe9b743c96157568a451cd95cf9",
    "sdk_bypass_excerpt.py": "ec541fecea508c261ba271b3acb97d60d5e299ac",
}


def git_blob(raw):
    return hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def wire(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def verify_pins():
    for name, pin in PINS.items():
        raw = (ROOT / name).read_bytes()
        assert git_blob(raw) == pin, name
        compile(raw, name, "exec")
        print("PIN", name, pin, flush=True)


# Isolated invocation: add only this private, pinned scratch after verification.
assert sys.flags.isolated and sys.dont_write_bytecode and __debug__
verify_pins()
sys.path.insert(0, str(ROOT))
import httpx
from jarvis.memory import DocumentGrant, pinned_document_from_bytes
from jarvis.hermes_document import TOOL_NAME, document_result, _checked_projection
from native_dispatch_excerpt import _dispatch_nonstreaming_api_request
from dispatch_observer import dispatch_with_observation
from m04_observed_page_coverage import observed_page_coverage


URL = "http://127.0.0.1:8080/v1/chat/completions"  # MockTransport only


class SDKCompletionDouble:
    def __init__(self, http, result):
        self.http = http
        self.result = result
        self.calls = 0

    def create(self, **kwargs):
        self.calls += 1
        self.http.post(URL, json=kwargs).raise_for_status()
        return self.result


class CallerCoverage(unittest.TestCase):
    def test_existing_dispatch_capture_consumed_by_rg05_once(self):
        raw = b"z" * 16382 + "€".encode() + b"\nSYNTHETIC_TAIL\n"
        path = "docs/fixture.md"
        oid = git_blob(raw)
        grant = DocumentGrant("fixture", "1" * 40, ((path, oid),))
        doc = pinned_document_from_bytes(grant, path, oid, raw)
        self.assertEqual(len(doc.segments), 2)
        exchange = ("synthetic-mission", "run-1", "attempt-1", "scope-1", "transition-1")

        # Controller-side independent fixture receipts exist before the outbound
        # body; no receipt is reconstructed from the capture itself.
        receipts, reads = [], []
        def fixture_reader(g, p):
            self.assertEqual((g, p), (grant, path))
            reads.append(p)
            return doc
        for index in range(2):
            args = dict(path=path, commit=grant.commit, index=index)
            projected = document_result(grant, args, fixture_reader, lambda: True)
            receipt = _checked_projection(grant, args, projected).encode()
            receipts.append(dict(args=args, call_id=f"page-{index}", receipt=receipt,
                                 receipt_sha256=digest(receipt), receipt_exchange=exchange,
                                 provenance_confirmed=True))  # synthetic only
        messages = [{"role": "user", "content": "fixture only"},
                    {"role": "assistant", "tool_calls": [
                         {"id": r["call_id"], "type": "function", "function": {
                              "name": TOOL_NAME, "arguments": wire(r["args"])}}
                         for r in receipts]},
                    *[{"role": "tool", "tool_call_id": r["call_id"],
                       "content": r["receipt"].decode()} for r in receipts]]
        kwargs = {"model": "fixture", "stream": False, "messages": messages}

        # A separate synthetic observer at the MockTransport receives the
        # actual Request and pins it. It is not the optional HTTPX hook.
        transport_observations = []
        def handle(request):
            transport_observations.append((exchange, digest(request.content)))
            return httpx.Response(200, json={"fixture": True})

        result_object = object()
        with httpx.Client(transport=httpx.MockTransport(handle), trust_env=False) as http:
            completion = SDKCompletionDouble(http, result_object)
            sdk = SimpleNamespace(_client=http, chat=SimpleNamespace(completions=completion))
            agent = SimpleNamespace(api_mode="chat_completions", provider="custom")
            before_hooks = {k: list(v) for k, v in http.event_hooks.items()}
            factories = []
            def factory(*args, **kw):
                factories.append((args, kw))
                return sdk
            result, capture = dispatch_with_observation(
                _dispatch_nonstreaming_api_request, agent, kwargs,
                make_client=factory, endpoint=URL, dedicated=True)
            self.assertIs(result, result_object)
            self.assertEqual(factories, [(('chat_completion_request',), {})])
            self.assertEqual(completion.calls, 1)
            self.assertEqual(len(transport_observations), 1)
            self.assertEqual(http.event_hooks, before_hooks)
            self.assertFalse(http.is_closed)
            self.assertEqual(reads, [path, path])
            self.assertEqual(capture["status"], "OBSERVED_BUFFERED_REQUEST_AFTER_RESPONSE")
            self.assertNotIn("provenance_confirmed", capture)
            # Never take the hook's self-reported digest as independent proof.
            observed_exchange, independently_pinned_body = transport_observations[0]
            self.assertEqual(capture["body_sha256"], independently_pinned_body)
            opts = dict(grant=grant, path=path, body=capture["body"],
                        body_sha256=independently_pinned_body, expected_exchange=exchange,
                        body_exchange=observed_exchange, receipts=receipts)
            coverage = observed_page_coverage(**opts, body_provenance_confirmed=True)
            self.assertEqual(coverage, {
                "status": "COMPLETE_PINNED_BYTES_IN_OBSERVED_FINAL_BATCH",
                "page_count": 2, "source_bytes": len(raw), "source_blob": oid,
                "delivery": "UNKNOWN", "interpretation": "UNKNOWN", "authority_granted": False})
            # The same capture does not authenticate itself if caller evidence
            # is unavailable. No second dispatcher invocation or transport.
            unknown = observed_page_coverage(**opts, body_provenance_confirmed=False)
            self.assertEqual(unknown["status"], "UNKNOWN")
            self.assertEqual(unknown["reason"], "BODY_PROVENANCE_UNKNOWN")
            self.assertEqual(len(transport_observations), 1)
            self.assertEqual(completion.calls, 1)
            self.assertNotIn("SYNTHETIC_TAIL", wire(coverage))
            self.assertNotIn("body", coverage)
            self.assertFalse(coverage["authority_granted"])
            del capture, opts
        print("PASS_SCOPE_EXISTING_DISPATCH_HTTPX_MOCK_TO_RG05_ONCE factories=1 posts=1 pages=2 provenance_synthetic=true delivery=UNKNOWN interpretation=UNKNOWN", flush=True)


if __name__ == "__main__":
    print("PRIMARY_PID", os.getpid(), "PYTHON", sys.version.split()[0], "HTTPX", httpx.__version__, flush=True)
    try:
        print("ISOLATED_SDK_METADATA", importlib.metadata.version("openai"), flush=True)
    except importlib.metadata.PackageNotFoundError:
        print("ISOLATED_SDK_METADATA_NOT_INSTALLED", flush=True)
    unittest.main(verbosity=2)
