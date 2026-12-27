import sys, pathlib, unittest, copy, hashlib, json
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_m01_release_inventory_consumer_restart_gate import (
    PartialWriteDetected, RestartGate, compute_hash, INVENTORY_SCHEMA,
)
from consumer_8f73b84c99a6 import Refusal, ReceiptSource, consume
from consumer_ebf043277869 import Consumer, ConsumptionRefused, original_fixture


def _valid_inventory(files=None, counts=None, schema=None, sv='v1'):
    if files is None:
        files = [
            {'path': 'a/b.py', 'sha256': hashlib.sha256(b'x').hexdigest(), 'size': 1,
             'containment': 'package-contained', 'source_version': sv},
            {'path': 'c/d.txt', 'sha256': hashlib.sha256(b'y').hexdigest(), 'size': 1,
             'containment': 'external-ref', 'source_version': sv},
        ]
    schema = schema or INVENTORY_SCHEMA
    payload = {'schema': schema, 'source_version': sv, 'files': files}
    inv_hash = compute_hash(payload)
    pc = sum(1 for f in files if f.get('containment') == 'package-contained')
    er = sum(1 for f in files if f.get('containment') == 'external-ref')
    if counts is None:
        counts = {'total': len(files), 'package_contained': pc, 'external_refs': er}
    return {'schema': schema, 'source_version': sv, 'files': files, 'inventory_sha256': inv_hash, 'counts': counts}


class TestNominal(unittest.TestCase):
    def test_valid_inventory_passes(self):
        RestartGate().validate(_valid_inventory())

    def test_handoff_success(self):
        r = RestartGate().handoff(_valid_inventory())
        self.assertEqual(r['status'], 'HANDED_OFF')

    def test_duplicate_handoff_flagged(self):
        g = RestartGate()
        inv = _valid_inventory()
        g.handoff(inv)
        self.assertTrue(g.handoff(inv)['duplicate'])

    def test_no_state_mutation_on_handoff(self):
        g = RestartGate()
        inv = _valid_inventory()
        snap = json.dumps(inv, sort_keys=True)
        g.handoff(inv)
        self.assertEqual(json.dumps(inv, sort_keys=True), snap)


class TestSchemaValue(unittest.TestCase):
    def test_wrong_schema_value_rejected(self):
        inv = _valid_inventory(schema='bogus.v99')
        with self.assertRaises(PartialWriteDetected) as c:
            RestartGate().validate(inv)
        self.assertIn('INVALID_SCHEMA_VALUE', c.exception.reason)

    def test_missing_schema_no_state_mutation(self):
        g = RestartGate()
        inv = _valid_inventory()
        snap = g.snapshot()
        del inv['schema']
        with self.assertRaises(PartialWriteDetected) as c:
            g.handoff(inv)
        self.assertEqual(c.exception.reason, 'MISSING_SCHEMA_VERSION')
        self.assertEqual(g.snapshot()[0], snap[0])


class TestFieldValidation(unittest.TestCase):
    def test_size_bool_rejected(self):
        inv = _valid_inventory(files=[{'path': 'x', 'sha256': 'a'*64, 'size': True,
                                       'containment': 'package-contained', 'source_version': 'v1'}])
        with self.assertRaises(PartialWriteDetected) as c:
            RestartGate().validate(inv)
        self.assertIn('INVALID_SIZE', c.exception.reason)

    def test_counts_bool_rejected(self):
        inv = _valid_inventory(counts={'total': True, 'package_contained': True, 'external_refs': False})
        with self.assertRaises(PartialWriteDetected) as c:
            RestartGate().validate(inv)
        self.assertIn('INVALID_COUNTS', c.exception.reason)

    def test_source_version_mismatch(self):
        files = [{'path': 'x', 'sha256': 'a'*64, 'size': 1, 'containment': 'package-contained', 'source_version': 'OTHER'}]
        inv = _valid_inventory(files=files, sv='v1')
        inv['files'][0]['source_version'] = 'OTHER'
        inv['inventory_sha256'] = compute_hash(inv)
        with self.assertRaises(PartialWriteDetected) as c:
            RestartGate().validate(inv)
        self.assertIn('SOURCE_VERSION_MISMATCH', c.exception.reason)

    def test_path_traversal_rejected(self):
        inv = _valid_inventory(files=[{'path': '../evil', 'sha256': 'a'*64, 'size': 1,
                                       'containment': 'package-contained', 'source_version': 'v1'}])
        with self.assertRaises(PartialWriteDetected) as c:
            RestartGate().validate(inv)
        self.assertIn('INVALID_PATH', c.exception.reason)

    def test_duplicate_path_rejected(self):
        f = {'path': 'a/b', 'sha256': 'a'*64, 'size': 1, 'containment': 'package-contained', 'source_version': 'v1'}
        inv = _valid_inventory(files=[f, dict(f)])
        with self.assertRaises(PartialWriteDetected) as c:
            RestartGate().validate(inv)
        self.assertIn('DUPLICATE_PATH', c.exception.reason)

    def test_digest_drift(self):
        inv = _valid_inventory()
        inv['files'][0]['size'] = 999
        with self.assertRaises(PartialWriteDetected) as c:
            RestartGate().validate(inv)
        self.assertIn('DIGEST_DRIFT', c.exception.reason)

    def test_empty_files(self):
        inv = _valid_inventory(files=[])
        with self.assertRaises(PartialWriteDetected) as c:
            RestartGate().validate(inv)
        self.assertIn('PARTIAL_WRITE', c.exception.reason)

    def test_counts_mismatch(self):
        inv = _valid_inventory(counts={'total': 99, 'package_contained': 1, 'external_refs': 1})
        with self.assertRaises(PartialWriteDetected) as c:
            RestartGate().validate(inv)
        self.assertIn('COUNTS_MISMATCH', c.exception.reason)

    def test_not_a_mapping_rejected(self):
        with self.assertRaises(PartialWriteDetected) as c:
            RestartGate().validate("not a dict")
        self.assertIn('NOT_A_MAPPING', c.exception.reason)

    def test_negative_size_rejected(self):
        inv = _valid_inventory(files=[{'path': 'x', 'sha256': 'a'*64, 'size': -1,
                                       'containment': 'package-contained', 'source_version': 'v1'}])
        with self.assertRaises(PartialWriteDetected) as c:
            RestartGate().validate(inv)
        self.assertIn('INVALID_SIZE', c.exception.reason)

    def test_invalid_containment_rejected(self):
        inv = _valid_inventory(files=[{'path': 'x', 'sha256': 'a'*64, 'size': 1,
                                       'containment': 'bogus', 'source_version': 'v1'}])
        with self.assertRaises(PartialWriteDetected) as c:
            RestartGate().validate(inv)
        self.assertIn('INVALID_CONTAINMENT', c.exception.reason)


class TestIntegration(unittest.TestCase):
    def test_consumer_8f73b84c99a6_missing_schema_version_rejected(self):
        with self.assertRaises(Refusal):
            consume(ReceiptSource.empty())

    def test_consumer_ebf043277869_duplicate_replay_no_duplicate_entries(self):
        c = Consumer()
        fix = original_fixture()
        r1 = c.consume(fix)
        self.assertFalse(r1['duplicate'])
        r2 = c.consume(original_fixture())
        self.assertTrue(r2['duplicate'])

    def test_consumer_ebf043277869_missing_field_no_mutation(self):
        c = Consumer()
        fix = original_fixture()
        del fix['receipt']['task_id']
        with self.assertRaises(ConsumptionRefused) as e:
            c.consume(fix)
        self.assertEqual(e.exception.reason, 'SOURCE_MISSING')

    def test_gate_blocks_partial_before_consumer(self):
        g = RestartGate()
        inv = _valid_inventory()
        del inv['counts']
        with self.assertRaises(PartialWriteDetected):
            g.handoff(inv)
        self.assertEqual(g.snapshot()[0], 0)


if __name__ == '__main__':
    unittest.main()
