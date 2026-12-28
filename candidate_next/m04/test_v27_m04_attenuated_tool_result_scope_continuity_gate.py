import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest
from v27_m04_attenuated_tool_result_scope_continuity_gate import (
    AttenuatedScopeGate, ScopeViolation,
)

TURN = 'a' * 32
SCOPE1 = 'b' * 32
SCOPE2 = 'c' * 32
KEY1 = 'd' * 32


class TestNominal(unittest.TestCase):
    def setUp(self):
        self.gate = AttenuatedScopeGate()
        self.gate.issue_scope(TURN, SCOPE1, 1)

    def test_accept_under_current_scope(self):
        r = self.gate.accept_result(scope_id=SCOPE1, turn_id=TURN, idempotency_key=KEY1, payload={'x': 1})
        self.assertEqual(r.scope_id, SCOPE1)
        self.assertEqual(r.turn_id, TURN)

    def test_replay_rejected(self):
        self.gate.accept_result(scope_id=SCOPE1, turn_id=TURN, idempotency_key=KEY1, payload={'x': 1})
        with self.assertRaises(ScopeViolation) as ctx:
            self.gate.accept_result(scope_id=SCOPE1, turn_id=TURN, idempotency_key=KEY1, payload={'x': 2})
        self.assertIn('DUPLICATE_REPLAY', str(ctx.exception))


class TestAttenuation(unittest.TestCase):
    def setUp(self):
        self.gate = AttenuatedScopeGate()
        self.gate.issue_scope(TURN, SCOPE1, 1)
        self.gate.attenuate_scope(TURN, SCOPE2, 2)

    def test_old_scope_rejected(self):
        with self.assertRaises(ScopeViolation) as ctx:
            self.gate.accept_result(scope_id=SCOPE1, turn_id=TURN, idempotency_key=KEY1, payload={})
        self.assertIn('SCOPE_MISMATCH', str(ctx.exception))

    def test_new_scope_accepted(self):
        r = self.gate.accept_result(scope_id=SCOPE2, turn_id=TURN, idempotency_key=KEY1, payload={'ok': True})
        self.assertEqual(r.scope_id, SCOPE2)

    def test_pre_correction_broad_result_rejected(self):
        with self.assertRaises(ScopeViolation):
            self.gate.accept_result(scope_id=SCOPE1, turn_id=TURN, idempotency_key='e' * 32, payload={'broad': True})


class TestNegative(unittest.TestCase):
    def setUp(self):
        self.gate = AttenuatedScopeGate()
        self.gate.issue_scope(TURN, SCOPE1, 1)

    def test_missing_scope_id(self):
        with self.assertRaises(ScopeViolation):
            self.gate.accept_result(scope_id=None, turn_id=TURN, idempotency_key=KEY1, payload={})

    def test_mismatched_turn(self):
        with self.assertRaises(ScopeViolation):
            self.gate.accept_result(scope_id=SCOPE1, turn_id='0' * 32, idempotency_key=KEY1, payload={})

    def test_unknown_turn(self):
        with self.assertRaises(ScopeViolation):
            self.gate.accept_result(scope_id=SCOPE1, turn_id='1' * 32, idempotency_key=KEY1, payload={})

    def test_invalid_scope_format(self):
        with self.assertRaises(ScopeViolation):
            self.gate.accept_result(scope_id='short', turn_id=TURN, idempotency_key=KEY1, payload={})


if __name__ == '__main__':
    unittest.main()
