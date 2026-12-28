import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import unittest
from v27_m03_m04_scoped_tool_scope_narrowing_replay_gate import (
    ToolScope, ScopeNarrowingGate, ScopeViolationError,
    ContinuityReceipt, ChatIntegrationAdapter,
)


class TestScopeNarrowingGate(unittest.TestCase):
    def setUp(self):
        self.gate = ScopeNarrowingGate(session_id="s1")
        self.broad = ToolScope(frozenset({"a", "b", "c"}))
        self.mid = ToolScope(frozenset({"a", "b"}))
        self.narrow = ToolScope(frozenset({"a"}))
        self.gate.set_initial_scope(self.broad)

    def test_nominal_narrow_revalidate_replay(self):
        self.gate.store_result(1, self.narrow)
        self.gate.narrow_scope(self.narrow)
        self.gate.revalidate_result(1)
        self.assertTrue(self.gate.replay(1))

    def test_replay_without_revalidation_fails_closed(self):
        self.gate.store_result(1, self.narrow)
        self.gate.narrow_scope(self.narrow)
        with self.assertRaises(ScopeViolationError):
            self.gate.replay(1)

    def test_stale_broad_result_blocked(self):
        self.gate.store_result(1, self.broad)
        self.gate.narrow_scope(self.narrow)
        with self.assertRaises(ScopeViolationError):
            self.gate.replay(1)

    def test_widening_rejected(self):
        self.gate.narrow_scope(self.narrow)
        with self.assertRaises(ScopeViolationError):
            self.gate.narrow_scope(self.broad)

    def test_reinit_after_narrow_rejected(self):
        self.gate.narrow_scope(self.narrow)
        with self.assertRaises(ScopeViolationError):
            self.gate.set_initial_scope(self.broad)

    def test_revalidated_flag_invalidated_on_narrow(self):
        self.gate.store_result(1, self.narrow)
        self.gate.narrow_scope(self.mid)
        self.gate.revalidate_result(1)
        self.gate.narrow_scope(self.narrow)
        with self.assertRaises(ScopeViolationError):
            self.gate.replay(1)

    def test_boundary_equal_scope_allows_replay(self):
        self.gate.store_result(1, self.broad)
        self.gate.narrow_scope(self.broad)
        self.gate.revalidate_result(1)
        self.assertTrue(self.gate.replay(1))

    def test_no_initial_scope_raises(self):
        gate = ScopeNarrowingGate()
        with self.assertRaises(ScopeViolationError):
            gate.narrow_scope(self.narrow)

    def test_store_exceeding_scope_rejected(self):
        self.gate.narrow_scope(self.narrow)
        with self.assertRaises(ScopeViolationError):
            self.gate.store_result(1, self.broad)

    def test_revalidate_missing_tool_raises(self):
        with self.assertRaises(ScopeViolationError):
            self.gate.revalidate_result(42)

    def test_full_user_journey(self):
        self.gate.store_result(10, self.broad)
        self.gate.store_result(11, self.narrow)
        r = self.gate.narrow_scope(self.narrow)
        self.assertEqual(r.stale_count, 1)
        self.gate.revalidate_result(11)
        self.assertTrue(self.gate.replay(11))
        with self.assertRaises(ScopeViolationError):
            self.gate.replay(10)

    def test_is_narrowed_property(self):
        self.assertFalse(self.gate.is_narrowed)
        self.gate.narrow_scope(self.narrow)
        self.assertTrue(self.gate.is_narrowed)

    def test_reinit_before_narrow_allowed(self):
        g = ScopeNarrowingGate()
        g.set_initial_scope(self.broad)
        g.set_initial_scope(self.mid)
        g.narrow_scope(self.narrow)
        self.assertEqual(g.current_scope, self.narrow)


class TestChatIntegrationAdapter(unittest.TestCase):
    def setUp(self):
        self.broad = ToolScope(frozenset({"a", "b", "c"}))
        self.narrow = ToolScope(frozenset({"a"}))
        self.adapter = ChatIntegrationAdapter(session_id="sess-42")
        self.adapter.initialize(self.broad)

    def test_narrow_records_chat_receipt(self):
        r = self.adapter.narrow(self.narrow)
        self.assertEqual(len(self.adapter.chat_log), 1)
        rec = self.adapter.chat_log[0]
        self.assertEqual(rec["event"], "scope_narrowed")
        self.assertEqual(rec["session_id"], "sess-42")
        self.assertIn("from_paths", rec)
        self.assertIn("to_paths", rec)
        self.assertEqual(rec["receipt_id"], r.receipt_id)

    def test_safe_replay_blocks_without_revalidation(self):
        self.adapter.gate.store_result(1, self.narrow)
        self.adapter.narrow(self.narrow)
        self.assertFalse(self.adapter.safe_replay(1))

    def test_safe_replay_allows_after_revalidation(self):
        self.adapter.gate.store_result(1, self.narrow)
        self.adapter.narrow(self.narrow)
        self.adapter.gate.revalidate_result(1)
        self.assertTrue(self.adapter.safe_replay(1))

    def test_safe_replay_missing_tool_returns_false(self):
        self.assertFalse(self.adapter.safe_replay(99))

    def test_receipt_as_chat_record_structure(self):
        r = ContinuityReceipt("x", self.broad, self.narrow, 0, 1.0, "s")
        d = r.as_chat_record()
        self.assertEqual(d["from_paths"], ["a", "b", "c"])
        self.assertEqual(d["to_paths"], ["a"])


if __name__ == "__main__":
    unittest.main()
