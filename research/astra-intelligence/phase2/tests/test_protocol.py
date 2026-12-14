from dataclasses import replace
import unittest

from astra2.protocol import (
    Subject,
    FIXED,
    CONTRASTS,
    partitions,
    prepare,
    exposure_match,
    compare_bundles,
)


class Protocol(unittest.TestCase):
    def setUp(self):
        self.x = Subject("c", "m", "f", "s", "h", "dev")

    def test_leakage(self):
        y = Subject("d", "n", "g", "t", "j", "blind")
        self.assertEqual(partitions((self.x, y))["cases"], 2)
        for k in ("family", "parent", "structure", "fingerprint"):
            other = replace(y, **{k: getattr(self.x, k)})
            with self.assertRaisesRegex(ValueError, "contamination"):
                partitions((self.x, other))

    def test_contrasts(self):
        items = tuple(
            replace(self.x, case=str(k), parent=str(k), fingerprint=str(k)) for k in range(4)
        )
        pins = {x.case: dict.fromkeys(FIXED, "fixed") for x in items}
        for campaign, contrasts in CONTRASTS.items():
            for factors in contrasts:
                plan = prepare(campaign, factors, items, pins, (10, 1, 2000), 23)
                self.assertEqual(len(plan["planned"]["0"][-1]), 2 ** len(factors))
                self.assertFalse(plan["execution_authorized"])
        self.assertFalse(exposure_match({"skill": "a"}, {"skill": "a", "new": "extra"}))
        del pins["1"]["permissions"]
        with self.assertRaises(ValueError):
            prepare("TI07", ("skill",), items, pins, (10, 1, 2000), 23)

    def test_models(self):
        a = dict(
            local=True,
            admitted=True,
            same_tasks=True,
            complete=True,
            stable=True,
            rollback=True,
            zero_cost=True,
            checked_outputs=True,
            guard=True,
            critical=False,
            successes=5,
            n=6,
            latency_ms=3000,
            peak_mib=3500,
            cpu_ms=3000,
            human_ms=1000,
            staging_mib=5100,
            control_pin="fixed",
        )
        self.assertFalse(
            compare_bundles({"local": a, "external": dict(a, local=False)})["frontier"]
        )
        b = dict(a, latency_ms=2900)
        self.assertEqual(compare_bundles({"a": a, "b": b})["frontier"], ["b"])
        self.assertEqual(
            compare_bundles({"a": a, "b": dict(b, successes=4)})["frontier"], ["a", "b"]
        )
        self.assertFalse(compare_bundles({"a": a, "b": dict(b, human_ms=None)})["frontier"])
        with self.assertRaises(ValueError):
            compare_bundles({"a": a, "b": dict(b, control_pin="other")})


class Wire(unittest.TestCase):
    def setUp(self):
        self.tool = {
            "type": "function",
            "function": {
                "name": "lookup",
                "parameters": {"type": "object", "additionalProperties": False},
            },
        }
        self.body = {"model": "DEV", "messages": [{"role": "user", "content": "question"}]}

    def check(self, body, tools, **override):
        import json
        from hashlib import sha256
        from astra2.protocol import first_body

        raw = body if type(body) is bytes else json.dumps(body).encode()
        kw = dict(
            pristine=True,
            expected_tools=tools,
            dispatched=0,
            expected_sha256=sha256(raw).hexdigest(),
        )
        return first_body(raw, **dict(kw, **override))

    def test_ti02_exact_exposure(self):
        a, b = self.body, dict(self.body, tools=[self.tool])
        self.assertEqual(self.check(a, []), "FIRST_BODY_ONLY")
        self.assertEqual(self.check(b, [self.tool]), "FIRST_BODY_ONLY")
        self.assertEqual(self.check(a, [], pristine=None), "UNCONFIRMED_SESSION")
        self.assertEqual(self.check(b, []), "TOOL_DRIFT")
        self.assertEqual(self.check(a, [], dispatched=1), "TOOL_DRIFT")
        self.assertEqual(self.check(a, [], expected_sha256="b" * 64), "BODY_DRIFT")
        self.assertEqual(self.check(dict(a, tool_choice="auto"), []), "TOOL_DRIFT")
        self.assertEqual(self.check(dict(b, tool_choice="none"), [self.tool]), "UNSUPPORTED_CHOICE")

    def test_name_is_not_a_contract(self):
        from copy import deepcopy

        x = deepcopy(self.tool)
        x["function"]["parameters"]["additionalProperties"] = 0
        self.assertEqual(x, self.tool)
        self.assertEqual(self.check(dict(self.body, tools=[x]), [self.tool]), "TOOL_DRIFT")
        self.assertEqual(self.check(dict(self.body, tools=[x, x]), [x, x]), "UNKNOWN")

    def test_exclude_legacy_duplicate_and_history(self):
        for body in (
            dict(self.body, functions=[]),
            dict(self.body, messages=[dict(role="tool", content="x")]),
            dict(self.body, messages=[dict(role="user", content="question", tool_calls=[])]),
            b'{"model":"DEV","messages":[],"messages":[{"role":"user","content":"question"}]}',
            dict(self.body, top_p=float("nan")),
        ):
            self.assertEqual(self.check(body, []), "UNKNOWN")
