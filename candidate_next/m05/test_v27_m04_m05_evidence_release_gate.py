import sys, pathlib, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_m04_m05_evidence_release_gate import (
    ReleaseGateError, canonical, digest, verify_manifest_digest,
    build_evidence_bundle, evaluate_release, release_gate, m01_release_handoff,
)

SAMPLE_MANIFEST = {'source_version': 'v1.0.0', 'files': [{'path': 'a.txt', 'sha256': 'a'*64, 'size': 1}]}
EXPECTED_SHA = digest(canonical({'files': SAMPLE_MANIFEST['files'], 'source_version': 'v1.0.0'}).encode('utf-8'))
REQUIRED = ['F01', 'F05', 'F11']

def ev(status='MATERIALIZED'):
    return [{'id': 'F01', 'status': status, 'artifact': 'a'}, {'id': 'F05', 'status': status, 'artifact': 'b'}, {'id': 'F11', 'status': status, 'artifact': 'c'}]

class TestVerifyManifestDigest(unittest.TestCase):
    def test_nominal(self):
        self.assertTrue(verify_manifest_digest(SAMPLE_MANIFEST, EXPECTED_SHA))
    def test_tampered_fails_closed(self):
        bad = {'source_version': 'v1.0.0', 'files': [{'path': 'a.txt', 'sha256': 'b'*64, 'size': 1}]}
        with self.assertRaises(ReleaseGateError) as ctx:
            verify_manifest_digest(bad, EXPECTED_SHA)
        self.assertEqual(ctx.exception.reason, 'DIGEST_MISMATCH')
    def test_empty_manifest_no_files(self):
        with self.assertRaises(ReleaseGateError) as ctx:
            verify_manifest_digest({'source_version': 'v1', 'files': []}, 'a'*64)
        self.assertEqual(ctx.exception.reason, 'EMPTY_MANIFEST')
    def test_empty_manifest_missing_files_key(self):
        with self.assertRaises(ReleaseGateError) as ctx:
            verify_manifest_digest({'source_version': 'v1'}, 'a'*64)
        self.assertEqual(ctx.exception.reason, 'EMPTY_MANIFEST')
    def test_non_mapping_manifest(self):
        with self.assertRaises(ReleaseGateError) as ctx:
            verify_manifest_digest(['not', 'a', 'map'], 'a'*64)
        self.assertEqual(ctx.exception.reason, 'INVALID_MANIFEST')

class TestBuildEvidenceBundle(unittest.TestCase):
    def test_nominal(self):
        b = build_evidence_bundle(SAMPLE_MANIFEST, ev())
        self.assertEqual(b['schema'], 'm05-evidence-bundle-v1')
        self.assertEqual(len(b['entries']), 3)
    def test_deterministic(self):
        self.assertEqual(build_evidence_bundle(SAMPLE_MANIFEST, ev())['bundle_digest'], build_evidence_bundle(SAMPLE_MANIFEST, ev())['bundle_digest'])
    def test_empty_manifest_rejected(self):
        with self.assertRaises(ReleaseGateError) as ctx:
            build_evidence_bundle({'source_version': 'x', 'files': []}, ev())
        self.assertEqual(ctx.exception.reason, 'EMPTY_MANIFEST')
    def test_invalid_entry(self):
        with self.assertRaises(ReleaseGateError):
            build_evidence_bundle(SAMPLE_MANIFEST, ['bad'])
    def test_missing_id(self):
        with self.assertRaises(ReleaseGateError):
            build_evidence_bundle(SAMPLE_MANIFEST, [{'status': 'MATERIALIZED'}])

class TestEvaluateRelease(unittest.TestCase):
    def setUp(self):
        self.bundle = build_evidence_bundle(SAMPLE_MANIFEST, ev())
    def test_all_materialized_go(self):
        r = evaluate_release(self.bundle, REQUIRED)
        self.assertEqual(r['decision'], 'GO')
        self.assertTrue(r['evidence_complete'])
    def test_missing_no_go(self):
        r = evaluate_release(self.bundle, ['F01', 'F99'])
        self.assertEqual(r['decision'], 'NO_GO')
        self.assertIn('F99', r['missing'])
        self.assertNotIn('F99', r['stale'])
    def test_stale_not_in_missing(self):
        bundle = build_evidence_bundle(SAMPLE_MANIFEST, ev('STALE'))
        r = evaluate_release(bundle, REQUIRED)
        self.assertEqual(r['decision'], 'NO_GO')
        self.assertEqual(r['missing'], [])
        self.assertEqual(r['stale'], ['F01', 'F05', 'F11'])
        self.assertEqual(r['all_blocking'], ['F01', 'F05', 'F11'])
    def test_unknown_status_blocking(self):
        bundle = build_evidence_bundle(SAMPLE_MANIFEST, [{'id': 'F01', 'status': 'PENDING'}])
        r = evaluate_release(bundle, ['F01'])
        self.assertEqual(r['decision'], 'NO_GO')
        self.assertIn('F01', r['not_materialized'])
        self.assertNotIn('F01', r['missing'])
        self.assertNotIn('F01', r['stale'])

class TestM01Handoff(unittest.TestCase):
    def test_handoff_fields(self):
        bundle = build_evidence_bundle(SAMPLE_MANIFEST, ev())
        result = evaluate_release(bundle, REQUIRED)
        h = m01_release_handoff(bundle, result, base_sha='2ad3069bc06c', source_version='v1.0.0')
        self.assertEqual(h['schema'], 'm01-release-handoff-v1')
        self.assertEqual(h['base_sha'], '2ad3069bc06c')
        self.assertEqual(h['inventory_sha256'], bundle['manifest_sha256'])
        self.assertEqual(h['release_decision'], 'GO')
        self.assertEqual(h['missing_consumer_evidence'], [])
    def test_handoff_stale_lists_missing(self):
        bundle = build_evidence_bundle(SAMPLE_MANIFEST, ev('STALE'))
        result = evaluate_release(bundle, REQUIRED)
        h = m01_release_handoff(bundle, result)
        self.assertEqual(h['release_decision'], 'NO_GO')
        self.assertEqual(set(h['missing_consumer_evidence']), set(REQUIRED))

class TestReleaseGate(unittest.TestCase):
    def test_nominal_go(self):
        r = release_gate(SAMPLE_MANIFEST, EXPECTED_SHA, ev(), REQUIRED)
        self.assertEqual(r['release_decision'], 'GO')
    def test_tampered_blocks(self):
        with self.assertRaises(ReleaseGateError):
            release_gate(SAMPLE_MANIFEST, 'bad_hash', ev(), REQUIRED)
    def test_missing_evidence_negative(self):
        r = release_gate(SAMPLE_MANIFEST, EXPECTED_SHA, [{'id': 'F01', 'status': 'MATERIALIZED'}], REQUIRED)
        self.assertEqual(r['release_decision'], 'NO_GO')
        self.assertFalse(r['assessment']['evidence_complete'])
    def test_stale_negative_not_warning(self):
        r = release_gate(SAMPLE_MANIFEST, EXPECTED_SHA, ev('STALE'), REQUIRED)
        self.assertEqual(r['release_decision'], 'NO_GO')
    def test_digest_regression(self):
        r = release_gate(SAMPLE_MANIFEST, EXPECTED_SHA, ev(), REQUIRED)
        self.assertEqual(r['evidence_bundle']['bundle_digest'], r['assessment']['bundle_digest'])
        self.assertEqual(r['m01_handoff']['bundle_digest'], r['evidence_bundle']['bundle_digest'])

if __name__ == '__main__':
    unittest.main()
