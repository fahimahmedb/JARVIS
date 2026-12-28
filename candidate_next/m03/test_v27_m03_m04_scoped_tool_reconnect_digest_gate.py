"""Tests for scoped tool reconnect digest continuity gate."""
import sys, pathlib, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_m03_m04_scoped_tool_reconnect_digest_gate import (
    ScopedToolReconnectGate, ReconnectRequest, GateRefusal, ToolResult,
)


class TestNominal(unittest.TestCase):
    def setUp(self):
        self.gate = ScopedToolReconnectGate()
        self.receipt = self.gate.execute_scoped_tool('t1', 'search', {'hits': 3}, 'ik1')

    def test_reconnect_preserves_digest(self):
        req = ReconnectRequest(turn_id='t1', tool_id='search', result_digest=self.receipt.result_digest, idempotency_key='ik1')
        out = self.gate.reconnect(req)
        self.assertEqual(out.result_digest, self.receipt.result_digest)
        self.assertEqual(out.turn_id, 't1')

    def test_m04_agreement_after_reconnect(self):
        req = ReconnectRequest(turn_id='t1', tool_id='search', result_digest=self.receipt.result_digest, idempotency_key='ik1')
        self.gate.reconnect(req)
        self.assertTrue(self.gate.verify_m04_agreement(req, 't1', self.receipt.result_digest))

    def test_duplicate_reconnect_no_double_exec(self):
        req = ReconnectRequest(turn_id='t1', tool_id='search', result_digest=self.receipt.result_digest, idempotency_key='ik1')
        self.gate.reconnect(req)
        self.gate.reconnect(req)
        self.assertEqual(self.gate.get_exec_count('t1', 'search'), 1)


class TestNegative(unittest.TestCase):
    def setUp(self):
        self.gate = ScopedToolReconnectGate()
        self.gate.execute_scoped_tool('t1', 'search', {'hits': 3}, 'ik1')

    def test_mismatched_digest_rejected(self):
        req = ReconnectRequest(turn_id='t1', tool_id='search', result_digest='0' * 64, idempotency_key='ik1')
        with self.assertRaises(GateRefusal) as ctx:
            self.gate.reconnect(req)
        self.assertEqual(ctx.exception.reason, 'digest_mismatch')

    def test_mismatched_digest_no_receipt_update(self):
        req = ReconnectRequest(turn_id='t1', tool_id='search', result_digest='0' * 64, idempotency_key='ik1')
        with self.assertRaises(GateRefusal):
            self.gate.reconnect(req)
        self.assertEqual(self.gate.get_exec_count('t1', 'search'), 1)

    def test_reconnect_unknown_tool(self):
        req = ReconnectRequest(turn_id='tx', tool_id='nope', result_digest='a' * 64, idempotency_key='ik')
        with self.assertRaises(GateRefusal) as ctx:
            self.gate.reconnect(req)
        self.assertEqual(ctx.exception.reason, 'no_persisted_result')

    def test_duplicate_execute_scoped_tool_idempotent(self):
        r2 = self.gate.execute_scoped_tool('t1', 'search', {'hits': 3}, 'ik2')
        self.assertEqual(self.gate.get_exec_count('t1', 'search'), 1)
        self.assertEqual(r2.idempotency_key, 'ik1')


class TestBoundary(unittest.TestCase):
    def test_empty_output_digest_stable(self):
        t = ToolResult(turn_id='t', tool_id='tool', output=None)
        self.assertEqual(len(t.result_digest), 64)

    def test_different_outputs_different_digest(self):
        a = ToolResult(turn_id='t', tool_id='x', output={'a': 1})
        b = ToolResult(turn_id='t', tool_id='x', output={'a': 2})
        self.assertNotEqual(a.result_digest, b.result_digest)


if __name__ == '__main__':
    unittest.main()
