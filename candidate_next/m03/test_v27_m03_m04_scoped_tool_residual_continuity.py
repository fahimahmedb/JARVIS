import sys
import pathlib
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / 'm04'))

from v27_m03_m04_scoped_tool_residual_continuity import (
    emit_scoped_residual, consume_residual, replay_residual,
    persist_residual, restore_residual, handle_crash_rollback,
    handoff_to_m04_allocation, m03_crash_to_m04_allocate,
    ResidualMismatch, ResidualRejected, _validate_receipt_integrity,
)
from v27_m03_conversation_turn_crash_idempotent_rollback import ConversationState

TID = 'a' * 32
HEX_KEY = 'b' * 32


class TestEmit(unittest.TestCase):
    def test_nominal(self):
        r = emit_scoped_residual([HEX_KEY, 'c' * 32], TID)
        self.assertEqual(r['scoped_tool_residual_count'], 2)
        self.assertEqual(r['turn_id'], TID)

    def test_empty_count_zero_has_effect_keys(self):
        r = emit_scoped_residual([], TID)
        self.assertEqual(r['scoped_tool_residual_count'], 0)
        self.assertEqual(r['effect_keys'], [])
        self.assertIn('residual_digest', r)

    def test_non_hex_turn_id_rejected(self):
        with self.assertRaises(ResidualRejected):
            emit_scoped_residual([HEX_KEY], 'Z' * 32)

    def test_non_list_rejected(self):
        with self.assertRaises(ResidualRejected):
            emit_scoped_residual('not-a-list', TID)

    def test_non_str_key_rejected(self):
        with self.assertRaises(ResidualRejected):
            emit_scoped_residual([123], TID)

    def test_deterministic_digest(self):
        r1 = emit_scoped_residual(['b' * 32, 'a' * 32], TID)
        r2 = emit_scoped_residual(['a' * 32, 'b' * 32], TID)
        self.assertEqual(r1['residual_digest'], r2['residual_digest'])


class TestConsume(unittest.TestCase):
    def test_nominal(self):
        r = emit_scoped_residual(['a' * 32, 'b' * 32, 'c' * 32], TID)
        out = consume_residual(r, 3)
        self.assertEqual(out['status'], 'consumed')

    def test_mismatch_fails_closed(self):
        r = emit_scoped_residual(['a' * 32], TID)
        with self.assertRaises(ResidualMismatch) as ctx:
            consume_residual(r, 5)
        self.assertEqual(ctx.exception.expected, 5)

    def test_missing_effect_keys_rejected_even_zero_count(self):
        r = {'turn_id': TID, 'scoped_tool_residual_count': 0, 'residual_digest': 'x' * 64}
        with self.assertRaises(ResidualRejected):
            consume_residual(r, 0)

    def test_tamper_digest_rejected(self):
        r = emit_scoped_residual(['a' * 32], TID)
        r['effect_keys'] = ['a' * 32, 'b' * 32]
        with self.assertRaises(ResidualRejected):
            consume_residual(r, 1)

    def test_negative_count_rejected(self):
        r = emit_scoped_residual(['a' * 32], TID)
        r['scoped_tool_residual_count'] = -1
        with self.assertRaises(ResidualRejected):
            consume_residual(r, -1)

    def test_negative_expected_rejected(self):
        r = emit_scoped_residual([], TID)
        with self.assertRaises(ResidualRejected):
            consume_residual(r, -1)


class TestReplay(unittest.TestCase):
    def test_stable_match(self):
        r = emit_scoped_residual(['x' * 32, 'y' * 32], TID)
        self.assertEqual(replay_residual(r), r['residual_digest'])

    def test_tampered_replay_raises(self):
        r = emit_scoped_residual(['x' * 32], TID)
        r['scoped_tool_residual_count'] = 99
        with self.assertRaises(ResidualRejected):
            replay_residual(r)

    def test_invalid_receipt_rejected(self):
        with self.assertRaises(ResidualRejected):
            replay_residual({})


class TestPersistence(unittest.TestCase):
    def test_roundtrip_validates_integrity(self):
        store: dict = {}
        r = emit_scoped_residual([HEX_KEY], TID)
        persist_residual(r, store)
        restored = restore_residual(r['residual_digest'], store)
        self.assertEqual(restored['residual_digest'], r['residual_digest'])

    def test_restore_detects_corruption(self):
        store: dict = {}
        r = emit_scoped_residual([HEX_KEY], TID)
        persist_residual(r, store)
        store[r['residual_digest']]['scoped_tool_residual_count'] = 99
        with self.assertRaises(ResidualRejected):
            restore_residual(r['residual_digest'], store)

    def test_restore_missing(self):
        with self.assertRaises(ResidualRejected):
            restore_residual('nonexistent', {})


class TestCrashRollback(unittest.TestCase):
    def test_missing_turn_id_rejected(self):
        snapshot = {'schema': 'v27_m03_conversation_state_v1', 'effect_keys': [HEX_KEY]}
        with self.assertRaises(ResidualRejected) as ctx:
            handle_crash_rollback(snapshot)
        self.assertIn('missing turn_id', str(ctx.exception))

    def test_no_fallback_zeros(self):
        snapshot = {'schema': 'v27_m03_conversation_state_v1', 'effect_keys': []}
        with self.assertRaises(ResidualRejected):
            handle_crash_rollback(snapshot)

    def test_valid(self):
        snapshot = {'schema': 'v27_m03_conversation_state_v1', 'effect_keys': [HEX_KEY], 'turn_id': TID}
        r = handle_crash_rollback(snapshot)
        self.assertEqual(r['scoped_tool_residual_count'], 1)

    def test_bad_schema_rejected(self):
        with self.assertRaises(ResidualRejected):
            handle_crash_rollback({'effect_keys': [], 'turn_id': TID})


class TestM04Handoff(unittest.TestCase):
    def test_full_pipeline(self):
        state = ConversationState()
        state.effect_keys = [HEX_KEY, 'c' * 32]
        result = m03_crash_to_m04_allocate(state, TID)
        self.assertEqual(result['consumption']['status'], 'consumed')
        self.assertEqual(result['m04_remainder'], 0)
        self.assertEqual(len(result['m04_allocations']), 2)

    def test_three_way_residual_count_preserved(self):
        state = ConversationState()
        state.effect_keys = ['a' * 32, 'b' * 32, 'c' * 32]
        result = m03_crash_to_m04_allocate(state, TID)
        self.assertEqual(result['residual']['scoped_tool_residual_count'], 3)
        self.assertEqual(len(result['m04_allocations']), 3)
        self.assertEqual(result['m04_remainder'], 0)

    def test_zero_residual(self):
        state = ConversationState()
        state.effect_keys = []
        result = m03_crash_to_m04_allocate(state, TID)
        self.assertEqual(result['consumption']['residual_count'], 0)
        self.assertEqual(result['m04_allocations'], [])

    def test_replay_idempotent(self):
        r = emit_scoped_residual([HEX_KEY], TID)
        d1 = replay_residual(r)
        d2 = replay_residual(r)
        self.assertEqual(d1, d2)
        self.assertEqual(d1, r['residual_digest'])

    def test_negative_count_rejected_before_handoff(self):
        r = emit_scoped_residual([], TID)
        r['scoped_tool_residual_count'] = -1
        with self.assertRaises(ResidualRejected):
            handoff_to_m04_allocation(r)


if __name__ == '__main__':
    unittest.main()
