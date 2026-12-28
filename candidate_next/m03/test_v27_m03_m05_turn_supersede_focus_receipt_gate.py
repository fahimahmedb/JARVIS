import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_m03_m05_turn_supersede_focus_receipt_gate import (
    begin_turn, supersede, complete_turn, supersede_receipt_count, new_state,
    SupersedeRefusal, REASON_NO_ACTIVE_TURN, REASON_ALREADY_SUPERSEDED,
    REASON_LATE_COMPLETION, REASON_TURN_ID_CONFLICT, FOCUS_COMPOSER,
    STATUS_SUPERSEDED, STATUS_COMPLETED, REASON_SUPERSEDED,
)

CID = 'a' * 32
T1 = 'b' * 32
T2 = 'c' * 32
T3 = 'd' * 32


class TestSupersedeNominal(unittest.TestCase):
    def test_supersede_restores_focus_and_one_receipt(self):
        s = new_state()
        begin_turn(s, CID, T1, 0)
        receipt = supersede(s, CID, T2)
        self.assertEqual(s['focus'], FOCUS_COMPOSER)
        self.assertEqual(supersede_receipt_count(s, CID), 1)
        self.assertIn('receipt_sha256', receipt)

    def test_superseded_turn_status(self):
        s = new_state()
        begin_turn(s, CID, T1, 0)
        supersede(s, CID, T2)
        self.assertEqual(s['conversations'][CID][T1]['status'], STATUS_SUPERSEDED)

    def test_new_turn_becomes_active(self):
        s = new_state()
        begin_turn(s, CID, T1, 0)
        supersede(s, CID, T2)
        self.assertEqual(s['active_turn'][CID], T2)
        self.assertEqual(s['conversations'][CID][T2]['status'], 'ACTIVE')


class TestSupersedeBoundary(unittest.TestCase):
    def test_new_turn_equals_active_rejected(self):
        s = new_state()
        begin_turn(s, CID, T1, 0)
        with self.assertRaises(SupersedeRefusal) as ctx:
            supersede(s, CID, T1)
        self.assertEqual(ctx.exception.reason, REASON_TURN_ID_CONFLICT)

    def test_new_turn_already_in_conversation_rejected(self):
        s = new_state()
        begin_turn(s, CID, T1, 0)
        supersede(s, CID, T2)
        # T2 is now active; try superseding T2 with T2 again
        with self.assertRaises(SupersedeRefusal) as ctx:
            supersede(s, CID, T2)
        self.assertEqual(ctx.exception.reason, REASON_TURN_ID_CONFLICT)

    def test_new_turn_previously_superseded_rejected(self):
        s = new_state()
        begin_turn(s, CID, T1, 0)
        supersede(s, CID, T2)
        supersede(s, CID, T3)
        # T1 is SUPERSEDED; try using it as new_turn_id
        with self.assertRaises(SupersedeRefusal) as ctx:
            supersede(s, CID, T1)
        self.assertEqual(ctx.exception.reason, REASON_TURN_ID_CONFLICT)

    def test_complete_after_supersede_rejected(self):
        s = new_state()
        begin_turn(s, CID, T1, 0)
        supersede(s, CID, T2)
        with self.assertRaises(SupersedeRefusal) as ctx:
            complete_turn(s, CID, T1)
        self.assertEqual(ctx.exception.reason, REASON_LATE_COMPLETION)

    def test_epoch_increments(self):
        s = new_state()
        begin_turn(s, CID, T1, 0)
        supersede(s, CID, T2)
        self.assertEqual(s['conversations'][CID][T2]['epoch'], 1)


class TestSupersedeNegative(unittest.TestCase):
    def test_no_active_turn_rejected(self):
        s = new_state()
        with self.assertRaises(SupersedeRefusal) as ctx:
            supersede(s, CID, T1)
        self.assertEqual(ctx.exception.reason, REASON_NO_ACTIVE_TURN)
        self.assertEqual(s['focus'], 'IDLE')
        self.assertEqual(len(s['receipts']), 0)

    def test_double_supersede_same_turn_truly_rejected(self):
        s = new_state()
        begin_turn(s, CID, T1, 0)
        begin_turn  # noqa - just referencing
        # Supersede T1 with T2
        supersede(s, CID, T2)
        # T2 is now active. Try to supersede T2 back with T1.
        # T1 already exists (superseded), so this must be rejected.
        with self.assertRaises(SupersedeRefusal) as ctx:
            supersede(s, CID, T1)
        self.assertEqual(ctx.exception.reason, REASON_TURN_ID_CONFLICT)
        # T1 still has exactly one supersede receipt
        t1_receipts = [r for r in s['receipts'] if r.get('superseded_turn_id') == T1]
        self.assertEqual(len(t1_receipts), 1)

    def test_invalid_id_rejected(self):
        s = new_state()
        with self.assertRaises(SupersedeRefusal):
            supersede(s, 'short', T1)

    def test_complete_normal_turn_clears_active(self):
        s = new_state()
        begin_turn(s, CID, T1, 0)
        complete_turn(s, CID, T1)
        self.assertEqual(s['focus'], FOCUS_COMPOSER)
        self.assertNotIn(CID, s['active_turn'])

    def test_constant_superseded_is_correctly_spelled(self):
        self.assertEqual(REASON_SUPERSEDED, 'SUPERSEDED')


if __name__ == '__main__':
    unittest.main()
