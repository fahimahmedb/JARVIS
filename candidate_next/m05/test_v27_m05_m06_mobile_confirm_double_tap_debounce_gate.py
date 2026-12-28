import sys, pathlib, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_m05_m06_mobile_confirm_double_tap_debounce_gate import (
    MobileConfirmDoubleTapDebounceGate, DEFAULT_DEBOUNCE_MS)
from v27_m05_cockpit_confirmation_turn_binding_gate import (
    build_action_request, confirm_for_request, check_binding)
from owner_1227d_review_receipt_digest_readback import build_local_receipt

_FIXTURE = build_local_receipt()
_GOOD_SHA = _FIXTURE['expected_sha256']


def _make_binding():
    req = build_action_request('mobile_confirm', conversation='a' * 32,
                               turn='b' * 32, action_id='c' * 32,
                               paraphrase='confirm deployment')
    conf = confirm_for_request(req, 'd' * 32)
    return req, conf


class TestRealM06Integration(unittest.TestCase):
    def test_real_readback_positive_dispatches(self):
        gate = MobileConfirmDoubleTapDebounceGate()
        r = gate.attempt_confirm(receipt=_FIXTURE['receipt'], handoff=_FIXTURE['handoff'],
                                 expected_sha256=_GOOD_SHA, now_ms=1000)
        self.assertTrue(r['dispatched'])
        self.assertEqual(gate.dispatch_count, 1)
        self.assertEqual(gate.focus, 'confirmed')
        self.assertEqual(gate.readback_call_count, 1)

    def test_real_readback_missing_digest_blocks(self):
        gate = MobileConfirmDoubleTapDebounceGate()
        r = gate.attempt_confirm(receipt=_FIXTURE['receipt'], handoff=_FIXTURE['handoff'],
                                 expected_sha256=None, now_ms=1000)
        self.assertFalse(r['dispatched'])
        self.assertEqual(r['reason'], 'EXPECTED_REFERENCE_MISSING')
        self.assertEqual(gate.focus, 'cancel')

    def test_real_readback_wrong_digest_blocks(self):
        gate = MobileConfirmDoubleTapDebounceGate()
        r = gate.attempt_confirm(receipt=_FIXTURE['receipt'], handoff=_FIXTURE['handoff'],
                                 expected_sha256='f' * 64, now_ms=1000)
        self.assertFalse(r['dispatched'])
        self.assertEqual(gate.focus, 'cancel')


class TestDoubleTapDebounce(unittest.TestCase):
    def test_double_tap_dispatches_once_no_second_readback(self):
        gate = MobileConfirmDoubleTapDebounceGate()
        gate.attempt_confirm(receipt=_FIXTURE['receipt'], handoff=_FIXTURE['handoff'],
                             expected_sha256=_GOOD_SHA, now_ms=1000)
        r2 = gate.attempt_confirm(receipt=_FIXTURE['receipt'], handoff=_FIXTURE['handoff'],
                                  expected_sha256=_GOOD_SHA, now_ms=1100)
        self.assertFalse(r2['dispatched'])
        self.assertEqual(gate.dispatch_count, 1)
        self.assertEqual(gate.readback_call_count, 1)
        self.assertFalse(r2['readback_called'])

    def test_exact_boundary_allows_second(self):
        gate = MobileConfirmDoubleTapDebounceGate(debounce_ms=400)
        gate.attempt_confirm(receipt=_FIXTURE['receipt'], handoff=_FIXTURE['handoff'],
                             expected_sha256=_GOOD_SHA, now_ms=0)
        r2 = gate.attempt_confirm(receipt=_FIXTURE['receipt'], handoff=_FIXTURE['handoff'],
                                  expected_sha256=_GOOD_SHA, now_ms=400)
        self.assertTrue(r2['dispatched'])
        self.assertEqual(gate.dispatch_count, 2)

    def test_one_ms_inside_blocks(self):
        gate = MobileConfirmDoubleTapDebounceGate(debounce_ms=400)
        gate.attempt_confirm(receipt=_FIXTURE['receipt'], handoff=_FIXTURE['handoff'],
                             expected_sha256=_GOOD_SHA, now_ms=0)
        r2 = gate.attempt_confirm(receipt=_FIXTURE['receipt'], handoff=_FIXTURE['handoff'],
                                  expected_sha256=_GOOD_SHA, now_ms=399)
        self.assertFalse(r2['dispatched'])


class TestCockpitBindingIntegration(unittest.TestCase):
    def test_bound_request_allows_dispatch(self):
        req, conf = _make_binding()
        gate = MobileConfirmDoubleTapDebounceGate()
        r = gate.attempt_confirm(receipt=_FIXTURE['receipt'], handoff=_FIXTURE['handoff'],
                                 expected_sha256=_GOOD_SHA, now_ms=5000,
                                 request=req, confirmation=conf)
        self.assertTrue(r['dispatched'])

    def test_mismatched_binding_blocks(self):
        req, conf = _make_binding()
        conf['turn'] = 'e' * 32
        gate = MobileConfirmDoubleTapDebounceGate()
        r = gate.attempt_confirm(receipt=_FIXTURE['receipt'], handoff=_FIXTURE['handoff'],
                                 expected_sha256=_GOOD_SHA, now_ms=5000,
                                 request=req, confirmation=conf)
        self.assertFalse(r['dispatched'])
        self.assertEqual(gate.focus, 'cancel')


class TestRegression(unittest.TestCase):
    def test_duplicate_dispatch_drops_from_2_to_1(self):
        gate = MobileConfirmDoubleTapDebounceGate()
        gate.attempt_confirm(receipt=_FIXTURE['receipt'], handoff=_FIXTURE['handoff'],
                             expected_sha256=_GOOD_SHA, now_ms=100)
        gate.attempt_confirm(receipt=_FIXTURE['receipt'], handoff=_FIXTURE['handoff'],
                             expected_sha256=_GOOD_SHA, now_ms=150)
        self.assertEqual(gate.dispatch_count, 1)

    def test_existing_cockpit_binding_still_works(self):
        req, conf = _make_binding()
        verdict = check_binding(req, conf)
        self.assertEqual(verdict.get('verdict'), 'BOUND')


if __name__ == '__main__':
    unittest.main()
