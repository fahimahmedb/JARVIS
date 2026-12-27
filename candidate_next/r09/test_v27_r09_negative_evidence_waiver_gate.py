"""Tests for the R09 negative-evidence waiver gate.

Covers the acceptance criteria of V27-AI-R09-R09-NEGATIVE-EVIDENCE-WAIV-1fa45736
(ref PRODUCT:F01): runner rejection of ``no_external=false``/``proposal_only=false``,
per-mission digest and waiver status in the verification receipt, fail-closed
handling of a ``negative.json`` missing ``no_external`` before schema pass, and
refusal of any waiver by omission of ``negative.json``.  Nominal, boundary and
adversarial cases; zero skips.
"""
import ast
import hashlib
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_r09_negative_evidence_waiver_gate as gate

# Real controller dossier documents (base 9bb5061f6139), kept so the gate is
# exercised against the actual repository interfaces.
AUTHORIZATION = ('{"approved_models": ["glm-5.3", "mimo-v2.6-pro"], "cap": 0.9, "free_only": false, '
                 '"paths": ["candidate_next/r09/v27_r09_negative_evidence_waiver_gate.py", '
                 '"candidate_next/r09/test_v27_r09_negative_evidence_waiver_gate.py"], "preferred_model": "glm-5.3"}')
MANDATE = ('{"canonical_mandate_sha": "eb238126e9fdde829ab1505cd92a5f729becc0b5802abb109489d0a3760e4305", '
           '"role": "R09", "scope": "V27_FACTORY_MISSION"}')
SFD = ('{"acceptance": ["Controller verification runner rejects any dossier whose negative.json sets '
       'no_external=false or proposal_only=false."], "criterion_id": '
       '"V27-AI-R09-R09-NEGATIVE-EVIDENCE-WAIV-1fa45736", "integration_targets": '
       '["controller/PREP-ARCH-EXP-039b5476bc23/verification.json"], "refs": ["PRODUCT:F01"]}')
VERIFICATION = ('{"argv": [["python3", "-m", "unittest", "discover", "-s", "candidate_next/r09", '
                '"-p", "test_v27_r09_negative_evidence_waiver_gate.py"]]}')
RECEIPT_DOC = '{"deps": {}, "scope": "local input readiness, not product qualification"}'
SCOPE_DOC = ('{"base": "9bb5061f6139eb288ee5fd8375721b2bc0889e76", '
             '"paths": ["candidate_next/r09/v27_r09_negative_evidence_waiver_gate.py", '
             '"candidate_next/r09/test_v27_r09_negative_evidence_waiver_gate.py"]}')
MISSION_NEGATIVE = '{"no_external":true,"no_product_q_claim":true}'  # exact controller negative.json
NON_TRUE_JSON = ['false', '0', '1', '-1', '0.0', '"true"', '"yes"', '""', 'null', '[]', '{}']


def perfect_dossier(negative=MISSION_NEGATIVE, include_negative=True):
    files = {
        'authorization.json': AUTHORIZATION,
        'mandate.json': MANDATE,
        'sfd.json': SFD,
        'verification.json': VERIFICATION,
        'receipt.json': RECEIPT_DOC,
        'scope.json': SCOPE_DOC,
    }
    if include_negative:
        files['negative.json'] = negative
    return files


class RecordingSchemaChecker:
    """Spy schema checker proving whether the schema pass was reached."""

    def __init__(self, passed=True, problems=None):
        self.calls = []
        self.passed = passed
        self.problems = list(problems or [])

    def __call__(self, files):
        self.calls.append(dict(files))
        return {'passed': self.passed, 'problems': list(self.problems)}


class TestCanonicalAndDigest(unittest.TestCase):
    def test_digest_matches_hashlib_sha256(self):
        raw = gate._digest_source(MISSION_NEGATIVE)
        self.assertEqual(gate.negative_evidence_digest(MISSION_NEGATIVE), hashlib.sha256(raw).hexdigest())

    def test_digest_changes_with_single_byte(self):
        first = gate.negative_evidence_digest('{"no_external": true}')
        second = gate.negative_evidence_digest('{"no_external":  true}')
        self.assertNotEqual(first, second)

    def test_canonical_serialization_is_sorted_and_stable(self):
        value = {'b': 1, 'a': {'z': 2, 'y': 3}}
        self.assertEqual(gate.canonical(value), '{"a":{"y":3,"z":2},"b":1}')
        self.assertEqual(gate.canonical(value), gate.canonical({'a': {'y': 3, 'z': 2}, 'b': 1}))


class TestNegativeEvidenceGateNominal(unittest.TestCase):
    def test_mission_controller_negative_json_accepted(self):
        verdict = gate.check_negative_evidence({'negative.json': MISSION_NEGATIVE})
        self.assertTrue(verdict['passed'])
        self.assertEqual(verdict['waiver_status'], gate.WAIVER_NONE)
        self.assertFalse(verdict['negative_evidence_waived'])
        self.assertEqual(verdict['reasons'], [])

    def test_all_affirmations_true_accepted(self):
        verdict = gate.check_negative_evidence({'negative.json': '{"no_external": true, "proposal_only": true}'})
        self.assertTrue(verdict['passed'])
        self.assertEqual(verdict['waiver_status'], gate.WAIVER_NONE)

    def test_proposal_only_may_be_omitted(self):
        verdict = gate.check_negative_evidence({'negative.json': '{"no_external": true}'})
        self.assertTrue(verdict['passed'])
        self.assertEqual(verdict['omitted_keys'], [])
        self.assertEqual(verdict['refused_keys'], [])

    def test_unknown_keys_do_not_block_acceptance(self):
        verdict = gate.check_negative_evidence({'negative.json': MISSION_NEGATIVE, 'extra.json': '{"x": 1}'})
        self.assertTrue(verdict['passed'])

    def test_str_bytes_and_parsed_object_agree(self):
        text = '{"no_external": true, "no_product_q_claim": true}'
        from_str = gate.check_negative_evidence({'negative.json': text})
        from_bytes = gate.check_negative_evidence({'negative.json': text.encode('utf-8')})
        from_object = gate.check_negative_evidence({'negative.json': {'no_external': True, 'no_product_q_claim': True}})
        self.assertTrue(from_str['passed'])
        self.assertTrue(from_bytes['passed'])
        self.assertTrue(from_object['passed'])
        self.assertEqual(from_str['negative_evidence_digest'], from_bytes['negative_evidence_digest'])
        self.assertEqual(from_object['negative_evidence_digest'], gate.negative_evidence_digest({'no_external': True, 'no_product_q_claim': True}))


class TestNegativeEvidenceGateWaivers(unittest.TestCase):
    def test_acceptance_1_no_external_false_is_refused(self):
        verdict = gate.check_negative_evidence({'negative.json': '{"no_external": false, "proposal_only": true}'})
        self.assertFalse(verdict['passed'])
        self.assertEqual(verdict['waiver_status'], gate.WAIVER_ASSERTION_REFUSED)
        self.assertEqual(verdict['refused_keys'], ['no_external'])

    def test_acceptance_1_proposal_only_false_is_refused(self):
        verdict = gate.check_negative_evidence({'negative.json': '{"no_external": true, "proposal_only": false}'})
        self.assertFalse(verdict['passed'])
        self.assertEqual(verdict['waiver_status'], gate.WAIVER_ASSERTION_REFUSED)
        self.assertEqual(verdict['refused_keys'], ['proposal_only'])

    def test_both_false_lists_both_refused_keys(self):
        verdict = gate.check_negative_evidence({'negative.json': '{"no_external": false, "proposal_only": false}'})
        self.assertFalse(verdict['passed'])
        self.assertEqual(verdict['refused_keys'], ['no_external', 'proposal_only'])

    def test_acceptance_3_missing_no_external_is_assertion_omitted(self):
        verdict = gate.check_negative_evidence({'negative.json': '{"proposal_only": true, "no_product_q_claim": true}'})
        self.assertFalse(verdict['passed'])
        self.assertEqual(verdict['waiver_status'], gate.WAIVER_ASSERTION_OMITTED)
        self.assertEqual(verdict['omitted_keys'], ['no_external'])
        self.assertIn(f'{gate.REASON_KEY_OMITTED}:no_external', verdict['reasons'])

    def test_empty_object_lists_required_key_omitted(self):
        verdict = gate.check_negative_evidence({'negative.json': '{}'})
        self.assertEqual(verdict['waiver_status'], gate.WAIVER_ASSERTION_OMITTED)
        self.assertEqual(verdict['omitted_keys'], ['no_external'])
        self.assertFalse(verdict['passed'])

    def test_waiver_status_precedence_refused_over_omitted(self):
        verdict = gate.check_negative_evidence({'negative.json': '{"proposal_only": false}'})
        self.assertEqual(verdict['waiver_status'], gate.WAIVER_ASSERTION_REFUSED)
        self.assertEqual(verdict['omitted_keys'], ['no_external'])
        self.assertEqual(verdict['refused_keys'], ['proposal_only'])

    def test_every_waiver_attempt_is_recorded_and_never_accepted(self):
        attempts = {
            gate.WAIVER_FILE_OMITTED: perfect_dossier(include_negative=False),
            gate.WAIVER_ASSERTION_OMITTED: perfect_dossier(negative='{"proposal_only": true}'),
            gate.WAIVER_ASSERTION_REFUSED: perfect_dossier(negative='{"no_external": false}'),
            gate.WAIVER_DOCUMENT_INVALID: perfect_dossier(negative='not json'),
        }
        for status, files in attempts.items():
            with self.subTest(status=status):
                verdict = gate.check_negative_evidence(files)
                self.assertFalse(verdict['passed'])
                self.assertEqual(verdict['waiver_status'], status)
                self.assertTrue(verdict['negative_evidence_waived'])
                self.assertIs(verdict['waiver_accepted'], False)
                self.assertIs(gate.NEGATIVE_EVIDENCE_WAIVABLE, False)

    def test_unusable_content_types_are_document_invalid(self):
        for content in (None, 5, 3.5, ['no_external'], True):
            with self.subTest(content=content):
                verdict = gate.check_negative_evidence({'negative.json': content})
                self.assertFalse(verdict['passed'])
                self.assertEqual(verdict['waiver_status'], gate.WAIVER_DOCUMENT_INVALID)
                self.assertIsNone(verdict['negative_evidence_digest'])


class TestAdversarialNegativeEvidence(unittest.TestCase):
    def test_no_external_must_be_exactly_json_true(self):
        for raw in NON_TRUE_JSON:
            with self.subTest(raw=raw):
                verdict = gate.check_negative_evidence({'negative.json': '{"no_external": %s}' % raw})
                self.assertFalse(verdict['passed'])
                self.assertEqual(verdict['waiver_status'], gate.WAIVER_ASSERTION_REFUSED)

    def test_proposal_only_must_be_exactly_json_true_when_present(self):
        for raw in NON_TRUE_JSON:
            with self.subTest(raw=raw):
                verdict = gate.check_negative_evidence({'negative.json': '{"no_external": true, "proposal_only": %s}' % raw})
                self.assertFalse(verdict['passed'])
                self.assertEqual(verdict['waiver_status'], gate.WAIVER_ASSERTION_REFUSED)

    def test_filename_variants_never_satisfy_the_gate(self):
        for name in ('Negative.JSON', 'negative.json ', ' negative.json', './negative.json',
                     'nested/negative.json', 'negative.json.bak', 'negative_json'):
            with self.subTest(name=name):
                verdict = gate.check_negative_evidence({name: '{"no_external": true}'})
                self.assertFalse(verdict['passed'])
                self.assertEqual(verdict['waiver_status'], gate.WAIVER_FILE_OMITTED)
                self.assertIsNone(verdict['negative_evidence_digest'])

    def test_unparseable_json_is_rejected(self):
        for raw in ('', '   ', 'not json', '{', "{'no_external': true}", '{"no_external": true',
                    '{"no_external": true} trailing', '"unclosed'):
            with self.subTest(raw=raw):
                verdict = gate.check_negative_evidence({'negative.json': raw})
                self.assertFalse(verdict['passed'])
                self.assertEqual(verdict['waiver_status'], gate.WAIVER_DOCUMENT_INVALID)
                self.assertTrue(verdict['reasons'][0].startswith(gate.REASON_DOCUMENT_INVALID))

    def test_non_object_json_is_rejected(self):
        for raw in ('[]', '["no_external"]', '"true"', 'true', 'false', 'null', '7'):
            with self.subTest(raw=raw):
                verdict = gate.check_negative_evidence({'negative.json': raw})
                self.assertFalse(verdict['passed'])
                self.assertEqual(verdict['waiver_status'], gate.WAIVER_DOCUMENT_INVALID)

    def test_duplicate_keys_are_rejected_in_both_orders(self):
        for raw in ('{"no_external": false, "no_external": true}',
                    '{"no_external": true, "no_external": false}'):
            with self.subTest(raw=raw):
                verdict = gate.check_negative_evidence({'negative.json': raw})
                self.assertFalse(verdict['passed'])
                self.assertEqual(verdict['waiver_status'], gate.WAIVER_DOCUMENT_INVALID)

    def test_non_finite_numbers_are_rejected(self):
        for raw in ('{"no_external": NaN}', '{"no_external": Infinity}', '{"no_external": -Infinity}'):
            with self.subTest(raw=raw):
                verdict = gate.check_negative_evidence({'negative.json': raw})
                self.assertFalse(verdict['passed'])
                self.assertEqual(verdict['waiver_status'], gate.WAIVER_DOCUMENT_INVALID)

    def test_utf8_bom_is_rejected(self):
        verdict = gate.check_negative_evidence({'negative.json': b'\xef\xbb\xbf{"no_external": true}'})
        self.assertFalse(verdict['passed'])
        self.assertEqual(verdict['waiver_status'], gate.WAIVER_DOCUMENT_INVALID)

    def test_invalid_utf8_is_rejected(self):
        verdict = gate.check_negative_evidence({'negative.json': b'{"no_external": \xff}'})
        self.assertFalse(verdict['passed'])
        self.assertEqual(verdict['waiver_status'], gate.WAIVER_DOCUMENT_INVALID)

    def test_invalid_document_still_records_tamper_digest(self):
        verdict = gate.check_negative_evidence({'negative.json': 'not json'})
        self.assertEqual(verdict['negative_evidence_digest'], hashlib.sha256(b'not json').hexdigest())

    def test_parsed_object_with_refused_assertion_is_rejected(self):
        verdict = gate.check_negative_evidence({'negative.json': {'no_external': False, 'proposal_only': True}})
        self.assertFalse(verdict['passed'])
        self.assertEqual(verdict['refused_keys'], ['no_external'])

    def test_non_serializable_parsed_object_is_rejected(self):
        verdict = gate.check_negative_evidence({'negative.json': {'no_external': True, 'x': object()}})
        self.assertFalse(verdict['passed'])
        self.assertEqual(verdict['waiver_status'], gate.WAIVER_DOCUMENT_INVALID)


class TestControllerVerificationRunner(unittest.TestCase):
    def test_acceptance_1_runner_rejects_no_external_false(self):
        receipt = gate.run_verification([{'mission_id': 'm1', 'files': perfect_dossier(negative='{"no_external": false}')}])
        entry = receipt['missions'][0]
        self.assertFalse(entry['accepted'])
        self.assertEqual(receipt['rejected_mission_ids'], ['m1'])
        self.assertEqual(entry['failure_stage'], gate.STAGE_NEGATIVE_EVIDENCE)
        self.assertEqual(entry['schema_status'], gate.SCHEMA_NOT_REACHED)
        self.assertEqual(entry['waiver_status'], gate.WAIVER_ASSERTION_REFUSED)
        self.assertIn(f'{gate.REASON_ASSERTION_REFUSED}:no_external', entry['reasons'])

    def test_acceptance_1_runner_rejects_proposal_only_false(self):
        entry = gate.verify_dossier('m1', perfect_dossier(negative='{"no_external": true, "proposal_only": false}'))
        self.assertFalse(entry['accepted'])
        self.assertEqual(entry['failure_stage'], gate.STAGE_NEGATIVE_EVIDENCE)
        self.assertEqual(entry['negative_refused_keys'], ['proposal_only'])
        self.assertEqual(entry['schema_status'], gate.SCHEMA_NOT_REACHED)

    def test_runner_accepts_clean_dossier(self):
        entry = gate.verify_dossier('m1', perfect_dossier())
        self.assertTrue(entry['accepted'])
        self.assertIsNone(entry['failure_stage'])
        self.assertEqual(entry['schema_status'], gate.SCHEMA_PASSED)
        self.assertEqual(entry['waiver_status'], gate.WAIVER_NONE)
        self.assertEqual(entry['negative_evidence_digest'], hashlib.sha256(MISSION_NEGATIVE.encode('utf-8')).hexdigest())

    def test_runner_rejects_every_waiver_variant(self):
        variants = [
            perfect_dossier(include_negative=False),
            perfect_dossier(negative='{"proposal_only": true}'),
            perfect_dossier(negative='{"no_external": false}'),
            perfect_dossier(negative='{"no_external": true, "proposal_only": false}'),
            perfect_dossier(negative='not json'),
            perfect_dossier(negative='[]'),
            perfect_dossier(negative='{"no_external": true, "no_external": false}'),
        ]
        receipt = gate.run_verification([{'mission_id': f'm{i}', 'files': files} for i, files in enumerate(variants)])
        self.assertFalse(receipt['all_accepted'])
        self.assertEqual(receipt['accepted_mission_ids'], [])
        self.assertEqual(len(receipt['rejected_mission_ids']), len(variants))
        for entry in receipt['missions']:
            self.assertFalse(entry['accepted'])
            self.assertTrue(entry['negative_evidence_waived'])
            self.assertIs(entry['waiver_accepted'], False)

    def test_mission_id_must_be_a_non_empty_string(self):
        for mission_id in ('', '   ', None, 5):
            with self.subTest(mission_id=mission_id):
                with self.assertRaises(ValueError):
                    gate.verify_dossier(mission_id, perfect_dossier())

    def test_files_must_be_a_mapping(self):
        for files in (None, ['negative.json'], 'negative.json'):
            with self.subTest(files=files):
                with self.assertRaises(TypeError):
                    gate.verify_dossier('m1', files)


class TestNegativeAcceptanceOrdering(unittest.TestCase):
    def test_acceptance_3_missing_no_external_fails_before_schema_pass(self):
        spy = RecordingSchemaChecker()
        entry = gate.verify_dossier('m1', perfect_dossier(negative='{"proposal_only": true}'), schema_checker=spy)
        self.assertFalse(entry['accepted'])
        self.assertEqual(entry['failure_stage'], gate.STAGE_NEGATIVE_EVIDENCE)
        self.assertEqual(entry['schema_status'], gate.SCHEMA_NOT_REACHED)
        self.assertEqual(entry['schema_problems'], [])
        self.assertEqual(spy.calls, [])

    def test_acceptance_3_negative_gate_precedes_schema_even_when_schema_is_broken(self):
        spy = RecordingSchemaChecker(passed=False, problems=['schema_unusable_document:verification.json:x'])
        files = perfect_dossier(negative='{"no_product_q_claim": true}')
        files['verification.json'] = 'not json'
        entry = gate.verify_dossier('m1', files, schema_checker=spy)
        self.assertFalse(entry['accepted'])
        self.assertEqual(entry['failure_stage'], gate.STAGE_NEGATIVE_EVIDENCE)
        self.assertEqual(entry['schema_status'], gate.SCHEMA_NOT_REACHED)
        self.assertEqual(spy.calls, [])

    def test_acceptance_4_omitted_negative_json_is_not_accepted(self):
        entry = gate.verify_dossier('m1', perfect_dossier(include_negative=False))
        self.assertFalse(entry['accepted'])
        self.assertEqual(entry['waiver_status'], gate.WAIVER_FILE_OMITTED)
        self.assertIsNone(entry['negative_evidence_digest'])
        self.assertEqual(entry['negative_evidence_digest_algorithm'], 'sha256')
        self.assertIn(f'{gate.REASON_FILE_OMITTED}:negative.json', entry['reasons'])
        self.assertEqual(entry['schema_status'], gate.SCHEMA_NOT_REACHED)

    def test_acceptance_4_runner_rejects_omitted_negative_json(self):
        receipt = gate.run_verification([{'mission_id': 'm1', 'files': perfect_dossier(include_negative=False)}])
        self.assertFalse(receipt['all_accepted'])
        self.assertEqual(receipt['rejected_mission_ids'], ['m1'])
        entry = receipt['missions'][0]
        self.assertIs(entry['waiver_accepted'], False)
        self.assertEqual(entry['waiver_status'], gate.WAIVER_FILE_OMITTED)

    def test_schema_checker_runs_once_when_gate_passes(self):
        spy = RecordingSchemaChecker(passed=True)
        entry = gate.verify_dossier('m1', perfect_dossier(), schema_checker=spy)
        self.assertTrue(entry['accepted'])
        self.assertEqual(entry['schema_status'], gate.SCHEMA_PASSED)
        self.assertIsNone(entry['failure_stage'])
        self.assertEqual(len(spy.calls), 1)

    def test_schema_checker_can_reject_after_gate_pass(self):
        spy = RecordingSchemaChecker(passed=False, problems=['schema_invalid_argv:verification.json'])
        entry = gate.verify_dossier('m1', perfect_dossier(), schema_checker=spy)
        self.assertFalse(entry['accepted'])
        self.assertEqual(entry['failure_stage'], gate.STAGE_SCHEMA)
        self.assertEqual(entry['schema_status'], gate.SCHEMA_FAILED)
        self.assertEqual(entry['schema_problems'], ['schema_invalid_argv:verification.json'])
        self.assertEqual(entry['waiver_status'], gate.WAIVER_NONE)

    def test_real_schema_failure_rejected_at_schema_stage(self):
        files = perfect_dossier()
        files['verification.json'] = '{"argv": "bad"}'
        entry = gate.verify_dossier('m1', files)
        self.assertFalse(entry['accepted'])
        self.assertEqual(entry['failure_stage'], gate.STAGE_SCHEMA)
        self.assertEqual(entry['schema_problems'], [f'{gate.SCHEMA_INVALID_ARGV}:verification.json'])
        self.assertEqual(entry['waiver_status'], gate.WAIVER_NONE)


class TestVerificationReceipt(unittest.TestCase):
    def test_acceptance_2_receipt_records_digest_and_waiver_status_per_mission(self):
        clean = perfect_dossier()
        denied = perfect_dossier(negative='{"no_external": false}')
        omitted = perfect_dossier(include_negative=False)
        receipt = gate.run_verification([
            {'mission_id': 'm-clean', 'files': clean},
            {'mission_id': 'm-denied', 'files': denied},
            {'mission_id': 'm-omitted', 'files': omitted},
        ])
        self.assertEqual(receipt['mission_count'], 3)
        self.assertEqual(receipt['receipt_kind'], gate.RECEIPT_KIND)
        by_id = {entry['mission_id']: entry for entry in receipt['missions']}
        self.assertEqual(by_id['m-clean']['negative_evidence_digest'],
                         hashlib.sha256(MISSION_NEGATIVE.encode('utf-8')).hexdigest())
        self.assertEqual(by_id['m-denied']['negative_evidence_digest'],
                         hashlib.sha256(denied['negative.json'].encode('utf-8')).hexdigest())
        self.assertIsNone(by_id['m-omitted']['negative_evidence_digest'])
        self.assertEqual(by_id['m-clean']['waiver_status'], gate.WAIVER_NONE)
        self.assertEqual(by_id['m-denied']['waiver_status'], gate.WAIVER_ASSERTION_REFUSED)
        self.assertEqual(by_id['m-omitted']['waiver_status'], gate.WAIVER_FILE_OMITTED)
        for entry in receipt['missions']:
            self.assertIn('negative_evidence_digest', entry)
            self.assertIn('waiver_status', entry)
            self.assertEqual(entry['negative_evidence_digest_algorithm'], 'sha256')

    def test_receipt_one_entry_per_mission_in_input_order(self):
        receipt = gate.run_verification([
            {'mission_id': 'm3', 'files': perfect_dossier()},
            {'mission_id': 'm1', 'files': perfect_dossier(negative='{"no_external": false}')},
            {'mission_id': 'm2', 'files': perfect_dossier()},
        ])
        self.assertEqual([entry['mission_id'] for entry in receipt['missions']], ['m3', 'm1', 'm2'])
        self.assertEqual(receipt['mission_count'], 3)

    def test_receipt_partitions_accepted_and_rejected(self):
        receipt = gate.run_verification([
            {'mission_id': 'ok', 'files': perfect_dossier()},
            {'mission_id': 'bad', 'files': perfect_dossier(negative='{}')},
        ])
        self.assertEqual(receipt['accepted_mission_ids'], ['ok'])
        self.assertEqual(receipt['rejected_mission_ids'], ['bad'])
        self.assertFalse(receipt['all_accepted'])

    def test_receipt_policy_records_non_waivable_negative_evidence(self):
        receipt = gate.run_verification([{'mission_id': 'm1', 'files': perfect_dossier()}])
        policy = receipt['policy']
        self.assertIs(policy['negative_evidence_waivable'], False)
        self.assertIs(policy['omitted_file_is_waiver'], True)
        self.assertEqual(policy['required_json_true_keys'], ['no_external'])
        self.assertEqual(policy['json_true_if_present_keys'], ['proposal_only'])
        self.assertEqual(policy['stage_order'], ['negative_evidence', 'schema'])
        self.assertEqual(receipt['criterion_id'], gate.CRITERION_ID)
        self.assertEqual(receipt['ref'], 'PRODUCT:F01')

    def test_receipt_serialization_is_deterministic_and_roundtrips(self):
        missions = [
            {'mission_id': 'm1', 'files': perfect_dossier()},
            {'mission_id': 'm2', 'files': perfect_dossier(include_negative=False)},
        ]
        first = gate.receipt_json(gate.run_verification(missions))
        second = gate.receipt_json(gate.run_verification(missions))
        self.assertEqual(first, second)
        self.assertEqual(json.loads(first), gate.run_verification(missions))

    def test_empty_batch_is_fail_closed(self):
        receipt = gate.run_verification([])
        self.assertEqual(receipt['mission_count'], 0)
        self.assertEqual(receipt['missions'], [])
        self.assertFalse(receipt['all_accepted'])

    def test_duplicate_mission_ids_each_get_an_entry(self):
        receipt = gate.run_verification([
            {'mission_id': 'm', 'files': perfect_dossier()},
            {'mission_id': 'm', 'files': perfect_dossier(negative='{"no_external": false}')},
        ])
        self.assertEqual(receipt['mission_count'], 2)
        self.assertEqual([entry['mission_id'] for entry in receipt['missions']], ['m', 'm'])

    def test_malformed_mission_specifications_raise(self):
        for missions in ('m1', 5, [{'mission_id': 'm1'}], [{'files': perfect_dossier()}], ['m1']):
            with self.subTest(missions=missions):
                with self.assertRaises((TypeError, ValueError)):
                    gate.run_verification(missions)


class TestSchemaPass(unittest.TestCase):
    def test_valid_documents_pass(self):
        result = gate.schema_pass(perfect_dossier())
        self.assertTrue(result['passed'])
        self.assertEqual(result['schema_status'], gate.SCHEMA_PASSED)
        self.assertEqual(result['problems'], [])

    def test_unusable_documents_fail(self):
        for name, content in (('a.json', 'not json'), ('b.json', '[]'), ('c.json', '{"k": NaN}'),
                              ('d.json', b'\xff'), ('e.json', None), ('f.json', 5)):
            with self.subTest(name=name):
                result = gate.schema_pass({name: content})
                self.assertFalse(result['passed'])
                self.assertEqual(result['schema_status'], gate.SCHEMA_FAILED)
                self.assertTrue(result['problems'][0].startswith(f'{gate.SCHEMA_UNUSABLE_DOCUMENT}:{name}'))

    def test_argv_shape_is_enforced(self):
        for argv in ('[]', '"x"', '[[]]', '[[""]]', '[[1]]', '{}', '[["python3"], "x"]'):
            with self.subTest(argv=argv):
                result = gate.schema_pass({'verification.json': '{"argv": %s}' % argv})
                self.assertFalse(result['passed'])
                self.assertEqual(result['problems'], [f'{gate.SCHEMA_INVALID_ARGV}:verification.json'])

    def test_verification_without_argv_passes(self):
        self.assertTrue(gate.schema_pass({'verification.json': '{}'})['passed'])
        self.assertTrue(gate.schema_pass({'verification.json': '{"other": 1}'})['passed'])

    def test_non_json_files_are_ignored(self):
        self.assertTrue(gate.schema_pass({'notes.md': 'not json {', 'image.bin': b'\x00\xff'})['passed'])

    def test_parsed_objects_are_accepted(self):
        result = gate.schema_pass({'verification.json': {'argv': [['python3', '-m', 'unittest']]},
                                  'negative.json': {'no_external': True}})
        self.assertTrue(result['passed'])

    def test_non_string_filename_is_a_problem(self):
        result = gate.schema_pass({1: '{}'})
        self.assertFalse(result['passed'])
        self.assertTrue(result['problems'][0].startswith(gate.SCHEMA_NON_STRING_FILENAME))


class TestLoadDossierDir(unittest.TestCase):
    def test_loads_only_top_level_json_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root / 'negative.json').write_text(MISSION_NEGATIVE, encoding='utf-8')
            (root / 'other.json').write_text('{"x": 1}', encoding='utf-8')
            (root / 'notes.md').write_text('not json {', encoding='utf-8')
            (root / 'sub').mkdir()
            (root / 'sub' / 'nested.json').write_text('{"y": 2}', encoding='utf-8')
            loaded = gate.load_dossier_dir(root)
            self.assertEqual(sorted(loaded), ['negative.json', 'other.json'])
            self.assertEqual(loaded['negative.json'], MISSION_NEGATIVE.encode('utf-8'))

    def test_roundtrip_accepts_clean_dossier_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            for name, content in perfect_dossier().items():
                (root / name).write_text(content, encoding='utf-8')
            entry = gate.verify_dossier('m1', gate.load_dossier_dir(root))
            self.assertTrue(entry['accepted'])

    def test_roundtrip_rejects_directory_without_negative_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            for name, content in perfect_dossier(include_negative=False).items():
                (root / name).write_text(content, encoding='utf-8')
            entry = gate.verify_dossier('m1', gate.load_dossier_dir(root))
            self.assertFalse(entry['accepted'])
            self.assertEqual(entry['waiver_status'], gate.WAIVER_FILE_OMITTED)

    def test_roundtrip_digest_covers_exact_file_bytes(self):
        raw = b'  {"no_external" : true}  '
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root / 'negative.json').write_bytes(raw)
            loaded = gate.load_dossier_dir(root)
            entry = gate.verify_dossier('m1', loaded)
            self.assertTrue(entry['accepted'])
            self.assertEqual(entry['negative_evidence_digest'], hashlib.sha256(raw).hexdigest())


class TestModuleHygiene(unittest.TestCase):
    def test_module_imports_stdlib_only(self):
        source = pathlib.Path(gate.__file__).read_text(encoding='utf-8')
        roots = set()
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Import):
                roots.update(alias.name.split('.')[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                roots.add(node.module.split('.')[0])
        allowed = {'__future__', 'collections', 'hashlib', 'json', 'pathlib', 'typing'}
        self.assertTrue(roots <= allowed, f'unexpected imports: {sorted(roots - allowed)}')

    def test_module_defines_no_network_or_write_calls(self):
        source = pathlib.Path(gate.__file__).read_text(encoding='utf-8')
        for forbidden in ('socket', 'urllib', 'http.client', 'requests', 'subprocess', 'write_text', 'write_bytes'):
            self.assertNotIn(forbidden, source)


if __name__ == '__main__':
    unittest.main()
