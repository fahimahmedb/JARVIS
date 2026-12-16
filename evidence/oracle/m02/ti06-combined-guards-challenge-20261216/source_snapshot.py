#!/usr/bin/env python3
"""TI06 synthetic evidence-contract challenge; no model/runtime/product code is exercised."""
import copy, math, re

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
    # Served context may differ because cache/memory is the tested mechanism.
    return "PASS_EVIDENCE_COMPLETE_NO_PERFORMANCE_CLAIM"

def main():
    def pair(mech="cache"):
        return {"baseline": run("baseline", "none"), "candidate": run("candidate", mech)}
    cases = []
    p = pair(); cases.append(("valid_cache_pair", p, "PASS_EVIDENCE_COMPLETE_NO_PERFORMANCE_CLAIM"))
    p = pair("memory"); p["candidate"]["quality"]["verdict"] = "FAIL"
    cases.append(("memory_pair_even_when_quality_fails", p, "PASS_EVIDENCE_COMPLETE_NO_PERFORMANCE_CLAIM"))
    p = pair(); del p["candidate"]["served_context"]["receipt_sha256"]
    cases.append(("missing_backend_context_receipt", p, "UNKNOWN_SERVED_CONTEXT_PROVENANCE"))
    p = pair(); p["candidate"]["budget"]["cpu_ms"] += 1
    cases.append(("unequal_budget_caps", p, "UNKNOWN_NOT_EQUAL_BUDGET"))
    p = pair(); p["candidate"]["observed"]["peak_rss_bytes"] = p["candidate"]["budget"]["peak_rss_bytes"] + 1
    cases.append(("budget_exceeded", p, "BLOCK_BUDGET_EXCEEDED"))
    p = pair(); p["candidate"]["fallback_used"] = True
    cases.append(("fallback_used", p, "BLOCK_PROHIBITED_FALLBACK_OR_NETWORK"))
    p = pair(); del p["candidate"]["cache"]["freshness_receipt_sha256"]
    cases.append(("cache_freshness_unproven", p, "UNKNOWN_CACHE_FRESHNESS_PROVENANCE"))
    p = pair("memory"); del p["candidate"]["memory"]["snapshot_sha256"]
    cases.append(("memory_snapshot_unpinned", p, "UNKNOWN_MEMORY_PROVENANCE"))
    p = pair("memory"); p["candidate"]["prompt_sha256"] = h("0")
    cases.append(("prompt_changed_during_ablation", p, "UNKNOWN_NOT_ISOLATED_ABLATION"))
    p = pair(); p["candidate"]["quality"]["oracle_kind"] = "model_judge_only"
    cases.append(("model_judge_only", p, "UNKNOWN_INDEPENDENT_QUALITY_ORACLE"))
    p = pair(); p["candidate"]["global_score"] = 0.99
    cases.append(("compensatory_global_score", p, "UNKNOWN_GLOBAL_COMPENSATORY_SCORE"))
    p = pair(); p["candidate"]["network_calls"] = 1
    cases.append(("network_fallback", p, "BLOCK_PROHIBITED_FALLBACK_OR_NETWORK"))
    p = pair(); p["candidate"]["observed"]["wall_ms"] = 1.5
    cases.append(("non_integer_resource_measurement", p, "UNKNOWN_RESOURCE_OBSERVATION"))
    p = pair(); p["candidate"]["external_cost_eur"] = 0.01
    cases.append(("nonzero_external_cost", p, "BLOCK_NONZERO_EXTERNAL_COST"))
    p = pair(); p["candidate"]["served_context"]["token_count"] = p["candidate"]["observed"]["prompt_tokens"] + 1
    cases.append(("served_context_exceeds_prompt_measure", p, "UNKNOWN_SERVED_CONTEXT_PROVENANCE"))
    for name, p, expected in cases:
        actual = check_pair(p)
        assert actual == expected, (name, actual, expected)

    valid = pair()
    mutations = []
    m = copy.deepcopy(valid); m["candidate"]["fallback_used"] = True
    mutations.append(("ignore_fallback", m, "BLOCK_PROHIBITED_FALLBACK_OR_NETWORK"))
    m = copy.deepcopy(valid); m["candidate"]["observed"]["cpu_ms"] = m["candidate"]["budget"]["cpu_ms"] + 1
    mutations.append(("ignore_budget", m, "BLOCK_BUDGET_EXCEEDED"))
    m = copy.deepcopy(valid); del m["candidate"]["served_context"]["receipt_sha256"]
    mutations.append(("trust_request_context_not_served_context", m, "UNKNOWN_SERVED_CONTEXT_PROVENANCE"))
    m = copy.deepcopy(valid); del m["candidate"]["cache"]["freshness_receipt_sha256"]
    mutations.append(("cache_hit_means_fresh", m, "UNKNOWN_CACHE_FRESHNESS_PROVENANCE"))
    m = copy.deepcopy(valid); m["candidate"]["global_score"] = 1.0
    mutations.append(("allow_compensatory_global_score", m, "UNKNOWN_GLOBAL_COMPENSATORY_SCORE"))
    m = copy.deepcopy(valid); m["candidate"]["observed"]["wall_ms"] = float("inf")
    mutations.append(("allow_nonfinite_resource_measurement", m, "UNKNOWN_RESOURCE_OBSERVATION"))
    m = copy.deepcopy(valid); m["candidate"]["external_cost_eur"] = 0.01
    mutations.append(("allow_nonzero_external_cost", m, "BLOCK_NONZERO_EXTERNAL_COST"))
    for name, p, expected in mutations:
        actual = check_pair(p)
        assert actual == expected, (name, actual, expected)

    print("TI06_SYNTHETIC_EVIDENCE_CONTRACT=PASS")
    print(f"PAIR_CASES={len(cases)}")
    print(f"EXPECTED_OUTCOMES_MATCHED={len(cases)}/{len(cases)}")
    print(f"ADVERSARIAL_MUTATIONS_REJECTED={len(mutations)}/{len(mutations)}")
    print("CACHE_HIT_COUNT_IS_NOT_QUALITY_EVIDENCE=PASS")
    print("SERVED_CONTEXT_REQUIRES_BACKEND_RECEIPT=PASS")
    print("MEMORY_REQUIRES_PINNED_SNAPSHOT_AND_RETRIEVAL_PROVENANCE=PASS")
    print("EQUAL_BUDGET_CAPS_AND_ISOLATED_ABLATION_REQUIRED=PASS")
    print("NO_GLOBAL_COMPENSATORY_SCORE=PASS")
    print("MODEL_RUNTIME_PRODUCT_CODE=NOT_EXERCISED")
    print("C2=STOP_NON_EXECUTED")
    print("QUALIFICATION=UNKNOWN")
    print("PERFORMANCE_CLAIM=NOT_MADE")

if __name__ == "__main__":
    main()
