"""M01 two-turn guard: decoded arguments must be finite and UTF-8 encodable."""
import hashlib
import json
import unittest
from tools.m01_context_fixture import check_tool_turn_budget as check, COUNT_PATH


ORACLE = 'TOOL-ONLY-4b25f7'


def pair(arguments):
    first = {'model': 'jarvis-qwen35-4b', 'stream': False, 'max_tokens': 1024,
             'messages': [{'role': 'system', 'content': 'Synthetic fixture'},
                          {'role': 'user', 'content': 'synthetic task'}],
             'tools': [{'type': 'function', 'function': {'name': 'lookup_receipt'}}]}
    second = json.loads(json.dumps(first))
    second['max_tokens'] = 512
    second['messages'] += [
        {'role': 'assistant', 'content': None, 'tool_calls': [
            {'id': 'call_1', 'type': 'function', 'function': {
                'name': 'lookup_receipt', 'arguments': arguments}}]},
        {'role': 'tool', 'tool_call_id': 'call_1', 'content': ORACLE}]
    return first, second


class DecodedArgumentTests(unittest.TestCase):
    def run_pair(self, args):
        first, second = pair(args)
        calls = []
        def post(path, body):
            calls.append((path, json.loads(json.dumps(body))))
            return {'object': 'response.input_tokens', 'input_tokens': 64000 + 110*(len(calls)-1)}
        try:
            result = check(post, first, second, prompt='synthetic task',
                           expected_model='jarvis-qwen35-4b', tool_name='lookup_receipt',
                           tool_value=ORACLE, slot=65536, initial_output_budget=1024,
                           final_output_budget=512, guard=128, expected_initial_count=64000)
        except Exception as exc:
            return type(exc).__name__, str(exc), calls
        return result, None, calls

    def assert_refused(self, args):
        result, msg, calls = self.run_pair(args)
        self.assertEqual((result, len(calls)), ('ValueError', 0), (result, msg, len(calls)))

    def test_numeric_overflow(self):
        for args in ('{"n":1e309}', '{"n":-1e309}', '{"n":[{"x":9e999}]}'):
            with self.subTest(args=args): self.assert_refused(args)

    def test_unpaired_surrogates(self):
        for args in (r'{"x":"\ud800"}', r'{"\udfff":0}', r'{"x":["\udc00"]}'):
            with self.subTest(args=args): self.assert_refused(args)

    def test_deep_decoded_oracle_scan_fails_closed(self):
        args = '{"x":' + '['*800 + '0' + ']'*800 + '}'
        self.assert_refused(args)

    def test_existing_rejections(self):
        for args in ('{"x":NaN}', '{"x":Infinity}', '{"x":0,"x":1}', '[]', '{',
                     r'{"lot":"TOOL-ONLY-4b25\u00667"}', r'{"TOOL-ONLY-4b25\u00667":0}'):
            with self.subTest(args=args): self.assert_refused(args)

    def test_valid_exact_transcript_unchanged(self):
        for args in ('{"lot":"TEST-042"}', '{"n":1e308,"x":[true,null,-0.0]}',
                     r'{"emoji":"\ud83d\ude00"}', '{"é":"漢字"}'):
            with self.subTest(args=args):
                result, msg, calls = self.run_pair(args)
                self.assertIsInstance(result, dict, msg)
                self.assertEqual(result['status'], 'TWO_TURN_BUDGET_FITS_UNQUALIFIED')
                self.assertFalse(result['qualified'])
                self.assertEqual((result['initial_residual_tokens'],result['continuation_residual_tokens']), (384,786))
                self.assertEqual(calls, [(COUNT_PATH,x) for x in pair(args)])
                for i,key in enumerate(('initial_body_sha256','continuation_body_sha256')):
                    raw=json.dumps(calls[i][1],sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode('utf-8')
                    self.assertEqual(result[key],hashlib.sha256(raw).hexdigest())

if __name__ == '__main__':
    unittest.main(verbosity=2)
