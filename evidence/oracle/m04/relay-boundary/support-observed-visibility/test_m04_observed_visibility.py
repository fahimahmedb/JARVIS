"""Exact Astra visibility excerpt + real M04 projection, synthetic wire only."""
import copy
import hashlib
import json
import os
import unittest
from jarvis.hermes_document import TOOL_NAME, _checked_projection, document_result
from jarvis.memory import DocumentGrant, pinned_document_from_bytes
from m04_observed_visibility import observed_find_visibility

ASTRA_STRATEGY = '''def require(condition, reason="unrepresentable"):
    if not condition:
        raise ValueError(reason)


def natural(x):
    return type(x) is int and 0 <= x <= 10**9


def label(x):
    return type(x) is str and 0 < len(x) <= 256 and bool(x.strip())


'''
ASTRA_EVIDENCE = '''def visibility(search, required):
    """DEV instrumentation only. 'required' is hidden evaluator data.
    Each literal must occur in a single excerpt. Do not splice fragments."""
    require(type(required) is tuple and 1 <= len(required) <= 32 and all(map(label, required)))
    hits = search["matches"]
    missing = [i for i, q in enumerate(required) if not any(q in h["excerpt"] for h in hits)]
    return dict(
        visible=not missing,
        missing=missing,
        omitted=search["omitted"],
        truncated=any(h["excerpt_truncated"] for h in hits),
        interpretation="UNKNOWN",
        authority_granted=False,
    )


'''


def fnv(value):
    h = 2166136261
    for c in value.encode():
        h = ((h ^ c) * 16777619) & 0xffffffff
    return h


def wire(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class VisibilityTests(unittest.TestCase):
    def setUp(self):
        self.assertEqual((len(ASTRA_STRATEGY), fnv(ASTRA_STRATEGY)), (255, 0x19df3bb0))
        self.assertEqual((len(ASTRA_EVIDENCE), fnv(ASTRA_EVIDENCE)), (642, 0xb3f43856))
        ns = {}
        exec(ASTRA_STRATEGY + ASTRA_EVIDENCE, ns)
        self.visibility = ns["visibility"]
        data = b"marker alpha\nmarker beta\nmarker BLOCK_LATE\n"
        blob = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\x00" + data).hexdigest()
        self.grant = DocumentGrant("synthetic-p", "a" * 40, (("doc.md", blob),))
        doc = pinned_document_from_bytes(self.grant, "doc.md", blob, data)
        self.args = dict(path="doc.md", commit=self.grant.commit, find="marker")
        row = document_result(self.grant, self.args, lambda g, p: doc, lambda: True)
        self.receipt = _checked_projection(self.grant, self.args, row).encode()
        self.body = {"model": "fixture", "messages": [
            {"role": "user", "content": "fixture"},
            {"role": "assistant", "tool_calls": [{"id": "call-1", "type": "function",
                 "function": {"name": TOOL_NAME, "arguments": wire(self.args).decode()}}]},
            {"role": "tool", "tool_call_id": "call-1", "name": TOOL_NAME,
             "content": self.receipt.decode()}]}
        self.context = ("mission", "run", "attempt", "scope", "transition")

    def call(self, body=None, **changes):
        actual = body if type(body) is bytes else wire(self.body if body is None else body)
        opts = dict(grant=self.grant, args=self.args, call_id="call-1", receipt=self.receipt,
                    body=actual, receipt_sha256=sha(self.receipt), body_sha256=sha(actual),
                    expected_exchange=self.context, receipt_exchange=self.context,
                    body_exchange=self.context, provenance_confirmed=True,
                    required=("BLOCK_LATE",), visibility=self.visibility)
        opts.update(changes)
        out = observed_find_visibility(**opts)
        self.assertIs(out["authority_granted"], False)
        self.assertEqual(out["interpretation"], "UNKNOWN")
        return out

    def test_exact_outbound_visible(self):
        self.assertEqual(self.call()["status"], "VISIBLE_IN_OBSERVED_TOOL_MESSAGE")

    def test_exact_outbound_missing_and_no_splicing(self):
        for literal in ("unseen", "alpha beta", "marker alpha\nmarker beta"):
            with self.subTest(literal=literal):
                out = self.call(required=(literal,))
                self.assertEqual(out["status"], "MISSING_LITERAL_IN_OBSERVED_TOOL_MESSAGE")
                self.assertIs(out["visible"], False)

    def test_receipt_only_false_positive_after_spill(self):
        # RED witness: old caller passes original receipt even when body has preview only.
        self.assertIs(self.visibility(json.loads(self.receipt)["search"], ("BLOCK_LATE",))["visible"], True)
        mutated = copy.deepcopy(self.body)
        mutated["messages"][-1]["content"] = "preview only; persisted output omitted"
        out = self.call(mutated)
        self.assertEqual(out["reason"], "RECEIPT_NOT_REINJECTED_EXACTLY")
        self.assertIsNone(out["visible"])
        self.assertNotIn("BLOCK_LATE", repr(out))

    def test_same_bytes_wrong_exchange(self):
        for k in ("receipt_exchange", "body_exchange"):
            self.assertEqual(self.call(**{k: self.context[:-1] + ("other",)})["reason"], "EXCHANGE_UNBOUND")
        self.assertEqual(self.call(provenance_confirmed=1)["reason"], "EXCHANGE_UNBOUND")

    def test_hash_drift(self):
        for k in ("receipt_sha256", "body_sha256"):
            self.assertEqual(self.call(**{k: "0" * 64})["reason"], "CAPTURE_DRIFT")

    def test_duplicate_or_old_call(self):
        for old in (self.body["messages"][-2], self.body["messages"][-1]):
            mutated = copy.deepcopy(self.body)
            mutated["messages"].insert(0, copy.deepcopy(old))
            self.assertEqual(self.call(mutated)["reason"], "CALL_AMBIGUOUS_OR_MISSING")
        mutated = copy.deepcopy(self.body)
        mutated["messages"].append({"role": "assistant", "content": "later"})
        self.assertEqual(self.call(mutated)["reason"], "CALL_AMBIGUOUS_OR_MISSING")

    def test_wrong_arguments_and_name(self):
        for field, value in (("name", "other"), ("arguments", wire(dict(self.args, find="other")).decode())):
            mutated = copy.deepcopy(self.body)
            mutated["messages"][-2]["tool_calls"][0]["function"][field] = value
            self.assertEqual(self.call(mutated)["reason"], "CALL_DRIFT")

    def test_duplicate_json_keys(self):
        raw = b'{"messages":[],"messages":[]}'
        self.assertEqual(self.call(body=raw, body_sha256=sha(raw))["reason"], "INVALID_PROJECTION_OR_BODY")
        mutated = copy.deepcopy(self.body)
        mutated["messages"][-2]["tool_calls"][0]["function"]["arguments"] = '{"find":"x","find":"marker"}'
        self.assertEqual(self.call(mutated)["reason"], "INVALID_PROJECTION_OR_BODY")

    def test_wrong_grant_and_receipt(self):
        other = DocumentGrant("synthetic-p", "b" * 40, self.grant.sources)
        self.assertEqual(self.call(grant=other)["reason"], "INVALID_PROJECTION_OR_BODY")
        row = json.loads(self.receipt)
        row["search"]["shown"] = True
        mutated = wire(row)
        self.assertEqual(self.call(receipt=mutated, receipt_sha256=sha(mutated))["reason"], "INVALID_PROJECTION_OR_BODY")

    def test_no_multifind_promotion(self):
        self.assertEqual(self.call(args=dict(path="doc.md", commit=self.grant.commit, find_many=["marker"]))["reason"], "UNSUPPORTED_SCOPE")

    def test_no_wrapping_or_multimodal_inference(self):
        for content in ("<untrusted>" + self.receipt.decode() + "</untrusted>",
                        [{"type": "text", "text": self.receipt.decode()}]):
            mutated = copy.deepcopy(self.body)
            mutated["messages"][-1]["content"] = content
            self.assertEqual(self.call(mutated)["reason"], "RECEIPT_NOT_REINJECTED_EXACTLY")


if __name__ == "__main__":
    print("PID", os.getpid(), flush=True)
    unittest.main(verbosity=2)
