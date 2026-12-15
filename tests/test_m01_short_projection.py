import json
import subprocess
import sys
import unittest
from pathlib import Path

from tools.m01_context_accounting import inspect_chat, inspect_short_projection


def projection(p=100, cached=0, output=5, expected=100, budget=384):
    return {"scope": "short_canary_accounting_projection_only", "qualified": False,
            "request_sha256": "a" * 64, "response_sha256": "b" * 64,
            "response_bytes": 512, "expected_prompt": expected, "output_budget": budget,
            "response": {"choices": [{"finish_reason": "stop"}],
                         "usage": {"prompt_tokens": p, "completion_tokens": output,
                                   "total_tokens": p + output,
                                   "prompt_tokens_details": {"cached_tokens": cached}},
                         "timings": {"prompt_n": p - cached, "cache_n": cached,
                                     "predicted_n": output}}}


class ShortProjection(unittest.TestCase):
    def test_nominal_and_cached(self):
        for cached in (0, 40, 100):
            v = inspect_short_projection(projection(cached=cached))
            self.assertEqual(v["status"], "SHORT_PROJECTION_CONSISTENT_UNQUALIFIED")
            self.assertIs(v["qualified"], False)
            self.assertIs(v["request_pin_verified"], False)
            self.assertIs(v["response_pin_verified"], False)
            self.assertEqual(v["accounting"]["status"], "INSUFFICIENT_CONTEXT")

    def test_short_mismatch_hidden_by_legacy_threshold(self):
        p = projection(expected=99)
        self.assertEqual(inspect_chat(p["response"])["status"], "INSUFFICIENT_CONTEXT")
        self.assertEqual(inspect_short_projection(p)["status"], "BLOCK_SHORT_PROMPT_COUNT_MISMATCH")

    def test_output_budget(self):
        for output in (0, 385):
            self.assertEqual(inspect_short_projection(projection(output=output))["status"],
                             "BLOCK_SHORT_OUTPUT_BUDGET")

    def test_invalid_or_divergent_counters(self):
        p = projection()
        p["response"]["timings"]["prompt_n"] = 101
        self.assertEqual(inspect_short_projection(p)["status"], "BLOCK_ACCOUNTING_DIVERGENCE")
        p["response"]["timings"]["prompt_n"] = None
        self.assertEqual(inspect_short_projection(p)["status"], "BLOCK_ACCOUNTING_MISSING_OR_INVALID")

    def test_projection_metadata(self):
        for key, value in (("qualified", True), ("scope", "other"),
                           ("request_sha256", "x" * 64), ("response_sha256", None),
                           ("response_bytes", 0), ("response_bytes", 8388609),
                           ("expected_prompt", True), ("output_budget", 0)):
            with self.subTest(key=key, value=value):
                p = projection()
                p[key] = value
                self.assertEqual(inspect_short_projection(p)["status"], "BLOCK_SHORT_PROJECTION_INPUT")

    def test_nonstop_and_long_context_not_qualified(self):
        p = projection()
        p["response"]["choices"][0]["finish_reason"] = "tool_calls"
        self.assertEqual(inspect_short_projection(p)["status"], "BLOCK_SHORT_NONSTOP")
        v = inspect_short_projection(projection(p=64000, expected=64000))
        self.assertEqual(v["status"], "SHORT_PROJECTION_CONSISTENT_UNQUALIFIED")
        self.assertEqual(v["accounting"]["status"], "BLOCK_CONTEXT_ORACLE_MISSING")
        self.assertIs(v["qualified"], False)

    def test_cli_separation_and_strict_json(self):
        path = Path(__file__).resolve().parents[1] / "tools/m01_context_accounting.py"
        raw = json.dumps(projection())
        def run(value, *args):
            return subprocess.run([sys.executable, str(path), *args], input=value,
                                  text=True, capture_output=True)
        self.assertEqual(run(raw, "--short-projection").returncode, 0)
        self.assertEqual(run(raw).returncode, 2)
        self.assertEqual(run(raw, "--short-projection", "--slot", "65536").returncode, 2)
        for invalid in (raw.replace('"qualified": false', '"qualified": true, "qualified": false'),
                        raw.replace('"response_bytes": 512', '"response_bytes": NaN')):
            r = run(invalid, "--short-projection")
            self.assertEqual(r.returncode, 2)
            self.assertEqual(json.loads(r.stdout)["status"], "BLOCK_RESPONSE_INPUT")


if __name__ == "__main__":
    unittest.main()
