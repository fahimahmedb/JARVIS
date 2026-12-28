import sys, pathlib, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_m01_m06_activation_denial_rollback_evide_6d6441b import (
    ActivationDenialRollback, RollbackEvidence, RollbackStore,
    BoundedRefusal, M06RecetteAdapter, on_activation_denied
)


class TestDetection(unittest.TestCase):
    def setUp(self):
        self.rb = ActivationDenialRollback()

    def test_denial(self):
        self.assertEqual(self.rb.detect_denial({"status": "denied", "reason": "quota"}), "quota")

    def test_no_denial(self):
        self.assertIsNone(self.rb.detect_denial({"status": "ok"}))

    def test_malformed(self):
        self.assertEqual(self.rb.detect_denial(None), "malformed_activation_response")

    def test_denial_no_reason(self):
        self.assertEqual(self.rb.detect_denial({"status": "denied"}), "unknown_denial")


class TestIdempotency(unittest.TestCase):
    def setUp(self):
        self.rb = ActivationDenialRollback()

    def test_same_reason_returns_existing(self):
        ev1 = self.rb.execute_rollback("s1", "dup", {"x": 1})
        ev2 = self.rb.execute_rollback("s1", "dup", {"x": 2})
        self.assertIs(ev1, ev2)

    def test_different_reasons(self):
        self.rb.execute_rollback("s1", "a", {"v": 1})
        self.rb.execute_rollback("s1", "b", {"v": 2})
        self.assertEqual(len(self.rb._store.retrieve("s1")), 2)

    def test_store_based_idempotency_no_inmemory_set(self):
        # Seed the shared store through the first instance.
        self.rb.execute_rollback("s1", "a", {"v": 1})
        rb2 = ActivationDenialRollback(store=self.rb._store)
        ev = rb2.execute_rollback("s1", "a", {"v": 99})
        self.assertEqual(ev.payload, {"v": 1})
        self.assertEqual(len(self.rb._store.retrieve("s1")), 1)
        self.assertTrue(ev.verify())


class TestHandoffIdempotency(unittest.TestCase):
    def setUp(self):
        self.rb = ActivationDenialRollback()

    def test_repeated_handoff_no_duplicate(self):
        self.rb.execute_rollback("s2", "r", {"v": 1})
        r1 = self.rb.handoff_to_m06("s2")
        r2 = self.rb.handoff_to_m06("s2")
        self.assertEqual(r1["accepted"], 1)
        self.assertEqual(r2["accepted"], 0)
        self.assertEqual(len(self.rb.m06_received), 1)

    def test_missing_evidence(self):
        with self.assertRaises(BoundedRefusal):
            self.rb.handoff_to_m06("ghost")

    def test_tampered_evidence(self):
        ev = self.rb.execute_rollback("s3", "x", {"d": 1})
        ev.payload = {"d": 999}
        with self.assertRaises(BoundedRefusal):
            self.rb.handoff_to_m06("s3")

    def test_empty_reason_refusal(self):
        with self.assertRaises(BoundedRefusal):
            self.rb.execute_rollback("s1", "", {})

    def test_empty_evidence_refusal(self):
        adapter = M06RecetteAdapter()
        with self.assertRaises(BoundedRefusal):
            adapter.receive([])


class TestSessionIsolation(unittest.TestCase):
    def setUp(self):
        self.rb = ActivationDenialRollback()

    def test_cross_session(self):
        self.rb.execute_rollback("a", "r1", {"s": 1})
        self.rb.execute_rollback("b", "r2", {"s": 2})
        with self.assertRaises(BoundedRefusal):
            self.rb.handoff_to_m06("c")

    def test_empty_session_id(self):
        with self.assertRaises(BoundedRefusal):
            self.rb.execute_rollback("", "r", {})

    def test_clear_session(self):
        self.rb.execute_rollback("z", "r", {"s": 1})
        self.rb._store.clear("z")
        with self.assertRaises(BoundedRefusal):
            self.rb.handoff_to_m06("z")
        self.assertEqual(self.rb._store.session_count, 0)


class TestIntegration(unittest.TestCase):
    def test_full_journey(self):
        rb = ActivationDenialRollback()
        result = on_activation_denied("j1", {"status": "denied", "reason": "auth"}, {"m": 3}, rb)
        self.assertEqual(result["accepted"], 1)
        self.assertEqual(len(rb.m06_received), 1)

    def test_no_denial(self):
        rb = ActivationDenialRollback()
        r = on_activation_denied("j2", {"status": "ok"}, {}, rb)
        self.assertEqual(r["status"], "no_denial")

    def test_repeated_denial_no_leak(self):
        rb = ActivationDenialRollback()
        on_activation_denied("j3", {"status": "denied", "reason": "x"}, {"p": 1}, rb)
        on_activation_denied("j3", {"status": "denied", "reason": "x"}, {"p": 2}, rb)
        self.assertEqual(len(rb.m06_received), 1)

    def test_tampered_then_handoff_blocked(self):
        rb = ActivationDenialRollback()
        ev = rb.execute_rollback("j4", "auth", {"m": 1})
        ev.state_checksum = "0000000000000000"
        with self.assertRaises(BoundedRefusal):
            on_activation_denied("j4", {"status": "denied", "reason": "auth"}, {"m": 1}, rb)
        self.assertEqual(len(rb.m06_received), 0)


class TestRegressionMetric(unittest.TestCase):
    def test_metric_structure(self):
        rb = ActivationDenialRollback()
        rb.execute_rollback("r1", "t", {"a": 1})
        rb.handoff_to_m06("r1")
        m = rb.regression_metric
        self.assertEqual(m["sessions"], 1)
        self.assertEqual(m["evidence"], 1)
        self.assertEqual(m["m06_total"], 1)
        self.assertEqual(m["m06_sessions"], 1)


if __name__ == "__main__":
    unittest.main()
