#!/usr/bin/env python3
"""Read b11742 non-streaming chat accounting, not a model or quality verdict.

The native response is an observation, not an independent oracle. The caller
must separately establish the formatted prompt count, effective slot, reserved
output/guard, absence of truncation/shift, and actual tool/semantic effects.
No network, inference, or access to a model file is performed here.
"""
import argparse
import json
import math
import sys

MIN_CONTEXT = 64000


def count(value):
    if type(value) is not int or value < 0:
        raise ValueError("counter absent or invalid")
    return value


def inspect_chat(response, *, slot=None, expected_prompt=None,
                 output_budget=None, guard=None):
    """Report observed counters and readiness for an independent context test."""
    result = {"scope": "native_chat_accounting_only", "qualified": False}
    try:
        usage = response["usage"]
        timing = response["timings"]
        choices = response["choices"]
        if not isinstance(choices, list) or len(choices) != 1:
            raise ValueError("one non-streaming choice required")
        p = count(usage["prompt_tokens"])
        cached = count(usage["prompt_tokens_details"]["cached_tokens"])
        fresh = count(timing["prompt_n"])
        cache_n = count(timing["cache_n"])
        output = count(usage["completion_tokens"])
        predicted = count(timing["predicted_n"])
        total = count(usage["total_tokens"])
        terminal = choices[0]["finish_reason"]
    except (KeyError, TypeError, ValueError, IndexError):
        return dict(result, status="BLOCK_ACCOUNTING_MISSING_OR_INVALID")

    result.update(prompt_tokens=p, cached_tokens=cached, fresh_prompt_tokens=fresh,
                  completion_tokens=output, terminal_reason=terminal,
                  configured_slot=slot)
    if cached != cache_n or cached > p or fresh + cached != p or output != predicted or total != p + output:
        return dict(result, status="BLOCK_ACCOUNTING_DIVERGENCE")
    if terminal not in ("stop", "tool_calls"):
        return dict(result, status="BLOCK_INCOMPLETE_TURN")
    if p < MIN_CONTEXT:
        return dict(result, status="INSUFFICIENT_CONTEXT")
    try:
        slot, expected_prompt, output_budget, guard = map(
            count, (slot, expected_prompt, output_budget, guard))
    except ValueError:
        return dict(result, status="BLOCK_CONTEXT_ORACLE_MISSING")
    if p != expected_prompt:
        return dict(result, status="BLOCK_PROMPT_COUNT_MISMATCH")
    if not output_budget or output > output_budget or p + output_budget + guard >= slot:
        return dict(result, status="BLOCK_CONTEXT_BUDGET")
    # Numbers do not establish non-truncation, prompt provenance or useful effects.
    return dict(result, status="ACCOUNTING_CONSISTENT_UNQUALIFIED",
                reserved_output_tokens=output_budget, guard_tokens=guard,
                residual_tokens=slot-p-output_budget-guard)


def unique_pairs(items):
    obj = {}
    for key, value in items:
        if key in obj:
            raise ValueError("duplicate JSON key")
        obj[key] = value
    return obj


def finite_float(literal):
    value = float(literal)
    if not math.isfinite(value):
        raise ValueError("nonfinite JSON number")
    return value


def invalid_constant(literal):
    raise ValueError("invalid JSON constant")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--slot", type=int)
    parser.add_argument("--expected-prompt", type=int)
    parser.add_argument("--output-budget", type=int)
    parser.add_argument("--guard", type=int)
    args = parser.parse_args()
    try:
        raw = sys.stdin.buffer.read(65537)
        if len(raw) > 65536:
            raise ValueError("oversized response")
        response = json.loads(raw, object_pairs_hook=unique_pairs,
                              parse_float=finite_float, parse_constant=invalid_constant)
    except (ValueError, UnicodeError, RecursionError):
        print(json.dumps({"scope": "native_chat_accounting_only", "qualified": False,
                          "status": "BLOCK_RESPONSE_INPUT"}))
        return 2
    result = inspect_chat(response, slot=args.slot, expected_prompt=args.expected_prompt,
                          output_budget=args.output_budget, guard=args.guard)
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "ACCOUNTING_CONSISTENT_UNQUALIFIED" else 2


if __name__ == "__main__":
    sys.exit(main())
