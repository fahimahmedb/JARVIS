import copy
import json
import unittest
from tools import m01_context_fixture as fixture


class PreambleExactTests(unittest.TestCase):
    def body(self, system='long', budget=1024):
        return {'model': 'fixture', 'stream': False, 'max_tokens': budget,
                'messages': [{'role': 'system', 'content': system},
                             {'role': 'user', 'content': 'Question été'}],
                'tools': [{'type': 'function', 'function': {'name': 'lookup'}}]}

    def compare(self, a, b, budget=1024):
        calls = []
        def post(path, body):
            self.assertEqual(path, fixture.COUNT_PATH)
            calls.append(copy.deepcopy(body))
            return {'object': 'response.input_tokens', 'input_tokens': 400 if len(calls) == 1 else 120}
        return fixture.compare_chat_preambles(
            post, a, b, prompt='Question été', expected_model='fixture',
            output_budget=budget, tool_value='SYNTHETIC-ONLY'), calls

    def assert_refused(self, a, b, budget=1024):
        calls = []
        def post(path, body):
            calls.append(path)
            return {'object': 'response.input_tokens', 'input_tokens': 400 if len(calls) == 1 else 120}
        try:
            result = fixture.compare_chat_preambles(
                post, a, b, prompt='Question été', expected_model='fixture',
                output_budget=budget, tool_value='SYNTHETIC-ONLY')
        except ValueError:
            self.assertEqual(calls, [], 'refusal must precede count calls')
        else:
            self.fail(f'accepted divergent candidate: calls={len(calls)}, saved={result["tokens_saved"]}')

    def test_numeric_type_aliases_at_root(self):
        for left, right in ((True, 1), (False, 0), (1, 1.0), (0.0, -0.0)):
            with self.subTest(left=left, right=right):
                a, b = self.body(), self.body('short')
                a['fixture_option'], b['fixture_option'] = left, right
                self.assertEqual(left, right)
                self.assertNotEqual(json.dumps(left), json.dumps(right))
                self.assert_refused(a, b)

    def test_nested_alias_is_refused(self):
        a, b = self.body(), self.body('short')
        a['tools'][0]['function']['parameters'] = {'type': 'object', 'fixture': [1, {'flag': True}]}
        b['tools'][0]['function']['parameters'] = {'type': 'object', 'fixture': [1.0, {'flag': 1}]}
        self.assertEqual(a['tools'], b['tools'])
        self.assert_refused(a, b)

    def test_output_budget_alias_must_be_integer(self):
        for budget, alias in ((1024, 1024.0), (1, True)):
            with self.subTest(budget=budget, alias=alias):
                a, b = self.body(budget=budget), self.body('short', budget=budget)
                a['max_completion_tokens'] = b['max_completion_tokens'] = alias
                self.assert_refused(a, b, budget)

    def test_exact_preamble_contrast_and_reordered_keys(self):
        a, b = self.body(), self.body('short')
        a['fixture_option'] = {'flag': True, 'n': 1.0}
        b['fixture_option'] = {'n': 1.0, 'flag': True}
        a['max_completion_tokens'] = b['max_completion_tokens'] = 1024
        b = dict(reversed(list(b.items())))
        result, calls = self.compare(a, b)
        self.assertEqual(result['tokens_saved'], 280)
        self.assertEqual(len(calls), 2)
        self.assertFalse(result['qualified'])
        self.assertNotEqual(result['baseline_body_sha256'], result['candidate_body_sha256'])
        self.assertEqual(calls, [a, b])


if __name__ == '__main__':
    unittest.main(verbosity=2)
