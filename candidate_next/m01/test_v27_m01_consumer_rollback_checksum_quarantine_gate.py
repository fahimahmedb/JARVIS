"""Tests for M01 consumer rollback checksum quarantine gate."""
from __future__ import annotations
import json, pathlib, sys, tempfile, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from consumer_8f73b84c99a6 import Refusal, readback
from v27_m01_consumer_rollback_checksum_quarantine_gate import (
    QuarantineGate, gate_rollback, sha256_bytes, consumer_rollback_readback, journal_hmac)


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".json", delete=False)
        self.tmp.close(); self.journal = pathlib.Path(self.tmp.name); self.journal.unlink()
        self.ev = b'\xff\xfe\x00binary\xe9vidence'
        self.good = sha256_bytes(self.ev); self.bad = "0" * 64

    def tearDown(self):
        for p in (self.journal, self.journal.with_suffix(".tmp")):
            if p.exists(): p.unlink()

    def _resign(self, raw: dict) -> dict:
        raw.pop("_hmac", None)
        raw["_hmac"] = journal_hmac(raw)
        return raw

    def test_pass_on_match(self):
        g = QuarantineGate(self.journal)
        self.assertEqual(g.rollback("r1", self.ev, self.good)["status"], "PASSED")
        self.assertEqual(g.quarantine_count, 0)

    def test_quarantine_on_mismatch(self):
        g = QuarantineGate(self.journal)
        r = g.rollback("r1", self.ev, self.bad)
        self.assertEqual(r["status"], "QUARANTINED")
        self.assertEqual(g.quarantine_count, 1)
        self.assertEqual(g.receipt_count, 1)

    def test_retained_bytes_hash_matches_pre_rollback(self):
        g = QuarantineGate(self.journal); g.rollback("r1", self.ev, self.bad)
        self.assertEqual(sha256_bytes(g.quarantined["r1"]["original_bytes"]), self.good)

    def test_restart_recovery(self):
        QuarantineGate(self.journal).rollback("r1", self.ev, self.bad)
        g2 = QuarantineGate(self.journal)
        self.assertEqual(g2.quarantine_count, 1); self.assertIn("r1", g2.quarantined)
        self.assertEqual(g2.quarantined["r1"]["original_bytes"], self.ev)

    def test_replay_idempotent_vs_stable_ref(self):
        g = QuarantineGate(self.journal); g.rollback("r1", self.ev, self.bad)
        ref = json.dumps({"rollback_id": "r1", "actual_sha256": sha256_bytes(self.ev),
                          "expected_sha256": self.bad, "status": "QUARANTINED"}, sort_keys=True)
        self.assertEqual(json.dumps(g.restart_replay("r1"), sort_keys=True), ref)

    def test_replay_emits_exactly_one_receipt(self):
        g = QuarantineGate(self.journal); g.rollback("r1", self.ev, self.bad)
        g.restart_replay("r1"); g.restart_replay("r1")
        self.assertEqual(g.receipt_count, 1)

    def test_duplicate_different_evidence_rejected_without_overwrite(self):
        g = QuarantineGate(self.journal); g.rollback("r1", self.ev, self.bad)
        with self.assertRaises(Refusal) as c: g.rollback("r1", b"new", self.bad)
        self.assertIn("duplicate_quarantine", str(c.exception))
        self.assertEqual(g.quarantined["r1"]["original_bytes"], self.ev)
        self.assertEqual(g.quarantine_count, 1)

    def test_duplicate_identical_evidence_still_rejected_direct(self):
        g = QuarantineGate(self.journal); g.rollback("r1", self.ev, self.bad)
        with self.assertRaises(Refusal) as c: g.rollback("r1", self.ev, self.bad)
        self.assertIn("duplicate_quarantine", str(c.exception))
        self.assertEqual(g.quarantine_count, 1); self.assertEqual(g.receipt_count, 1)

    def test_corrupted_evidence_fails_closed(self):
        g = QuarantineGate(self.journal); g.rollback("r1", self.ev, self.bad)
        g._quarantine["r1"]["original_bytes"] = b"tampered"
        with self.assertRaises(Refusal) as c: g.restart_replay("r1")
        self.assertIn("evidence_corrupted", str(c.exception))

    def test_truncated_evidence_fails_closed(self):
        g = QuarantineGate(self.journal); g.rollback("r1", self.ev, self.bad)
        g._quarantine["r1"]["original_bytes"] = self.ev[:-1]
        with self.assertRaises(Refusal) as c: g.restart_replay("r1")
        self.assertIn("evidence_corrupted", str(c.exception))

    def test_journal_hmac_detects_tamper(self):
        QuarantineGate(self.journal).rollback("r1", self.ev, self.bad)
        raw = json.loads(self.journal.read_text()); raw["quarantine_count"] = 99
        self.journal.write_text(json.dumps(raw, sort_keys=True))
        with self.assertRaises(Refusal) as c: QuarantineGate(self.journal)
        self.assertIn("journal_unauthenticated", str(c.exception))

    def test_journal_corrupt_json(self):
        self.journal.write_text("NOT JSON{{{")
        with self.assertRaises(Refusal) as c: QuarantineGate(self.journal)
        self.assertIn("journal_corrupt", str(c.exception))

    def test_journal_non_object_root(self):
        self.journal.write_text("[1, 2, 3]")
        with self.assertRaises(Refusal) as c: QuarantineGate(self.journal)
        self.assertIn("journal_corrupt", str(c.exception))

    def test_receipts_missing_in_journal_raises(self):
        QuarantineGate(self.journal).rollback("r1", self.ev, self.bad)
        raw = json.loads(self.journal.read_text()); del raw["receipts"]
        self.journal.write_text(json.dumps(self._resign(raw), sort_keys=True))
        with self.assertRaises(Refusal) as c: QuarantineGate(self.journal)
        self.assertIn("journal_corrupt", str(c.exception))

    def test_consumer_readback_integration_idempotent(self):
        s1 = consumer_rollback_readback(self.journal, "r1", self.ev, self.bad)
        s2 = consumer_rollback_readback(self.journal, "r1", self.ev, self.bad)
        self.assertEqual(s1, s2)
        self.assertEqual(s1, readback(json.loads(s1)))
        self.assertEqual(QuarantineGate(self.journal).quarantine_count, 1)
        self.assertEqual(QuarantineGate(self.journal).receipt_count, 1)

    def test_consumer_readback_rejects_differing_evidence(self):
        consumer_rollback_readback(self.journal, "r1", self.ev, self.bad)
        with self.assertRaises(Refusal) as c:
            consumer_rollback_readback(self.journal, "r1", b"other", self.bad)
        self.assertIn("duplicate_quarantine", str(c.exception))
        g = QuarantineGate(self.journal)
        self.assertEqual(g.quarantined["r1"]["original_bytes"], self.ev)

    def test_consumer_readback_survives_restart(self):
        consumer_rollback_readback(self.journal, "r1", self.ev, self.bad)
        g = QuarantineGate(self.journal)
        self.assertEqual(g.quarantine_count, 1)
        self.assertEqual(g.restart_replay("r1")["status"], "QUARANTINED")

    def test_gate_rollback_wire_point(self):
        r = gate_rollback(self.journal, "r1", self.ev, self.bad)
        self.assertEqual(r["status"], "QUARANTINED")

    def test_no_journal_no_crash(self):
        self.assertEqual(QuarantineGate(None).rollback("r1", self.ev, self.bad)["status"], "QUARANTINED")

    def test_atomic_no_tmp_leftover(self):
        QuarantineGate(self.journal).rollback("r1", self.ev, self.bad)
        self.assertFalse(self.journal.with_suffix(".tmp").exists())

    def test_replay_missing_raises(self):
        with self.assertRaises(Refusal) as c: QuarantineGate(self.journal).restart_replay("x")
        self.assertIn("replay_not_found", str(c.exception))

    def test_empty_evidence_boundary(self):
        g = QuarantineGate(self.journal)
        empty = b""
        self.assertEqual(g.rollback("r1", empty, sha256_bytes(empty))["status"], "PASSED")
        self.assertEqual(g.quarantine_count, 0)


if __name__ == "__main__":
    unittest.main()
