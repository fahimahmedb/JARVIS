"""Tests for M01 to M06 rollback evidence retention handoff."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m01_m06_rollback_evidence_retention_handoff import (
    REASON_DIGEST_MISMATCH,
    REASON_DUPLICATE_REPLAY,
    REASON_EMPTY_EVIDENCE,
    REASON_MISSING_EVIDENCE,
    EvidenceStore,
    Refusal,
    m06_digest_readback,
    rollback_and_retain,
    sha256_text,
)


class TestNominal(unittest.TestCase):
    def test_rollback_retains_nonempty_evidence(self):
        store = EvidenceStore()
        digest = rollback_and_retain(store, "turn-1", {"action": "rollback", "seq": 1})
        self.assertTrue(store.has("turn-1"))
        self.assertEqual(len(digest), 64)
        self.assertEqual(store.record_count(), 1)

    def test_m06_readback_observes_unchanged(self):
        store = EvidenceStore()
        evidence = {"data": "abc", "step": 42}
        digest = rollback_and_retain(store, "turn-2", evidence)
        result = m06_digest_readback(store, "turn-2", digest)
        self.assertEqual(result["status"], "OBSERVED_UNCHANGED")
        self.assertEqual(result["digest"], digest)
        self.assertEqual(result["content"], evidence)

    def test_retry_content_also_unchanged(self):
        store = EvidenceStore()
        evidence = {"files": ["a.py", "b.py"], "deleted": True}
        digest = rollback_and_retain(store, "turn-3", evidence)
        r1 = m06_digest_readback(store, "turn-3", digest)
        r2 = m06_digest_readback(store, "turn-3", digest)
        self.assertEqual(r1["digest"], r2["digest"])
        self.assertEqual(r1["content"], r2["content"])
        self.assertEqual(r1["payload_sha256"], r2["payload_sha256"])
        self.assertEqual(r1["content"], evidence)

    def test_m01_consumer_then_m06_readback_integration(self):
        store = EvidenceStore()
        turn_id = "task_8f73b84c99a6"
        evidence = {"base_sha": "1647e294d4b8", "role": "M01", "rollback": "complete"}
        digest = rollback_and_retain(store, turn_id, evidence)
        readback_result = m06_digest_readback(store, turn_id, digest)
        self.assertEqual(readback_result["status"], "OBSERVED_UNCHANGED")
        self.assertEqual(readback_result["content"], evidence)
        self.assertEqual(store.record_count(), 1)

    def test_missing_evidence_count_drops_to_zero(self):
        """After retention, targeted missing-evidence count is 0."""
        store = EvidenceStore()
        turn_id = "turn-m06-check"
        self.assertFalse(store.has(turn_id))
        digest = rollback_and_retain(store, turn_id, {"x": 1})
        self.assertTrue(store.has(turn_id))
        result = store.readback(turn_id, digest)
        self.assertEqual(result["digest"], digest)
        self.assertEqual(store.record_count(), 1)


class TestNegative(unittest.TestCase):
    def test_missing_evidence_raises_refusal(self):
        store = EvidenceStore()
        with self.assertRaises(Refusal) as ctx:
            m06_digest_readback(store, "ghost", "a" * 64)
        self.assertEqual(ctx.exception.reason, REASON_MISSING_EVIDENCE)

    def test_digest_mismatch_raises_refusal(self):
        store = EvidenceStore()
        rollback_and_retain(store, "t", {"k": "v"})
        with self.assertRaises(Refusal) as ctx:
            m06_digest_readback(store, "t", "f" * 64)
        self.assertEqual(ctx.exception.reason, REASON_DIGEST_MISMATCH)

    def test_duplicate_replay_raises_refusal(self):
        store = EvidenceStore()
        rollback_and_retain(store, "dup", {"a": 1})
        with self.assertRaises(Refusal) as ctx:
            rollback_and_retain(store, "dup", {"a": 1})
        self.assertEqual(ctx.exception.reason, REASON_DUPLICATE_REPLAY)

    def test_duplicate_does_not_overwrite_digest(self):
        store = EvidenceStore()
        d1 = rollback_and_retain(store, "keep", {"orig": True})
        with self.assertRaises(Refusal) as ctx:
            rollback_and_retain(store, "keep", {"orig": False})
        self.assertEqual(ctx.exception.reason, REASON_DUPLICATE_REPLAY)
        self.assertEqual(store.record_count(), 1)
        rb = m06_digest_readback(store, "keep", d1)
        self.assertEqual(rb["content"], {"orig": True})

    def test_duplicate_count_stays_zero(self):
        store = EvidenceStore()
        rollback_and_retain(store, "x", {"v": 1})
        duplicates = 0
        for _ in range(5):
            try:
                rollback_and_retain(store, "x", {"v": 999})
            except Refusal as exc:
                if exc.reason == REASON_DUPLICATE_REPLAY:
                    duplicates += 1
        self.assertEqual(duplicates, 5)
        self.assertEqual(store.record_count(), 1)

    def test_empty_turn_id_raises(self):
        store = EvidenceStore()
        with self.assertRaises(Refusal) as ctx:
            rollback_and_retain(store, "", {"a": 1})
        self.assertEqual(ctx.exception.reason, REASON_EMPTY_EVIDENCE)

    def test_empty_evidence_raises(self):
        store = EvidenceStore()
        with self.assertRaises(Refusal) as ctx:
            rollback_and_retain(store, "t", {})
        self.assertEqual(ctx.exception.reason, REASON_EMPTY_EVIDENCE)

    def test_no_success_receipt_on_missing(self):
        store = EvidenceStore()
        try:
            m06_digest_readback(store, "nope", "a" * 64)
            self.fail("should have raised")
        except Refusal as exc:
            self.assertNotIn("OBSERVED", str(exc))


class TestBoundary(unittest.TestCase):
    def test_single_char_turn_id(self):
        store = EvidenceStore()
        d = rollback_and_retain(store, "x", {"v": 1})
        self.assertEqual(m06_digest_readback(store, "x", d)["status"], "OBSERVED_UNCHANGED")

    def test_unicode_evidence(self):
        store = EvidenceStore()
        d = rollback_and_retain(store, "u", {"emoji": "\u00e9\u00e8\u00ea"})
        self.assertEqual(len(d), 64)

    def test_large_evidence_payload(self):
        store = EvidenceStore()
        big = {"items": list(range(1000))}
        d = rollback_and_retain(store, "big", big)
        rb = m06_digest_readback(store, "big", d)
        self.assertEqual(rb["content"], big)


if __name__ == "__main__":
    unittest.main()
