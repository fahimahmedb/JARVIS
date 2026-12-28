"""Tests for M04 rollback evidence negative boundary with integration."""
import sys
import pathlib
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from v27_m04_rollback_evidence_negative_boundary import (
    RollbackAction, RollbackEvidenceBoundary, RollbackEvidenceIntegration,
    EvidenceOmissionError, EvidenceIntegrityError, EvidenceDuplicateError,
    RollbackExecutionError, ToolRollbackPort, rollback_with_evidence_gate,
)


class _FakeTool:
    def __init__(self, tool_id: str, rollback_ok: bool = True):
        self.tool_id = tool_id
        self._rollback_ok = rollback_ok
        self._called_with: list[str] = []

    def rollback(self, scope: str) -> bool:
        self._called_with.append(scope)
        return self._rollback_ok


class TestNominal(unittest.TestCase):
    def setUp(self):
        self.integration = RollbackEvidenceIntegration("sess-1")

    def test_scoped_rollback_retains_evidence(self):
        tool = _FakeTool("deploy-chat")
        rec = self.integration.execute_scoped_rollback(tool, "prod")
        self.assertEqual(rec.action.tool_id, "deploy-chat")
        self.assertEqual(self.integration.rollback_count, 1)

    def test_evidence_gates_before_execution(self):
        tool = _FakeTool("deploy-chat", rollback_ok=True)
        self.integration.execute_scoped_rollback(tool, "prod")
        self.assertEqual(tool._called_with, ["prod"])

    def test_rollback_false_raises_execution_error(self):
        tool = _FakeTool("bad", rollback_ok=False)
        with self.assertRaises(RollbackExecutionError):
            self.integration.execute_scoped_rollback(tool, "x")
        # Evidence must NOT be retained on failure
        self.assertEqual(self.integration.rollback_count, 0)

    def test_verify_retained_evidence(self):
        tool = _FakeTool("w")
        rec = self.integration.execute_scoped_rollback(tool, "staging")
        self.assertTrue(self.integration.verify(rec.evidence_hash))

    def test_legacy_gate_still_works(self):
        b = RollbackEvidenceBoundary()
        rec = rollback_with_evidence_gate(b, "t", "s", "api")
        self.assertTrue(b.verify_evidence(rec.evidence_hash, "s"))

    def test_tool_conforms_to_port(self):
        self.assertIsInstance(_FakeTool("x"), ToolRollbackPort)

    def test_compensation_idempotent(self):
        b = RollbackEvidenceBoundary()
        a = RollbackAction(tool_id="t", session_id="s", scope="k")
        a.evidence_hash = a.compute_evidence()
        b.submit_rollback(a)
        self.assertTrue(b.compensate(a.evidence_hash))
        self.assertFalse(b.compensate(a.evidence_hash))
        self.assertEqual(b.get_rollback_count(), 0)


class TestNegative(unittest.TestCase):
    def setUp(self):
        self.integration = RollbackEvidenceIntegration("sess-A")

    def test_empty_scope_rejected(self):
        tool = _FakeTool("t")
        with self.assertRaises(EvidenceOmissionError):
            self.integration.execute_scoped_rollback(tool, "")

    def test_empty_session_rejected_at_init(self):
        with self.assertRaises(EvidenceOmissionError):
            RollbackEvidenceIntegration("")

    def test_forged_hash_rejected(self):
        b = RollbackEvidenceBoundary()
        action = RollbackAction(tool_id="x", session_id="s", scope="k")
        action.evidence_hash = "bad_hash_value"
        with self.assertRaises(EvidenceIntegrityError):
            b.submit_rollback(action)

    def test_omitted_evidence_rejected(self):
        b = RollbackEvidenceBoundary()
        action = RollbackAction(tool_id="x", session_id="s", scope="k")
        with self.assertRaises(EvidenceOmissionError):
            b.submit_rollback(action)

    def test_duplicate_rejected(self):
        b = RollbackEvidenceBoundary()
        action = RollbackAction(tool_id="d", session_id="s", scope="k")
        action.evidence_hash = action.compute_evidence()
        b.submit_rollback(action)
        with self.assertRaises(EvidenceDuplicateError):
            b.submit_rollback(action)

    def test_cross_session_replay_blocked(self):
        b = RollbackEvidenceBoundary()
        action = RollbackAction(tool_id="t", session_id="orig", scope="run")
        action.evidence_hash = action.compute_evidence()
        b.submit_rollback(action)
        replay = RollbackAction(tool_id="t", session_id="evil", scope="run")
        replay.evidence_hash = action.evidence_hash
        self.assertFalse(b.attempt_cross_session_replay(replay))

    def test_empty_session_boundary_rejects(self):
        b = RollbackEvidenceBoundary()
        action = RollbackAction(tool_id="t", session_id="", scope="k")
        action.evidence_hash = action.compute_evidence()
        with self.assertRaises(EvidenceOmissionError):
            b.submit_rollback(action)

    def test_empty_scope_boundary_rejects(self):
        b = RollbackEvidenceBoundary()
        action = RollbackAction(tool_id="t", session_id="s", scope="")
        action.evidence_hash = action.compute_evidence()
        with self.assertRaises(EvidenceOmissionError):
            b.submit_rollback(action)

    def test_validate_does_not_mutate_store(self):
        b = RollbackEvidenceBoundary()
        action = RollbackAction(tool_id="t", session_id="s", scope="k")
        action.evidence_hash = action.compute_evidence()
        b.validate(action)
        self.assertEqual(b.get_rollback_count(), 0)


class TestRegression(unittest.TestCase):
    def test_gap_detects_missing(self):
        b = RollbackEvidenceBoundary()
        a1 = RollbackAction(tool_id="a", session_id="s", scope="x")
        a1.evidence_hash = a1.compute_evidence()
        b.submit_rollback(a1)
        a2 = RollbackAction(tool_id="b", session_id="s", scope="y")
        a3 = RollbackAction(tool_id="c", session_id="s", scope="z")
        a3.evidence_hash = "ffffffffffffffff"
        self.assertEqual(b.measure_evidence_gap([a1, a2, a3]), 2)

    def test_integration_gap_count(self):
        integ = RollbackEvidenceIntegration("s")
        integ.execute_scoped_rollback(_FakeTool("t"), "ok")
        missing = RollbackAction(tool_id="ghost", session_id="s", scope="gone")
        missing.evidence_hash = "nothere0000000"
        self.assertEqual(integ.gap_count([missing]), 1)

    def test_empty_list_zero_gap(self):
        self.assertEqual(RollbackEvidenceBoundary().measure_evidence_gap([]), 0)

    def test_multiple_rollbacks_accumulate(self):
        integ = RollbackEvidenceIntegration("multi")
        for scope in ("a", "b", "c"):
            integ.execute_scoped_rollback(_FakeTool(f"t{scope}"), scope)
        self.assertEqual(integ.rollback_count, 3)

    def test_different_sessions_independent(self):
        i1 = RollbackEvidenceIntegration("sess1")
        i2 = RollbackEvidenceIntegration("sess2")
        i1.execute_scoped_rollback(_FakeTool("t"), "x")
        i2.execute_scoped_rollback(_FakeTool("t"), "x")
        self.assertEqual(i1.rollback_count, 1)
        self.assertEqual(i2.rollback_count, 1)


if __name__ == "__main__":
    unittest.main()
