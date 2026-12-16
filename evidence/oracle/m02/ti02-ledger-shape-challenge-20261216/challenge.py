#!/usr/bin/env python3
"""TI02 source-derived shape probes for two exact check_run predicates; fixtures only."""
import math

def source_quality_guard(q):
    # Exact condition from pinned TI02 check_run().
    if (not isinstance(q, dict) or q.get("verdict") not in {"PASS", "FAIL", "UNKNOWN"}
        or q.get("oracle_kind") not in {"deterministic_test", "blind_human", "primary_source"}
        or not good(q.get("receipt_sha256"))):
        return "UNKNOWN_INDEPENDENT_QUALITY_ORACLE"
    return "PASS"

def source_cost_budget_guard(budget, total_cost=0.0):
    # Exact condition from pinned TI02 check_run().
    if budget.get("external_cost_eur") != 0.0 or total_cost != 0.0:
        return "BLOCK_NONZERO_EXTERNAL_COST"
    return "PASS"

def good(value):
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)

def hardened_quality_guard(q):
    if not isinstance(q, dict) or not isinstance(q.get("oracle_kind"), str):
        return "UNKNOWN_INDEPENDENT_QUALITY_ORACLE"
    return source_quality_guard(q)

def hardened_cost_budget_guard(budget, total_cost=0.0):
    value = budget.get("external_cost_eur") if isinstance(budget, dict) else None
    if type(value) not in (int, float) or not math.isfinite(value) or value != 0.0:
        return "UNKNOWN_BUDGET_CAP"
    return source_cost_budget_guard(budget, total_cost)

def outcome(fn, *args):
    try:
        return fn(*args)
    except Exception as exc:
        return f"RAISED:{type(exc).__name__}"

def main():
    valid_q = {"verdict":"PASS", "oracle_kind":"deterministic_test", "receipt_sha256":"a"*64}
    bad_q = {"verdict":"PASS", "oracle_kind":["deterministic_test"], "receipt_sha256":"a"*64}
    cases = [
        ("nominal_quality", outcome(source_quality_guard, valid_q), outcome(hardened_quality_guard, valid_q),
         "PASS", "PASS"),
        ("unhashable_oracle_kind", outcome(source_quality_guard, bad_q), outcome(hardened_quality_guard, bad_q),
         "RAISED:TypeError", "UNKNOWN_INDEPENDENT_QUALITY_ORACLE"),
        ("boolean_zero_cost_budget", outcome(source_cost_budget_guard, {"external_cost_eur":False}),
         outcome(hardened_cost_budget_guard, {"external_cost_eur":False}),
         "PASS", "UNKNOWN_BUDGET_CAP"),
        ("nominal_numeric_zero_budget", outcome(source_cost_budget_guard, {"external_cost_eur":0.0}),
         outcome(hardened_cost_budget_guard, {"external_cost_eur":0.0}),
         "PASS", "PASS"),
        ("missing_cost_budget", outcome(source_cost_budget_guard, {}),
         outcome(hardened_cost_budget_guard, {}),
         "BLOCK_NONZERO_EXTERNAL_COST", "UNKNOWN_BUDGET_CAP"),
    ]
    for name, original, hardened, expected_original, expected_hardened in cases:
        assert (original, hardened) == (expected_original, expected_hardened), (name, original, hardened)
        print(f"{name}: original={original}; hardened={hardened}; match=PASS")
    print(f"CASES={len(cases)}")
    print(f"EXPECTED_OUTCOMES_MATCHED={len(cases)}/{len(cases)}")
    print("ORACLE_KIND_TYPE_CHECK_BEFORE_SET_MEMBERSHIP=PASS")
    print("EXTERNAL_COST_BUDGET_REQUIRES_NUMERIC_ZERO=PASS")
    print("NOMINAL_QUALITY_AND_COST_CONTROLS=PASS")
    print("MODEL_RUNTIME_BACKEND_COST=NOT_EXERCISED")
    print("C2=STOP_NON_EXECUTED")
    print("QUALIFICATION=UNKNOWN")
    print("PERFORMANCE_CLAIM=NOT_MADE")
    print("EXIT_CODE=0")

if __name__ == "__main__":
    main()
