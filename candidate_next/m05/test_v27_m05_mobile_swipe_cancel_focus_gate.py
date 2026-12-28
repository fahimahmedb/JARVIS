import sys
import pathlib
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m05_cockpit_confirmation_turn_binding_gate import (
    build_action_request, ConfirmationBindingRefusal,
)
from v27_m05_mobile_swipe_cancel_focus_gate import (
    SwipeCancelGate, SwipeCancelRefusal, swipe_cancel, confirm_sheet,
)

_CONV = 'a' * 32
_TURN = 'b' * 32
_ACT = 'c' * 32
_CONF = 'd' * 32


def _valid_request():
    return build_action_request(
        'send', conversation=_CONV, turn=_TURN,
        action_id=_ACT, paraphrase='hello world',
    )


class TestSwipeDismissNominal(unittest.TestCase):
    def test_swipe_emits_cancel_event(self):
        r = swipe_cancel('btn-1', _valid_request())
        self.assertEqual(r['event']['type'], 'swipe_cancel')

    def test_swipe_no_commit_receipt(self):
        r = swipe_cancel('btn-1', _valid_request())
        self.assertEqual(r['commit_receipts'], [])

    def test_swipe_no_sealed_confirmation(self):
        r = swipe_cancel('btn-1', _valid_request())
        self.assertIsNone(r['sealed_confirmation'])

    def test_focus_restored_to_trigger(self):
        r = swipe_cancel('btn-2', _valid_request())
        self.assertEqual(r['focus'], 'btn-2')

    def test_screen_reader_announces_cancelled(self):
        r = swipe_cancel('btn-3', _valid_request())
        self.assertEqual(r['screen_reader'], 'cancelled')

    def test_state_cancelled_not_closed(self):
        r = swipe_cancel('btn-4', _valid_request())
        self.assertEqual(r['state'], 'CANCELLED')


class TestBackGesture(unittest.TestCase):
    def test_back_uses_cancel_boundary(self):
        r = swipe_cancel('btn-5', _valid_request(), back_gesture=True)
        self.assertEqual(r['event']['type'], 'swipe_cancel')
        self.assertEqual(r['commit_receipts'], [])
        self.assertIsNone(r['sealed_confirmation'])
        self.assertEqual(r['state'], 'CANCELLED')

    def test_back_no_pending_raises(self):
        g = SwipeCancelGate()
        with self.assertRaises(SwipeCancelRefusal):
            g.back_gesture()


class TestConfirmPath(unittest.TestCase):
    def test_confirm_produces_receipt(self):
        r = confirm_sheet('t', _valid_request(), _CONF)
        self.assertIn('receipt_id', r['commit_receipts'][0])
        self.assertIsNotNone(r['sealed_confirmation'])

    def test_confirm_state_closed(self):
        r = confirm_sheet('t', _valid_request(), _CONF)
        self.assertEqual(r['state'], 'CLOSED')

    def test_confirm_focus_trigger(self):
        r = confirm_sheet('btn-x', _valid_request(), _CONF)
        self.assertEqual(r['focus'], 'btn-x')


class TestNegativeAndAdversarial(unittest.TestCase):
    def test_confirm_then_swipe_raises(self):
        g = SwipeCancelGate()
        g.open_sheet('t', _valid_request())
        g.confirm(_CONF)
        with self.assertRaises(SwipeCancelRefusal):
            g.swipe_dismiss()

    def test_swipe_twice_raises(self):
        g = SwipeCancelGate()
        g.open_sheet('t', _valid_request())
        g.swipe_dismiss()
        with self.assertRaises(SwipeCancelRefusal):
            g.swipe_dismiss()

    def test_invalid_request_rejected(self):
        g = SwipeCancelGate()
        with self.assertRaises(ConfirmationBindingRefusal):
            g.open_sheet('t', {'bad': 'schema'})

    def test_empty_trigger_raises(self):
        g = SwipeCancelGate()
        with self.assertRaises(SwipeCancelRefusal):
            g.open_sheet('   ', _valid_request())

    def test_cancelled_terminal_no_reopen(self):
        g = SwipeCancelGate()
        g.open_sheet('t', _valid_request())
        g.swipe_dismiss()
        with self.assertRaises(SwipeCancelRefusal):
            g.open_sheet('t2', _valid_request())

    def test_reset_allows_reuse(self):
        g = SwipeCancelGate()
        g.open_sheet('t', _valid_request())
        g.swipe_dismiss()
        g.reset()
        g.open_sheet('t2', _valid_request())
        self.assertEqual(g.state, 'PENDING')


if __name__ == '__main__':
    unittest.main()
