import sys, pathlib, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import v27_dropin_guard_rollback_reconcile_idempotency_gate as gate


class TestNominal(unittest.TestCase):
    def setUp(self):
        self.s = gate.initial_state()
        gate.activate_guard(self.s, "L1", "N1", 100.0)
        self.receipt = {"ready": True, "gate_sha256": "abc"}
        self.digest = gate.compute_evidence_digest("r1", self.receipt)

    def test_commit_once(self):
        r = gate.reconcile_release(self.s, "r1", self.receipt, self.digest, 101.0)
        self.assertEqual(r["status"], gate.STATUS_COMMITTED)
        self.assertTrue(r["changed"])
        self.assertEqual(self.s["releases"]["r1"]["evidence_digest"], self.digest)

    def test_idempotent_replay(self):
        gate.reconcile_release(self.s, "r1", self.receipt, self.digest, 101.0)
        r2 = gate.reconcile_release(self.s, "r1", self.receipt, self.digest, 102.0)
        self.assertEqual(r2["status"], gate.STATUS_IDEMPOTENT)
        self.assertFalse(r2["changed"])
        self.assertEqual(r2["digest"], self.digest)

    def test_rollback_then_recommit(self):
        gate.reconcile_release(self.s, "r1", self.receipt, self.digest, 101.0)
        rb = gate.rollback_release(self.s, "r1", self.digest)
        self.assertEqual(rb["status"], gate.STATUS_ROLLED_BACK)
        self.assertNotIn("r1", self.s["releases"])


class TestBoundary(unittest.TestCase):
    def test_lease_expires(self):
        s = gate.initial_state()
        gate.activate_guard(s, "L1", "N1", 100.0)
        d = gate.compute_evidence_digest("r1", {"x": 1})
        r = gate.reconcile_release(s, "r1", {"x": 1}, d, 100.0 + gate.LEASE_TTL + 1)
        self.assertEqual(r["status"], gate.STATUS_REFUSED)
        self.assertEqual(r["reason"], gate.REASON_STALE_LEASE)

    def test_no_guard_activated(self):
        s = gate.initial_state()
        d = gate.compute_evidence_digest("r1", {"x": 1})
        r = gate.reconcile_release(s, "r1", {"x": 1}, d, 50.0)
        self.assertEqual(r["reason"], gate.REASON_STALE_LEASE)


class TestNegative(unittest.TestCase):
    def setUp(self):
        self.s = gate.initial_state()
        gate.activate_guard(self.s, "L1", "N1", 100.0)
        self.receipt = {"ready": True}
        self.digest = gate.compute_evidence_digest("r1", self.receipt)

    def test_missing_digest_refused(self):
        r = gate.reconcile_release(self.s, "r1", self.receipt, "", 101.0)
        self.assertEqual(r["status"], gate.STATUS_REFUSED)
        self.assertEqual(r["reason"], gate.REASON_MISSING_EVIDENCE)

    def test_mismatched_digest_refused(self):
        r = gate.reconcile_release(self.s, "r1", self.receipt, "bad", 101.0)
        self.assertEqual(r["reason"], gate.REASON_MISMATCH_EVIDENCE)
        self.assertNotIn("r1", self.s["releases"])

    def test_duplicate_lease_rejected(self):
        r = gate.activate_guard(self.s, "L1", "N2", 101.0)
        self.assertEqual(r["status"], gate.STATUS_REFUSED)
        self.assertEqual(r["reason"], gate.REASON_DUPLICATE_LEASE)

    def test_stale_lease_different_id_rejected(self):
        r = gate.activate_guard(self.s, "L2", "N2", 101.0)
        self.assertEqual(r["reason"], gate.REASON_STALE_LEASE)

    def test_rollback_wrong_digest(self):
        gate.reconcile_release(self.s, "r1", self.receipt, self.digest, 101.0)
        rb = gate.rollback_release(self.s, "r1", "wrong")
        self.assertEqual(rb["reason"], gate.REASON_MISMATCH_EVIDENCE)
        self.assertIn("r1", self.s["releases"])
