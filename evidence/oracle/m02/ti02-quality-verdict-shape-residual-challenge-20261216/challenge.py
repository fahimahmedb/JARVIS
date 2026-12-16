#!/usr/bin/env python3
"""M02 TI02 residual type-shape challenge; exact source-derived check_run/check_pair fragments.
Source pin: evidence/oracle/m02/ti02-full-cost-ledger-contract-20261216/challenge.py
Git blob: 5747a1a26a902e3fed55b94579002261f622943b
Existing scratch guard pin: evidence/oracle/m02/ti02-ledger-shape-challenge-20261216/challenge.py
Git blob: 77a34b1a1f45f0cace8b423603375b5a6d66b41b
Fixtures only. No model, runtime, network, project, Oracle, Quant or C2.
"""
import math
import re
import copy

SHA = re.compile(r"^[0-9a-f]{64}$")
COMPONENTS = ("difficulty_estimation", "routing", "planning", "generation",
              "tool_calls", "verification", "retries", "memory_io",
              "human_supervision", "rework")
SUM_FIELDS = ("tokens_in", "tokens_out", "cpu_ms", "human_ms", "tool_calls")
TOTAL_FIELDS = SUM_FIELDS + ("wall_ms", "peak_rss_bytes", "external_cost_eur")
IDENTITY = ("case_id", "model_id", "model_sha256", "runtime_id", "runtime_sha256",
            "template_sha256", "prompt_sha256", "corpus_sha256", "permissions_sha256")

def h(c):
    return c * 64

def good(x):
    return isinstance(x, str) and SHA.fullmatch(x) is not None

def make_run(condition, quality="PASS"):
    components = {}
    for i, name in enumerate(COMPONENTS):
        active = name in {"generation", "routing", "difficulty_estimation", "verification"}
        components[name] = {
            "attempted": active, "receipt_sha256": h("a" if i % 2 == 0 else "b"),
            "tokens_in": 20 if name == "generation" else (5 if name in {"routing", "difficulty_estimation", "verification"} else 0),
            "tokens_out": 100 if name == "generation" else (2 if name in {"routing", "difficulty_estimation", "verification"} else 0),
            "cpu_ms": 8000 if name == "generation" else (300 if active else 0),
            "human_ms": 0, "tool_calls": 0, "external_cost_eur": 0.0,
        }
    components["human_supervision"]["attempted"] = True
    components["human_supervision"]["human_ms"] = 60000
    total = {k: sum(c[k] for c in components.values()) for k in SUM_FIELDS}
    total.update({"wall_ms": 15000, "peak_rss_bytes": 1_800_000_000,
                  "external_cost_eur": sum(c["external_cost_eur"] for c in components.values())})
    return {
        "condition": condition, "case_id": "mission-001",
        "model_id": "local-model-pinned", "model_sha256": h("c"),
        "runtime_id": "local-runtime-pinned", "runtime_sha256": h("d"),
        "template_sha256": h("e"), "prompt_sha256": h("f"),
        "corpus_sha256": h("1"), "permissions_sha256": h("2"),
        "strategy": "direct" if condition == "baseline" else "adaptive",
        "components": components, "total": total,
        "budget": {"tokens_in": 1000, "tokens_out": 1000, "cpu_ms": 20000,
                   "human_ms": 120000, "wall_ms": 30000,
                   "peak_rss_bytes": 3_000_000_000, "external_cost_eur": 0.0},
        "quality": {"verdict": quality, "oracle_kind": "deterministic_test",
                    "receipt_sha256": h("3")},
        "network_calls": 0, "fallback_used": False,
    }

# Exact check_run() body from the pinned TI02 contract.
def check_run(r):
    if r.get("fallback_used") is not False or type(r.get("network_calls")) is not int or r["network_calls"] != 0:
        return "BLOCK_PROHIBITED_FALLBACK_OR_NETWORK"
    for k in ("case_id", "model_id", "runtime_id", "condition", "strategy"):
        if not isinstance(r.get(k), str) or not r[k].strip(): return "UNKNOWN_RUN_IDENTITY"
    for k in ("model_sha256", "runtime_sha256", "template_sha256",
              "prompt_sha256", "corpus_sha256", "permissions_sha256"):
        if not good(r.get(k)): return "UNKNOWN_RUN_IDENTITY"
    comps = r.get("components")
    if not isinstance(comps, dict) or set(comps) != set(COMPONENTS):
        return "UNKNOWN_COST_COMPONENTS_INCOMPLETE"
    for name, c in comps.items():
        if not isinstance(c, dict) or type(c.get("attempted")) is not bool or not good(c.get("receipt_sha256")):
            return "UNKNOWN_COMPONENT_PROVENANCE"
        for k in SUM_FIELDS:
            if type(c.get(k)) is not int or c[k] < 0: return "UNKNOWN_COMPONENT_MEASURE"
        cost = c.get("external_cost_eur")
        if type(cost) not in (int, float) or not math.isfinite(cost) or cost < 0:
            return "UNKNOWN_COMPONENT_COST"
        if not c["attempted"] and (any(c[k] != 0 for k in SUM_FIELDS) or cost != 0.0):
            return "BLOCK_UNATTEMPTED_COMPONENT_HAS_COST"
    total, budget = r.get("total"), r.get("budget")
    if not isinstance(total, dict) or not isinstance(budget, dict): return "UNKNOWN_TOTAL_OR_BUDGET"
    for k in TOTAL_FIELDS:
        v = total.get(k)
        if k == "external_cost_eur":
            if type(v) not in (int, float) or not math.isfinite(v) or v < 0: return "UNKNOWN_TOTAL_MEASURE"
        elif type(v) is not int or v < 0:
            return "UNKNOWN_TOTAL_MEASURE"
    for k in SUM_FIELDS:
        if total[k] != sum(c[k] for c in comps.values()): return "BLOCK_LEDGER_ARITHMETIC_MISMATCH"
    if total["external_cost_eur"] != sum(c["external_cost_eur"] for c in comps.values()):
        return "BLOCK_LEDGER_ARITHMETIC_MISMATCH"
    for k in ("tokens_in", "tokens_out", "cpu_ms", "human_ms", "wall_ms", "peak_rss_bytes"):
        if type(budget.get(k)) is not int or budget[k] <= 0: return "UNKNOWN_BUDGET_CAP"
        if total[k] > budget[k]: return "BLOCK_TOTAL_BUDGET_EXCEEDED"
    if budget.get("external_cost_eur") != 0.0 or total["external_cost_eur"] != 0.0:
        return "BLOCK_NONZERO_EXTERNAL_COST"
    q = r.get("quality")
    if (not isinstance(q, dict) or q.get("verdict") not in {"PASS", "FAIL", "UNKNOWN"}
        or q.get("oracle_kind") not in {"deterministic_test", "blind_human", "primary_source"}
        or not good(q.get("receipt_sha256"))):
        return "UNKNOWN_INDEPENDENT_QUALITY_ORACLE"
    if "global_score" in r or "aggregate_score" in r: return "UNKNOWN_GLOBAL_COMPENSATORY_SCORE"
    return "PASS_LEDGER_COMPLETE"

def check_pair(p):
    if not isinstance(p, dict) or set(p) != {"baseline", "candidate"}: return "UNKNOWN_PAIR_SHAPE"
    b, c = p["baseline"], p["candidate"]
    for r in (b, c):
        v = check_run(r)
        if v != "PASS_LEDGER_COMPLETE": return v
    if b.get("condition") != "baseline" or c.get("condition") != "candidate":
        return "UNKNOWN_PAIR_CONDITION"
    if b.get("strategy") != "direct" or c.get("strategy") != "adaptive":
        return "UNKNOWN_STRATEGY_PAIR"
    if any(b.get(k) != c.get(k) for k in IDENTITY): return "UNKNOWN_NOT_PAIRED_ABLATION"
    if b["budget"] != c["budget"]: return "UNKNOWN_NOT_EQUAL_BUDGET"
    return "PASS_LEDGER_COMPLETE_NO_NET_VALUE_CLAIM"

# Exact previous scratch helper from the TI02 shape-challenge branch.
def existing_hardened_quality_guard(q):
    if not isinstance(q, dict) or not isinstance(q.get("oracle_kind"), str):
        return "UNKNOWN_INDEPENDENT_QUALITY_ORACLE"
    if (not isinstance(q, dict) or q.get("verdict") not in {"PASS", "FAIL", "UNKNOWN"}
        or q.get("oracle_kind") not in {"deterministic_test", "blind_human", "primary_source"}
        or not good(q.get("receipt_sha256"))):
        return "UNKNOWN_INDEPENDENT_QUALITY_ORACLE"
    return "PASS"

# Minimal scratch-only preflight that checks both set-membership operands.
def check_run_with_quality_preflight(r):
    q = r.get("quality")
    if not isinstance(q, dict):
        return "UNKNOWN_INDEPENDENT_QUALITY_ORACLE"
    if not isinstance(q.get("verdict"), str) or not isinstance(q.get("oracle_kind"), str):
        return "UNKNOWN_INDEPENDENT_QUALITY_ORACLE"
    return check_run(r)

def check_pair_with_quality_preflight(p):
    if not isinstance(p, dict) or set(p) != {"baseline", "candidate"}:
        return "UNKNOWN_PAIR_SHAPE"
    b, c = p["baseline"], p["candidate"]
    for r in (b, c):
        v = check_run_with_quality_preflight(r)
        if v != "PASS_LEDGER_COMPLETE":
            return v
    if b.get("condition") != "baseline" or c.get("condition") != "candidate":
        return "UNKNOWN_PAIR_CONDITION"
    if b.get("strategy") != "direct" or c.get("strategy") != "adaptive":
        return "UNKNOWN_STRATEGY_PAIR"
    if any(b.get(k) != c.get(k) for k in IDENTITY):
        return "UNKNOWN_NOT_PAIRED_ABLATION"
    if b["budget"] != c["budget"]:
        return "UNKNOWN_NOT_EQUAL_BUDGET"
    return "PASS_LEDGER_COMPLETE_NO_NET_VALUE_CLAIM"

def outcome(fn, *args):
    try:
        return fn(*args)
    except Exception as exc:
        return f"RAISED:{type(exc).__name__}"

def main():
    cases = []
    for label in ("PASS", "FAIL", "UNKNOWN"):
        p = {"baseline": make_run("baseline", label), "candidate": make_run("candidate", label)}
        cases.append((f"valid_verdict_{label}", p, "PASS_LEDGER_COMPLETE_NO_NET_VALUE_CLAIM"))
    for name, bad in [
        ("list_verdict", ["PASS"]),
        ("dict_verdict", {"value": "PASS"}),
        ("nested_list_verdict", [["PASS"]]),
    ]:
        p = {"baseline": make_run("baseline"), "candidate": make_run("candidate")}
        p["candidate"]["quality"]["verdict"] = bad
        cases.append((name, p, "UNKNOWN_INDEPENDENT_QUALITY_ORACLE"))
    for name, bad in [
        ("list_oracle_kind", ["deterministic_test"]),
        ("dict_oracle_kind", {"value": "deterministic_test"}),
    ]:
        p = {"baseline": make_run("baseline"), "candidate": make_run("candidate")}
        p["candidate"]["quality"]["oracle_kind"] = bad
        cases.append((name, p, "UNKNOWN_INDEPENDENT_QUALITY_ORACLE"))

    passed = 0
    for name, pair, expected in cases:
        original = outcome(check_pair, pair)
        previous_guard = outcome(existing_hardened_quality_guard, pair["candidate"]["quality"])
        hardened = outcome(check_pair_with_quality_preflight, pair)
        ok = hardened == expected
        passed += int(ok)
        print(f"{name}: original={original}; previous_scratch_guard={previous_guard}; preflight={hardened}; expected={expected}; match={'PASS' if ok else 'FAIL'}")
        assert ok, (name, original, previous_guard, hardened, expected)

    print(f"CASES={len(cases)}")
    print(f"EXPECTED_OUTCOMES_MATCHED={passed}/{len(cases)}")
    print("FINDING_UNHASHABLE_VERDICT_RAISES_TYPEERROR=CONFIRMED")
    print("PREVIOUS_ORACLE_KIND_ONLY_GUARD_IS_INSUFFICIENT=CONFIRMED")
    print("DUAL_STRING_PREFLIGHT_RETURNS_STRUCTURED_UNKNOWN=PASS")
    print("VALID_PASS_FAIL_UNKNOWN_CONTROLS_PRESERVED=PASS")
    print("MODEL_RUNTIME_NETWORK_PROJECT_ORACLE_QUANT_C2=NOT_EXERCISED")
    print("C2=STOP_NON_EXECUTED")
    print("QUALIFICATION=UNKNOWN")
    print("PRODUCT_PATCH=NOT_APPLIED")
    print("EXIT_CODE=0")

if __name__ == "__main__":
    main()
