import sys, pathlib, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_m01_m03_torn_rollback_record_recovery_gate import (
    GateRefusal, RecoveryGate, validate_rollback_record, compute_digest,
    ROLLBACK_VERSION, REASON_TORN, REASON_VERSION, REASON_MISSING_FIELD,
    REASON_CHECKSUM, REASON_EPOCH_REGRESSION, REASON_SCHEMA_INVALID,
    REASON_DUPLICATE_REPLAY, REASON_STATUS_INVALID,
)


def _rec(epoch=1, key='a' * 32, status='rolled_back'):
    r = {'version': ROLLBACK_VERSION, 'idempotency_key': key, 'epoch': epoch, 'status': status}
    r['digest'] = compute_digest(r)
    return r


class TestNominal(unittest.TestCase):
    def test_valid_record_passes(self):
        gate = RecoveryGate()
        res = gate.commit_rollback(_rec(), 'conv1')
        self.assertEqual(res['status'], 'gate_passed')

    def test_replay_idempotent_same_payload(self):
        gate = RecoveryGate()
        rec = _rec()
        gate.commit_rollback(rec, 'conv1')
        res = gate.replay(rec, 'conv1')
        self.assertEqual(res['status'], 'idempotent_replay')
        self.assertFalse(res['side_effect'])

    def test_restart_snapshot_restore(self):
        gate = RecoveryGate()
        rec = _rec()
        gate.commit_rollback(rec, 'conv1')
        snap = gate.snapshot()
        gate2 = RecoveryGate.from_snapshot(snap)
        res = gate2.replay(rec, 'conv1')
        self.assertEqual(res['status'], 'idempotent_replay')
        self.assertEqual(len(gate2.committed), 1)

    def test_advance_epoch(self):
        gate = RecoveryGate()
        gate.commit_rollback(_rec(epoch=2, key='a' * 32), 'c')
        res = gate.commit_rollback(_rec(epoch=5, key='b' * 32), 'c')
        self.assertEqual(res['status'], 'gate_passed')
        self.assertEqual(gate.epochs['c'], 5)


class TestBoundary(unittest.TestCase):
    def test_unknown_version(self):
        r = _rec(); r['version'] = 99; r['digest'] = compute_digest(r)
        with self.assertRaises(GateRefusal) as ctx:
            validate_rollback_record(r)
        self.assertEqual(ctx.exception.reason, REASON_VERSION)

    def test_missing_digest_field(self):
        r = {'version': 1, 'idempotency_key': 'a' * 32, 'epoch': 1, 'status': 'rolled_back'}
        with self.assertRaises(GateRefusal) as ctx:
            validate_rollback_record(r)
        self.assertEqual(ctx.exception.reason, REASON_TORN)

    def test_epoch_regression_rolled_back_rejected(self):
        gate = RecoveryGate()
        gate.commit_rollback(_rec(epoch=5, status='rolled_back'), 'c')
        with self.assertRaises(GateRefusal) as ctx:
            gate.commit_rollback(_rec(epoch=3, key='b' * 32, status='rolled_back'), 'c')
        self.assertEqual(ctx.exception.reason, REASON_EPOCH_REGRESSION)

    def test_invalid_status(self):
        r = _rec(status='bogus'); r['digest'] = compute_digest(r)
        with self.assertRaises(GateRefusal) as ctx:
            validate_rollback_record(r)
        self.assertEqual(ctx.exception.reason, REASON_STATUS_INVALID)

    def test_bool_epoch_rejected(self):
        r = _rec(epoch=True); r['digest'] = compute_digest(r)
        with self.assertRaises(GateRefusal) as ctx:
            validate_rollback_record(r)
        self.assertEqual(ctx.exception.reason, REASON_SCHEMA_INVALID)

    def test_bad_idempotency_key(self):
        r = _rec(key='ZZ'); r['digest'] = compute_digest(r)
        with self.assertRaises(GateRefusal) as ctx:
            validate_rollback_record(r)
        self.assertEqual(ctx.exception.reason, REASON_SCHEMA_INVALID)


class TestNegative(unittest.TestCase):
    def test_truncated_digest_detected_as_torn(self):
        r = _rec(); r['digest'] = r['digest'][:40]
        with self.assertRaises(GateRefusal) as ctx:
            validate_rollback_record(r)
        self.assertEqual(ctx.exception.reason, REASON_TORN)

    def test_checksum_mismatch_no_mutation(self):
        gate = RecoveryGate()
        r = _rec(epoch=99); r['digest'] = compute_digest(_rec(epoch=1))
        with self.assertRaises(GateRefusal) as ctx:
            gate.commit_rollback(r, 'c')
        self.assertEqual(ctx.exception.reason, REASON_CHECKSUM)
        self.assertEqual(len(gate.committed), 0)
        self.assertEqual(len(gate.epochs), 0)

    def test_replay_conflict_different_payload(self):
        gate = RecoveryGate()
        gate.commit_rollback(_rec(epoch=1), 'c')
        conflicting = _rec(epoch=1)
        conflicting['status'] = 'committed'
        conflicting['digest'] = compute_digest(conflicting)
        with self.assertRaises(GateRefusal) as ctx:
            gate.replay(conflicting, 'c')
        self.assertEqual(ctx.exception.reason, REASON_DUPLICATE_REPLAY)

    def test_non_dict_rejected(self):
        with self.assertRaises(GateRefusal) as ctx:
            validate_rollback_record("x")
        self.assertEqual(ctx.exception.reason, REASON_SCHEMA_INVALID)

    def test_extra_fields_rejected(self):
        r = _rec(); r['extra'] = 1; r['digest'] = compute_digest(r)
        with self.assertRaises(GateRefusal) as ctx:
            validate_rollback_record(r)
        self.assertEqual(ctx.exception.reason, REASON_SCHEMA_INVALID)

    def test_no_overwrite_newer_epoch(self):
        gate = RecoveryGate()
        gate.commit_rollback(_rec(epoch=10, key='a' * 32), 'c')
        with self.assertRaises(GateRefusal) as ctx:
            gate.commit_rollback(_rec(epoch=3, key='b' * 32), 'c')
        self.assertEqual(ctx.exception.reason, REASON_EPOCH_REGRESSION)
        self.assertEqual(gate.epochs['c'], 10)


if __name__ == '__main__':
    unittest.main()
