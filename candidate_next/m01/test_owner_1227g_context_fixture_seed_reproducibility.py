"""Positive and negative tests — reproducible context-fixture seed (OWNER 2026-12-27 G, M01).

Positive evidence: exact frozen fingerprints, two independent child-process
productions agreeing byte-for-byte, and delegation to the versioned
``make_fixture`` contract.

Negative evidence: seed / tool_value / rows / instruction variation changes
the identity, invalid inputs and oracle leaks are refused locally and in the
isolated child entry, and no fixture is ever an inference measurement.

DEV candidate only: no network, no qualification claim, no files written.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import owner_1227g_context_fixture_seed_reproducibility as candidate

SEED = '0123456789abcdef' * 4
SEED_OTHER = 'fedcba9876543210' * 4
ROWS = 16
INSTRUCTION = 'Call the synthetic receipt tool to obtain the receipt value.'
INSTRUCTION_ALT = 'Ask the synthetic receipt tool for its recorded receipt value.'
TOOL_VALUE = 'rcpt-7f3c9a'
TOOL_VALUE_ALT = 'rcpt-000000'
PINNED_SOURCE_SHA256 = '248e6363076b233ce63a106047434efb026b913ced12536adfe4e97436dc6a47'
GOLDEN = {
    'identity_sha256': '6172480f6b6067929db134e94b4e27b05c7244cb1febaaae285e575d00a419f5',
    'inference_measurement': None,
    'kind': 'synthetic_context_fixture',
    'oracle_sha256': '964c5643fbf130f2cc42e342160d2fe735574329554382add934e5108fd11982',
    'prompt_sha256': 'dafb2a08df61e23d57414f74fbf9609888b8af76bd13329a476cbd869d1c4381',
    'qualified': False,
    'rows': 16,
    'scope': 'synthetic_fixture_generation_only',
    'versioned_source_sha256': PINNED_SOURCE_SHA256,
}
FINGERPRINT_KEYS = ('identity_sha256', 'oracle_sha256', 'prompt_sha256')
SEED_ERROR = 'seed must be 64 lowercase hex characters'
ROWS_ERROR = 'rows out of bounds'
SEPARATE_ERROR = 'separate synthetic tool instruction and oracle required'
LEAK_ERROR = 'tool oracle leaked into prompt'


class ReproducibleFixtureSeedTests(unittest.TestCase):
    def setUp(self):
        self.record = candidate.produce(SEED, ROWS, INSTRUCTION, TOOL_VALUE)

    # ------------------------------------------------------------------ positive

    def test_two_independent_productions_have_exact_identical_fingerprints(self):
        summary = candidate.independent_productions(SEED, ROWS, INSTRUCTION, TOOL_VALUE)
        self.assertEqual(summary['productions'], 2)
        self.assertEqual(summary['scope'], candidate.SCOPE)
        self.assertIs(summary['qualified'], False)
        self.assertTrue(summary['identical'], summary['fingerprints'])
        self.assertTrue(summary['matches_local'], summary['fingerprints'])

        local = {k: self.record[k] for k in FINGERPRINT_KEYS}
        self.assertEqual(summary['fingerprints'][0], summary['fingerprints'][1])
        for fingerprint in summary['fingerprints']:
            self.assertEqual(fingerprint, local)
            for value in fingerprint.values():
                self.assertRegex(value, r'^[0-9a-f]{64}$')

        # Independence: two distinct child processes, none of them the parent.
        pids = summary['child_pids']
        self.assertEqual(len(pids), 2)
        self.assertNotEqual(pids[0], pids[1])
        self.assertNotIn(os.getpid(), pids)
        self.assertEqual(summary['parent_pid'], os.getpid())
        for child_record, pid in zip(summary['records'], pids):
            self.assertEqual(child_record['producer_pid'], pid)
            self.assertEqual(child_record['kind'], 'synthetic_context_fixture')
            self.assertEqual(child_record['scope'], candidate.SCOPE)
            self.assertEqual(child_record['versioned_source_sha256'],
                             PINNED_SOURCE_SHA256)
            self.assertIsNone(child_record['inference_measurement'])

    def test_frozen_golden_fingerprints(self):
        """Exact established fingerprints for the pinned inputs and source."""
        actual = {k: self.record[k] for k in GOLDEN}
        self.assertEqual(actual, GOLDEN)

    def test_repeat_productions_are_stable_in_process(self):
        triples = [tuple(candidate.produce(SEED, ROWS, INSTRUCTION, TOOL_VALUE)[k]
                         for k in FINGERPRINT_KEYS) for _ in range(3)]
        self.assertEqual(triples[0], triples[1])
        self.assertEqual(triples[1], triples[2])
        self.assertEqual(triples[0], tuple(self.record[k] for k in FINGERPRINT_KEYS))

    def test_generation_delegates_to_versioned_make_fixture(self):
        """REUSE proof: the versioned make_fixture is the one actually called."""
        versioned_module = candidate.versioned()
        original = versioned_module.make_fixture
        calls = []

        def spy(*args, **kwargs):
            calls.append(args)
            return original(*args, **kwargs)

        versioned_module.make_fixture = spy
        try:
            produced = candidate.produce(SEED, ROWS, INSTRUCTION, TOOL_VALUE)
        finally:
            versioned_module.make_fixture = original
        self.assertEqual(calls, [(SEED, ROWS, INSTRUCTION, TOOL_VALUE)])
        self.assertEqual(produced, self.record)

        direct = original(SEED, ROWS, INSTRUCTION, TOOL_VALUE)
        via_candidate = candidate.make_fixture(SEED, ROWS, INSTRUCTION, TOOL_VALUE)
        self.assertEqual(direct.prompt, via_candidate.prompt)
        self.assertEqual(direct.oracle, via_candidate.oracle)
        self.assertEqual(direct.rows, via_candidate.rows)
        self.assertEqual(direct.prompt_sha256, self.record['prompt_sha256'])

    def test_versioned_source_pin_matches_manifest(self):
        digest = hashlib.sha256(candidate.VERSIONED_SOURCE.read_bytes()).hexdigest()
        self.assertEqual(digest, PINNED_SOURCE_SHA256)
        self.assertEqual(candidate.VERSIONED_SOURCE_SHA256, PINNED_SOURCE_SHA256)
        self.assertEqual(candidate.versioned_source_sha256(), PINNED_SOURCE_SHA256)
        self.assertEqual(self.record['versioned_source_sha256'], PINNED_SOURCE_SHA256)

    def test_prompt_keeps_oracle_separate(self):
        fixture = candidate.make_fixture(SEED, ROWS, INSTRUCTION, TOOL_VALUE)
        self.assertIn(INSTRUCTION, fixture.prompt)
        self.assertNotIn(TOOL_VALUE, fixture.prompt)
        self.assertEqual(fixture.rows, ROWS)
        self.assertEqual(fixture.prompt_sha256, self.record['prompt_sha256'])
        oracle = dict(fixture.oracle)
        self.assertEqual(oracle['receipt'], TOOL_VALUE)
        for key in ('begin', 'middle', 'end'):
            self.assertRegex(oracle[key], r'^V-[0-9a-f]{24}$')
        self.assertEqual(candidate.oracle_sha256(fixture.oracle),
                         self.record['oracle_sha256'])

    def test_label_is_excluded_from_identity(self):
        """SFD identity rule: relabelling an identical fixture keeps identity."""
        first = candidate.produce(SEED, ROWS, INSTRUCTION, TOOL_VALUE,
                                  label='first wording')
        second = candidate.produce(SEED, ROWS, INSTRUCTION, TOOL_VALUE,
                                   label='different wording')
        bare = candidate.produce(SEED, ROWS, INSTRUCTION, TOOL_VALUE)
        for key in FINGERPRINT_KEYS:
            self.assertEqual(first[key], second[key])
            self.assertEqual(first[key], bare[key])
        self.assertEqual((first['label'], second['label'], bare['label']),
                         ('first wording', 'different wording', None))
        self.assertNotEqual(first, second)

        summary = candidate.independent_productions(
            SEED, ROWS, INSTRUCTION, TOOL_VALUE, label='child wording')
        self.assertTrue(summary['identical'], summary['fingerprints'])
        self.assertTrue(summary['matches_local'], summary['fingerprints'])
        for fingerprint in summary['fingerprints']:
            self.assertEqual(fingerprint['identity_sha256'],
                             first['identity_sha256'])

    # ------------------------------------------------------------------ negative

    def test_seed_variation_changes_identity_and_prompt(self):
        other = candidate.produce(SEED_OTHER, ROWS, INSTRUCTION, TOOL_VALUE)
        self.assertNotEqual(self.record['identity_sha256'], other['identity_sha256'])
        self.assertNotEqual(self.record['prompt_sha256'], other['prompt_sha256'])
        self.assertNotEqual(self.record['oracle_sha256'], other['oracle_sha256'])
        base_oracle = dict(self.record['oracle'])
        other_oracle = dict(other['oracle'])
        for key in ('begin', 'middle', 'end'):
            self.assertNotEqual(base_oracle[key], other_oracle[key])
        self.assertEqual(base_oracle['receipt'], other_oracle['receipt'])

    def test_tool_value_variation_changes_identity_but_not_prompt(self):
        other = candidate.produce(SEED, ROWS, INSTRUCTION, TOOL_VALUE_ALT)
        self.assertNotEqual(self.record['identity_sha256'], other['identity_sha256'])
        self.assertNotEqual(self.record['oracle_sha256'], other['oracle_sha256'])
        # The prompt never contains the tool oracle, so it is byte-identical.
        self.assertEqual(self.record['prompt_sha256'], other['prompt_sha256'])
        base_oracle = dict(self.record['oracle'])
        other_oracle = dict(other['oracle'])
        self.assertNotEqual(base_oracle['receipt'], other_oracle['receipt'])
        for key in ('begin', 'middle', 'end'):
            self.assertEqual(base_oracle[key], other_oracle[key])

    def test_rows_and_instruction_variations_change_identity(self):
        fewer_rows = candidate.produce(SEED, 8, INSTRUCTION, TOOL_VALUE)
        self.assertNotEqual(self.record['identity_sha256'], fewer_rows['identity_sha256'])
        self.assertNotEqual(self.record['prompt_sha256'], fewer_rows['prompt_sha256'])
        self.assertEqual(self.record['oracle_sha256'], fewer_rows['oracle_sha256'])

        other_instruction = candidate.produce(SEED, ROWS, INSTRUCTION_ALT, TOOL_VALUE)
        self.assertNotEqual(self.record['identity_sha256'],
                            other_instruction['identity_sha256'])
        self.assertNotEqual(self.record['prompt_sha256'],
                            other_instruction['prompt_sha256'])
        self.assertEqual(self.record['oracle_sha256'],
                         other_instruction['oracle_sha256'])
        fixture = candidate.make_fixture(SEED, ROWS, INSTRUCTION_ALT, TOOL_VALUE)
        self.assertIn(INSTRUCTION_ALT, fixture.prompt)
        self.assertNotIn(INSTRUCTION, fixture.prompt)

    def test_invalid_inputs_are_refused(self):
        refusals = [
            ('non-hex seed', 'not-a-valid-seed', ROWS, INSTRUCTION, TOOL_VALUE, SEED_ERROR),
            ('uppercase seed', SEED.upper(), ROWS, INSTRUCTION, TOOL_VALUE, SEED_ERROR),
            ('non-string seed', None, ROWS, INSTRUCTION, TOOL_VALUE, SEED_ERROR),
            ('bool rows', SEED, True, INSTRUCTION, TOOL_VALUE, ROWS_ERROR),
            ('string rows', SEED, '16', INSTRUCTION, TOOL_VALUE, ROWS_ERROR),
            ('float rows', SEED, 1.5, INSTRUCTION, TOOL_VALUE, ROWS_ERROR),
            ('zero rows', SEED, 0, INSTRUCTION, TOOL_VALUE, ROWS_ERROR),
            ('rows above bound', SEED, 12001, INSTRUCTION, TOOL_VALUE, ROWS_ERROR),
            ('value inside instruction', SEED, ROWS, INSTRUCTION, 'receipt value', SEPARATE_ERROR),
            ('empty value', SEED, ROWS, INSTRUCTION, '', SEPARATE_ERROR),
            ('empty instruction', SEED, ROWS, '', TOOL_VALUE, SEPARATE_ERROR),
            ('value too long', SEED, ROWS, INSTRUCTION, 'x' * 129, SEPARATE_ERROR),
            ('instruction too long', SEED, ROWS, 'i' * 513, TOOL_VALUE, SEPARATE_ERROR),
            ('oracle leaked into prompt', SEED, ROWS, INSTRUCTION, 'archived', LEAK_ERROR),
        ]
        for name, seed, rows, instruction, value, message in refusals:
            with self.subTest(name=name):
                with self.assertRaisesRegex(ValueError, message):
                    candidate.produce(seed, rows, instruction, value)
        with self.assertRaisesRegex(ValueError, 'label must be a string'):
            candidate.produce(SEED, ROWS, INSTRUCTION, TOOL_VALUE, label=7)

    def test_child_entry_refuses_without_emitting_a_fingerprint(self):
        script = str(candidate.MODULE_PATH)
        cases = [
            (['--emit', 'bad-seed', str(ROWS), INSTRUCTION, TOOL_VALUE], 1, SEED_ERROR),
            (['--emit', SEED, '0', INSTRUCTION, TOOL_VALUE], 1, ROWS_ERROR),
            (['--emit', 'only'], 2, 'usage:'),
        ]
        for argv, expected_code, message in cases:
            with self.subTest(argv=argv):
                proc = subprocess.run([sys.executable, script] + argv,
                                      capture_output=True, text=True, timeout=60)
                self.assertEqual(proc.returncode, expected_code, proc.stderr)
                self.assertEqual(proc.stdout, '')
                self.assertIn(message, proc.stderr)
                self.assertNotIn('"identity_sha256"', proc.stdout)

    def test_independent_production_bounds_refused_before_running(self):
        for runs in (0, 1, 4, True, 2.0):
            with self.subTest(runs=runs):
                with self.assertRaisesRegex(ValueError, 'independent productions required'):
                    candidate.independent_productions(
                        SEED, ROWS, INSTRUCTION, TOOL_VALUE, runs=runs)

    def test_no_fixture_is_an_inference_measurement(self):
        self.assertIsNone(candidate.INFERENCE_MEASUREMENT)
        self.assertFalse(candidate.QUALIFIED)
        self.assertEqual(candidate.SCOPE, 'synthetic_fixture_generation_only')
        record = self.record
        self.assertIsNone(record['inference_measurement'])
        self.assertFalse(record['qualified'])
        self.assertEqual(record['scope'], candidate.SCOPE)
        self.assertFalse([k for k in record if 'token' in k or 'count' in k])
        # No counter, endpoint or calibration API is reachable from the candidate.
        exported = vars(candidate)
        self.assertNotIn('COUNT_PATH', exported)
        self.assertNotIn('calibrate', exported)
        self.assertNotIn('calibrate_chat', exported)
        for args in ((record,), (64000,), ()):
            with self.assertRaises(ValueError):
                candidate.as_token_count(*args)


if __name__ == '__main__':
    unittest.main()
