"""DEV only: regression for the observed Hermes reasoning_effort field."""
import copy
import hashlib
import json
import unittest
from astra2.protocol import first_body


def wire(body):
    return json.dumps(body, separators=(',', ':'), ensure_ascii=False).encode()


def schema(path):
    return {"type": "function", "function": {"name": "jarvis_document_page",
            "parameters": {"type": "object", "properties": {"path": {"enum": [path]}}}}}


class FirstBodyRegression(unittest.TestCase):
    def setUp(self):
        self.body = {"model": "jarvis-qwen35-4b", "messages": [
            {"role": "system", "content": "fixture only"},
            {"role": "user", "content": "hello"}], "max_tokens": 384,
            "reasoning_effort": "medium"}

    def verdict(self, body=None, *, reference=None, tools=None, pristine=True, dispatched=0):
        b = self.body if body is None else body
        raw = wire(b)
        pin = hashlib.sha256(wire(b if reference is None else reference)).hexdigest()
        return first_body(raw, pin, pristine=pristine,
                          expected_tools=[] if tools is None else tools, dispatched=dispatched)

    def test_native_medium_and_legacy_absence(self):
        self.assertEqual(self.verdict(), "FIRST_BODY_ONLY")
        b = copy.deepcopy(self.body); del b['reasoning_effort']
        self.assertEqual(self.verdict(b), "FIRST_BODY_ONLY")

    def test_reasoning_drift_even_if_supported(self):
        b = copy.deepcopy(self.body); del b['reasoning_effort']
        self.assertEqual(self.verdict(b, reference=self.body), "BODY_DRIFT")

    def test_unqualified_reasoning_values(self):
        for value in (None, True, 1, [], {}, "high", "low", "MEDIUM"):
            with self.subTest(value=value):
                b = dict(self.body, reasoning_effort=value)
                self.assertEqual(self.verdict(b), "UNKNOWN")

    def test_old_tool_pin(self):
        self.assertEqual(self.verdict(dict(self.body, tools=[schema('old')])), "TOOL_DRIFT")

    def test_same_name_changed_schema(self):
        b = dict(self.body, tools=[schema('old')])
        self.assertEqual(self.verdict(b, tools=[schema('new')]), "TOOL_DRIFT")
        self.assertEqual(self.verdict(b, tools=[schema('old')]), "FIRST_BODY_ONLY")

    def test_dispatch_and_session(self):
        self.assertEqual(self.verdict(dispatched=1), "TOOL_DRIFT")
        self.assertEqual(self.verdict(pristine=False), "UNCONFIRMED_SESSION")

    def test_unknown_extensions_and_tool_choice(self):
        self.assertEqual(self.verdict(dict(self.body, options={})), "UNKNOWN")
        self.assertEqual(self.verdict(dict(self.body, tool_choice="auto")), "TOOL_DRIFT")

    def test_duplicate_key(self):
        raw = wire(self.body)[:-1] + b',"reasoning_effort":"medium"}'
        self.assertEqual(first_body(raw, hashlib.sha256(raw).hexdigest(), pristine=True,
                         expected_tools=[], dispatched=0), "UNKNOWN")


if __name__ == '__main__':
    unittest.main()
