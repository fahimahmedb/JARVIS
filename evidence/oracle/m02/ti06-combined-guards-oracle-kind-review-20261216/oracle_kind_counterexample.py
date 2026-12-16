#!/usr/bin/env python3
"""Source-derived TI06 combined-guard omission: unhashable oracle_kind."""
import math
import re
from copy import deepcopy

SHA = re.compile(r"^[0-9a-f]{64}$")
METRICS = ("prompt_tokens", "completion_tokens", "wall_ms", "cpu_ms", "peak_rss_bytes")

def h(c): return c * 64
def good_sha(x): return isinstance(x, str) and SHA.fullmatch(x) is not None

def run(condition="candidate", mechanism="cache"):
    r = {
        "run_id": "synthetic-" + condition, "case_id": "case-001",
        "condition": condition, "mechanism": mechanism,
        "model_id": "local-model-pinned", "model_sha256": h("a"),
        "runtime_id": "local-runtime-pinned", "runtime_sha256": h("b"),
        "template_sha256": h("c"), "prompt_sha256": h("d"),
        "corpus_sha256": h("e"), "permissions_sha256": h("f"),
        "budget": dict(prompt_tokens=8192, completion_tokens=1024, wall_ms=120000,
                       cpu_ms=90000, peak_rss_bytes=4_000_000_000),
        "observed": dict(prompt_tokens=4096, completion_tokens=180, wall_ms=18000,
                         cpu_ms=12500, peak_rss_bytes=2_100_000_000),
        "served_context": {"sha256": h("2"), "token_count": 3700,
                           "receipt_sha256": h("3"), "measurement_source": "backend_receipt"},
        "quality": {"verdict": "PASS", "oracle_kind": "deterministic_test",
                    "oracle_receipt_sha256": h("4")},
        "external_cost_eur": 0.0, "network_calls": 0, "fallback_used": False,
        "cache": {"enabled": True, "hit": True, "key_sha256": h("5"),
                  "source_sha256": h("6"), "freshness_receipt_sha256": h("7"),
                  "invalidation_receipt_sha256": h("8")},
    }
    return r

# Source-derived copy of check_run() quality predicate from source snapshot
# Git blob d6d6b04428c594b593fa32596186c685f57ad604.
def check_run(r):
    for k in ("run_id", "case_id", "condition", "model_id", "runtime_id"):
        if not isinstance(r.get(k), str) or not r[k].strip(): return "UNKNOWN_UNPINNED_IDENTITY"
    if r.get("fallback_used") is not False or type(r.get("network_calls")) is not int or r["network_calls"] != 0:
        return "BLOCK_PROHIBITED_FALLBACK_OR_NETWORK"
    cost = r.get("external_cost_eur")
    if type(cost) not in (int, float) or not math.isfinite(cost): return "UNKNOWN_COST_ACCOUNTING"
    if cost != 0.0: return "BLOCK_NONZERO_EXTERNAL_COST"
    b, o = r.get("budget"), r.get("observed")
    if not isinstance(b, dict) or not isinstance(o, dict): return "UNKNOWN_RESOURCE_ACCOUNTING"
    for k in METRICS:
        if type(b.get(k)) is not int or b[k] <= 0: return "UNKNOWN_RESOURCE_BUDGET"
        if type(o.get(k)) is not int or o[k] < 0: return "UNKNOWN_RESOURCE_OBSERVATION"
        if o[k] > b[k]: return "BLOCK_BUDGET_EXCEEDED"
    for k in ("model_sha256", "runtime_sha256", "template_sha256",
              "prompt_sha256", "corpus_sha256", "permissions_sha256"):
        if not good_sha(r.get(k)): return "UNKNOWN_UNPINNED_IDENTITY"
    ctx = r.get("served_context")
    if (not isinstance(ctx, dict) or not good_sha(ctx.get("sha256"))
        or not good_sha(ctx.get("receipt_sha256"))
        or ctx.get("measurement_source") != "backend_receipt"
        or type(ctx.get("token_count")) is not int or ctx["token_count"] < 0
        or ctx["token_count"] > o["prompt_tokens"]):
        return "UNKNOWN_SERVED_CONTEXT_PROVENANCE"
    q = r.get("quality")
    if (not isinstance(q, dict) or not isinstance(q.get("verdict"), str)
        or q["verdict"] not in {"PASS", "FAIL", "UNKNOWN"}
        or q.get("oracle_kind") not in {"deterministic_test", "blind_human", "primary_source"}
        or not good_sha(q.get("oracle_receipt_sha256"))):
        return "UNKNOWN_INDEPENDENT_QUALITY_ORACLE"
    m = r.get("mechanism")
    if not isinstance(m, str): return "UNKNOWN_UNDECLARED_MECHANISM"
    if m == "none":
        if "cache" in r or "memory" in r: return "UNKNOWN_BASELINE_MECHANISM_MISMATCH"
    elif m == "cache":
        c = r.get("cache")
        if not isinstance(c, dict) or c.get("enabled") is not True or type(c.get("hit")) is not bool:
            return "UNKNOWN_CACHE_PROVENANCE"
        if any(not good_sha(c.get(k)) for k in
               ("key_sha256", "source_sha256", "freshness_receipt_sha256", "invalidation_receipt_sha256")):
            return "UNKNOWN_CACHE_FRESHNESS_PROVENANCE"
    elif m == "memory":
        x = r.get("memory")
        if not isinstance(x, dict) or x.get("enabled") is not True: return "UNKNOWN_MEMORY_PROVENANCE"
        if any(not good_sha(x.get(k)) for k in
               ("snapshot_sha256", "retrieval_receipt_sha256", "sources_receipt_sha256", "freshness_receipt_sha256")):
            return "UNKNOWN_MEMORY_PROVENANCE"
    else: return "UNKNOWN_UNDECLARED_MECHANISM"
    if "global_score" in r or "aggregate_score" in r: return "UNKNOWN_GLOBAL_COMPENSATORY_SCORE"
    return "PASS_EVIDENCE_COMPLETE"

def guarded_check_run(r):
    q = r.get("quality") if isinstance(r, dict) else None
    if not isinstance(q, dict) or not isinstance(q.get("oracle_kind"), str):
        return "UNKNOWN_INDEPENDENT_QUALITY_ORACLE"
    return check_run(r)

def main():
    base = run()
    assert check_run(base) == "PASS_EVIDENCE_COMPLETE"
    observed = {}
    for value in ([], {}):
        case = deepcopy(base); case["quality"]["oracle_kind"] = value
        try:
            result = check_run(case)
        except Exception as exc:
            result = type(exc).__name__
        guarded = guarded_check_run(case)
        assert result == "TypeError", (value, result)
        assert guarded == "UNKNOWN_INDEPENDENT_QUALITY_ORACLE", (value, guarded)
        observed[type(value).__name__] = {"source": result, "guarded": guarded}
    for value in (None, 1):
        case = deepcopy(base); case["quality"]["oracle_kind"] = value
        assert check_run(case) == "UNKNOWN_INDEPENDENT_QUALITY_ORACLE"
        assert guarded_check_run(case) == "UNKNOWN_INDEPENDENT_QUALITY_ORACLE"
    case = deepcopy(base); case["quality"]["verdict"] = []
    assert check_run(case) == "UNKNOWN_INDEPENDENT_QUALITY_ORACLE"
    assert guarded_check_run(case) == "UNKNOWN_INDEPENDENT_QUALITY_ORACLE"
    print("TI06_COMBINED_GUARD_ORACLE_KIND_OMISSION=PASS")
    print("UNHASHABLE_ORACLE_KIND_TYPEERRORS=2/2")
    print("NONSTRING_ORACLE_KIND_STRUCTURED_UNKNOWN=2/2")
    print("UNHASHABLE_VERDICT_ALREADY_STRUCTURED_UNKNOWN=1/1")
    print("MINIMAL_GUARD_CONTROLS=5/5")
    print("SOURCE_RUNTIME=NOT_EXERCISED")
    print("C2=STOP_NON_EXECUTED")
    print("OBSERVED=" + repr(observed))

if __name__ == "__main__":
    main()
