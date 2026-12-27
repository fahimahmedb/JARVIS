import sys, pathlib, json, unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / 'm01'))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import release_inventory as m01_release_inventory
from v27_m01_m05_release_inventory_cockpit_readiness_gate import (
    SCHEMA, RECEIPT_DIGEST_KEY, RECEIPT_SCHEMA_KEY, RECEIPT_SOURCE_VERSION_KEY,
    REASON_INVALID_INVENTORY, REASON_UNEXPECTED_FIELDS, REASON_UNSUPPORTED_SCHEMA,
    REASON_MISSING_DIGEST, REASON_INCONSISTENT_DIGEST, REASON_DIGEST_MISMATCH,
    REASON_INVALID_ENTRY, REASON_MISSING_PATH, REASON_INVALID_PATH,
    REASON_DUPLICATE_PATH, REASON_UNORDERED_FILES, REASON_INVALID_COUNTS,
    REASON_EMPTY_INVENTORY, REASON_STALE_INVENTORY, REASON_INVALID_CANDIDATE_DIGEST,
    REASON_MISSING_RECEIPT_DIGEST, REASON_RECEIPT_DIGEST_MISMATCH,
    REASON_INVALID_RECEIPT, REASON_NEGATIVE_EVIDENCE_NOT_WAIVABLE,
    CockpitReadinessError, canonical, inventory_payload, inventory_digest,
    read_release_inventory, stale_regression, record_release_inventory_digest,
    replay_release_inventory_digest, cockpit_turn,
)

SOURCE_VERSION = '2ad3069bc06c'

BASE_RECEIPT = {
    'conversation': 'c-1', 'request': 't-1',
    'question_sha256': '1' * 64, 'answer_sha256': '2' * 64,
    'documents': [{'name': 'ROADMAP.md', 'sha256': '3' * 64}],
    'citations': [], 'usage': {}, 'seconds': 0.42,
    'created': 1, 'completed': 2, 'attempts': 1, 'hermes_message': 'm-1',
}


def f(path, sha, size=0, containment='package-contained', sv=SOURCE_VERSION):
    return {'path': path, 'sha256': sha, 'size': size, 'source_version': sv, 'containment': containment}


def make_inventory(files=None, source_version=SOURCE_VERSION):
    if files is None:
        files = [f('jarvis/core.py', 'a' * 64, 10), f('ref/dep.txt', 'b' * 64, 3, 'external-ref')]
    files = [dict(x) for x in files]
    for x in files:
        x.setdefault('source_version', source_version)
    files.sort(key=lambda r: r['path'])
    package = [r for r in files if r['containment'] == 'package-contained']
    external = [r for r in files if r['containment'] == 'external-ref']
    inv = {
        'schema': SCHEMA, 'source_version': source_version, 'files': files,
        'package_contained': package, 'external_refs': external,
        'counts': {'total': len(files), 'package_contained': len(package),
                   'external_refs': len(external)},
        'total_bytes': sum(r['size'] for r in files),
    }
    inv['inventory_sha256'] = inventory_digest(inv)
    return inv


def different_digest(digest):
    """A 64-hex string guaranteed to differ from ``digest``."""
    return ('0' if digest[0] != '0' else '1') * 64


def m01_manifest():
    return {
        'source_version': SOURCE_VERSION,
        'files': [
            {'path': 'jarvis/core.py',
             'sha256': 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
             'size': 0, 'containment': 'package-contained'},
            {'path': 'docs/ROADMAP.md', 'sha256': 'c' * 64, 'size': 12,
             'containment': 'external-ref'},
        ],
    }


class TestReadReleaseInventory(unittest.TestCase):
    """Reading the real M01 release_inventory schema."""

    def test_schema_constant(self):
        self.assertEqual(SCHEMA, 'jarvis.release_inventory/1')

    def test_nominal_read(self):
        read = read_release_inventory(make_inventory())
        self.assertEqual(read['schema'], SCHEMA)
        self.assertEqual(read['source_version'], SOURCE_VERSION)
        self.assertEqual(read['counts']['total'], 2)
        self.assertEqual(read['counts']['package_contained'], 1)
        self.assertEqual(read['counts']['external_refs'], 1)
        self.assertEqual(read['total_bytes'], 13)
        self.assertEqual(len(read['inventory_sha256']), 64)

    def test_digest_matches_recomputed(self):
        inv = make_inventory()
        self.assertEqual(read_release_inventory(inv)['inventory_sha256'], inventory_digest(inv))

    def test_payload_projection(self):
        inv = make_inventory()
        self.assertEqual(
            set(inventory_payload(inv)), {'schema', 'source_version', 'files'})

    def test_non_mapping_inventory(self):
        for bad in (None, [], 'inv', 7):
            with self.assertRaises(CockpitReadinessError) as ctx:
                read_release_inventory(bad)
            self.assertEqual(ctx.exception.reason, REASON_INVALID_INVENTORY)

    def test_missing_schema(self):
        inv = make_inventory()
        del inv['schema']
        with self.assertRaises(CockpitReadinessError) as ctx:
            read_release_inventory(inv)
        self.assertEqual(ctx.exception.reason, REASON_UNSUPPORTED_SCHEMA)

    def test_wrong_schema(self):
        inv = make_inventory()
        inv['schema'] = 'jarvis.release_inventory/2'
        with self.assertRaises(CockpitReadinessError) as ctx:
            read_release_inventory(inv)
        self.assertEqual(ctx.exception.reason, REASON_UNSUPPORTED_SCHEMA)

    def test_missing_digest(self):
        inv = make_inventory()
        del inv['inventory_sha256']
        with self.assertRaises(CockpitReadinessError) as ctx:
            read_release_inventory(inv)
        self.assertEqual(ctx.exception.reason, REASON_MISSING_DIGEST)

    def test_non_string_digest(self):
        inv = make_inventory()
        inv['inventory_sha256'] = 123
        with self.assertRaises(CockpitReadinessError) as ctx:
            read_release_inventory(inv)
        self.assertEqual(ctx.exception.reason, REASON_INCONSISTENT_DIGEST)

    def test_uppercase_digest_rejected(self):
        inv = make_inventory()
        inv['inventory_sha256'] = inv['inventory_sha256'].upper()
        with self.assertRaises(CockpitReadinessError) as ctx:
            read_release_inventory(inv)
        self.assertEqual(ctx.exception.reason, REASON_INCONSISTENT_DIGEST)

    def test_tampered_file_fails_closed(self):
        inv = make_inventory()
        inv['files'][0]['sha256'] = 'd' * 64
        with self.assertRaises(CockpitReadinessError) as ctx:
            read_release_inventory(inv)
        self.assertEqual(ctx.exception.reason, REASON_DIGEST_MISMATCH)

    def test_missing_files_key(self):
        inv = make_inventory()
        del inv['files']
        with self.assertRaises(CockpitReadinessError) as ctx:
            read_release_inventory(inv)
        self.assertEqual(ctx.exception.reason, REASON_INVALID_ENTRY)

    def test_files_not_a_list(self):
        inv = make_inventory()
        inv['files'] = {'a': 1}
        with self.assertRaises(CockpitReadinessError) as ctx:
            read_release_inventory(inv)
        self.assertEqual(ctx.exception.reason, REASON_INVALID_ENTRY)

    def test_empty_inventory_blocked(self):
        with self.assertRaises(CockpitReadinessError) as ctx:
            read_release_inventory(make_inventory([]))
        self.assertEqual(ctx.exception.reason, REASON_EMPTY_INVENTORY)

    def test_absolute_path_rejected(self):
        inv = make_inventory()
        inv['files'][0]['path'] = '/etc/passwd'
        with self.assertRaises(CockpitReadinessError) as ctx:
            read_release_inventory(inv)
        self.assertEqual(ctx.exception.reason, REASON_INVALID_PATH)

    def test_traversal_path_rejected(self):
        inv = make_inventory()
        inv['files'][0]['path'] = '../escape.py'
        with self.assertRaises(CockpitReadinessError) as ctx:
            read_release_inventory(inv)
        self.assertEqual(ctx.exception.reason, REASON_INVALID_PATH)

    def test_unnormalized_path_rejected(self):
        inv = make_inventory()
        inv['files'][0]['path'] = 'jarvis//core.py'
        with self.assertRaises(CockpitReadinessError) as ctx:
            read_release_inventory(inv)
        self.assertEqual(ctx.exception.reason, REASON_INVALID_PATH)

    def test_empty_path_rejected(self):
        inv = make_inventory()
        inv['files'][0]['path'] = ''
        with self.assertRaises(CockpitReadinessError) as ctx:
            read_release_inventory(inv)
        self.assertEqual(ctx.exception.reason, REASON_MISSING_PATH)

    def test_non_string_path_rejected(self):
        inv = make_inventory()
        inv['files'][0]['path'] = None
        with self.assertRaises(CockpitReadinessError) as ctx:
            read_release_inventory(inv)
        self.assertEqual(ctx.exception.reason, REASON_MISSING_PATH)

    def test_duplicate_identical_path(self):
        inv = make_inventory()
        inv['files'].append(dict(inv['files'][0]))
        inv['files'].sort(key=lambda r: r['path'])
        with self.assertRaises(CockpitReadinessError) as ctx:
            read_release_inventory(inv)
        self.assertEqual(ctx.exception.reason, REASON_DUPLICATE_PATH)

    def test_duplicate_conflicting_digest(self):
        inv = make_inventory()
        dup = dict(inv['files'][0])
        dup['sha256'] = 'd' * 64
        inv['files'].append(dup)
        inv['files'].sort(key=lambda r: r['path'])
        with self.assertRaises(CockpitReadinessError) as ctx:
            read_release_inventory(inv)
        self.assertEqual(ctx.exception.reason, REASON_INCONSISTENT_DIGEST)

    def test_unordered_files_rejected(self):
        inv = make_inventory()
        inv['files'] = list(reversed(inv['files']))
        inv['inventory_sha256'] = inventory_digest(inv)
        with self.assertRaises(CockpitReadinessError) as ctx:
            read_release_inventory(inv)
        self.assertEqual(ctx.exception.reason, REASON_UNORDERED_FILES)

    def test_negative_size_rejected(self):
        inv = make_inventory()
        inv['files'][0]['size'] = -1
        with self.assertRaises(CockpitReadinessError) as ctx:
            read_release_inventory(inv)
        self.assertEqual(ctx.exception.reason, REASON_INVALID_ENTRY)

    def test_bool_size_rejected(self):
        inv = make_inventory()
        inv['files'][0]['size'] = True
        with self.assertRaises(CockpitReadinessError) as ctx:
            read_release_inventory(inv)
        self.assertEqual(ctx.exception.reason, REASON_INVALID_ENTRY)

    def test_bad_containment_rejected(self):
        inv = make_inventory()
        inv['files'][0]['containment'] = 'maybe'
        with self.assertRaises(CockpitReadinessError) as ctx:
            read_release_inventory(inv)
        self.assertEqual(ctx.exception.reason, REASON_INVALID_ENTRY)

    def test_missing_file_source_version(self):
        inv = make_inventory()
        del inv['files'][0]['source_version']
        with self.assertRaises(CockpitReadinessError) as ctx:
            read_release_inventory(inv)
        self.assertEqual(ctx.exception.reason, REASON_INVALID_ENTRY)

    def test_empty_file_source_version(self):
        inv = make_inventory()
        inv['files'][0]['source_version'] = '   '
        with self.assertRaises(CockpitReadinessError) as ctx:
            read_release_inventory(inv)
        self.assertEqual(ctx.exception.reason, REASON_INVALID_ENTRY)

    def test_uppercase_file_sha_rejected(self):
        inv = make_inventory()
        inv['files'][0]['sha256'] = 'AB' + 'a' * 62
        with self.assertRaises(CockpitReadinessError) as ctx:
            read_release_inventory(inv)
        self.assertEqual(ctx.exception.reason, REASON_INCONSISTENT_DIGEST)

    def test_non_hex_file_sha_rejected(self):
        inv = make_inventory()
        inv['files'][0]['sha256'] = 'z' * 64
        with self.assertRaises(CockpitReadinessError) as ctx:
            read_release_inventory(inv)
        self.assertEqual(ctx.exception.reason, REASON_INCONSISTENT_DIGEST)

    def test_missing_counts_rejected(self):
        inv = make_inventory()
        del inv['counts']
        with self.assertRaises(CockpitReadinessError) as ctx:
            read_release_inventory(inv)
        self.assertEqual(ctx.exception.reason, REASON_INVALID_COUNTS)

    def test_tampered_counts_rejected(self):
        inv = make_inventory()
        inv['counts']['total'] = 99
        with self.assertRaises(CockpitReadinessError) as ctx:
            read_release_inventory(inv)
        self.assertEqual(ctx.exception.reason, REASON_INVALID_COUNTS)

    def test_tampered_total_bytes_rejected(self):
        inv = make_inventory()
        inv['total_bytes'] = inv['total_bytes'] + 1
        with self.assertRaises(CockpitReadinessError) as ctx:
            read_release_inventory(inv)
        self.assertEqual(ctx.exception.reason, REASON_INVALID_COUNTS)

    def test_tampered_package_view_rejected(self):
        inv = make_inventory()
        inv['package_contained'] = []
        with self.assertRaises(CockpitReadinessError) as ctx:
            read_release_inventory(inv)
        self.assertEqual(ctx.exception.reason, REASON_INVALID_COUNTS)

    def test_unexpected_top_level_field_rejected(self):
        inv = make_inventory()
        inv['waive_negative'] = True
        with self.assertRaises(CockpitReadinessError) as ctx:
            read_release_inventory(inv)
        self.assertEqual(ctx.exception.reason, REASON_UNEXPECTED_FIELDS)

    def test_unexpected_file_field_rejected(self):
        inv = make_inventory()
        inv['files'][0]['waive'] = True
        with self.assertRaises(CockpitReadinessError) as ctx:
            read_release_inventory(inv)
        self.assertEqual(ctx.exception.reason, REASON_UNEXPECTED_FIELDS)


class TestStaleRegression(unittest.TestCase):
    def test_match_is_not_blocking(self):
        reg = stale_regression('a' * 64, 'a' * 64)
        self.assertTrue(reg['equal'])
        self.assertFalse(reg['blocking'])
        self.assertEqual(reg['drift'], 'MATCH')
        self.assertEqual(reg['differing_hex_chars'], 0)

    def test_drift_is_measurable(self):
        inv_sha = 'a' * 64
        cur = 'b' * 64
        reg = stale_regression(inv_sha, cur)
        self.assertFalse(reg['equal'])
        self.assertTrue(reg['blocking'])
        self.assertEqual(reg['drift'], 'DRIFT')
        self.assertEqual(reg['differing_hex_chars'], 64)
        self.assertEqual(reg['inventory_sha256'], inv_sha)
        self.assertEqual(reg['current_candidate_sha256'], cur)

    def test_partial_drift_counted(self):
        reg = stale_regression('aaaa' + '0' * 60, 'aaab' + '0' * 60)
        self.assertEqual(reg['differing_hex_chars'], 1)


class TestCockpitTurnNominal(unittest.TestCase):
    def test_proceed(self):
        inv = make_inventory()
        result = cockpit_turn(inv, current_candidate_sha256=inv['inventory_sha256'])
        self.assertEqual(result['decision'], 'PROCEED')
        self.assertFalse(result['turn_blocked'])
        self.assertIsNone(result['abstention'])
        self.assertIsNone(result['regression'])

    def test_receipt_records_digest(self):
        inv = make_inventory()
        result = cockpit_turn(inv)
        receipt = result['receipt']
        self.assertEqual(receipt[RECEIPT_DIGEST_KEY], inv['inventory_sha256'])
        self.assertEqual(receipt[RECEIPT_SCHEMA_KEY], SCHEMA)
        self.assertEqual(receipt[RECEIPT_SOURCE_VERSION_KEY], SOURCE_VERSION)
        self.assertEqual(result['inventory_sha256'], inv['inventory_sha256'])

    def test_receipt_preserves_chat_turn_fields(self):
        inv = make_inventory()
        result = cockpit_turn(inv, base_receipt=dict(BASE_RECEIPT))
        receipt = result['receipt']
        for key, value in BASE_RECEIPT.items():
            self.assertEqual(receipt[key], value)

    def test_fresh_candidate_digest_accepted(self):
        inv = make_inventory()
        self.assertEqual(cockpit_turn(inv, current_candidate_sha256=inv['inventory_sha256'])['decision'], 'PROCEED')

    def test_uppercase_candidate_digest_accepted(self):
        inv = make_inventory()
        result = cockpit_turn(inv, current_candidate_sha256=inv['inventory_sha256'].upper())
        self.assertEqual(result['decision'], 'PROCEED')


class TestConnectedJourneyRestart(unittest.TestCase):
    def test_records_and_replays_same_digest_after_restart(self):
        inv = make_inventory()
        first = cockpit_turn(inv, current_candidate_sha256=inv['inventory_sha256'],
                             base_receipt=dict(BASE_RECEIPT))
        self.assertEqual(first['decision'], 'PROCEED')
        persisted = canonical(first['receipt'])
        reloaded = json.loads(persisted)
        second = cockpit_turn(inv, current_candidate_sha256=inv['inventory_sha256'],
                              prior_receipt=reloaded, base_receipt=reloaded)
        self.assertEqual(second['decision'], 'PROCEED')
        self.assertEqual(second['receipt'][RECEIPT_DIGEST_KEY],
                         first['receipt'][RECEIPT_DIGEST_KEY])
        self.assertEqual(second['receipt'][RECEIPT_DIGEST_KEY], inv['inventory_sha256'])
        self.assertEqual(second['prior_replay']['decision'], 'PROCEED')
        self.assertEqual(second['prior_replay']['recorded'], inv['inventory_sha256'])
        self.assertEqual(second['receipt']['conversation'], 'c-1')

    def test_replay_from_canonical_json_string(self):
        inv = make_inventory()
        receipt = record_release_inventory_digest(dict(BASE_RECEIPT), inv)
        result = cockpit_turn(inv, prior_receipt=canonical(receipt))
        self.assertEqual(result['decision'], 'PROCEED')
        self.assertEqual(result['receipt'][RECEIPT_DIGEST_KEY], inv['inventory_sha256'])

    def test_recording_is_idempotent(self):
        inv = make_inventory()
        once = record_release_inventory_digest(dict(BASE_RECEIPT), inv)
        twice = record_release_inventory_digest(once, inv)
        self.assertEqual(twice[RECEIPT_DIGEST_KEY], inv['inventory_sha256'])
        self.assertEqual(once, twice)

    def test_restart_with_changed_inventory_blocks(self):
        inv_a = make_inventory([f('a.py', 'a' * 64, 1)])
        inv_b = make_inventory([f('b.py', 'b' * 64, 1)])
        receipt_a = record_release_inventory_digest(dict(BASE_RECEIPT), inv_a)
        result = cockpit_turn(inv_b, current_candidate_sha256=inv_b['inventory_sha256'],
                              prior_receipt=json.loads(canonical(receipt_a)))
        self.assertEqual(result['decision'], 'BLOCK')
        self.assertTrue(result['turn_blocked'])
        self.assertEqual(result['abstention']['reason'], REASON_RECEIPT_DIGEST_MISMATCH)
        self.assertEqual(result['prior_replay']['decision'], 'ABSTAIN')
        self.assertIsNone(result['receipt'])


class TestTurnBlocking(unittest.TestCase):
    def test_stale_inventory_blocks_turn(self):
        inv = make_inventory()
        current = different_digest(inv['inventory_sha256'])
        result = cockpit_turn(inv, current_candidate_sha256=current)
        self.assertEqual(result['decision'], 'BLOCK')
        self.assertTrue(result['turn_blocked'])
        self.assertEqual(result['abstention']['reason'], REASON_STALE_INVENTORY)
        self.assertTrue(result['abstention']['explicit'])
        self.assertFalse(result['abstention']['silent_pass'])
        self.assertIsNone(result['receipt'])

    def test_stale_regression_against_current_candidate(self):
        inv = make_inventory()
        current = different_digest(inv['inventory_sha256'])
        result = cockpit_turn(inv, current_candidate_sha256=current)
        reg = result['regression']
        self.assertIsNotNone(reg)
        self.assertEqual(reg['inventory_sha256'], inv['inventory_sha256'])
        self.assertEqual(reg['current_candidate_sha256'], current)
        self.assertFalse(reg['equal'])
        self.assertEqual(reg['drift'], 'DRIFT')
        self.assertGreater(reg['differing_hex_chars'], 0)

    def test_forged_rehashed_inventory_detected_as_stale(self):
        inv = make_inventory()
        original = inv['inventory_sha256']
        inv['files'][0]['sha256'] = 'd' * 64
        inv['inventory_sha256'] = inventory_digest(inv)
        result = cockpit_turn(inv, current_candidate_sha256=original)
        self.assertEqual(result['decision'], 'BLOCK')
        self.assertEqual(result['abstention']['reason'], REASON_STALE_INVENTORY)
        self.assertNotEqual(result['inventory_sha256'], original)

    def test_missing_digest_blocks_turn(self):
        inv = make_inventory()
        del inv['inventory_sha256']
        result = cockpit_turn(inv)
        self.assertEqual(result['decision'], 'BLOCK')
        self.assertEqual(result['abstention']['reason'], REASON_MISSING_DIGEST)
        self.assertTrue(result['abstention']['explicit'])
        self.assertFalse(result['abstention']['silent_pass'])
        self.assertIsNone(result['receipt'])
        self.assertIsNone(result['inventory_sha256'])

    def test_no_inventory_blocks_turn(self):
        result = cockpit_turn(None)
        self.assertEqual(result['decision'], 'BLOCK')
        self.assertEqual(result['abstention']['reason'], REASON_INVALID_INVENTORY)
        self.assertIsNone(result['receipt'])

    def test_empty_inventory_blocks_turn(self):
        result = cockpit_turn(make_inventory([]))
        self.assertEqual(result['decision'], 'BLOCK')
        self.assertEqual(result['abstention']['reason'], REASON_EMPTY_INVENTORY)

    def test_invalid_candidate_digest_blocks_turn(self):
        inv = make_inventory()
        result = cockpit_turn(inv, current_candidate_sha256='not-a-digest')
        self.assertEqual(result['decision'], 'BLOCK')
        self.assertEqual(result['abstention']['reason'], REASON_INVALID_CANDIDATE_DIGEST)

    def test_conflicting_base_receipt_blocks_turn(self):
        inv = make_inventory()
        stale_receipt = dict(BASE_RECEIPT)
        stale_receipt[RECEIPT_DIGEST_KEY] = different_digest(inv['inventory_sha256'])
        result = cockpit_turn(inv, base_receipt=stale_receipt)
        self.assertEqual(result['decision'], 'BLOCK')
        self.assertEqual(result['abstention']['reason'], REASON_RECEIPT_DIGEST_MISMATCH)
        self.assertIsNone(result['receipt'])


class TestReplayAbstention(unittest.TestCase):
    def test_missing_receipt_digest_key(self):
        result = replay_release_inventory_digest(dict(BASE_RECEIPT), make_inventory())
        self.assertEqual(result['decision'], 'ABSTAIN')
        self.assertEqual(result['abstention']['reason'], REASON_MISSING_RECEIPT_DIGEST)
        self.assertTrue(result['abstention']['explicit'])
        self.assertFalse(result['abstention']['silent_pass'])

    def test_none_receipt_abstains(self):
        result = replay_release_inventory_digest(None, make_inventory())
        self.assertEqual(result['decision'], 'ABSTAIN')
        self.assertEqual(result['abstention']['reason'], REASON_MISSING_RECEIPT_DIGEST)

    def test_invalid_json_receipt_abstains(self):
        result = replay_release_inventory_digest('{not json', make_inventory())
        self.assertEqual(result['decision'], 'ABSTAIN')
        self.assertEqual(result['abstention']['reason'], REASON_INVALID_RECEIPT)

    def test_non_mapping_receipt_abstains(self):
        result = replay_release_inventory_digest(['a', 'b'], make_inventory())
        self.assertEqual(result['decision'], 'ABSTAIN')
        self.assertEqual(result['abstention']['reason'], REASON_INVALID_RECEIPT)

    def test_non_string_recorded_digest_abstains(self):
        receipt = dict(BASE_RECEIPT)
        receipt[RECEIPT_DIGEST_KEY] = 123
        result = replay_release_inventory_digest(receipt, make_inventory())
        self.assertEqual(result['decision'], 'ABSTAIN')
        self.assertEqual(result['abstention']['reason'], REASON_INVALID_RECEIPT)

    def test_mismatched_digest_abstains(self):
        receipt = dict(BASE_RECEIPT)
        receipt[RECEIPT_DIGEST_KEY] = 'a' * 64
        inv = make_inventory()
        result = replay_release_inventory_digest(receipt, inv)
        self.assertEqual(result['decision'], 'ABSTAIN')
        self.assertEqual(result['abstention']['reason'], REASON_RECEIPT_DIGEST_MISMATCH)
        self.assertEqual(result['recorded'], 'a' * 64)
        self.assertEqual(result['current'], inv['inventory_sha256'])

    def test_invalid_inventory_abstains(self):
        receipt = {RECEIPT_DIGEST_KEY: 'a' * 64}
        result = replay_release_inventory_digest(receipt, None)
        self.assertEqual(result['decision'], 'ABSTAIN')
        self.assertEqual(result['abstention']['reason'], REASON_INVALID_INVENTORY)
        self.assertEqual(result['recorded'], 'a' * 64)
        self.assertIsNone(result['current'])

    def test_nominal_replay_proceeds(self):
        inv = make_inventory()
        receipt = record_release_inventory_digest(dict(BASE_RECEIPT), inv)
        result = replay_release_inventory_digest(receipt, inv)
        self.assertEqual(result['decision'], 'PROCEED')
        self.assertIsNone(result['abstention'])
        self.assertEqual(result['recorded'], result['current'])


class TestReceiptRecording(unittest.TestCase):
    def test_record_adds_digest_keys(self):
        inv = make_inventory()
        receipt = record_release_inventory_digest(dict(BASE_RECEIPT), inv)
        self.assertEqual(receipt[RECEIPT_DIGEST_KEY], inv['inventory_sha256'])
        self.assertEqual(receipt[RECEIPT_SCHEMA_KEY], SCHEMA)
        self.assertEqual(receipt[RECEIPT_SOURCE_VERSION_KEY], SOURCE_VERSION)
        self.assertNotIn(RECEIPT_DIGEST_KEY, BASE_RECEIPT)

    def test_record_conflicting_digest_refused(self):
        inv = make_inventory()
        receipt = dict(BASE_RECEIPT)
        receipt[RECEIPT_DIGEST_KEY] = different_digest(inv['inventory_sha256'])
        with self.assertRaises(CockpitReadinessError) as ctx:
            record_release_inventory_digest(receipt, inv)
        self.assertEqual(ctx.exception.reason, REASON_RECEIPT_DIGEST_MISMATCH)

    def test_record_non_mapping_receipt_refused(self):
        with self.assertRaises(CockpitReadinessError) as ctx:
            record_release_inventory_digest([], make_inventory())
        self.assertEqual(ctx.exception.reason, REASON_INVALID_RECEIPT)

    def test_record_invalid_inventory_refused(self):
        inv = make_inventory()
        del inv['inventory_sha256']
        with self.assertRaises(CockpitReadinessError) as ctx:
            record_release_inventory_digest(dict(BASE_RECEIPT), inv)
        self.assertEqual(ctx.exception.reason, REASON_MISSING_DIGEST)

    def test_record_empty_inventory_refused(self):
        with self.assertRaises(CockpitReadinessError) as ctx:
            record_release_inventory_digest(dict(BASE_RECEIPT), make_inventory([]))
        self.assertEqual(ctx.exception.reason, REASON_EMPTY_INVENTORY)


class TestNegativeEvidenceNotWaivable(unittest.TestCase):
    def test_waiver_cannot_pass_valid_turn(self):
        inv = make_inventory()
        for waiver in (True, 1, 'yes'):
            result = cockpit_turn(inv, waive_negative=waiver)
            self.assertEqual(result['decision'], 'BLOCK')
            self.assertEqual(result['abstention']['reason'],
                             REASON_NEGATIVE_EVIDENCE_NOT_WAIVABLE)
            self.assertIsNone(result['receipt'])

    def test_waiver_cannot_lift_stale_inventory(self):
        inv = make_inventory()
        current = different_digest(inv['inventory_sha256'])
        result = cockpit_turn(inv, current_candidate_sha256=current, waive_negative=True)
        self.assertEqual(result['decision'], 'BLOCK')
        self.assertNotEqual(result['abstention']['reason'], REASON_STALE_INVENTORY)

    def test_no_silent_pass_matrix(self):
        valid = make_inventory()
        stale = different_digest(valid['inventory_sha256'])
        missing = make_inventory()
        del missing['inventory_sha256']
        cases = [
            lambda waive_negative=False: cockpit_turn(None, waive_negative=waive_negative),
            lambda waive_negative=False: cockpit_turn(missing, waive_negative=waive_negative),
            lambda waive_negative=False: cockpit_turn(make_inventory([]), waive_negative=waive_negative),
            lambda waive_negative=False: cockpit_turn(valid, current_candidate_sha256=stale,
                                                      waive_negative=waive_negative),
            lambda waive_negative=False: cockpit_turn(valid, current_candidate_sha256='nope',
                                                      waive_negative=waive_negative),
            lambda waive_negative=False: cockpit_turn(valid, prior_receipt=dict(BASE_RECEIPT),
                                                      waive_negative=waive_negative),
        ]
        for case in cases:
            for waiver in (False, True):
                result = case(waiver)
                self.assertEqual(result['decision'], 'BLOCK')
                self.assertTrue(result['turn_blocked'])
                self.assertTrue(result['abstention']['explicit'])
                self.assertFalse(result['abstention']['silent_pass'])
                self.assertIsNone(result['receipt'])


class TestM01BuilderInterface(unittest.TestCase):
    """REUSE: real candidate_next/m01/release_inventory outputs must pass."""

    def test_builder_inventory_passes_gate(self):
        inv = m01_release_inventory.build_inventory(m01_manifest())
        result = cockpit_turn(inv, current_candidate_sha256=inv['inventory_sha256'])
        self.assertEqual(result['decision'], 'PROCEED')
        self.assertEqual(result['receipt'][RECEIPT_DIGEST_KEY], inv['inventory_sha256'])
        self.assertEqual(result['source_version'], SOURCE_VERSION)

    def test_builder_normalizes_uppercase_digest(self):
        manifest = m01_manifest()
        manifest['files'][0]['sha256'] = manifest['files'][0]['sha256'].upper()
        inv = m01_release_inventory.build_inventory(manifest)
        read = read_release_inventory(inv)
        self.assertEqual(read['inventory_sha256'], inv['inventory_sha256'])
        self.assertEqual(cockpit_turn(inv)['decision'], 'PROCEED')

    def test_builder_tampered_inventory_blocks(self):
        inv = m01_release_inventory.build_inventory(m01_manifest())
        inv['files'][0]['sha256'] = 'd' * 64
        result = cockpit_turn(inv)
        self.assertEqual(result['decision'], 'BLOCK')
        self.assertEqual(result['abstention']['reason'], REASON_DIGEST_MISMATCH)

    def test_builder_duplicate_manifest_refused_at_source(self):
        manifest = m01_manifest()
        manifest['files'].append(dict(manifest['files'][0]))
        with self.assertRaises(m01_release_inventory.InventoryError) as ctx:
            m01_release_inventory.build_inventory(manifest)
        self.assertEqual(ctx.exception.reason, 'DUPLICATE_PATH')

    def test_builder_empty_inventory_blocks(self):
        inv = m01_release_inventory.build_inventory(
            {'source_version': SOURCE_VERSION, 'files': []})
        result = cockpit_turn(inv)
        self.assertEqual(result['decision'], 'BLOCK')
        self.assertEqual(result['abstention']['reason'], REASON_EMPTY_INVENTORY)

    def test_builder_rehash_forgery_blocked(self):
        inv = m01_release_inventory.build_inventory(m01_manifest())
        inv['files'] = list(reversed(inv['files']))
        inv['inventory_sha256'] = m01_release_inventory.inventory_hash(inv)
        result = cockpit_turn(inv, current_candidate_sha256=inv['inventory_sha256'])
        self.assertEqual(result['decision'], 'BLOCK')
        self.assertEqual(result['abstention']['reason'], REASON_UNORDERED_FILES)

    def test_builder_counts_and_views_valid(self):
        inv = m01_release_inventory.build_inventory(m01_manifest())
        read = read_release_inventory(inv)
        self.assertEqual(read['counts'], {'total': 2, 'package_contained': 1,
                                          'external_refs': 1})
        self.assertEqual(read['total_bytes'], inv['total_bytes'])


if __name__ == '__main__':
    unittest.main()
