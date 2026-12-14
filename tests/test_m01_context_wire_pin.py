import hashlib
import json
import unittest
from tools import m01_context_fixture as fixture


class WirePinTests(unittest.TestCase):
    def setUp(self):
        self.body = {'model': 'fixture', 'stream': False, 'max_tokens': 10,
                     'messages': [{'role': 'user', 'content': 'été'}],
                     'tools': [{'type': 'function', 'function': {'name': 'lookup'}}]}
        self.pin = fixture._chat_body(self.body, prompt='été', expected_model='fixture',
                                      output_budget=10, tool_value='SYNTHETIC-ONLY')[1]
        self.raw = json.dumps(self.body, ensure_ascii=False, separators=(',', ':')).encode()

    def verify(self, raw):
        return fixture.pin_observed_chat_count_body(raw, expected_body_sha256=self.pin)

    def test_exact_capture_retains_distinct_raw_pin(self):
        got = self.verify(self.raw)
        self.assertEqual(got['body_sha256'], self.pin)
        self.assertEqual(got['wire_body_sha256'], hashlib.sha256(self.raw).hexdigest())
        self.assertNotEqual(got['wire_body_sha256'], self.pin)
        self.assertFalse(got['qualified'])
        other = self.verify(json.dumps(self.body, sort_keys=True, indent=2).encode())
        self.assertEqual(got['body_sha256'], other['body_sha256'])
        self.assertNotEqual(got['wire_body_sha256'], other['wire_body_sha256'])

    def test_effective_body_drift_and_duplicate_key_fail_closed(self):
        for change in ({'stream': True}, {'tools': []}, {'max_tokens': 1}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.verify(json.dumps(dict(self.body, **change)).encode())
        duplicate = b'{"stream":true,' + self.raw[1:]
        self.assertEqual(json.loads(duplicate), self.body)
        with self.assertRaises(ValueError):
            self.verify(duplicate)

    def test_invalid_nonfinite_nonobject_and_size_fail_closed(self):
        for invalid in (b'', b'[]', b'\xff', b'{"x":NaN}', b'{"x":1e309}',
                        b'{"x":"\\ud800"}', b' '*(fixture.MAX_CHAT_BYTES+1)):
            with self.subTest(size=len(invalid)), self.assertRaises(ValueError):
                self.verify(invalid)

    def test_independent_pin_required(self):
        for bad in (None, '', '0'*64):
            with self.assertRaises(ValueError):
                fixture.pin_observed_chat_count_body(self.raw, expected_body_sha256=bad)


if __name__ == '__main__':
    unittest.main()
