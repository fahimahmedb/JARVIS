import unittest

from tools import m01_context_accounting as account


def native(prompt=64000, cached=0, output=2, terminal="stop"):
    return {"usage": {"prompt_tokens": prompt,
                      "prompt_tokens_details": {"cached_tokens": cached},
                      "completion_tokens": output, "total_tokens": prompt+output},
            "timings": {"prompt_n": prompt-cached, "cache_n": cached,
                        "predicted_n": output},
            "choices": [{"finish_reason": terminal}]}


class ContextAccountingTests(unittest.TestCase):
    def inspect(self, response, **kwargs):
        config = {"slot": 65536, "expected_prompt": 64000,
                  "output_budget": 1024, "guard": 128}
        config.update(kwargs)
        return account.inspect_chat(response, **config)

    def test_short_prompt_never_passes_configured_64k(self):
        r = self.inspect(native(prompt=20))
        self.assertEqual(r["status"], "INSUFFICIENT_CONTEXT")
        self.assertFalse(r["qualified"])

    def test_cold_and_warm_count_cache_once(self):
        for cached in (0, 63999):
            with self.subTest(cached=cached):
                r = self.inspect(native(cached=cached))
                self.assertEqual(r["status"], "ACCOUNTING_CONSISTENT_UNQUALIFIED")
                self.assertEqual(r["residual_tokens"], 384)
                self.assertEqual(r["fresh_prompt_tokens"] + r["cached_tokens"], 64000)
                self.assertFalse(r["qualified"])

    def test_tool_turn_is_not_mission_qualification(self):
        r = self.inspect(native(terminal="tool_calls"))
        self.assertEqual(r["status"], "ACCOUNTING_CONSISTENT_UNQUALIFIED")
        self.assertFalse(r["qualified"])

    def test_counter_divergences_block(self):
        for area, key, value in (("timings", "cache_n", 1),
                                 ("timings", "prompt_n", 63999),
                                 ("timings", "predicted_n", 1),
                                 ("usage", "total_tokens", 64003)):
            with self.subTest(key=key):
                data = native()
                data[area][key] = value
                self.assertEqual(self.inspect(data)["status"], "BLOCK_ACCOUNTING_DIVERGENCE")

    def test_missing_and_invalid_counters_block(self):
        for value in (None, -1, True, 64000.0, "64000"):
            with self.subTest(value=value):
                data = native()
                data["usage"]["prompt_tokens"] = value
                self.assertEqual(self.inspect(data)["status"], "BLOCK_ACCOUNTING_MISSING_OR_INVALID")
        self.assertEqual(self.inspect({})["status"], "BLOCK_ACCOUNTING_MISSING_OR_INVALID")

    def test_length_or_unknown_terminal_blocks(self):
        for terminal in ("length", None, "content_filter"):
            with self.subTest(terminal=terminal):
                self.assertEqual(self.inspect(native(terminal=terminal))["status"], "BLOCK_INCOMPLETE_TURN")

    def test_expected_count_and_guard_are_required(self):
        self.assertEqual(self.inspect(native(), expected_prompt=None)["status"], "BLOCK_CONTEXT_ORACLE_MISSING")
        self.assertEqual(self.inspect(native(), guard=None)["status"], "BLOCK_CONTEXT_ORACLE_MISSING")
        self.assertEqual(self.inspect(native(), expected_prompt=64001)["status"], "BLOCK_PROMPT_COUNT_MISMATCH")

    def test_reserved_budget_cannot_be_cut_after_observation(self):
        for config in ({"output_budget": 2048}, {"output_budget": 1536, "guard": 0},
                       {"output_budget": 0}, {"output_budget": 1}):
            with self.subTest(config=config):
                self.assertEqual(self.inspect(native(), **config)["status"], "BLOCK_CONTEXT_BUDGET")


if __name__ == "__main__":
    unittest.main(verbosity=2)
