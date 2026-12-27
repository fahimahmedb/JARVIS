import sys, pathlib, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import v27_m01_m03_release_readiness_conversation_s_6d01f0f as m03

NOW = 1_700_000_000.0


def _pass_receipt(now=NOW):
    return m03.make_receipt(m03.DECISION_PASS, "abc123", ["PRODUCT:F01", "PRODUCT:F02"], now=now)


class TestNominal(unittest.TestCase):
    def setUp(self):
        m03.reset_registry()

    def test_valid_receipt_starts_turn(self):
        r = _pass_receipt()
        result = m03.start_conversation_turn(r, "t1", "hello", now=NOW)
        self.assertEqual(result["status"], m03.DECISION_PASS)
        self.assertEqual(result["receipt_id"], r["receipt_id"])

    def test_receipt_id_in_turn_metadata(self):
        r = _pass_receipt()
        result = m03.start_conversation_turn(r, "t2", "hi", now=NOW)
        self.assertEqual(result["turn"]["receipt_id"], r["receipt_id"])
        self.assertEqual(result["turn"]["gate_sha256"], "abc123")

    def test_duplicate_turn_persistent_no_caller_state(self):
        r = _pass_receipt()
        m03.start_conversation_turn(r, "t3", "a", now=NOW)
        dup = m03.start_conversation_turn(r, "t3", "b", now=NOW)
        self.assertEqual(dup["status"], m03.ABSTAIN)
        self.assertEqual(dup["reason"], "duplicate_turn")


class TestNegative(unittest.TestCase):
    def setUp(self):
        m03.reset_registry()

    def test_missing_receipt_abstains(self):
        result = m03.start_conversation_turn(None, "t4", "hello", now=NOW)
        self.assertEqual(result["status"], m03.ABSTAIN)
        self.assertEqual(result["reason"], "receipt_missing")

    def test_failed_decision_blocks(self):
        r = m03.make_receipt(m03.DECISION_FAIL, "x", [], now=NOW)
        result = m03.start_conversation_turn(r, "t5", "hello", now=NOW)
        self.assertEqual(result["status"], m03.ABSTAIN)
        self.assertEqual(result["reason"], "receipt_decision_fail")

    def test_stale_receipt_blocks(self):
        r = _pass_receipt(now=NOW)
        result = m03.start_conversation_turn(r, "t6", "hello", now=NOW + 400)
        self.assertEqual(result["status"], m03.ABSTAIN)
        self.assertEqual(result["reason"], "receipt_stale")

    def test_tampered_receipt_blocks(self):
        r = _pass_receipt()
        r["decision"] = m03.DECISION_FAIL
        result = m03.start_conversation_turn(r, "t7", "hello", now=NOW)
        self.assertEqual(result["status"], m03.ABSTAIN)
        self.assertEqual(result["reason"], "receipt_integrity")

    def test_duplicate_after_blocked_readiness_zero_turn(self):
        started_before = set(m03._started_turns)
        m03.start_conversation_turn(None, "t8", "a", now=NOW)
        m03.start_conversation_turn(None, "t8", "b", now=NOW)
        self.assertEqual(m03._started_turns, started_before)

    def test_blocked_readiness_does_not_mutate_receipt(self):
        r = _pass_receipt(now=NOW)
        snapshot = dict(r)
        m03.start_conversation_turn(None, "t9", "a", now=NOW)
        self.assertEqual(r, snapshot)


class TestBoundary(unittest.TestCase):
    def setUp(self):
        m03.reset_registry()

    def test_at_expiry_is_stale(self):
        r = _pass_receipt(now=NOW)
        result = m03.start_conversation_turn(r, "tb", "x", now=NOW + 300.0)
        self.assertEqual(result["status"], m03.ABSTAIN)

    def test_just_before_expiry_is_valid(self):
        r = _pass_receipt(now=NOW)
        result = m03.start_conversation_turn(r, "tc", "x", now=NOW + 299.999)
        self.assertEqual(result["status"], m03.DECISION_PASS)


if __name__ == "__main__":
    unittest.main()
