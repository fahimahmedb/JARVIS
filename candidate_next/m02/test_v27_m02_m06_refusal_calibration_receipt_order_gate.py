"""Tests wired to real v30 constructors and M06 quote_neighbours."""

import sys
import pathlib
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / 'm06'))

from v27_m02_m06_refusal_calibration_receipt_order_gate import (
    emit_calibration_receipts, verify_calibration_gate)
from v30_owner_probe_phase_receipt_exact_counts import train_receipt, use_receipt
from owner_1227f_l10_receipt_quote_left_right_context import quote_neighbours

EPOCH = 42
BUILD = 'abc123'
CTX = 'outcome was refused here'


def _confirmation(train_n=1, use_n=1, epoch=EPOCH, ctx=CTX):
    return {'epoch': epoch, 'confirmed_train_count': train_n,
            'confirmed_use_count': use_n, 'quote_context': ctx}


class TestNominal(unittest.TestCase):
    def test_emit_and_verify(self):
        receipts = emit_calibration_receipts(
            'f1', epoch=EPOCH, build=BUILD, lesson_tid='L1',
            program='p1', control_tid='C1', points=[(1, 2, 't1')],
            retirement_tid='R1')
        result = verify_calibration_gate(receipts, _confirmation(),
                                         epoch=EPOCH, build=BUILD)
        self.assertTrue(result['accepted'], result['reasons'])
        self.assertEqual(result['exact_counts'], {'train': 1, 'use': 1})

    def test_real_constructors(self):
        tr = train_receipt('f1', epoch=EPOCH, build=BUILD, lesson_tid='L1',
                           program='p1', control_tid='C1', seq=0)
        ur = use_receipt('f1', epoch=EPOCH, build=BUILD, lesson_tid='L1',
                         program='p1', points=[(1, 2, 't1')],
                         retirement_tid='R1', seq=1)
        result = verify_calibration_gate([tr, ur], _confirmation(),
                                         epoch=EPOCH, build=BUILD)
        self.assertTrue(result['accepted'])


class TestTrainBeforeUse(unittest.TestCase):
    def test_use_before_train_rejected(self):
        tr = train_receipt('f1', epoch=EPOCH, build=BUILD, lesson_tid='L1',
                           program='p1', control_tid='C1', seq=5)
        ur = use_receipt('f1', epoch=EPOCH, build=BUILD, lesson_tid='L1',
                         program='p1', points=[(1, 2, 't1')],
                         retirement_tid='R1', seq=3)
        result = verify_calibration_gate([ur, tr], _confirmation(),
                                         epoch=EPOCH, build=BUILD)
        self.assertFalse(result['accepted'])
        self.assertIn('TRAIN_NOT_BEFORE_USE', result['reasons'])

    def test_equal_seq_rejected(self):
        tr = train_receipt('f1', epoch=EPOCH, build=BUILD, lesson_tid='L1',
                           program='p1', control_tid='C1', seq=1)
        ur = use_receipt('f1', epoch=EPOCH, build=BUILD, lesson_tid='L1',
                         program='p1', points=[(1, 2, 't1')],
                         retirement_tid='R1', seq=1)
        result = verify_calibration_gate([tr, ur], _confirmation(),
                                         epoch=EPOCH, build=BUILD)
        self.assertFalse(result['accepted'])
        self.assertIn('TRAIN_NOT_BEFORE_USE', result['reasons'])


class TestNegative(unittest.TestCase):
    def test_missing(self):
        r = verify_calibration_gate([], _confirmation(), epoch=EPOCH, build=BUILD)
        self.assertFalse(r['accepted'])
        self.assertIn('M02_RECEIPT_MISSING', r['reasons'])

    def test_replay(self):
        receipts = emit_calibration_receipts(
            'f1', epoch=EPOCH, build=BUILD, lesson_tid='L1',
            program='p1', control_tid='C1', points=[(1, 2, 't1')],
            retirement_tid='R1')
        dup = dict(receipts[0]); dup['seq'] = 2
        r = verify_calibration_gate(receipts + [dup], _confirmation(2, 1),
                                    epoch=EPOCH, build=BUILD)
        self.assertIn('REPLAY_DETECTED', r['reasons'])

    def test_count_mismatch(self):
        receipts = emit_calibration_receipts(
            'f1', epoch=EPOCH, build=BUILD, lesson_tid='L1',
            program='p1', control_tid='C1', points=[(1, 2, 't1')],
            retirement_tid='R1')
        r = verify_calibration_gate(receipts, _confirmation(5, 1),
                                    epoch=EPOCH, build=BUILD)
        self.assertIn('TRAIN_COUNT_MISMATCH', r['reasons'])

    def test_no_quote_context(self):
        receipts = emit_calibration_receipts(
            'f1', epoch=EPOCH, build=BUILD, lesson_tid='L1',
            program='p1', control_tid='C1', points=[(1, 2, 't1')],
            retirement_tid='R1')
        r = verify_calibration_gate(receipts, _confirmation(ctx=''),
                                    epoch=EPOCH, build=BUILD)
        self.assertFalse(r['accepted'])


if __name__ == '__main__':
    unittest.main()
