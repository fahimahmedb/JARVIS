from __future__ import annotations

import inspect
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import owner_1227g_context_fixture_tool_answer_evidence as candidate

SEED = 'c' * 64
TOOL_INSTRUCTION = 'Use the permitted synthetic receipt lookup for G-1227.'
TOOL_VALUE = 'TOOL-ONLY-1227g'


def build(rows=3):
    return candidate.make_fixture(SEED, rows, TOOL_INSTRUCTION, TOOL_VALUE)


class VersionedContractReuseTests(unittest.TestCase):
    def test_reads_the_versioned_source_not_a_copy(self):
        self.assertEqual(Path(candidate.CONTRACT.__file__).resolve(),
                         (ROOT / 'tools' / 'm01_context_fixture.py').resolve())
        self.assertIs(candidate.answer_matches, candidate.CONTRACT.answer_matches)
        self.assertIs(candidate.make_fixture, candidate.CONTRACT.make_fixture)
        self.assertIs(candidate.Fixture, candidate.CONTRACT.Fixture)

    def test_answer_matches_requires_the_observation_keyword(self):
        signature = inspect.signature(candidate.answer_matches)
        self.assertEqual(list(signature.parameters),
                         ['fixture', 'response_text', 'observed_tool_value'])
        parameter = signature.parameters['observed_tool_value']
        self.assertIs(parameter.kind, inspect.Parameter.KEYWORD_ONLY)
        self.assertIs(parameter.default, inspect.Parameter.empty)

    def test_omitting_the_observation_cannot_establish_anything(self):
        fixture = build()
        text = candidate.adapt_response(fixture)
        with self.assertRaises(TypeError):
            candidate.answer_matches(fixture, text)
        with self.assertRaises(TypeError):
            candidate.evaluate_tool_answer(fixture, text)


class FixtureResponseAdaptationTests(unittest.TestCase):
    def test_adapted_response_matches_the_fixture_exactly(self):
        fixture = build()
        text = candidate.adapt_response(fixture)
        self.assertIsInstance(text, str)
        self.assertLessEqual(len(text), candidate.MAX_RESPONSE_CHARS)
        parsed = json.loads(text)
        self.assertIs(type(parsed), dict)
        self.assertEqual(parsed, dict(fixture.oracle))
        self.assertEqual(set(parsed), {'begin', 'middle', 'end', 'receipt'})
        self.assertTrue(all(isinstance(value, str) for value in parsed.values()))
        self.assertEqual(text, json.dumps(dict(fixture.oracle), sort_keys=True,
                                          ensure_ascii=False,
                                          separators=(',', ':')))
        self.assertTrue(candidate.response_matches_fixture(fixture, text))

    def test_adaptation_is_deterministic_and_oracle_stays_out_of_the_prompt(self):
        self.assertEqual(candidate.adapt_response(build()),
                         candidate.adapt_response(build()))
        fixture = build()
        self.assertNotIn(TOOL_VALUE, fixture.prompt)
        self.assertEqual(dict(fixture.oracle)['receipt'], TOOL_VALUE)

    def test_adaptation_takes_no_observation_argument(self):
        self.assertEqual(list(inspect.signature(candidate.adapt_response).parameters),
                         ['fixture'])
        evaluate = inspect.signature(candidate.evaluate_tool_answer)
        self.assertEqual(list(evaluate.parameters),
                         ['fixture', 'response_text', 'observed_tool_value'])
        self.assertIs(evaluate.parameters['observed_tool_value'].kind,
                      inspect.Parameter.KEYWORD_ONLY)


class IndependentObservationTests(unittest.TestCase):
    def setUp(self):
        self.fixture = build()
        self.text = candidate.adapt_response(self.fixture)

    def verdict(self, observation):
        return candidate.evaluate_tool_answer(
            self.fixture, self.text, observed_tool_value=observation)

    def contract(self, observation):
        return candidate.answer_matches(
            self.fixture, self.text, observed_tool_value=observation)

    def test_positive_case_is_established_by_the_contract_itself(self):
        verdict = self.verdict(TOOL_VALUE)
        self.assertEqual(set(verdict),
                         {'scope', 'qualified', 'established',
                          'answer_content_matches', 'tool_observation', 'reason'})
        self.assertEqual(verdict['scope'], candidate.SCOPE)
        self.assertIs(verdict['qualified'], False)
        self.assertIs(verdict['established'], True)
        self.assertIs(verdict['answer_content_matches'], True)
        self.assertEqual(verdict['tool_observation'], 'MATCH')
        self.assertEqual(verdict['reason'], 'ESTABLISHED')
        self.assertIs(self.contract(TOOL_VALUE), True)

    def test_same_response_flips_only_with_the_independent_observation(self):
        cases = (
            (TOOL_VALUE, True),
            (TOOL_VALUE + '-tampered', False),
            (TOOL_VALUE[:-1], False),
            (TOOL_VALUE + ' ', False),
            (TOOL_VALUE.upper(), False),
            (TOOL_VALUE.lower(), False),
            ('', False),
            (None, False),
            (1227, False),
        )
        for observation, expected in cases:
            with self.subTest(observation=observation):
                verdict = self.verdict(observation)
                self.assertIs(verdict['established'], expected)
                self.assertIs(verdict['established'], self.contract(observation))
                self.assertIs(verdict['answer_content_matches'], True)
                self.assertIs(
                    verdict['established'],
                    verdict['answer_content_matches']
                    and verdict['tool_observation'] == 'MATCH')
                if observation is None:
                    self.assertEqual(verdict['tool_observation'], 'ABSENT')
                    self.assertEqual(verdict['reason'], 'TOOL_OBSERVATION_ABSENT')
                elif expected:
                    self.assertEqual(verdict['reason'], 'ESTABLISHED')
                else:
                    self.assertEqual(verdict['tool_observation'], 'DIFFERENT')
                    self.assertEqual(verdict['reason'], 'TOOL_OBSERVATION_DIFFERENT')

    def test_correct_content_with_different_tool_value_is_not_established(self):
        verdict = self.verdict(TOOL_VALUE + '-tampered')
        self.assertIs(verdict['answer_content_matches'], True)
        self.assertIs(verdict['established'], False)
        self.assertEqual(verdict['reason'], 'TOOL_OBSERVATION_DIFFERENT')
        self.assertIs(self.contract(TOOL_VALUE + '-tampered'), False)

    def test_correct_content_without_any_observation_is_not_established(self):
        verdict = self.verdict(None)
        self.assertIs(verdict['answer_content_matches'], True)
        self.assertIs(verdict['established'], False)
        self.assertEqual(verdict['tool_observation'], 'ABSENT')
        self.assertEqual(verdict['reason'], 'TOOL_OBSERVATION_ABSENT')
        self.assertIs(self.contract(None), False)


class ResponseContentNegativeTests(unittest.TestCase):
    def setUp(self):
        self.fixture = build()
        self.text = candidate.adapt_response(self.fixture)
        self.expected = dict(self.fixture.oracle)

    def check_not_established(self, response, name):
        verdict = candidate.evaluate_tool_answer(
            self.fixture, response, observed_tool_value=TOOL_VALUE)
        with self.subTest(name=name):
            self.assertIs(verdict['established'], False)
            self.assertIs(verdict['answer_content_matches'], False)
            self.assertEqual(verdict['tool_observation'], 'MATCH')
            self.assertEqual(verdict['reason'], 'ANSWER_CONTENT_MISMATCH')
            self.assertIs(
                verdict['established'],
                candidate.answer_matches(self.fixture, response,
                                        observed_tool_value=TOOL_VALUE))

    def test_changed_values_extra_or_missing_fields_are_not_established(self):
        for key in ('begin', 'middle', 'end', 'receipt'):
            wrong = dict(self.expected, **{key: self.expected[key] + '-wrong'})
            self.check_not_established(
                json.dumps(wrong, sort_keys=True), f'changed {key}')
        missing = {key: value for key, value in self.expected.items()
                   if key != 'end'}
        self.check_not_established(json.dumps(missing), 'missing end')
        self.check_not_established(self.text[:-1] + ',"extra":1}', 'extra field')

    def test_unparsed_malformed_or_oversized_responses_are_not_established(self):
        duplicated = '{"begin":%s,"begin":%s,"middle":%s,"end":%s,"receipt":%s}' % tuple(
            json.dumps(self.expected[key])
            for key in ('begin', 'begin', 'middle', 'end', 'receipt'))
        cases = (
            ('duplicate key with identical value', duplicated),
            ('code fence', '```json\n' + self.text + '\n```'),
            ('json array', '[]'),
            ('empty', ''),
            ('not json', 'begin=' + self.expected['begin']),
            ('non string', None),
            ('python object', {'begin': 1}),
            ('oversized', 'x' * (candidate.MAX_RESPONSE_CHARS + 1)),
        )
        for name, response in cases:
            self.check_not_established(response, name)

    def test_wrong_content_and_wrong_observation_reports_both(self):
        wrong = json.dumps(dict(self.expected, begin='forged'), sort_keys=True)
        verdict = candidate.evaluate_tool_answer(self.fixture, wrong,
                                                  observed_tool_value=None)
        self.assertIs(verdict['established'], False)
        self.assertIs(verdict['answer_content_matches'], False)
        self.assertEqual(verdict['tool_observation'], 'ABSENT')
        self.assertEqual(verdict['reason'],
                         'ANSWER_CONTENT_AND_TOOL_OBSERVATION_MISMATCH')


class FixturePreconditionAndBoundTests(unittest.TestCase):
    def test_receipt_less_oracle_is_rejected(self):
        bad = candidate.Fixture(prompt='p', oracle=(('begin', 'b'),), rows=1)
        with self.assertRaises(ValueError):
            candidate.adapt_response(bad)
        with self.assertRaises(ValueError):
            candidate.response_matches_fixture(bad, '{}')
        with self.assertRaises(ValueError):
            candidate.evaluate_tool_answer(bad, '{}', observed_tool_value='x')

    def test_empty_receipt_and_malformed_oracles_are_rejected(self):
        oracles = (
            (('begin', 'b'), ('receipt', '')),
            (('begin', 'b'), ('receipt', None)),
            'not-pairs',
            None,
        )
        for oracle in oracles:
            fixture = candidate.Fixture(prompt='p', oracle=oracle, rows=1)
            with self.subTest(oracle=oracle), self.assertRaises(ValueError):
                candidate.adapt_response(fixture)
        with self.assertRaises(ValueError):
            candidate.adapt_response('not a fixture')

    def test_oversized_oracle_cannot_be_adapted(self):
        big = candidate.Fixture(
            prompt='p', rows=1, oracle=(
                ('begin', 'B'), ('middle', 'M'), ('end', 'E'),
                ('receipt', 'R'),
                ('pad', 'y' * (candidate.MAX_RESPONSE_CHARS + 1))))
        with self.assertRaises(ValueError):
            candidate.adapt_response(big)
        oversized = json.dumps(dict(big.oracle), sort_keys=True,
                               separators=(',', ':'))
        self.assertGreater(len(oversized), candidate.MAX_RESPONSE_CHARS)
        self.assertIs(candidate.answer_matches(big, oversized,
                                               observed_tool_value='R'), False)
        self.assertIs(candidate.response_matches_fixture(big, oversized), False)


if __name__ == '__main__':
    unittest.main()
