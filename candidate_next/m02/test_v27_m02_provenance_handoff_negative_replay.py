import sys, pathlib, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import v27_m02_provenance_handoff_negative_replay as h

REV = 'a' * 40
REV_B = 'b' * 40
PAY = 'f' * 64
KNOWN = {REV}
NOW = 1000.0
FUTURE = 1001.0

def env(hid='h1', rev=REV, prov='prov:x', payload_sha=PAY):
    return {'handoff_id': hid, 'source_revision': rev, 'provenance': prov,
            'payload_sha256': payload_sha}


class NominalTests(unittest.TestCase):
    def test_valid_handoff_commits(self):
        r = h.attempt_handoff(h.new_state(), env(), KNOWN, NOW, FUTURE)
        self.assertEqual(r['status'], h.STATUS_COMMITTED)
        self.assertIsNotNone(r['receipt'])
        self.assertIn('h1', r['state']['handoffs'])

    def test_idempotent_replay_same_envelope(self):
        r1 = h.attempt_handoff(h.new_state(), env(), KNOWN, NOW, FUTURE)
        r2 = h.replay_handoff(r1['state'], env(), KNOWN, NOW, FUTURE)
        self.assertEqual(r2['status'], h.STATUS_IDEMPOTENT)
        self.assertEqual(r2['receipt'], r1['receipt'])
        self.assertEqual(r2['state'], r1['state'])

    def test_stage_commit_two_phase(self):
        s0 = h.new_state()
        r = h.stage_handoff(s0, env(), KNOWN, NOW, FUTURE)
        self.assertEqual(r['status'], 'STAGED')
        self.assertIsNotNone(r['state']['staged'])
        c = h.commit_staged(r['state'])
        self.assertEqual(c['status'], h.STATUS_COMMITTED)
        self.assertIsNone(c['state']['staged'])
        self.assertEqual(c['receipt'], r['receipt'])


class NegativeTests(unittest.TestCase):
    def test_missing_field_rejected(self):
        e = env(); del e['provenance']
        r = h.attempt_handoff(h.new_state(), e, KNOWN, NOW, FUTURE)
        self.assertEqual(r['status'], h.STATUS_REJECTED)
        self.assertIn('SCHEMA_MISSING_FIELD', r['error'])

    def test_non_hex_revision_rejected(self):
        r = h.attempt_handoff(h.new_state(), env(rev='z' * 40), KNOWN, NOW, FUTURE)
        self.assertEqual(r['status'], h.STATUS_REJECTED)
        self.assertIn('SCHEMA_INVALID_REVISION', r['error'])

    def test_non_hex64_payload_rejected(self):
        r = h.attempt_handoff(h.new_state(), env(payload_sha='short'), KNOWN, NOW, FUTURE)
        self.assertEqual(r['status'], h.STATUS_REJECTED)
        self.assertIn('SCHEMA_INVALID_PAYLOAD', r['error'])

    def test_non_hex64_length_payload_rejected(self):
        r = h.attempt_handoff(h.new_state(), env(payload_sha='z' * 64), KNOWN, NOW, FUTURE)
        self.assertEqual(r['status'], h.STATUS_REJECTED)
        self.assertIn('SCHEMA_INVALID_PAYLOAD', r['error'])

    def test_stale_revision_rejected(self):
        r = h.attempt_handoff(h.new_state(), env(rev=REV_B), {REV}, NOW, FUTURE)
        self.assertEqual(r['status'], h.STATUS_REJECTED)
        self.assertIn('STALE_REVISION', r['error'])

    def test_expired_envelope_dedicated_error(self):
        r = h.attempt_handoff(h.new_state(), env(), KNOWN, NOW, 999.0)
        self.assertEqual(r['status'], h.STATUS_REJECTED)
        self.assertIn('ENVELOPE_EXPIRED', r['error'])

    def test_idempotency_conflict_on_provenance_change(self):
        r1 = h.attempt_handoff(h.new_state(), env(prov='prov:x'), KNOWN, NOW, FUTURE)
        r2 = h.attempt_handoff(r1['state'], env(prov='prov:Y'), KNOWN, NOW, FUTURE)
        self.assertEqual(r2['status'], h.STATUS_REJECTED)
        self.assertIn('IDEMPOTENCY_CONFLICT', r2['error'])

    def test_rollback_with_no_staged_returns_no_staged(self):
        r = h.rollback(h.new_state())
        self.assertEqual(r['status'], h.STATUS_NO_STAGED)

    def test_rollback_clears_real_staged(self):
        s = h.stage_handoff(h.new_state(), env(), KNOWN, NOW, FUTURE)['state']
        r = h.rollback(s)
        self.assertEqual(r['status'], h.STATUS_ROLLED_BACK)
        self.assertIsNone(r['state']['staged'])
        self.assertEqual(len(r['state']['handoffs']), 0)


class BoundaryTests(unittest.TestCase):
    def test_inspect_state_verifies_sha(self):
        r = h.attempt_handoff(h.new_state(), env(), KNOWN, NOW, FUTURE)
        insp = h.inspect_state(r['state'])
        self.assertTrue(insp['consistent'])
        self.assertTrue(insp['sha_valid'])

    def test_inspect_detects_corrupted_sha(self):
        s = h.attempt_handoff(h.new_state(), env(), KNOWN, NOW, FUTURE)['state']
        s['handoffs'] = {}
        insp = h.inspect_state(s)
        self.assertFalse(insp['consistent'])
        self.assertFalse(insp['sha_valid'])

    def test_non_dict_envelope_rejected(self):
        r = h.attempt_handoff(h.new_state(), [1, 2], KNOWN, NOW, FUTURE)
        self.assertEqual(r['status'], h.STATUS_REJECTED)
        self.assertIn('SCHEMA_MALFORMED', r['error'])


if __name__ == '__main__':
    unittest.main()
