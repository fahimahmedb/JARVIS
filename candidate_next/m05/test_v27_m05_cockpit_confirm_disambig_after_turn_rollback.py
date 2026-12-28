import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "m03"))

from v27_m05_cockpit_confirm_disambig_after_turn_rollback import (
    DisambiguationRefusal, disambiguate, confirm_unique,
    require_rollback_output, validate_confirmation,
    ERROR_NO_ROLLBACK_OUTPUT, ERROR_MALFORMED_ROLLBACK,
    ERROR_AMBIGUOUS, ERROR_NO_CANDIDATES, ERROR_NOT_MAPPING,
    ERROR_CONFIRMATION_INVALID,
)
from v27_m03_conversation_turn_crash_idempotent_rollback import TurnStore
from v27_m05_cockpit_confirmation_turn_binding_gate import build_action_request, confirm_for_request

CONV = 'a' * 32
TURN_A = '1' * 32
TURN_B = '2' * 32
TURN_C = '3' * 32
ACT_1 = 'f' * 32
ACT_2 = 'e' * 32


def _real_conf(turn, action_id, conf_id):
    req = build_action_request('deploy', conversation=CONV, turn=turn,
                               action_id=action_id, paraphrase='go')
    return confirm_for_request(req, conf_id)


class TestIntegrationWithM03(unittest.TestCase):
    def test_turnstore_rollback_output_consumed(self):
        store = TurnStore()
        store.receipts[TURN_A] = {'status': 'ROLLED_BACK', 'key': TURN_A}
        store.receipts[TURN_B] = {'status': 'COMMITTED', 'key': TURN_B}
        conf = _real_conf(TURN_B, ACT_1, '9' * 32)
        result = disambiguate(store, [conf])
        self.assertEqual(result['status'], 'UNIQUE')
        self.assertEqual(result['confirmation']['turn'], TURN_B)

    def test_stale_from_rolled_back_turn_never_offered(self):
        store = TurnStore()
        store.receipts[TURN_A] = {'status': 'ROLLED_BACK', 'key': TURN_A}
        stale = _real_conf(TURN_A, ACT_1, 'a' * 32)
        with self.assertRaises(DisambiguationRefusal) as ctx:
            disambiguate(store, [stale])
        self.assertEqual(ctx.exception.reason, ERROR_NO_CANDIDATES)

    def test_multiple_live_after_rollback_is_ambiguous(self):
        store = TurnStore()
        store.receipts[TURN_C] = {'status': 'ROLLED_BACK', 'key': TURN_C}
        c1 = _real_conf(TURN_A, ACT_1, 'b' * 32)
        c2 = _real_conf(TURN_B, ACT_2, 'c' * 32)
        result = disambiguate(store, [c1, c2])
        self.assertEqual(result['status'], 'AMBIGUOUS')
        self.assertEqual(result['stale_excluded'], 0)

    def test_ambiguous_with_stale_exclusion(self):
        store = TurnStore()
        store.receipts[TURN_C] = {'status': 'ROLLED_BACK', 'key': TURN_C}
        c1 = _real_conf(TURN_A, ACT_1, 'b' * 32)
        c2 = _real_conf(TURN_B, ACT_2, 'c' * 32)
        stale = _real_conf(TURN_C, ACT_1, 'd' * 32)
        result = disambiguate(store, [c1, c2, stale])
        self.assertEqual(result['stale_excluded'], 1)
        self.assertEqual(len(result['candidates']), 2)
        self.assertEqual(len(result['disambiguation_digest']), 64)


class TestFailClosed(unittest.TestCase):
    def test_none_rollback(self):
        with self.assertRaises(DisambiguationRefusal) as ctx:
            disambiguate(None, [_real_conf(TURN_A, ACT_1, '1' * 32)])
        self.assertEqual(ctx.exception.reason, ERROR_NO_ROLLBACK_OUTPUT)

    def test_string_rollback(self):
        with self.assertRaises(DisambiguationRefusal) as ctx:
            disambiguate('bad', [_real_conf(TURN_A, ACT_1, '1' * 32)])
        self.assertEqual(ctx.exception.reason, ERROR_MALFORMED_ROLLBACK)

    def test_invalid_id_in_rollback(self):
        with self.assertRaises(DisambiguationRefusal) as ctx:
            disambiguate(['short'], [_real_conf(TURN_A, ACT_1, '1' * 32)])
        self.assertEqual(ctx.exception.reason, ERROR_MALFORMED_ROLLBACK)

    def test_malformed_confirmation_rejected_by_gate(self):
        with self.assertRaises(DisambiguationRefusal) as ctx:
            disambiguate([], [{'bad': True}])
        self.assertEqual(ctx.exception.reason, ERROR_CONFIRMATION_INVALID)

    def test_pending_not_iterable(self):
        with self.assertRaises(DisambiguationRefusal):
            disambiguate([], 42)

    def test_empty_pending_no_candidates(self):
        with self.assertRaises(DisambiguationRefusal) as ctx:
            disambiguate([], [])
        self.assertEqual(ctx.exception.reason, ERROR_NO_CANDIDATES)


class TestNominal(unittest.TestCase):
    def test_single_live_unique(self):
        result = disambiguate([TURN_A], [_real_conf(TURN_B, ACT_1, '9' * 32)])
        self.assertEqual(result['status'], 'UNIQUE')
        self.assertEqual(result['confirmation']['turn'], TURN_B)

    def test_confirm_unique_passes(self):
        c = confirm_unique([], [_real_conf(TURN_A, ACT_1, '1' * 32)])
        self.assertEqual(c['turn'], TURN_A)

    def test_confirm_unique_raises_ambiguous(self):
        c1 = _real_conf(TURN_A, ACT_1, '1' * 32)
        c2 = _real_conf(TURN_B, ACT_2, '2' * 32)
        with self.assertRaises(DisambiguationRefusal) as ctx:
            confirm_unique([], [c1, c2])
        self.assertEqual(ctx.exception.reason, ERROR_AMBIGUOUS)

    def test_dict_rollback_format(self):
        result = disambiguate({'rolled_back_turns': [TURN_A]}, [_real_conf(TURN_B, ACT_1, '5' * 32)])
        self.assertEqual(result['status'], 'UNIQUE')

    def test_all_stale_raises(self):
        with self.assertRaises(DisambiguationRefusal):
            disambiguate([TURN_A], [_real_conf(TURN_A, ACT_1, '1' * 32)])


if __name__ == '__main__':
    unittest.main()
