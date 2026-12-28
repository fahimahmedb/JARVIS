"""Tests for the slot-identity context-accounting diagnostic (M01, lot 1227H).

Positive: on exact synthetic responses of the versioned `inspect_chat`, the
candidate reports the observed slot field, the expected slot, the associated
counters and the prompt provenance.

Negative: a different, absent, or invalid slot is never reported as an
observation of the expected context, and every accounting block of the reused
contract passes through before any slot claim.
"""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import owner_1227h_context_accounting_slot_mismatch_diagnostic as cand  # noqa: E402

MODULE_PATH = HERE / "owner_1227h_context_accounting_slot_mismatch_diagnostic.py"
REPO_ROOT = HERE.parents[1]

# Budget geometry shared by the fixtures (all values satisfy inspect_chat):
#   prompt(65536) + output_budget(2048) + guard(512) = 68096 < slot(131072).
EXPECTED_SLOT = 131072
EXPECTED_PROMPT = 65536
OUTPUT_BUDGET = 2048
GUARD = 512
CACHED = 1024
OUTPUT = 512


def make_response(*, observed_slot=EXPECTED_SLOT, include_slot=True,
                  prompt=EXPECTED_PROMPT, cached=CACHED, output=OUTPUT,
                  cache_n=None, finish="stop"):
    """Exact synthetic non-streaming response with consistent accounting."""
    response = {
        "usage": {
            "prompt_tokens": prompt,
            "prompt_tokens_details": {"cached_tokens": cached},
            "completion_tokens": output,
            "total_tokens": prompt + output,
        },
        "timings": {
            "prompt_n": prompt - cached,
            "cache_n": cached if cache_n is None else cache_n,
            "predicted_n": output,
        },
        "choices": [{"finish_reason": finish,
                     "message": {"content": "synthetic, not a model"}}],
    }
    if include_slot:
        response["slot"] = observed_slot
    return response


def diagnose(response, **overrides):
    kwargs = dict(expected_slot=EXPECTED_SLOT, expected_prompt=EXPECTED_PROMPT,
                  output_budget=OUTPUT_BUDGET, guard=GUARD)
    kwargs.update(overrides)
    return cand.diagnose_slot_identity(response, **kwargs)


class PositiveTests(unittest.TestCase):
    def test_match_reports_observed_and_expected_slot(self):
        result = diagnose(make_response())
        self.assertEqual(result["status"], cand.MATCH_STATUS)
        self.assertEqual(result["observed_slot"], EXPECTED_SLOT)
        self.assertEqual(result["expected_slot"], EXPECTED_SLOT)
        self.assertEqual(result["observed_slot_field_state"], "present")
        self.assertEqual(result["slot_identity"], "MATCH")
        self.assertTrue(result["expected_context_observed"])
        self.assertFalse(result["qualified"])
        self.assertEqual(result["scope"], "slot_identity_diagnostic")

    def test_match_reports_associated_counters(self):
        counters = diagnose(make_response())["counters"]
        self.assertEqual(counters["prompt_tokens"], 65536)
        self.assertEqual(counters["cached_tokens"], 1024)
        self.assertEqual(counters["fresh_prompt_tokens"], 64512)
        self.assertEqual(counters["cache_n"], 1024)
        self.assertEqual(counters["completion_tokens"], 512)
        self.assertEqual(counters["predicted_n"], 512)
        self.assertEqual(counters["total_tokens"], 66048)
        self.assertEqual(counters["terminal_reason"], "stop")

    def test_prompt_provenance_is_reported(self):
        result = diagnose(make_response())
        provenance = result["prompt_provenance"]
        self.assertEqual(provenance["observed_prompt_tokens"],
                         "response.usage.prompt_tokens")
        self.assertEqual(provenance["observed_cached_tokens"],
                         "response.usage.prompt_tokens_details.cached_tokens")
        self.assertEqual(provenance["observed_fresh_prompt_tokens"],
                         "response.timings.prompt_n")
        self.assertEqual(provenance["expected_prompt_tokens"],
                         "caller_argument:expected_prompt")
        self.assertEqual(provenance["expected_slot"],
                         "caller_argument:expected_slot (= inspect_chat --slot)")
        self.assertEqual(result["expected_prompt"], EXPECTED_PROMPT)

    def test_accounting_is_the_reused_inspect_chat_verbatim(self):
        response = make_response()
        result = diagnose(response)
        self.assertEqual(
            result["accounting"],
            cand.inspect_chat(response, slot=EXPECTED_SLOT,
                              expected_prompt=EXPECTED_PROMPT,
                              output_budget=OUTPUT_BUDGET, guard=GUARD))
        self.assertEqual(result["accounting_status"],
                         "ACCOUNTING_CONSISTENT_UNQUALIFIED")
        self.assertEqual(result["accounting"]["configured_slot"],
                         EXPECTED_SLOT)

    def test_cli_executable_match_exits_zero(self):
        proc = subprocess.run(
            [sys.executable, str(MODULE_PATH),
             "--slot", str(EXPECTED_SLOT),
             "--expected-prompt", str(EXPECTED_PROMPT),
             "--output-budget", str(OUTPUT_BUDGET),
             "--guard", str(GUARD)],
            input=json.dumps(make_response()),
            capture_output=True, text=True, cwd=REPO_ROOT, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["status"], cand.MATCH_STATUS)
        self.assertEqual(payload["observed_slot"], EXPECTED_SLOT)
        self.assertEqual(payload["expected_slot"], EXPECTED_SLOT)
        self.assertFalse(payload["qualified"])


class NegativeTests(unittest.TestCase):
    def test_slot_mismatch_is_not_observation_of_expected_context(self):
        result = diagnose(make_response(observed_slot=65536))
        self.assertEqual(result["status"], "SLOT_MISMATCH_NOT_OBSERVED")
        self.assertEqual(result["observed_slot"], 65536)
        self.assertEqual(result["expected_slot"], EXPECTED_SLOT)
        self.assertEqual(result["slot_identity"], "MISMATCH")
        self.assertFalse(result["expected_context_observed"])
        self.assertFalse(result["qualified"])
        # The accounting itself stays consistent: the block is the identity.
        self.assertEqual(result["accounting_status"],
                         "ACCOUNTING_CONSISTENT_UNQUALIFIED")

    def test_absent_slot_is_not_observation_of_expected_context(self):
        result = diagnose(make_response(include_slot=False))
        self.assertEqual(result["status"], "SLOT_ABSENT_NOT_OBSERVED")
        self.assertIsNone(result["observed_slot"])
        self.assertEqual(result["observed_slot_field_state"], "absent")
        self.assertEqual(result["expected_slot"], EXPECTED_SLOT)
        self.assertEqual(result["slot_identity"], "ABSENT")
        self.assertFalse(result["expected_context_observed"])

    def test_invalid_slot_field_is_not_observation(self):
        for bad in ("131072", -1, 131072.0, None):
            with self.subTest(observed_slot=bad):
                result = diagnose(make_response(observed_slot=bad))
                self.assertEqual(result["status"],
                                 "SLOT_FIELD_INVALID_NOT_OBSERVED")
                self.assertEqual(result["observed_slot"], bad)
                self.assertEqual(result["slot_identity"], "INVALID")
                self.assertFalse(result["expected_context_observed"])

    def test_expected_slot_missing_surfaces_accounting_oracle_block(self):
        result = diagnose(make_response(), expected_slot=None)
        self.assertEqual(result["status"], "BLOCK_CONTEXT_ORACLE_MISSING")
        self.assertEqual(result["slot_identity"], "UNDECLARED")
        self.assertFalse(result["expected_context_observed"])
        self.assertFalse(result["qualified"])

    def test_accounting_divergence_passes_through_before_slot_claim(self):
        # Slot matches, but the reused contract blocks on cache_n divergence.
        result = diagnose(make_response(cache_n=CACHED + 1))
        self.assertEqual(result["status"], "BLOCK_ACCOUNTING_DIVERGENCE")
        self.assertEqual(result["accounting_status"],
                         "BLOCK_ACCOUNTING_DIVERGENCE")
        self.assertEqual(result["slot_identity"], "MATCH")
        self.assertFalse(result["expected_context_observed"])

    def test_missing_accounting_passes_through_but_slot_still_reported(self):
        response = make_response()
        del response["usage"]
        result = diagnose(response)
        self.assertEqual(result["status"],
                         "BLOCK_ACCOUNTING_MISSING_OR_INVALID")
        self.assertEqual(result["observed_slot"], EXPECTED_SLOT)
        self.assertFalse(result["expected_context_observed"])

    def test_insufficient_context_passes_through(self):
        result = diagnose(make_response(prompt=1000, cached=100),
                          expected_prompt=1000)
        self.assertEqual(result["status"], "INSUFFICIENT_CONTEXT")
        self.assertFalse(result["expected_context_observed"])

    def test_prompt_count_mismatch_passes_through_even_on_slot_match(self):
        result = diagnose(make_response(), expected_prompt=70000)
        self.assertEqual(result["status"], "BLOCK_PROMPT_COUNT_MISMATCH")
        self.assertEqual(result["slot_identity"], "MATCH")
        self.assertFalse(result["expected_context_observed"])

    def test_incomplete_turn_passes_through(self):
        result = diagnose(make_response(finish="length"))
        self.assertEqual(result["status"], "BLOCK_INCOMPLETE_TURN")
        self.assertFalse(result["expected_context_observed"])

    def test_qualified_is_always_false_on_every_fixture(self):
        fixtures = [
            make_response(),
            make_response(observed_slot=65536),
            make_response(include_slot=False),
            make_response(observed_slot="131072"),
            make_response(cache_n=CACHED + 1),
            make_response(finish="length"),
            make_response(prompt=1000, cached=100),
            make_response(),
        ]
        overrides = [{}, {}, {}, {}, {}, {}, {"expected_prompt": 1000},
                     {"expected_prompt": 70000}]
        for response, extra in zip(fixtures, overrides):
            with self.subTest(status_extra=extra):
                result = diagnose(response, **extra)
                self.assertFalse(result["qualified"])
                self.assertFalse(
                    result["expected_context_observed"]
                    and result["status"] != cand.MATCH_STATUS)

    def test_cli_executable_mismatch_exits_two(self):
        proc = subprocess.run(
            [sys.executable, str(MODULE_PATH),
             "--slot", str(EXPECTED_SLOT),
             "--expected-prompt", str(EXPECTED_PROMPT),
             "--output-budget", str(OUTPUT_BUDGET),
             "--guard", str(GUARD)],
            input=json.dumps(make_response(observed_slot=65536)),
            capture_output=True, text=True, cwd=REPO_ROOT, timeout=30)
        self.assertEqual(proc.returncode, 2, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["status"], "SLOT_MISMATCH_NOT_OBSERVED")
        self.assertFalse(payload["expected_context_observed"])

    def test_cli_rejects_oversized_response(self):
        proc = subprocess.run(
            [sys.executable, str(MODULE_PATH), "--slot", str(EXPECTED_SLOT)],
            input="x" * 65537,
            capture_output=True, text=True, cwd=REPO_ROOT, timeout=30)
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["status"],
                         "BLOCK_RESPONSE_INPUT")


if __name__ == "__main__":
    unittest.main()
