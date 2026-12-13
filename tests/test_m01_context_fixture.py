import json
import unittest
from tools import m01_context_fixture as fixture

SEED = 'a' * 64
TOOL_INSTRUCTION = 'Use the permitted synthetic receipt lookup for TEST-042.'
TOOL_VALUE = 'TOOL-ONLY-4b25f7'


def build(rows=10, seed=SEED):
    return fixture.make_fixture(seed, rows, TOOL_INSTRUCTION, TOOL_VALUE)


def surrogate(prompt):
    # Synthetic test counter only, NOT Qwen tokenization.
    return 40 * prompt.count('\nCASE ') + 200


class ContextFixtureTests(unittest.TestCase):
    def test_repeatable_distinct_facts_and_tool_oracle_hidden(self):
        a, b = build(), build(seed='b'*64)
        self.assertEqual(a, build())
        self.assertNotEqual(a.prompt_sha256, b.prompt_sha256)
        self.assertEqual(len(set(dict(a.oracle).values())), 4)
        for k, v in a.oracle[:-1]:
            self.assertEqual(a.prompt.count('FACT '+k.upper()+' = '+v), 1)
        self.assertNotIn(TOOL_VALUE, a.prompt)

    def test_facts_are_separated_in_records_not_token_positions(self):
        a = build(100)
        positions = [a.prompt.index('FACT '+k.upper()+' = '+v)/len(a.prompt)
                     for k, v in a.oracle[:-1]]
        for actual, expected in zip(positions, (1/6, 1/2, 5/6)):
            self.assertLess(abs(actual-expected), 0.03)

    def test_native_counter_contract_uses_measured_value_only(self):
        a, p, calls = fixture.calibrate(surrogate, seed=SEED,
            tool_instruction=TOOL_INSTRUCTION, tool_value=TOOL_VALUE,
            slot=65536, output_budget=1024, guard=128)
        self.assertEqual(p, surrogate(a.prompt))
        self.assertGreaterEqual(p, 64000)
        self.assertLess(p+1024+128, 65536)
        self.assertLessEqual(len(calls), fixture.MAX_CALLS)
        self.assertGreater(len(a.prompt), 100000)

    def test_impossible_budget_never_calls_counter(self):
        def forbidden(_):
            self.fail('counter called despite impossible budget')
        with self.assertRaises(ValueError):
            fixture.calibrate(forbidden, seed=SEED, tool_instruction=TOOL_INSTRUCTION,
                              tool_value=TOOL_VALUE, slot=65536, output_budget=2048, guard=0)

    def test_invalid_or_unreachable_counts_fail(self):
        for counter in (lambda _: None, lambda _: 20, lambda _: 1000000):
            with self.subTest(counter=counter), self.assertRaises(ValueError):
                fixture.calibrate(counter, seed=SEED, tool_instruction=TOOL_INSTRUCTION,
                                  tool_value=TOOL_VALUE, slot=65536, output_budget=1024, guard=128)

    def test_nonmonotonic_samples_fail(self):
        vals = iter((60000, 59000))
        with self.assertRaisesRegex(ValueError, 'nonmonotonic'):
            fixture.calibrate(lambda _: next(vals), seed=SEED, tool_instruction=TOOL_INSTRUCTION,
                              tool_value=TOOL_VALUE, slot=65536, output_budget=1024, guard=128)

    def test_unstable_final_count_blocks(self):
        vals = iter((64001, 64002))
        with self.assertRaisesRegex(ValueError, 'changed on identical prompt'):
            fixture.calibrate(lambda _: next(vals), seed=SEED, tool_instruction=TOOL_INSTRUCTION,
                              tool_value=TOOL_VALUE, slot=65536, output_budget=1024, guard=128)

    def test_answer_needs_actual_tool_and_all_facts(self):
        a = build()
        correct = dict(a.oracle)
        self.assertTrue(fixture.answer_matches(a, json.dumps(correct), observed_tool_value=TOOL_VALUE))
        self.assertFalse(fixture.answer_matches(a, json.dumps(correct), observed_tool_value=None))
        for key in correct:
            bad = dict(correct, **{key: 'wrong'})
            self.assertFalse(fixture.answer_matches(a, json.dumps(bad), observed_tool_value=TOOL_VALUE))

    def test_no_duplicate_extra_or_unparsed_answer(self):
        a = build()
        raw = json.dumps(dict(a.oracle))
        for bad in (raw[:-1]+', "begin": "duplicate"}', raw[:-1]+', "extra": 1}',
                    '```json\n'+raw+'\n```', '[]'):
            self.assertFalse(fixture.answer_matches(a, bad, observed_tool_value=TOOL_VALUE))

    def test_tool_oracle_must_not_be_in_instruction(self):
        with self.assertRaises(ValueError):
            fixture.make_fixture(SEED, 1, 'Return '+TOOL_VALUE, TOOL_VALUE)


if __name__ == '__main__':
    unittest.main(verbosity=2)
