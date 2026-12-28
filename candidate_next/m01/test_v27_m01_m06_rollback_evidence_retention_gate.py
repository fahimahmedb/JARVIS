import sys, pathlib, unittest, os, tempfile, json
from pathlib import Path
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_m01_m06_rollback_evidence_retention_gate import (
    EvidenceStore, RollbackGate, RollbackGateError, STAGES, _sha256, _canonical,
)

class Base(unittest.TestCase):
    def setUp(self):
        fd, self.tmp_path = tempfile.mkstemp(suffix='.json')
        os.close(fd); os.unlink(self.tmp_path)
        self.store = EvidenceStore(self.tmp_path)
        self.gate = RollbackGate(self.store)
    def tearDown(self):
        if os.path.isfile(self.tmp_path): os.unlink(self.tmp_path)

class TestNominal(Base):
    def test_record_writes_digest(self):
        d = self.gate.record_rollback('rel-1', 'M03', 'undo', {'x': 1})
        self.assertEqual(len(d), 64)
        self.assertTrue(all(c in '0123456789abcdef' for c in d))
        self.assertEqual(self.store.count, 1)

    def test_replay_same_payload_returns_same_digest(self):
        d1 = self.gate.record_rollback('rel-1', 'M03', 'undo', {'x': 1})
        d2 = self.gate.record_rollback('rel-1', 'M03', 'undo', {'x': 1})
        self.assertEqual(d1, d2)
        self.assertEqual(self.store.count, 1)

    def test_restart_survives_via_disk(self):
        d = self.gate.record_rollback('rel-R', 'M02', 'rb', {'k': 7})
        store2 = EvidenceStore(self.tmp_path)
        gate2 = RollbackGate(store2)
        ev = gate2.get_evidence('rel-R', 'M02', 'rb')
        self.assertEqual(ev['digest'], d)

    def test_no_duplicate_after_restart(self):
        self.gate.record_rollback('rel-Q', 'M05', 's', {'a': 2})
        store2 = EvidenceStore(self.tmp_path)
        gate2 = RollbackGate(store2)
        gate2.record_rollback('rel-Q', 'M05', 's', {'a': 2})
        self.assertEqual(store2.count, 1)

    def test_all_stages(self):
        for st in STAGES:
            self.gate.record_rollback('rel-Z', st, 's1', {'stage': st})
        self.assertEqual(self.store.count, 6)

    def test_distinct_steps_same_release(self):
        self.gate.record_rollback('rel-A', 'M04', 'step1', {'p': 1})
        self.gate.record_rollback('rel-A', 'M04', 'step2', {'p': 2})
        self.assertEqual(self.store.count, 2)

    def test_verify_digest_ok(self):
        d = self.gate.record_rollback('rel-V', 'M01', 'x', {'q': 0})
        self.assertTrue(self.gate.verify_digest('rel-V', 'M01', 'x', d))

class TestNegative(Base):
    def test_empty_id_rejected(self):
        with self.assertRaises(RollbackGateError) as ctx:
            self.gate.record_rollback('', 'M01', 's', {})
        self.assertEqual(ctx.exception.reason, 'INVALID_ID')

    def test_invalid_stage_rejected(self):
        with self.assertRaises(RollbackGateError) as ctx:
            self.gate.record_rollback('r', 'M99', 's', {})
        self.assertEqual(ctx.exception.reason, 'INVALID_STAGE')

    def test_non_dict_payload_rejected(self):
        with self.assertRaises(RollbackGateError) as ctx:
            self.gate.record_rollback('r', 'M01', 's', 'str')
        self.assertEqual(ctx.exception.reason, 'INVALID_PAYLOAD')

    def test_non_hex_digest_rejected(self):
        self.gate.record_rollback('r', 'M01', 's', {'a': 1})
        with self.assertRaises(RollbackGateError) as ctx:
            self.gate.verify_digest('r', 'M01', 's', 'g' * 64)
        self.assertEqual(ctx.exception.reason, 'INVALID_DIGEST')

    def test_corrupt_json_rejected(self):
        Path(self.tmp_path).write_text('{bad')
        with self.assertRaises(RollbackGateError) as ctx:
            EvidenceStore(self.tmp_path)
        self.assertEqual(ctx.exception.reason, 'CORRUPT_SNAPSHOT')

    def test_valid_json_non_dict_rejected(self):
        Path(self.tmp_path).write_text('[]')
        with self.assertRaises(RollbackGateError) as ctx:
            EvidenceStore(self.tmp_path)
        self.assertEqual(ctx.exception.reason, 'CORRUPT_SNAPSHOT')

    def test_missing_evidence_not_found(self):
        with self.assertRaises(RollbackGateError) as ctx:
            self.gate.get_evidence('nope', 'M01', 's')
        self.assertEqual(ctx.exception.reason, 'NOT_FOUND')

    def test_empty_step_rejected(self):
        with self.assertRaises(RollbackGateError) as ctx:
            self.gate.record_rollback('r', 'M01', '', {})
        self.assertEqual(ctx.exception.reason, 'INVALID_STEP')

class TestPayloadConcordance(Base):
    def test_replay_different_payload_raises(self):
        self.gate.record_rollback('r', 'M01', 's', {'x': 1})
        with self.assertRaises(RollbackGateError) as ctx:
            self.gate.record_rollback('r', 'M01', 's', {'x': 2})
        self.assertEqual(ctx.exception.reason, 'PAYLOAD_CONFLICT')

    def test_replay_different_payload_no_state_mutation(self):
        d = self.gate.record_rollback('r', 'M01', 's', {'x': 1})
        with self.assertRaises(RollbackGateError):
            self.gate.record_rollback('r', 'M01', 's', {'y': 99})
        ev = self.gate.get_evidence('r', 'M01', 's')
        self.assertEqual(ev['rollback_payload'], {'x': 1})
        self.assertEqual(ev['digest'], d)
        self.assertEqual(self.store.count, 1)

class TestStructuralValidation(Base):
    def test_corrupt_digest_in_record_rejected(self):
        self.gate.record_rollback('r', 'M01', 's', {'a': 1})
        rec = self.store._records[next(iter(self.store._records))]
        rec['digest'] = 'not_hex'
        self.store._flush()
        with self.assertRaises(RollbackGateError) as ctx:
            EvidenceStore(self.tmp_path)
        self.assertEqual(ctx.exception.reason, 'CORRUPT_SNAPSHOT')

    def test_corrupt_stage_in_record_rejected(self):
        self.gate.record_rollback('r', 'M01', 's', {'a': 1})
        rec = self.store._records[next(iter(self.store._records))]
        rec['stage'] = 'BAD'
        self.store._flush()
        with self.assertRaises(RollbackGateError) as ctx:
            EvidenceStore(self.tmp_path)
        self.assertEqual(ctx.exception.reason, 'CORRUPT_SNAPSHOT')

    def test_corrupt_payload_in_record_rejected(self):
        self.gate.record_rollback('r', 'M01', 's', {'a': 1})
        rec = self.store._records[next(iter(self.store._records))]
        rec['rollback_payload'] = 'not_a_dict'
        self.store._flush()
        with self.assertRaises(RollbackGateError) as ctx:
            EvidenceStore(self.tmp_path)
        self.assertEqual(ctx.exception.reason, 'CORRUPT_SNAPSHOT')

class TestAtomicWrite(Base):
    def test_flush_leaves_no_temp_files(self):
        self.gate.record_rollback('r', 'M01', 's', {'a': 1})
        tmps = [f for f in os.listdir(os.path.dirname(self.tmp_path))
                if f.startswith('.rb_ev_')]
        self.assertEqual(tmps, [])
