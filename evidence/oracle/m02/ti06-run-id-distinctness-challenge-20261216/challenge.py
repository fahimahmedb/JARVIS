#!/usr/bin/env python3
"""Independent TI06 pair-identity challenge against the pinned synthetic evidence gate.

The run(), check_run(), and check_pair() predicates below are copied from:
  branch m02/ti06-context-cache-memory-evidence-contract-20261216
  commit 8974c53e76245f7ddee287c9dbf49cb68de9e79d
  challenge.py blob d6d6b04428c594b593fa32596186c685f57ad604

This is a source-derived predicate reproducer, not a byte-identical execution of the
full source suite. No model, backend, runtime, network, final corpus, or project state
is exercised.
"""
import math
import re

SHA = re.compile(r"^[0-9a-f]{64}$")
METRICS = ("prompt_tokens", "completion_tokens", "wall_ms", "cpu_ms", "peak_rss_bytes")
IDENTITY = ("model_id", "model_sha256", "runtime_id", "runtime_sha256",
            "template_sha256", "prompt_sha256", "corpus_sha256", "permissions_sha256")

def h(c): return c * 64
def good_sha(x): return isinstance(x, str) and SHA.fullmatch(x) is not None

def run(condition, mechanism, quality="PASS"):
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
        "served_context": {"sha256": h("1" if mechanism == "none" else "2"),
                           "token_count": 3500 if mechanism == "none" else 3700,
                           "receipt_sha256": h("3"), "measurement_source": "backend_receipt"},
        "quality": {"verdict": quality, "oracle_kind": "deterministic_test",
                    "oracle_receipt_sha256": h("4")},
        "external_cost_eur": 0.0, "network_calls": 0, "fallback_used": False,
    }
    if mechanism == "cache":
        r["cache"] = {"enabled": True, "hit": True, "key_sha256": h("5"),
                      "source_sha256": h("6"), "freshness_receipt_sha256": h("7"),
                      "invalidation_receipt_sha256": h("8")}
    if mechanism == "memory":
        r["memory"] = {"enabled": True, "snapshot_sha256": h("9"),
                       "retrieval_receipt_sha256": h("a"), "sources_receipt_sha256": h("b"),
                       "freshness_receipt_sha256": h("c")}
    return r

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
                "key_sha256", "source_sha256", "freshness_receipt_sha256", "invalidation_receipt_sha256")):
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

def check_pair(p):
    if not isinstance(p, dict) or set(p) != {"baseline", "candidate"}: return "UNKNOWN_PAIR_SHAPE"
    b, c = p["baseline"], p["candidate"]
    for r in (b, c):
        v = check_run(r)
        if v != "PASS_EVIDENCE_COMPLETE": return v
    if b["mechanism"] != "none" or c["mechanism"] not in {"cache", "memory"}: return "UNKNOWN_MECHANISM_PAIR"
    if b["condition"] != "baseline" or c["condition"] != "candidate": return "UNKNOWN_PAIR_CONDITION"
    if b["case_id"] != c["case_id"]: return "UNKNOWN_UNPAIRED_CASE"
    if any(b[k] != c[k] for k in IDENTITY): return "UNKNOWN_NOT_ISOLATED_ABLATION"
    if b["budget"] != c["budget"]: return "UNKNOWN_NOT_EQUAL_BUDGET"
    return "PASS_EVIDENCE_COMPLETE_NO_PERFORMANCE_CLAIM"

def corrected_check_pair(p):
    if not isinstance(p, dict) or set(p) != {"baseline", "candidate"}:
        return "UNKNOWN_PAIR_SHAPE"
    baseline, candidate = p["baseline"], p["candidate"]
    for current in (baseline, candidate):
        verdict = check_run(current)
        if verdict != "PASS_EVIDENCE_COMPLETE":
            return verdict
    if baseline["run_id"] == candidate["run_id"]:
        return "UNKNOWN_DUPLICATE_RUN_ID"
    return check_pair(p)


def main():
    nominal = {"baseline": run("baseline", "none"),
               "candidate": run("candidate", "cache")}
    original_nominal = check_pair(nominal)
    corrected_nominal = corrected_check_pair(nominal)
    assert original_nominal == "PASS_EVIDENCE_COMPLETE_NO_PERFORMANCE_CLAIM"
    assert corrected_nominal == original_nominal

    collision = {"baseline": run("baseline", "none"),
                 "candidate": run("candidate", "cache")}
    collision["candidate"]["run_id"] = collision["baseline"]["run_id"]
    original_collision = check_pair(collision)
    corrected_collision = corrected_check_pair(collision)
    assert original_collision == "PASS_EVIDENCE_COMPLETE_NO_PERFORMANCE_CLAIM"
    assert corrected_collision == "UNKNOWN_DUPLICATE_RUN_ID"

    invalid = {"baseline": run("baseline", "none"),
               "candidate": run("candidate", "cache")}
    invalid["candidate"]["run_id"] = ""
    assert check_pair(invalid) == "UNKNOWN_UNPINNED_IDENTITY"
    assert corrected_check_pair(invalid) == "UNKNOWN_UNPINNED_IDENTITY"

    print("TI06_DISTINCT_RUN_ID_NOMINAL_CONTROL=PASS")
    print("TI06_SAME_RUN_ID_ACCEPTED_BY_CURRENT_GATE=FINDING")
    print("TI06_CORRECTED_DUPLICATE_RUN_ID_GUARD=PASS")
    print("TI06_INVALID_EMPTY_RUN_ID_REMAINS_UNKNOWN=PASS")
    print("COUNTEREXAMPLES=1")
    print("COUNTEREXAMPLES_REPRODUCED=1/1")
    print("SCRATCH_GUARD_EXPECTED_OUTCOMES=1/1")
    print("MODEL_BACKEND_RUNTIME_PERFORMANCE=NOT_EXERCISED")
    print("C2=STOP_NON_EXECUTED")
    print("QUALIFICATION=UNKNOWN")
    print("PERFORMANCE_CLAIM=NOT_MADE")
    print("EXIT_CODE=0")


if __name__ == "__main__":
    main()
