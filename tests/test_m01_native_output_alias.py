"""DEV only: output budget aliases of the pinned llama.cpp b11742 server."""
import copy
import hashlib
import json
import unittest
from tools import m01_context_fixture as fixture

MODEL = 'jarvis-qwen35-4b'
PROMPT = 'synthetic task'
VALUE = 'TOOL-ONLY-4b25f7'
TOOL = 'lookup_receipt'
BAD = (4096, -1, 0, True, None, 1024.0, '1024')


def body(prompt=PROMPT):
    return {'model': MODEL, 'stream': False, 'max_tokens': 1024,
            'messages': [{'role': 'system', 'content': 'Synthetic test only'},
                         {'role': 'user', 'content': prompt}],
            'tools': [{'type': 'function', 'function': {'name': TOOL,
                       'parameters': {'type': 'object'}}}]}


def pair():
    first = body()
    second = copy.deepcopy(first)
    second['max_tokens'] = 512
    second['messages'] += [
        {'role': 'assistant', 'content': None, 'tool_calls': [
            {'id': 'call_1', 'type': 'function', 'function': {
                'name': TOOL, 'arguments': '{"lot":"TEST-042"}'}}]},
        {'role': 'tool', 'tool_call_id': 'call_1', 'content': VALUE}]
    return first, second


def counter(calls, counts=(64000, 64400)):
    def post(path, value):
        assert path == fixture.COUNT_PATH
        calls.append(copy.deepcopy(value))
        return {'object': 'response.input_tokens',
                'input_tokens': counts[min(len(calls)-1, len(counts)-1)]}
    return post


def check(first, second, calls):
    return fixture.check_tool_turn_budget(
        counter(calls), first, second, prompt=PROMPT, expected_model=MODEL,
        tool_name=TOOL, tool_value=VALUE, slot=65536,
        initial_output_budget=1024, final_output_budget=512, guard=128)


def canonical_sha(value):
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False,
                     separators=(',', ':'), allow_nan=False).encode('utf-8')
    return hashlib.sha256(raw).hexdigest()


class NativeOutputAliasTests(unittest.TestCase):
    def test_calibration_rejects_bad_native_alias_before_count(self):
        for value in BAD:
            with self.subTest(value=value):
                calls = []
                with self.assertRaises(ValueError):
                    fixture.calibrate_chat(
                        counter(calls, (64000,)),
                        lambda p: dict(body(p), n_predict=value), seed='a'*64,
                        tool_instruction='Use the permitted synthetic receipt lookup for TEST-042.',
                        tool_value=VALUE, expected_model=MODEL, slot=65536,
                        output_budget=1024, guard=128)
                self.assertEqual(calls, [])

    def test_preamble_contrast_rejects_equal_but_wrong_alias(self):
        a, b = body(), body()
        a['n_predict'] = b['n_predict'] = 4096
        b['messages'][0]['content'] = 'compact'
        calls = []
        with self.assertRaises(ValueError):
            fixture.compare_chat_preambles(counter(calls), a, b, prompt=PROMPT,
                expected_model=MODEL, output_budget=1024, tool_value=VALUE)
        self.assertEqual(calls, [])

    def test_two_turn_rejects_same_wrong_alias_on_both(self):
        for value in BAD:
            with self.subTest(value=value):
                first, second = pair()
                first['n_predict'] = second['n_predict'] = value
                calls = []
                with self.assertRaises(ValueError):
                    check(first, second, calls)
                self.assertEqual(calls, [])

    def test_two_turn_rejects_stale_initial_alias(self):
        first, second = pair()
        first['n_predict'] = second['n_predict'] = 1024
        calls = []
        with self.assertRaises(ValueError):
            check(first, second, calls)
        self.assertEqual(calls, [])

    def test_correct_alias_transition_preserves_exact_bodies_and_pins(self):
        for include_other_alias in (False, True):
            with self.subTest(other=include_other_alias):
                first, second = pair()
                first['n_predict'], second['n_predict'] = 1024, 512
                if include_other_alias:
                    first['max_completion_tokens'], second['max_completion_tokens'] = 1024, 512
                before = copy.deepcopy((first, second))
                calls = []
                result = check(first, second, calls)
                self.assertEqual(result['status'], 'TWO_TURN_BUDGET_FITS_UNQUALIFIED')
                self.assertFalse(result['qualified'])
                self.assertEqual(result['initial_residual_tokens'], 384)
                self.assertEqual(result['continuation_residual_tokens'], 496)
                self.assertEqual((first, second), before)
                self.assertEqual(calls, [first, second])
                for name, value in (('initial', first), ('continuation', second)):
                    pin = canonical_sha(value)
                    self.assertEqual(result[name+'_body_sha256'], pin)
                    raw = json.dumps(value, ensure_ascii=False).encode('utf-8')
                    self.assertEqual(fixture.pin_observed_chat_count_body(raw,
                        expected_body_sha256=pin)['wire_body_sha256'],
                        hashlib.sha256(raw).hexdigest())

    def test_alias_cannot_be_added_removed_or_mistyped_on_second_turn(self):
        for variant in ('add', 'remove', 'float', 'null', 'negative', 'bool', 'string'):
            with self.subTest(variant=variant):
                first, second = pair()
                if variant == 'add':
                    second['n_predict'] = 512
                elif variant == 'remove':
                    first['n_predict'] = 1024
                else:
                    first['n_predict'] = 1024
                    second['n_predict'] = {'float': 512.0, 'null': None,
                                           'negative': -1, 'bool': True, 'string': '512'}[variant]
                calls = []
                with self.assertRaises(ValueError):
                    check(first, second, calls)
                self.assertEqual(calls, [])

    def test_nominal_no_alias_and_existing_completion_alias(self):
        for use_alias in (False, True):
            first, second = pair()
            if use_alias:
                first['max_completion_tokens'], second['max_completion_tokens'] = 1024, 512
            calls = []
            result = check(first, second, calls)
            self.assertEqual(result['status'], 'TWO_TURN_BUDGET_FITS_UNQUALIFIED')
            self.assertFalse(result['qualified'])
            self.assertEqual(calls, [first, second])

    def test_matching_alias_calibration_and_contrast(self):
        calls = []
        f, returned, count, digest, trace = fixture.calibrate_chat(
            counter(calls, (64000,)), lambda p: dict(body(p), n_predict=1024),
            seed='a'*64, tool_instruction='Use the permitted synthetic receipt lookup for TEST-042.',
            tool_value=VALUE, expected_model=MODEL, slot=65536,
            output_budget=1024, guard=128)
        self.assertEqual(count, 64000)
        self.assertEqual(len(trace), 2)
        self.assertEqual(calls, [returned, returned])
        self.assertEqual(digest, canonical_sha(returned))
        self.assertEqual(f.prompt, returned['messages'][1]['content'])
        a, b = dict(body(), n_predict=1024), dict(body(), n_predict=1024)
        b['messages'][0]['content'] = 'compact'
        calls = []
        result = fixture.compare_chat_preambles(counter(calls, (400, 120)), a, b,
            prompt=PROMPT, expected_model=MODEL, output_budget=1024, tool_value=VALUE)
        self.assertEqual(result['tokens_saved'], 280)
        self.assertFalse(result['qualified'])
        self.assertEqual(calls, [a, b])


if __name__ == '__main__':
    unittest.main()
