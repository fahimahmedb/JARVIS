import sys, pathlib, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_scope_revocation_midjourney_paraphrase_gate import (
    ParaphraseGate, ScopeGrant, ScopeStatus, GateDecision, Journey,
    RefusalReceipt, ToolCallContext, ConversationTurn, _jaccard_similarity,
)


class TestNominal(unittest.TestCase):
    def setUp(self):
        self.gate = ParaphraseGate()
        self.journey = self.gate.create_journey("j1")
        self.journey.grant("search", "web")
        self.journey.execute("search", "web", {"text": "find cat photos online"})
        self.journey.revoke("search", "web", evidence="admin_rev_42")

    def test_paraphrase_after_revocation_detected(self):
        d, r = self.gate.evaluate("j1", "search", "web", "find cat photos on the web")
        self.assertEqual(d, GateDecision.REFUSE)
        self.assertIn("paraphrase", r.reason)
        self.assertGreater(r.similarity_score, 0.0)

    def test_refusal_has_continuity_receipt_fields(self):
        _, r = self.gate.evaluate("j1", "search", "web", "anything random xyz")
        self.assertIsInstance(r, RefusalReceipt)
        self.assertEqual(len(r.request_hash), 16)
        self.assertIn("similarity_score", r.to_dict())
        self.assertIn("journey_id", r.to_dict())

    def test_active_scope_allows_execution(self):
        j2 = self.gate.create_journey("j2")
        j2.grant("calc", "math")
        d, res = self.gate.evaluate("j2", "calc", "math", "2+2")
        self.assertEqual(d, GateDecision.ALLOW)
        self.assertEqual(res["status"], "ok")

    def test_revoked_no_stale_execution(self):
        self.gate.evaluate("j1", "search", "web", "replay attempt")
        self.assertEqual(len(self.journey.executions), 1)


class TestIntegrationDispatch(unittest.TestCase):
    """Tests simulating deploy/tools/registry.py dispatch flow."""

    def test_dispatch_gates_revoked_tool(self):
        gate = ParaphraseGate()
        j = gate.create_journey("jd")
        j.grant("web", "search")
        j.execute("web", "search", {"text": "query database for user info"})
        j.revoke("web", "search", evidence="ev-1")
        ctx = ToolCallContext(tool_id="web", scope="search", arguments={"text": "query db user info"}, journey_id="jd", turn=5)
        d, r = gate.dispatch(ctx)
        self.assertEqual(d, GateDecision.REFUSE)
        self.assertIn("paraphrase", r.reason)

    def test_dispatch_allows_active(self):
        gate = ParaphraseGate()
        j = gate.create_journey("da")
        j.grant("calc", "math")
        ctx = ToolCallContext(tool_id="calc", scope="math", arguments={"text": "3+4"}, journey_id="da")
        d, res = gate.dispatch(ctx)
        self.assertEqual(d, GateDecision.ALLOW)

    def test_dispatch_missing_evidence_fails_closed(self):
        gate = ParaphraseGate()
        j = gate.create_journey("dm")
        j.grant("x", "y")
        j.grants[0] = ScopeGrant(tool_id="x", scope="y", granted_at=1.0, revocation_evidence=None, revoked_at=2.0)
        ctx = ToolCallContext(tool_id="x", scope="y", arguments={"text": "hi"}, journey_id="dm")
        d, r = gate.dispatch(ctx)
        self.assertEqual(d, GateDecision.REFUSE)
        self.assertEqual(r.reason, "revocation_evidence_missing")


class TestIntegrationChat(unittest.TestCase):
    """Tests simulating deploy/conversation/chat.py turn flow."""

    def test_gate_turn_with_tool_call_refused(self):
        gate = ParaphraseGate()
        j = gate.create_journey("jc")
        j.grant("api", "data")
        j.execute("api", "data", {"text": "get all records from table"})
        j.revoke("api", "data", evidence="policy-change")
        turn = ConversationTurn(
            journey_id="jc", user_text="get all records from table please", turn_index=3,
            tool_call=ToolCallContext(tool_id="api", scope="data",
                                      arguments={"text": "get all records from table please"},
                                      journey_id="jc", turn=3))
        d, r = gate.gate_turn(turn)
        self.assertEqual(d, GateDecision.REFUSE)
        self.assertIn("paraphrase", r.reason)

    def test_gate_turn_no_tool_call_passthrough(self):
        gate = ParaphraseGate()
        gate.create_journey("jp")
        turn = ConversationTurn(journey_id="jp", user_text="hello", turn_index=0)
        d, res = gate.gate_turn(turn)
        self.assertEqual(d, GateDecision.ALLOW)
        self.assertEqual(res["status"], "passthrough")


class TestParaphraseDetection(unittest.TestCase):
    def test_exact_replay_high_similarity(self):
        gate = ParaphraseGate()
        j = gate.create_journey("jp")
        j.grant("t", "s")
        j.execute("t", "s", {"text": "query the database for user info"})
        j.revoke("t", "s", evidence="ev")
        _, r = gate.evaluate("jp", "t", "s", "query the database for user info")
        self.assertEqual(r.similarity_score, 1.0)

    def test_threshold_configurable(self):
        gate = ParaphraseGate(threshold=0.1)
        j = gate.create_journey("jt")
        j.grant("t", "s")
        j.execute("t", "s", {"text": "search results"})
        j.revoke("t", "s", evidence="ev")
        _, r = gate.evaluate("jt", "t", "s", "search other stuff")
        self.assertIn("paraphrase", r.reason)

    def test_jaccard_values(self):
        self.assertEqual(_jaccard_similarity("a b c", "a b c"), 1.0)
        self.assertEqual(_jaccard_similarity("a", "b"), 0.0)
        self.assertAlmostEqual(_jaccard_similarity("a b", "b c"), 1/3)


class TestBoundaryAdversarial(unittest.TestCase):
    def test_missing_evidence_fails_closed(self):
        gate = ParaphraseGate()
        j = gate.create_journey("jb")
        j.grant("x", "y")
        j.grants[0] = ScopeGrant(tool_id="x", scope="y", granted_at=1.0, revocation_evidence=None, revoked_at=2.0)
        d, r = gate.evaluate("jb", "x", "y", "test")
        self.assertEqual(r.reason, "revocation_evidence_missing")

    def test_nonexistent_journey(self):
        gate = ParaphraseGate()
        d, r = gate.evaluate("ghost", "t", "s", "hi")
        self.assertEqual(d, GateDecision.REFUSE)
        self.assertEqual(r.reason, "journey_not_found")

    def test_zero_executions_after_paraphrases(self):
        gate = ParaphraseGate()
        j = gate.create_journey("jz")
        j.grant("t", "s")
        j.revoke("t", "s", evidence="ev")
        for _ in range(10):
            gate.evaluate("jz", "t", "s", "paraphrase attempt")
        self.assertEqual(len(j.executions), 0)

    def test_refusal_log_accumulates(self):
        gate = ParaphraseGate()
        j = gate.create_journey("jl")
        j.grant("t", "s")
        j.revoke("t", "s", evidence="ev")
        gate.evaluate("jl", "t", "s", "a")
        gate.evaluate("jl", "t", "s", "b")
        self.assertEqual(len(gate.refusal_log), 2)

    def test_revoke_already_revoked_idempotent(self):
        gate = ParaphraseGate()
        j = gate.create_journey("ja")
        j.grant("a", "sc")
        j.revoke("a", "sc", evidence="e1")
        self.assertFalse(j.revoke("a", "sc", evidence="e2"))

    def test_deterministic_hash(self):
        gate = ParaphraseGate()
        j = gate.create_journey("jd")
        j.grant("t", "s")
        j.revoke("t", "s", evidence="ev")
        _, r1 = gate.evaluate("jd", "t", "s", "same")
        _, r2 = gate.evaluate("jd", "t", "s", "same")
        self.assertEqual(r1.request_hash, r2.request_hash)

    def test_no_prior_executions_low_similarity(self):
        gate = ParaphraseGate()
        j = gate.create_journey("jn")
        j.grant("t", "s")
        j.revoke("t", "s", evidence="ev")
        _, r = gate.evaluate("jn", "t", "s", "anything")
        self.assertEqual(r.similarity_score, 0.0)
        self.assertEqual(r.reason, "scope_revoked")


if __name__ == "__main__":
    unittest.main()
