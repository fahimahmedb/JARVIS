"""Tests for v27_m01_restart_idempotent_release_schema_gate."""
import sys, pathlib, unittest, hashlib, tempfile, os
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_m01_restart_idempotent_release_schema_gate import (
    SchemaGateError, ReconciliationState, reconcile, validate_schema)
from release_inventory import build_inventory, inventory_hash


def _make_receipt(n=2, path_prefix='lib'):
    files = [{'path': f'{path_prefix}/mod{i}.py',
              'sha256': hashlib.sha256(f'mod{i}'.encode()).hexdigest(),
              'size': 10 + i, 'containment': 'package-contained'}
             for i in range(n)]
    return {'schema': 'release/1', 'source_version': 'v27', 'files': files}


def _tmp_path():
    fd, path = tempfile.mkstemp(suffix='.json')
    os.close(fd)
    return path


class TestSchemaGate(unittest.TestCase):
    def test_valid_schema_passes(self):
        validate_schema(_make_receipt())

    def test_missing_keys_rejected(self):
        with self.assertRaises(SchemaGateError):
            validate_schema({'schema': 'release/1'})

    def test_wrong_schema_value_rejected(self):
        r = _make_receipt(); r['schema'] = 'release/2'
        with self.assertRaises(SchemaGateError):
            validate_schema(r)

    def test_empty_source_version_rejected(self):
        r = _make_receipt(); r['source_version'] = ''
        with self.assertRaises(SchemaGateError):
            validate_schema(r)

    def test_non_hex_sha256_rejected(self):
        r = _make_receipt(n=1); r['files'][0]['sha256'] = 'z' * 64
        with self.assertRaises(SchemaGateError):
            validate_schema(r)

    def test_bad_containment_rejected(self):
        r = _make_receipt(n=1); r['files'][0]['containment'] = 'unknown'
        with self.assertRaises(SchemaGateError):
            validate_schema(r)

    def test_path_at_max_len_boundary(self):
        r = _make_receipt(n=1); r['files'][0]['path'] = 'a' * 2048
        validate_schema(r)

    def test_path_exceeds_max_rejected(self):
        r = _make_receipt(n=1); r['files'][0]['path'] = 'a' * 2049
        with self.assertRaises(SchemaGateError):
            validate_schema(r)


class TestReconcileIdempotent(unittest.TestCase):
    def test_first_call_mutates_and_returns_inventory(self):
        state = ReconciliationState()
        result = reconcile(_make_receipt(), state, 'T1')
        self.assertEqual(result['status'], 'COMMITTED')
        self.assertEqual(result['mutations'], 1)
        self.assertIn('inventory', result)
        expected_h = inventory_hash(result['inventory'])
        self.assertEqual(result['inventory_sha256'], expected_h)

    def test_replay_is_noop_with_same_digest(self):
        state = ReconciliationState()
        r = _make_receipt()
        r1 = reconcile(r, state, 'T1')
        r2 = reconcile(r, state, 'T1')
        self.assertEqual(r2['status'], 'NOOP')
        self.assertEqual(r2['mutations'], 0)
        self.assertEqual(r1['inventory_sha256'], r2['inventory_sha256'])

    def test_restart_preserves_idempotence(self):
        path = _tmp_path()
        try:
            state1 = ReconciliationState(state_file=path)
            r = _make_receipt()
            res1 = reconcile(r, state1, 'T1')
            state2 = ReconciliationState(state_file=path)
            res2 = reconcile(r, state2, 'T1')
            self.assertEqual(res2['status'], 'NOOP')
            self.assertEqual(res1['inventory_sha256'], res2['inventory_sha256'])
        finally:
            os.unlink(path)

    def test_conflicting_duplicate_after_restart(self):
        path = _tmp_path()
        try:
            state1 = ReconciliationState(state_file=path)
            reconcile(_make_receipt(n=2), state1, 'T1')
            state2 = ReconciliationState(state_file=path)
            with self.assertRaises(SchemaGateError) as ctx:
                reconcile(_make_receipt(n=3), state2, 'T1')
            self.assertIn('CONFLICTING_DUPLICATE', str(ctx.exception))
        finally:
            os.unlink(path)

    def test_schema_reject_before_mutation(self):
        state = ReconciliationState()
        with self.assertRaises(SchemaGateError):
            reconcile({'schema': 'x'}, state, 'T1')
        self.assertFalse(state.has('T1'))

    def test_truncated_schema_rejected(self):
        state = ReconciliationState()
        with self.assertRaises(SchemaGateError):
            reconcile({'schema': 'release/1', 'source_version': 'v27'}, state, 'T1')
        self.assertFalse(state.has('T1'))

    def test_corrupted_state_file_treated_as_empty(self):
        path = _tmp_path()
        try:
            with open(path, 'w') as f:
                f.write('{truncated')
            state = ReconciliationState(state_file=path)
            self.assertFalse(state.has('T1'))
            result = reconcile(_make_receipt(), state, 'T1')
            self.assertEqual(result['status'], 'COMMITTED')
        finally:
            os.unlink(path)

    def test_integration_digest_matches_release_inventory(self):
        r = _make_receipt(n=3)
        inv_direct = build_inventory(r)
        expected_h = inventory_hash(inv_direct)
        state = ReconciliationState()
        result = reconcile(r, state, 'T_integration')
        self.assertEqual(result['inventory_sha256'], expected_h)


if __name__ == '__main__':
    unittest.main()
