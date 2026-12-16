import copy
import unittest
from tools import m01_context_fixture as fixture


class PreambleCountStabilityTests(unittest.TestCase):
    def body(self, system='same preamble'):
        return {'model': 'fixture', 'stream': False, 'max_tokens': 1024,
                'messages': [{'role': 'system', 'content': system},
                             {'role': 'user', 'content': 'Synthetic task'}],
                'tools': [{'type': 'function', 'function': {'name': 'lookup'}}]}

    def contrast(self, first, second, counts):
        replies = iter(counts)
        seen = []
        def count(path, body):
            self.assertEqual(path, fixture.COUNT_PATH)
            seen.append(copy.deepcopy(body))
            return {'object': 'response.input_tokens', 'input_tokens': next(replies)}
        result = fixture.compare_chat_preambles(
            count, first, second, prompt='Synthetic task', expected_model='fixture',
            output_budget=1024, tool_value='SYNTHETIC-RECEIPT')
        self.assertEqual(seen, [first, second])
        return result

    def test_identical_body_requires_stable_count(self):
        first = self.body()
        for counts in ((400, 120), (120, 400)):
            with self.subTest(counts=counts), self.assertRaisesRegex(ValueError, 'count changed on identical preamble body'):
                self.contrast(first, copy.deepcopy(first), counts)

    def test_identical_body_with_equal_counts_has_zero_savings(self):
        first = self.body()
        second = dict(reversed(list(first.items())))
        result = self.contrast(first, second, (400, 400))
        self.assertEqual(result['baseline_body_sha256'], result['candidate_body_sha256'])
        self.assertEqual(result['tokens_saved'], 0)
        self.assertFalse(result['qualified'])

    def test_distinct_preambles_preserve_signed_count_difference(self):
        for counts in ((400, 120), (120, 400), (400, 400)):
            with self.subTest(counts=counts):
                result = self.contrast(self.body('baseline'), self.body('candidate'), counts)
                self.assertNotEqual(result['baseline_body_sha256'], result['candidate_body_sha256'])
                self.assertEqual(result['tokens_saved'], counts[0] - counts[1])
                self.assertFalse(result['qualified'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
