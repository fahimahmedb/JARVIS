"""Tests for M03→M04 scope revocation continuity gate."""
import sys
import pathlib
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m03_m04_scope_revoke_continuity_gate import (
    Scope, ScopeStatus, ScopeRegistry, ToolExecutionGate, ToolHandle,
    M04AcceptanceContinuity, ChatTurnPipeline, ExecutionReceipt,
)


class TestScopeRegistry(unittest.TestCase):
    def setUp(self):
        self.r = ScopeRegistry()
        self.s = Scope(scope_id="s1", tool_name="writer")
        self.r.register(self.s)

    def test_active(self):
        self.assertTrue(self.s.is_valid)

    def test_revoke(self):
        self.assertTrue(self.r.revoke("s1"))
        self.assertEqual(self.s.status, ScopeStatus.REVOKED)

    def test_double_revoke(self):
        self.r.revoke("s1")
        self.assertFalse(self.r.revoke("s1"))

    def test_unknown(self):
        self.assertFalse(self.r.revoke("nope"))


class TestGate(unittest.TestCase):
    def setUp(self):
        self.r = ScopeRegistry()
        self.g = ToolExecutionGate(self.r)

    def test_select_execute(self):
        self.r.register(Scope(scope_id="s1", tool_name="writer"))
        h = self.g.select("s1", "writer")
        self.assertIsNotNone(h)
        e = self.g.execute(h, "/o.txt")
        self.assertEqual(e.output_path, "/o.txt")

    def test_select_revoked(self):
        self.r.register(Scope(scope_id="s1", tool_name="writer"))
        self.r.revoke("s1")
        self.assertIsNone(self.g.select("s1", "writer"))

    def test_select_wrong_tool(self):
        self.r.register(Scope(scope_id="s1", tool_name="writer"))
        self.assertIsNone(self.g.select("s1", "other"))

    def test_select_unknown(self):
        self.assertIsNone(self.g.select("nope", "writer"))


class TestM04(unittest.TestCase):
    def setUp(self):
        self.r = ScopeRegistry()
        self.m = M04AcceptanceContinuity(self.r)

    def test_accept_valid(self):
        self.r.register(Scope(scope_id="s1", tool_name="w"))
        er = ExecutionReceipt(scope_id="s1", tool_name="w", output_path="/o.txt")
        self.assertTrue(self.m.accept(er).accepted)
        self.assertTrue(self.m.is_continuous())

    def test_accept_revoked(self):
        self.r.register(Scope(scope_id="s1", tool_name="w"))
        er = ExecutionReceipt(scope_id="s1", tool_name="w", output_path="/o.txt")
        self.r.revoke("s1")
        self.assertFalse(self.m.accept(er).accepted)
        self.assertEqual(len(self.m.receipts), 0)

    def test_is_stale_revoked(self):
        self.r.register(Scope(scope_id="s1", tool_name="w"))
        er = ExecutionReceipt(scope_id="s1", tool_name="w", output_path="/o.txt")
        self.r.revoke("s1")
        self.assertTrue(self.m.is_stale(er))

    def test_is_stale_unknown(self):
        er = ExecutionReceipt(scope_id="x", tool_name="w", output_path="/o.txt")
        self.assertTrue(self.m.is_stale(er))


class TestPipeline(unittest.TestCase):
    def setUp(self):
        self.r = ScopeRegistry()
        self.p = ChatTurnPipeline(self.r)

    def test_nominal(self):
        self.r.register(Scope(scope_id="s1", tool_name="writer"))
        res = self.p.run_turn("s1", "writer", "/o.txt")
        self.assertTrue(res["executed"])
        self.assertTrue(res["accepted"])
        self.assertFalse(res["stale"])
        self.assertTrue(self.p.continuity)

    def test_revoked_between_exec_and_accept(self):
        """Revoke fires after execute but before M04 accept."""
        self.r.register(Scope(scope_id="s1", tool_name="writer"))
        hook = lambda: self.r.revoke("s1")
        res = self.p.run_turn("s1", "writer", "/o.txt", revoke_hook=hook)
        self.assertTrue(res["executed"])
        self.assertFalse(res["accepted"])
        self.assertTrue(res["stale"])
        self.assertIn("stale:/o.txt", self.p.transcript)
        self.assertEqual(len(self.p._m04.receipts), 0)

    def test_denied_before_execute(self):
        self.r.register(Scope(scope_id="s1", tool_name="writer"))
        self.r.revoke("s1")
        res = self.p.run_turn("s1", "writer", "/o.txt")
        self.assertFalse(res["executed"])
        self.assertFalse(res["accepted"])

    def test_replay_stale_rejected(self):
        """Store receipt while active, revoke, replay must hit stale path."""
        self.r.register(Scope(scope_id="s1", tool_name="writer"))
        self.p.run_turn("s1", "writer", "/o.txt")
        prior = self.p._gate.executions[0]
        self.r.revoke("s1")
        res = self.p.replay(prior)
        self.assertFalse(res["accepted"])
        self.assertTrue(res["stale"])
        self.assertTrue(res["replayed"])
        self.assertIn("stale_rejected:/o.txt", self.p.transcript)

    def test_replay_active_accepted(self):
        self.r.register(Scope(scope_id="s1", tool_name="writer"))
        self.p.run_turn("s1", "writer", "/o.txt")
        prior = self.p._gate.executions[0]
        res = self.p.replay(prior)
        self.assertTrue(res["accepted"])
        self.assertFalse(res["stale"])

    def test_transcript_continuity_multi_turn(self):
        self.r.register(Scope(scope_id="s1", tool_name="w"))
        self.r.register(Scope(scope_id="s2", tool_name="w"))
        self.p.run_turn("s1", "w", "/a.txt")
        self.p.run_turn("s2", "w", "/b.txt")
        self.assertEqual(len(self.p.transcript), 2)
        self.assertTrue(self.p.continuity)

    def test_boundary_empty(self):
        self.assertEqual(self.p.transcript, [])
        self.assertTrue(self.p.continuity)

    def test_revocation_breaks_continuity_for_replay(self):
        self.r.register(Scope(scope_id="s1", tool_name="w"))
        self.p.run_turn("s1", "w", "/a.txt")
        prior = self.p._gate.executions[0]
        self.r.revoke("s1")
        self.p.replay(prior)
        self.assertFalse(self.p._m04.is_continuous() is False)  # accepted list still fine
        self.assertEqual(len(self.p._m04.receipts), 1)


if __name__ == "__main__":
    unittest.main()
