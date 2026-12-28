import sys
import pathlib
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_m02_m06_refusal_tie_receipt_handoff import (
    emit_tie_explanation, handoff_to_m06, m06_readback, SCHEMA, HANDOFF_SCHEMA,
)


class TestNominal(unittest.TestCase):
    def test_full_handoff(self):
        exp = emit_tie_explanation('t1', 'rcpt-99', 'REFUSAL_TIE_EXACT')
        self.assertEqual(exp['schema'], SCHEMA)
        h = handoff_to_m06(exp)
        self.assertEqual(h['schema'], HANDOFF_SCHEMA)
        r = m06_readback(h, 'rcpt-99', 'REFUSAL_TIE_EXACT')
        self.assertTrue(r['positive'])
        self.assertEqual(r['tie_reason'], 'REFUSAL_TIE_EXACT')
        self.assertEqual(r['receipt_id'], 'rcpt-99')

    def test_no_fields_dropped(self):
        exp = emit_tie_explanation('t2', 'rcpt-01', 'TIE_MULTI')
        h = handoff_to_m06(exp)
        r = m06_readback(h, 'rcpt-01', 'TIE_MULTI')
        self.assertEqual(r['turn_id'], 't2')


class TestBoundary(unittest.TestCase):
    def test_long_reason(self):
        long_reason = 'X' * 500
        exp = emit_tie_explanation('t3', 'r', long_reason)
        h = handoff_to_m06(exp)
        r = m06_readback(h, 'r', long_reason)
        self.assertTrue(r['positive'])

    def test_unicode_receipt(self):
        exp = emit_tie_explanation('t4', 'receipt\u00e9', 'reason')
        h = handoff_to_m06(exp)
        r = m06_readback(h, 'receipt\u00e9', 'reason')
        self.assertTrue(r['positive'])


class TestNegative(unittest.TestCase):
    def test_missing_receipt_id_refused(self):
        with self.assertRaises(ValueError) as ctx:
            emit_tie_explanation('t1', '', 'reason')
        self.assertIn('MISSING_RECEIPT_ID', str(ctx.exception))

    def test_none_receipt_id_refused(self):
        with self.assertRaises(ValueError):
            emit_tie_explanation('t1', None, 'reason')

    def test_identity_mismatch_rejected(self):
        exp = emit_tie_explanation('t1', 'rcpt-A', 'reason1')
        h = handoff_to_m06(exp)
        r = m06_readback(h, 'rcpt-B', 'reason1')
        self.assertFalse(r['positive'])
        self.assertEqual(r['reason'], 'RECEIPT_ID_MISMATCH')

    def test_tie_reason_mismatch_rejected(self):
        exp = emit_tie_explanation('t1', 'rcpt-A', 'reason1')
        h = handoff_to_m06(exp)
        r = m06_readback(h, 'rcpt-A', 'reason2')
        self.assertFalse(r['positive'])
        self.assertEqual(r['reason'], 'TIE_REASON_MISMATCH')

    def test_missing_expected_receipt_id(self):
        exp = emit_tie_explanation('t1', 'rcpt-A', 'r')
        h = handoff_to_m06(exp)
        r = m06_readback(h, '', 'r')
        self.assertFalse(r['positive'])
        self.assertEqual(r['reason'], 'EXPECTED_RECEIPT_ID_MISSING')

    def test_schema_drift_rejected(self):
        exp = emit_tie_explanation('t1', 'r', 're')
        exp['schema'] = 'BAD'
        with self.assertRaises(ValueError):
            handoff_to_m06(exp)

    def test_empty_tie_reason_refused(self):
        with self.assertRaises(ValueError):
            emit_tie_explanation('t1', 'rcpt', '   ')

    def test_tampered_payload(self):
        exp = emit_tie_explanation('t1', 'r', 're')
        exp['tie_reason'] = 'TAMPERED'
        with self.assertRaises(ValueError) as ctx:
            handoff_to_m06(exp)
        self.assertIn('PAYLOAD_DIGEST_DRIFT', str(ctx.exception))


if __name__ == '__main__':
    unittest.main()
