import sys, pathlib, unittest, types
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_m05_mobile_confirm_double_tap_debounce_gate import (
    DoubleTapDebounceGate, DebounceRefusal, _sha, _canonical, _canonical_confirm, receipt_stable
)
from v27_m05_cockpit_confirmation_turn_binding_gate import sha as cockpit_sha, canonical as cockpit_canonical

CID_A = 'a' * 64
CID_B = 'b' * 64

class TestNominal(unittest.TestCase):
    def test_first_tap_arms_returns_none(self):
        g = DoubleTapDebounceGate(0.5)
        self.assertIsNone(g.tap(CID_A, now=0.0))
        self.assertEqual(g.state, 'ARMED')

    def test_second_tap_emits_confirm_and_receipt(self):
        g = DoubleTapDebounceGate(0.5)
        g.tap(CID_A, now=0.0)
        r = g.tap(CID_A, now=0.3)
        self.assertIsNotNone(r)
        self.assertEqual(r['confirmation_id'], CID_A)

    def test_receipt_stable_readback(self):
        g = DoubleTapDebounceGate(0.5)
        g.tap(CID_A, now=0.0); g.tap(CID_A, now=0.1)
        self.assertTrue(receipt_stable(g, CID_A))

    def test_window_expiry_rearms(self):
        g = DoubleTapDebounceGate(0.5)
        g.tap(CID_A, now=0.0)
        self.assertIsNone(g.tap(CID_B, now=1.0))
        self.assertEqual(g.state, 'ARMED')

class TestBoundary(unittest.TestCase):
    def test_delta_exactly_equal_window_confirms(self):
        g = DoubleTapDebounceGate(0.5)
        g.tap(CID_A, now=0.0)
        r = g.tap(CID_A, now=0.5)
        self.assertIsNotNone(r)
        self.assertEqual(g.state, 'IN_FLIGHT')

    def test_delta_just_over_window_rearms(self):
        g = DoubleTapDebounceGate(0.5)
        g.tap(CID_A, now=0.0)
        r = g.tap(CID_B, now=0.500001)
        self.assertIsNone(r)
        self.assertEqual(g.state, 'ARMED')
        self.assertEqual(g._confirm_id, CID_B)

class TestNegative(unittest.TestCase):
    def test_third_tap_in_flight_no_duplicate(self):
        g = DoubleTapDebounceGate(0.5)
        g.tap(CID_A, now=0.0); g.tap(CID_A, now=0.1)
        self.assertIsNone(g.tap(CID_B, now=0.2))
        self.assertEqual(g.receipt['confirmation_id'], CID_A)

    def test_second_tap_different_id_confirms_armed_id(self):
        g = DoubleTapDebounceGate(0.5)
        g.tap(CID_A, now=0.0)
        r = g.tap(CID_B, now=0.2)
        self.assertIsNotNone(r)
        self.assertEqual(r['confirmation_id'], CID_A)

    def test_cancel_while_armed_zero_confirms(self):
        g = DoubleTapDebounceGate(0.5)
        g.tap(CID_A, now=0.0); g.cancel()
        self.assertEqual(g.state, 'IDLE'); self.assertIsNone(g.receipt)

    def test_dismiss_while_armed_zero_confirms(self):
        g = DoubleTapDebounceGate(0.5)
        g.tap(CID_A, now=0.0); g.dismiss()
        self.assertEqual(g.state, 'IDLE'); self.assertIsNone(g.receipt)

    def test_cancel_after_emit_raises(self):
        g = DoubleTapDebounceGate(0.5)
        g.tap(CID_A, now=0.0); g.tap(CID_A, now=0.1)
        with self.assertRaises(DebounceRefusal): g.cancel()

    def test_invalid_id_refused(self):
        g = DoubleTapDebounceGate(0.5)
        with self.assertRaises(DebounceRefusal): g.tap('short')

    def test_invalid_window_refused(self):
        with self.assertRaises(DebounceRefusal): DoubleTapDebounceGate(0)

    def test_clock_regression_raises(self):
        g = DoubleTapDebounceGate(0.5)
        g.tap(CID_A, now=1.0)
        with self.assertRaises(DebounceRefusal) as ctx: g.tap(CID_A, now=0.5)
        self.assertEqual(ctx.exception.reason, 'CLOCK_REGRESSION')

    def test_receipt_immutable(self):
        g = DoubleTapDebounceGate(0.5)
        g.tap(CID_A, now=0.0); r = g.tap(CID_A, now=0.1)
        with self.assertRaises(TypeError): r['confirmation_id'] = CID_B

    def test_clock_non_numeric_refused(self):
        g = DoubleTapDebounceGate(0.5)
        with self.assertRaises(DebounceRefusal): g.tap(CID_A, now='bad')

class TestCockpitWiring(unittest.TestCase):
    def test_receipt_digest_matches_cockpit_sha_canonical(self):
        """Wiring proof: receipt digest equals cockpit gate's sha(canonical(struct))."""
        g = DoubleTapDebounceGate(0.5)
        g.tap(CID_A, now=0.0); r = g.tap(CID_A, now=0.1)
        struct = {'confirmation_id': CID_A, 'schema': 'm05.mobile.confirm.v1'}
        expected = cockpit_sha(cockpit_canonical(struct))
        self.assertEqual(r['receipt_digest'], expected)

    def test_canonical_function_produces_identical_json(self):
        d = {'b': 2, 'a': 1}
        self.assertEqual(_canonical(d), cockpit_canonical(d))

    def test_sha_function_produces_identical_digest(self):
        self.assertEqual(_sha('hello'), cockpit_sha('hello'))

    def test_receipt_is_mapping_proxy(self):
        g = DoubleTapDebounceGate(0.5)
        g.tap(CID_A, now=0.0); r = g.tap(CID_A, now=0.1)
        self.assertIsInstance(r, types.MappingProxyType)

if __name__ == '__main__':
    unittest.main()
