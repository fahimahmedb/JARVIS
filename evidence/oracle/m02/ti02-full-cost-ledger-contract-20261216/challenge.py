#!/usr/bin/env python3
"""TI02 synthetic full-cost ledger contract; no model/runtime/product code is exercised."""
import copy, math, re

SHA = re.compile(r"^[0-9a-f]{64}$")
COMPONENTS = ("difficulty_estimation", "routing", "planning", "generation",
              "tool_calls", "verification", "retries", "memory_io",
              "human_supervision", "rework")
SUM_FIELDS = ("tokens_in", "tokens_out", "cpu_ms", "human_ms", "tool_calls")
TOTAL_FIELDS = SUM_FIELDS + ("wall_ms", "peak_rss_bytes", "external_cost_eur")
IDENTITY = ("case_id", "model_id", "model_sha256", "runtime_id", "runtime_sha256",
            "template_sha256", "prompt_sha256", "corpus_sha256", "permissions_sha256")
def h(c): return c * 64
def good(x): return isinstance(x, str) and SHA.fullmatch(x) is not None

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
    # CPU, human time, tokens, end-to-end wall and peak RSS remain separate.
    return "PASS_LEDGER_COMPLETE_NO_NET_VALUE_CLAIM"

def main():
    def pair():
        return {"baseline": make_run("baseline"), "candidate": make_run("candidate")}
    cases = []
    p = pair(); cases.append(("complete_ledger", p, "PASS_LEDGER_COMPLETE_NO_NET_VALUE_CLAIM"))
    p = pair(); del p["candidate"]["components"]["routing"]
    cases.append(("routing_cost_missing", p, "UNKNOWN_COST_COMPONENTS_INCOMPLETE"))
    p = pair(); del p["candidate"]["components"]["difficulty_estimation"]
    cases.append(("difficulty_estimation_cost_missing", p, "UNKNOWN_COST_COMPONENTS_INCOMPLETE"))
    p = pair(); del p["candidate"]["components"]["verification"]
    cases.append(("verification_cost_missing", p, "UNKNOWN_COST_COMPONENTS_INCOMPLETE"))
    p = pair(); p["candidate"]["total"]["tokens_in"] += 1
    cases.append(("token_total_mismatch", p, "BLOCK_LEDGER_ARITHMETIC_MISMATCH"))
    p = pair(); p["candidate"]["total"]["cpu_ms"] += 1
    cases.append(("cpu_total_mismatch", p, "BLOCK_LEDGER_ARITHMETIC_MISMATCH"))
    p = pair(); p["candidate"]["total"]["human_ms"] += 1
    cases.append(("human_total_mismatch", p, "BLOCK_LEDGER_ARITHMETIC_MISMATCH"))
    p = pair(); p["candidate"]["components"]["generation"]["cpu_ms"] = 20000
    p["candidate"]["total"]["cpu_ms"] = sum(c["cpu_ms"] for c in p["candidate"]["components"].values())
    cases.append(("cpu_budget_exceeded", p, "BLOCK_TOTAL_BUDGET_EXCEEDED"))
    p = pair(); p["candidate"]["total"]["external_cost_eur"] = 0.01
    cases.append(("external_cost_nonzero", p, "BLOCK_LEDGER_ARITHMETIC_MISMATCH"))
    p = pair(); p["candidate"]["network_calls"] = 1
    cases.append(("network_fallback", p, "BLOCK_PROHIBITED_FALLBACK_OR_NETWORK"))
    p = pair(); p["candidate"]["quality"]["oracle_kind"] = "model_judge_only"
    cases.append(("model_judge_only", p, "UNKNOWN_INDEPENDENT_QUALITY_ORACLE"))
    p = pair(); p["candidate"]["budget"]["human_ms"] += 1
    cases.append(("unequal_budget_caps", p, "UNKNOWN_NOT_EQUAL_BUDGET"))
    p = pair(); p["candidate"]["model_sha256"] = h("9")
    cases.append(("model_changed_during_ablation", p, "UNKNOWN_NOT_PAIRED_ABLATION"))
    p = pair(); p["candidate"]["strategy"] = "direct"
    cases.append(("strategy_not_changed", p, "UNKNOWN_STRATEGY_PAIR"))
    p = pair(); p["candidate"]["global_score"] = 0.99
    cases.append(("global_score", p, "UNKNOWN_GLOBAL_COMPENSATORY_SCORE"))
    p = pair(); p["candidate"]["components"]["retries"]["attempted"] = False
    p["candidate"]["components"]["retries"]["cpu_ms"] = 1
    cases.append(("unattempted_component_with_cost", p, "BLOCK_UNATTEMPTED_COMPONENT_HAS_COST"))
    p = pair(); p["candidate"]["total"]["wall_ms"] = p["candidate"]["budget"]["wall_ms"] + 1
    cases.append(("wall_budget_exceeded", p, "BLOCK_TOTAL_BUDGET_EXCEEDED"))
    p = pair(); p["candidate"]["total"]["peak_rss_bytes"] = p["candidate"]["budget"]["peak_rss_bytes"] + 1
    cases.append(("rss_budget_exceeded", p, "BLOCK_TOTAL_BUDGET_EXCEEDED"))
    p = pair(); p["candidate"]["total"]["external_cost_eur"] = 0.01
    p["candidate"]["components"]["generation"]["external_cost_eur"] = 0.01
    cases.append(("nonzero_external_cost_consistent", p, "BLOCK_NONZERO_EXTERNAL_COST"))
    p = pair(); p["candidate"]["total"]["human_ms"] += 30000
    p["candidate"]["components"]["human_supervision"]["human_ms"] += 30000
    p["candidate"]["total"]["cpu_ms"] -= 1000
    p["candidate"]["components"]["generation"]["cpu_ms"] -= 1000
    cases.append(("cpu_gain_with_more_human_time", p, "PASS_LEDGER_COMPLETE_NO_NET_VALUE_CLAIM"))
    for name, p, expected in cases:
        actual = check_pair(p)
        assert actual == expected, (name, actual, expected)

    valid = pair()
    mutations = []
    m = copy.deepcopy(valid); del m["candidate"]["components"]["routing"]
    mutations.append(("ignore_routing_overhead", m, "UNKNOWN_COST_COMPONENTS_INCOMPLETE"))
    m = copy.deepcopy(valid); del m["candidate"]["components"]["verification"]
    mutations.append(("ignore_verifier_overhead", m, "UNKNOWN_COST_COMPONENTS_INCOMPLETE"))
    m = copy.deepcopy(valid); m["candidate"]["total"]["cpu_ms"] -= 100
    mutations.append(("count_generation_only", m, "BLOCK_LEDGER_ARITHMETIC_MISMATCH"))
    m = copy.deepcopy(valid); m["candidate"]["total"]["human_ms"] -= 60000
    mutations.append(("omit_human_supervision", m, "BLOCK_LEDGER_ARITHMETIC_MISMATCH"))
    m = copy.deepcopy(valid); m["candidate"]["components"]["generation"]["cpu_ms"] = 20000
    m["candidate"]["total"]["cpu_ms"] = sum(c["cpu_ms"] for c in m["candidate"]["components"].values())
    mutations.append(("ignore_cpu_budget", m, "BLOCK_TOTAL_BUDGET_EXCEEDED"))
    m = copy.deepcopy(valid); m["candidate"]["fallback_used"] = True
    mutations.append(("allow_fallback", m, "BLOCK_PROHIBITED_FALLBACK_OR_NETWORK"))
    m = copy.deepcopy(valid); m["candidate"]["global_score"] = 1.0
    mutations.append(("allow_compensatory_score", m, "UNKNOWN_GLOBAL_COMPENSATORY_SCORE"))
    for name, p, expected in mutations:
        actual = check_pair(p)
        assert actual == expected, (name, actual, expected)

    print("TI02_SYNTHETIC_FULL_COST_LEDGER=PASS")
    print(f"PAIR_CASES={len(cases)}")
    print(f"EXPECTED_OUTCOMES_MATCHED={len(cases)}/{len(cases)}")
    print(f"ADVERSARIAL_MUTATIONS_REJECTED={len(mutations)}/{len(mutations)}")
    print("ROUTING_ESTIMATION_VERIFICATION_INCLUDED=PASS")
    print("CPU_HUMAN_TOKENS_WALL_RSS_SEPARATE=PASS")
    print("CPU_GAIN_WITH_MORE_HUMAN_TIME_NOT_A_NET_WIN=PASS")
    print("EQUAL_BUDGET_PAIRED_ABLATION_REQUIRED=PASS")
    print("NO_GLOBAL_COMPENSATORY_SCORE=PASS")
    print("MODEL_RUNTIME_PRODUCT_CODE=NOT_EXERCISED")
    print("C2=STOP_NON_EXECUTED")
    print("QUALIFICATION=UNKNOWN")
    print("PERFORMANCE_CLAIM=NOT_MADE")

if __name__ == "__main__":
    main()
