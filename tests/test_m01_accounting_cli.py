import json
from pathlib import Path
import subprocess
import sys
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'tools' / 'm01_context_accounting.py'
OPTIONS = ['--slot', '65536', '--expected-prompt', '64000', '--output-budget', '1024', '--guard', '128']
VALID = (b'{"usage":{"prompt_tokens":64000,"prompt_tokens_details":{"cached_tokens":0},'
         b'"completion_tokens":2,"total_tokens":64002},'
         b'"timings":{"prompt_n":64000,"cache_n":0,"predicted_n":2},'
         b'"choices":[{"finish_reason":"stop"}]}')
BLOCK = {'scope': 'native_chat_accounting_only', 'qualified': False, 'status': 'BLOCK_RESPONSE_INPUT'}


class AccountingCliTests(unittest.TestCase):
    def run_cli(self, raw):
        return subprocess.run([sys.executable, '-I', '-B', str(SCRIPT), *OPTIONS],
                              input=raw, capture_output=True, timeout=5, check=False)

    def assert_blocked_input(self, raw):
        p = self.run_cli(raw)
        self.assertEqual(p.returncode, 2, (p.returncode, p.stdout, p.stderr))
        self.assertEqual(p.stderr, b'')
        self.assertEqual(json.loads(p.stdout), BLOCK)

    def test_duplicate_keys_cannot_mask_accounting_or_terminal(self):
        for raw in (VALID.replace(b'"prompt_tokens":64000', b'"prompt_tokens":63999,"prompt_tokens":64000'),
                    VALID.replace(b'"cached_tokens":0', b'"cached_tokens":1,"cached_tokens":0'),
                    VALID.replace(b'"finish_reason":"stop"', b'"finish_reason":"length","finish_reason":"stop"'),
                    VALID.replace(b'"cache_n":0', b'"cache_n":0,"cache_n":0'),
                    b'{"usage":{},'+VALID[1:]):
            with self.subTest(raw=raw):
                self.assert_blocked_input(raw)

    def test_nonfinite_json_constants_and_overflow_are_refused(self):
        for literal in (b'NaN', b'Infinity', b'-Infinity', b'1e309', b'-1e309'):
            with self.subTest(literal=literal):
                self.assert_blocked_input(VALID[:-1]+b',"fixture":'+literal+b'}')

    def test_deep_input_is_refused_without_traceback(self):
        for depth in (2000, 10000):
            with self.subTest(depth=depth):
                p = self.run_cli(b'['*depth+b'0'+b']'*depth)
                self.assertEqual(p.returncode, 2)
                self.assertEqual(p.stderr, b'')
                result = json.loads(p.stdout)
                self.assertFalse(result['qualified'])
                self.assertIn(result['status'], ('BLOCK_RESPONSE_INPUT', 'BLOCK_ACCOUNTING_MISSING_OR_INVALID'))

    def test_nominal_and_finite_native_extra_fields_preserved(self):
        for raw in (VALID, VALID[:-1]+b',"fixture":1.25e2}'):
            with self.subTest(raw=raw):
                p = self.run_cli(raw)
                self.assertEqual(p.returncode, 0)
                self.assertEqual(p.stderr, b'')
                result = json.loads(p.stdout)
                self.assertEqual(result['status'], 'ACCOUNTING_CONSISTENT_UNQUALIFIED')
                self.assertEqual(result['residual_tokens'], 384)
                self.assertFalse(result['qualified'])

    def test_valid_but_incomplete_response_keeps_semantic_status(self):
        p = self.run_cli(VALID.replace(b'"finish_reason":"stop"', b'"finish_reason":"length"'))
        self.assertEqual(p.returncode, 2)
        self.assertEqual(p.stderr, b'')
        self.assertEqual(json.loads(p.stdout)['status'], 'BLOCK_INCOMPLETE_TURN')


if __name__ == '__main__':
    unittest.main(verbosity=2)
