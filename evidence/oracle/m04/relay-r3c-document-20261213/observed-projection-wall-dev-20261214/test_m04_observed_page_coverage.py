"""Discriminating DEV composition; no runtime, network, reference or model."""
import copy
import hashlib
import json
import os
import sys
import unittest
from jarvis.hermes_document import TOOL_NAME, _checked_projection, document_result
from jarvis.memory import DocumentGrant, pinned_document_from_bytes, verify_document_pages
from m04_observed_projection import observe_document_projection
from m04_observed_page_coverage import observed_page_coverage


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def wire(row):
    return json.dumps(row, ensure_ascii=False, separators=(",", ":")).encode()


def blob(raw):
    return hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()


class Coverage(unittest.TestCase):
    def setUp(self):
        self.path = "docs/fixture.md"
        self.raw = b"x" * 16382 + "€".encode() + b"\nPRIVATE_FIXTURE_TAIL\n"
        self.other = b"unrelated"
        self.grant = DocumentGrant("fixture", "1" * 40,
                                   ((self.path, blob(self.raw)), ("other.md", blob(self.other))))
        self.docs = {p: pinned_document_from_bytes(self.grant, p, oid, raw)
                     for (p, oid), raw in zip(self.grant.sources, (self.raw, self.other))}
        self.exchange = ("mission", "run", "attempt", "scope", "body-A")
        self.items = [self.item(self.path, 0, "p0"), self.item(self.path, 1, "p1")]
        self.assertEqual(len(self.docs[self.path].segments), 2)

    def item(self, path, index, cid, **change):
        args = {"path": path, "commit": self.grant.commit, "index": index}
        row = document_result(self.grant, args, lambda g,p: self.docs[p], lambda: True)
        row.update(change)
        receipt = _checked_projection(self.grant, args, row).encode()
        return dict(args=args, call_id=cid, receipt=receipt, receipt_sha256=sha(receipt),
                    receipt_exchange=self.exchange, provenance_confirmed=True)

    def body(self, items, *, prefix=()):
        return {"messages": [*prefix, {"role": "assistant", "tool_calls": [
                    {"id": i["call_id"], "type": "function", "function": {"name": TOOL_NAME,
                     "arguments": wire(i["args"]).decode()}} for i in items]},
                    *[{"role": "tool", "tool_call_id": i["call_id"],
                       "content": i["receipt"].decode()} for i in items]]}

    def check(self, items, body, **change):
        raw = wire(body)
        opts = dict(grant=self.grant, path=self.path, body=raw, body_sha256=sha(raw),
                    expected_exchange=self.exchange, body_exchange=self.exchange,
                    body_provenance_confirmed=True, receipts=items)
        opts.update(change)
        return observed_page_coverage(**opts)

    def one(self, item, body):
        raw = wire(body)
        return observe_document_projection(grant=self.grant, body=raw, body_sha256=sha(raw),
                    expected_exchange=self.exchange, body_exchange=self.exchange, **item)

    def expect_unknown(self, result, reason):
        self.assertEqual(result, {"status": "UNKNOWN", "reason": reason,
                         "delivery": "UNKNOWN", "interpretation": "UNKNOWN",
                         "authority_granted": False})

    def expect_complete(self, result, raw, count):
        self.assertEqual(result, {"status": "COMPLETE_PINNED_BYTES_IN_OBSERVED_FINAL_BATCH",
                         "page_count": count, "source_bytes": len(raw), "source_blob": blob(raw),
                         "delivery": "UNKNOWN", "interpretation": "UNKNOWN",
                         "authority_granted": False})
        self.assertNotIn("PRIVATE_FIXTURE_TAIL", json.dumps(result))

    def test_complete_reconstructs_source_order_not_call_order(self):
        # Calls and supplied receipts are reversed; reconstruction by page index.
        ordered = self.items[::-1]
        other = self.item("other.md", 0, "other")
        self.expect_complete(self.check(ordered, self.body([ordered[0], other, ordered[1]])),
                             self.raw, 2)

    def test_union_of_separate_bodies_is_not_one_observed_batch(self):
        a, b = [self.body([i]) for i in self.items]
        for item, body in zip(self.items, (a, b)):
            self.assertEqual(self.one(item, body)["status"], "EXACT_PROJECTION_IN_OBSERVED_OUTBOUND")
        # Both genuine pages individually reconstruct; that is not outbound coverage.
        pages = [json.loads(i["receipt"]) for i in self.items]
        self.assertEqual(verify_document_pages(self.grant, self.path, pages), self.docs[self.path])
        self.expect_unknown(self.check(self.items, b), "PAGE_OBSERVATION_UNKNOWN")
        print("COUNTEREXAMPLE_INDIVIDUAL_EXACT_AND_BLOB_VALID_BUT_NO_SINGLE_BATCH", flush=True)

    def test_old_history_cannot_be_promoted_to_current_batch(self):
        prior = self.body([self.items[0]])["messages"]
        current = self.body([self.items[1]], prefix=prior)
        self.expect_unknown(self.check(self.items, current), "PAGE_OBSERVATION_UNKNOWN")

    def test_shape_valid_forgery_not_complete_pinned_blob(self):
        # Deliberately forged content has the correct page length and its own
        # segment hash, but still claims the original complete blob/SHA256.
        row = json.loads(self.items[1]["receipt"])
        altered = row["text"].replace("PRIVATE", "ALTERED")
        self.assertNotEqual(altered, row["text"])
        forged = self.item(self.path, 1, "p1", text=altered,
                           segment_sha256=sha(altered.encode()))
        items = [self.items[0], forged]
        body = self.body(items)
        for item in items:
            self.assertEqual(self.one(item, body)["status"], "EXACT_PROJECTION_IN_OBSERVED_OUTBOUND")
        self.expect_unknown(self.check(items, body), "COVERAGE_NOT_VERIFIED")
        print("COUNTEREXAMPLE_SHAPE_AND_EXACT_CAPTURE_NOT_FULL_BLOB_IDENTITY", flush=True)

    def test_preview_partial_and_missing_receipt_not_complete(self):
        body = self.body(self.items)
        body["messages"][-1]["content"] = "preview only"
        self.expect_unknown(self.check(self.items, body), "PAGE_OBSERVATION_UNKNOWN")
        self.expect_unknown(self.check(self.items[:1], body), "COVERAGE_NOT_VERIFIED")

    def test_duplicate_index_and_other_path_not_counted(self):
        duplicate = self.item(self.path, 0, "p0b")
        items = [self.items[0], duplicate]
        self.expect_unknown(self.check(items, self.body(items)), "DUPLICATE_PAGE_INDEX")
        items = [self.items[0], self.item("other.md", 0, "other")]
        self.expect_unknown(self.check(items, self.body(items)), "PAGE_SCOPE_MISMATCH")

    def test_unknown_provenance_pin_and_exchange(self):
        body = self.body(self.items)
        self.expect_unknown(self.check(self.items, body, body_provenance_confirmed=1), "BODY_PROVENANCE_UNKNOWN")
        self.expect_unknown(self.check(self.items, body, body_sha256="0" * 64), "PAGE_OBSERVATION_UNKNOWN")
        stale = copy.deepcopy(self.items)
        stale[0]["receipt_exchange"] = (*self.exchange[:-1], "body-B")
        self.expect_unknown(self.check(stale, body), "PAGE_OBSERVATION_UNKNOWN")
        stale = copy.deepcopy(self.items)
        stale[0]["provenance_confirmed"] = False
        self.expect_unknown(self.check(stale, body), "PAGE_OBSERVATION_UNKNOWN")

    def test_empty_blob_has_one_explicit_empty_page(self):
        self.raw = b""
        self.grant = DocumentGrant("fixture", "1" * 40, ((self.path, blob(self.raw)),))
        self.docs = {self.path: pinned_document_from_bytes(self.grant, self.path, blob(self.raw), self.raw)}
        items = [self.item(self.path, 0, "empty")]
        self.expect_complete(self.check(items, self.body(items)), b"", 1)
        self.expect_unknown(self.check([], self.body(items)), "COVERAGE_INPUT_INVALID")


if __name__ == "__main__":
    print("PRIMARY_PID", os.getpid(), "PYTHON", sys.version.split()[0], flush=True)
    unittest.main(verbosity=2)
