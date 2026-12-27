import sys, pathlib, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from journey_f16_96914a8d85 import ground_brief, quarantine_check, build_m02_envelope, journey
from v27_grounded_brief_judgment_budget import Refusal, claim_token_cost

GOOD_SHA = 'a' * 64
STALE_SHA = 'b' * 64
FRESH_SHA = 'c' * 64
VALID_BRIEF = {
    'claims': [{'statement': 'fresh fact', 'citation': {'receipt_sha256': GOOD_SHA, 'source': 'doc1', 'path': 'a.py', 'line': 1}}],
    'sources': [{'source': 'doc1', 'receipt_sha256': GOOD_SHA}]
}


class TestGroundBrief(unittest.TestCase):
    def test_nominal(self):
        r = ground_brief(VALID_BRIEF)
        self.assertEqual(r['claims_count'], 1)
        self.assertGreaterEqual(r['total_token_cost'], 1)

    def test_empty_claims_refused(self):
        with self.assertRaises(Refusal):
            ground_brief({'claims': [], 'sources': [{'source': 'x', 'receipt_sha256': GOOD_SHA}]})

    def test_not_dict_refused(self):
        with self.assertRaises(Refusal):
            ground_brief('not a dict')

    def test_none_refused(self):
        with self.assertRaises(Refusal):
            ground_brief(None)

    def test_claim_without_citation_refused(self):
        with self.assertRaises(Refusal) as ctx:
            ground_brief({'claims': [{'statement': 'x'}], 'sources': [{'source': 'x', 'receipt_sha256': GOOD_SHA}]})
        self.assertIn('CITATION_MISSING', ctx.exception.code)

    def test_claim_citation_no_sha_refused(self):
        with self.assertRaises(Refusal) as ctx:
            ground_brief({'claims': [{'statement': 'x', 'citation': {'source': 'a'}}], 'sources': [{'source': 'x', 'receipt_sha256': GOOD_SHA}]})
        self.assertIn('CITATION_SHA_MISSING', ctx.exception.code)

    def test_malformed_claim_not_dict(self):
        with self.assertRaises(Refusal):
            ground_brief({'claims': ['bad'], 'sources': [{'source': 'x', 'receipt_sha256': GOOD_SHA}]})


class TestQuarantine(unittest.TestCase):
    def test_fresh_passes(self):
        self.assertTrue(quarantine_check(VALID_BRIEF, STALE_SHA))

    def test_stale_claim_quarantined(self):
        with self.assertRaises(Refusal) as ctx:
            quarantine_check(VALID_BRIEF, GOOD_SHA)
        self.assertIn('STALE_CITATION_CLAIM', ctx.exception.code)

    def test_stale_source_quarantined(self):
        brief = {'claims': [{'statement': 'ok', 'citation': {'receipt_sha256': FRESH_SHA, 'source': 's', 'path': 'p', 'line': 1}}],
                 'sources': [{'source': 's', 'receipt_sha256': GOOD_SHA}]}
        with self.assertRaises(Refusal) as ctx:
            quarantine_check(brief, GOOD_SHA)
        self.assertIn('STALE_CITATION_SOURCE', ctx.exception.code)

    def test_malformed_stale_sha_short(self):
        with self.assertRaises(Refusal):
            quarantine_check(VALID_BRIEF, 'short')

    def test_malformed_stale_sha_none(self):
        with self.assertRaises(Refusal):
            quarantine_check(VALID_BRIEF, None)

    def test_quarantine_non_dict_brief(self):
        with self.assertRaises(Refusal) as ctx:
            quarantine_check('not a dict', GOOD_SHA)
        self.assertIn('BRIEF_MALFORMED', ctx.exception.code)

    def test_quarantine_list_brief(self):
        with self.assertRaises(Refusal):
            quarantine_check([1, 2, 3], GOOD_SHA)


class TestEnvelope(unittest.TestCase):
    def test_structure(self):
        env = build_m02_envelope(VALID_BRIEF, 'JARVIS', '2ad3069')
        self.assertEqual(env['project'], 'JARVIS')
        self.assertEqual(env['base_sha'], '2ad3069')
        self.assertEqual(len(env['claims']), 1)
        self.assertEqual(len(env['pins']), 1)

    def test_source_missing_key_refused(self):
        brief = {'claims': [{'statement': 'x', 'citation': {'receipt_sha256': GOOD_SHA}}],
                 'sources': [{'receipt_sha256': GOOD_SHA}]}
        with self.assertRaises(Refusal) as ctx:
            build_m02_envelope(brief, 'JARVIS', 'sha')
        self.assertIn('SOURCE_KEY_MISSING', ctx.exception.code)

    def test_non_dict_brief(self):
        with self.assertRaises(Refusal):
            build_m02_envelope(None, 'JARVIS', 'sha')


class TestJourney(unittest.TestCase):
    def test_full_journey_fresh(self):
        r = journey(VALID_BRIEF, 'JARVIS', '2ad3069', STALE_SHA)
        self.assertIn('pipeline_result', r)
        self.assertIn('decision', r['pipeline_result'])
        self.assertEqual(len(r['envelope_sha256']), 64)
        self.assertTrue(r['quarantine_passed'])

    def test_stale_claim_refused_no_partial(self):
        with self.assertRaises(Refusal):
            journey(VALID_BRIEF, 'JARVIS', '2ad3069', GOOD_SHA)

    def test_stale_source_refused_no_partial(self):
        brief = {'claims': [{'statement': 'ok', 'citation': {'receipt_sha256': FRESH_SHA, 'source': 's', 'path': 'p', 'line': 1}}],
                 'sources': [{'source': 's', 'receipt_sha256': STALE_SHA}]}
        with self.assertRaises(Refusal):
            journey(brief, 'JARVIS', '2ad3069', STALE_SHA)

    def test_empty_brief_no_success(self):
        with self.assertRaises(Refusal):
            journey({'claims': [], 'sources': []}, 'JARVIS', '2ad3069', GOOD_SHA)

    def test_none_brief(self):
        with self.assertRaises(Refusal):
            journey(None, 'JARVIS', '2ad3069', GOOD_SHA)

    def test_quarantine_mandatory_no_default(self):
        with self.assertRaises(TypeError):
            journey(VALID_BRIEF, 'JARVIS', '2ad3069')


if __name__ == '__main__':
    unittest.main()
