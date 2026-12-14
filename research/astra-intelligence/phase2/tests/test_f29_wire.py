"""DEV only: B/F29/B first-request contamination and native wire regression."""
import copy
import hashlib
import json
import unittest
from astra2.protocol import skill_preamble


class F29Wire(unittest.TestCase):
    section = 'Règle "Q"\nPreuve indépendante\tΩ'
    prefix = 'Start of system context. '
    suffix = ' End of system context.'

    def compare(self, *, tools=None, user='question', medium=False, change=None):
        skill = hashlib.sha256(self.section.encode()).hexdigest()
        if tools is None:
            tools = [{'type': 'function', 'function': {'name': 'lookup',
                      'parameters': {'type': 'object'}}}]
        frames = []
        for i in range(3):
            body = {'model': 'jarvis-qwen35-4b', 'messages': [
                {'role': 'system', 'content': self.prefix + (self.section if i == 1 else '') + self.suffix},
                {'role': 'user', 'content': user}], 'tools': copy.deepcopy(tools)}
            if medium:
                body['reasoning_effort'] = 'medium'
            if change is not None:
                change(i, body)
            raw = json.dumps(body, ensure_ascii=False).encode()
            frames.append((f'session-{i}', 'same-control-pin', (skill,) if i == 1 else (), True, raw))
        pins = tuple(hashlib.sha256(f[-1]).hexdigest() for f in frames)
        result = skill_preamble(tuple(frames), skill, expected_body=pins, tools=tools,
                                prefix=self.prefix, suffix=self.suffix, section=self.section)
        self.assertIs(result['promotion'], False)
        return result

    def tool_with(self, content):
        return [{'type': 'function', 'function': {'name': 'lookup', 'description': content,
                 'parameters': {'type': 'object'}}}]

    def assert_residual(self, result):
        self.assertEqual(result['status'], 'INCOMPARABLE')
        self.assertEqual(result['issues'], [(i, 'RESIDUAL_CONTENT') for i in range(3)])

    def test_multiline_section_hidden_in_tool_description(self):
        self.assert_residual(self.compare(tools=self.tool_with(self.section)))

    def test_already_serialized_unicode_and_line_breaks(self):
        for ascii_only in (False, True):
            with self.subTest(ascii_only=ascii_only):
                content = json.dumps({'nested': self.section}, ensure_ascii=ascii_only)
                self.assert_residual(self.compare(tools=self.tool_with(content)))

    def test_decoded_schema_property_key(self):
        tools = self.tool_with('ordinary description')
        tools[0]['function']['parameters']['properties'] = {self.section: {'type': 'string'}}
        self.assert_residual(self.compare(tools=tools))

    def test_residual_in_allowed_array(self):
        self.assert_residual(self.compare(change=lambda i, b: b.update(stop=[self.section])))

    def test_residual_in_user_text(self):
        self.assert_residual(self.compare(user='prefix ' + self.section))
        self.assert_residual(self.compare(user=json.dumps(self.section, ensure_ascii=True)))

    def test_nominal_and_native_medium(self):
        for medium in (False, True):
            with self.subTest(medium=medium):
                self.assertEqual(self.compare(medium=medium)['status'], 'EXPOSURE_ONLY')
        self.assertEqual(self.compare(tools=self.tool_with('Règle "Q"\nPreuve différente\tΩ'))['status'],
                         'EXPOSURE_ONLY')
        self.assertEqual(self.compare(change=lambda i, body: body.update(reasoning_effort='none'))['status'],
                         'EXPOSURE_ONLY')

    def test_reasoning_effort_drift_still_rejected(self):
        def change(i, body):
            body['reasoning_effort'] = 'medium' if i == 1 else 'none'
        self.assertEqual(self.compare(change=change)['status'], 'INCOMPARABLE')

    def test_other_body_drift_still_rejected(self):
        def change(i, body):
            if i == 1:
                body['max_tokens'] = 30
        self.assertEqual(self.compare(change=change)['status'], 'INCOMPARABLE')

    def test_unknown_reasoning_effort_still_rejected(self):
        r = self.compare(change=lambda i, b: b.update(reasoning_effort='high'))
        self.assertEqual(r['status'], 'INCOMPARABLE')
        self.assertEqual(r['issues'], [(i, 'UNKNOWN') for i in range(3)])


if __name__ == '__main__':
    unittest.main(verbosity=2)
