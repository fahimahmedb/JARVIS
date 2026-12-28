#!/usr/bin/env python3
"""Slot-identity diagnostic over b11742 non-streaming chat accounting.

Strict reuse of the versioned contract `tools/m01_context_accounting.py`
(`inspect_chat`, `MIN_CONTEXT` and its JSON input guards). Nothing is
reimplemented: the accounting verdict of the reused function is passed through
unchanged; this candidate adds exactly one question the source defers to the
caller -- "which slot does the response itself evidence?".

Reported on every exact synthetic response:
  - observed_slot: the slot field carried by the response, if any;
  - expected_slot: the slot the caller declares (same argument as `--slot`);
  - the associated counters (prompt/cached/fresh/completion/...) ;
  - prompt_provenance: which concrete field supplies each prompt count, and
    that the expected prompt count is only a caller declaration.

Rule: a different or absent slot is never reported as an observation of the
expected context (`expected_context_observed` stays False). `qualified` stays
False always, exactly as in the reused contract: numbers are not a verdict.

No network, no inference, no model file, no side effect.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

SCOPE = "slot_identity_diagnostic"
MATCH_STATUS = "SLOT_IDENTITY_MATCH_UNQUALIFIED"


def _load_reused_module():
    """Import the versioned tools/m01_context_accounting.py contract."""
    try:
        from tools import m01_context_accounting as mod  # repo root on sys.path
        return mod
    except Exception:
        pass
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "tools" / "m01_context_accounting.py"
        if candidate.is_file():
            spec = importlib.util.spec_from_file_location(
                "m01_context_accounting_reused", candidate)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
    raise RuntimeError("versioned tools/m01_context_accounting.py not found")


_accounting = _load_reused_module()
inspect_chat = _accounting.inspect_chat  # reused, never duplicated

# Where every reported number physically comes from. The expected prompt count
# and the expected slot exist only as caller declarations, never in the body.
PROMPT_PROVENANCE = {
    "observed_prompt_tokens": "response.usage.prompt_tokens",
    "observed_cached_tokens": "response.usage.prompt_tokens_details.cached_tokens",
    "observed_fresh_prompt_tokens": "response.timings.prompt_n",
    "observed_cache_n": "response.timings.cache_n",
    "observed_total_tokens": "response.usage.total_tokens",
    "observed_completion_tokens": "response.usage.completion_tokens",
    "observed_predicted_n": "response.timings.predicted_n",
    "observed_terminal_reason": "response.choices[0].finish_reason",
    "observed_slot": "response.slot",
    "expected_prompt_tokens": "caller_argument:expected_prompt",
    "expected_slot": "caller_argument:expected_slot (= inspect_chat --slot)",
}


def _read_slot_field(response):
    """Return (state, raw): state in present | absent | invalid."""
    if not isinstance(response, dict) or "slot" not in response:
        return "absent", None
    raw = response["slot"]
    if type(raw) is int and raw >= 0:
        return "present", raw
    return "invalid", raw


def _declared_int(value):
    if type(value) is int and value >= 0:
        return value
    return None


def _counter(container, key):
    value = container.get(key)
    if type(value) is int and value >= 0:
        return value
    return None


def _counters(response):
    """Best-effort reading of the accounting counters of the response."""
    if not isinstance(response, dict):
        return {}
    usage = response.get("usage")
    usage = usage if isinstance(usage, dict) else {}
    details = usage.get("prompt_tokens_details")
    details = details if isinstance(details, dict) else {}
    timing = response.get("timings")
    timing = timing if isinstance(timing, dict) else {}
    choices = response.get("choices")
    terminal = None
    if isinstance(choices, list) and len(choices) == 1 and isinstance(choices[0], dict):
        terminal = choices[0].get("finish_reason")
    return {
        "prompt_tokens": _counter(usage, "prompt_tokens"),
        "cached_tokens": _counter(details, "cached_tokens"),
        "fresh_prompt_tokens": _counter(timing, "prompt_n"),
        "cache_n": _counter(timing, "cache_n"),
        "completion_tokens": _counter(usage, "completion_tokens"),
        "predicted_n": _counter(timing, "predicted_n"),
        "total_tokens": _counter(usage, "total_tokens"),
        "terminal_reason": terminal,
    }


def diagnose_slot_identity(response, *, expected_slot, expected_prompt=None,
                            output_budget=None, guard=None):
    """Report observed vs expected slot identity, counters and provenance.

    The accounting verdict comes verbatim from the reused `inspect_chat`; any
    accounting block passes through first. Only a fully consistent, match-case
    accounting can yield `expected_context_observed=True`, and even then the
    result stays unqualified.
    """
    base = inspect_chat(response, slot=expected_slot,
                        expected_prompt=expected_prompt,
                        output_budget=output_budget, guard=guard)
    state, raw = _read_slot_field(response)
    expected = _declared_int(expected_slot)

    if expected is None:
        identity = "UNDECLARED"
    elif state == "absent":
        identity = "ABSENT"
    elif state == "invalid":
        identity = "INVALID"
    elif raw == expected:
        identity = "MATCH"
    else:
        identity = "MISMATCH"

    accounting_status = base.get("status")
    consistent = accounting_status == "ACCOUNTING_CONSISTENT_UNQUALIFIED"
    observed_context = consistent and identity == "MATCH"

    if not consistent:
        status = accounting_status          # accounting block first, verbatim
    elif identity == "MATCH":
        status = MATCH_STATUS
    elif identity == "ABSENT":
        status = "SLOT_ABSENT_NOT_OBSERVED"
    elif identity == "INVALID":
        status = "SLOT_FIELD_INVALID_NOT_OBSERVED"
    elif identity == "MISMATCH":
        status = "SLOT_MISMATCH_NOT_OBSERVED"
    else:
        status = "BLOCK_EXPECTED_SLOT_MISSING"

    return {
        "scope": SCOPE,
        "qualified": False,
        "status": status,
        "accounting_status": accounting_status,
        "expected_slot": expected_slot,
        "observed_slot": raw if state != "absent" else None,
        "observed_slot_field_state": state,
        "slot_identity": identity,
        "expected_context_observed": observed_context,
        "counters": _counters(response),
        "expected_prompt": expected_prompt,
        "prompt_provenance": PROMPT_PROVENANCE,
        "accounting": base,
    }


def unique_pairs(items):
    return _accounting.unique_pairs(items)


def finite_float(literal):
    return _accounting.finite_float(literal)


def invalid_constant(literal):
    return _accounting.invalid_constant(literal)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--slot", type=int,
                        help="expected slot declared by the caller")
    parser.add_argument("--expected-prompt", type=int)
    parser.add_argument("--output-budget", type=int)
    parser.add_argument("--guard", type=int)
    args = parser.parse_args()
    try:
        raw = sys.stdin.buffer.read(65537)
        if len(raw) > 65536:
            raise ValueError("oversized response")
        response = json.loads(raw, object_pairs_hook=unique_pairs,
                              parse_float=finite_float,
                              parse_constant=invalid_constant)
    except (ValueError, UnicodeError, RecursionError):
        print(json.dumps({"scope": SCOPE, "qualified": False,
                          "status": "BLOCK_RESPONSE_INPUT"}))
        return 2
    result = diagnose_slot_identity(
        response, expected_slot=args.slot, expected_prompt=args.expected_prompt,
        output_budget=args.output_budget, guard=args.guard)
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == MATCH_STATUS else 2


if __name__ == "__main__":
    sys.exit(main())
