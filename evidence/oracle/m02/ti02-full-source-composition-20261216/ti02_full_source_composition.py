import math, re, copy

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


def composed_preflight(run):
    if not isinstance(run, dict):
        return "UNKNOWN_RUN_SHAPE"
    budget = run.get("budget")
    if not isinstance(budget, dict):
        return "UNKNOWN_BUDGET_CAP"
    cost = budget.get("external_cost_eur")
    if type(cost) not in (int, float):
        return "UNKNOWN_BUDGET_CAP"
    if isinstance(cost, float) and not math.isfinite(cost):
        return "UNKNOWN_BUDGET_CAP"
    if cost != 0.0:
        return "BLOCK_NONZERO_EXTERNAL_COST"
    q = run.get("quality")
    if not isinstance(q, dict):
        return "UNKNOWN_INDEPENDENT_QUALITY_ORACLE"
    verdict = q.get("verdict")
    oracle_kind = q.get("oracle_kind")
    if not isinstance(verdict, str) or not isinstance(oracle_kind, str):
        return "UNKNOWN_INDEPENDENT_QUALITY_ORACLE"
    if verdict not in {"PASS", "FAIL", "UNKNOWN"} or oracle_kind not in {"deterministic_test", "blind_human", "primary_source"}:
        return "UNKNOWN_INDEPENDENT_QUALITY_ORACLE"
    return "PASS_PREFLIGHT"


def pair():
    return {"baseline": make_run("baseline"), "candidate": make_run("candidate")}

def composed_pair(p):
    if not isinstance(p, dict) or set(p) != {"baseline", "candidate"}:
        return "UNKNOWN_PAIR_SHAPE"
    for run in (p["baseline"], p["candidate"]):
        result = composed_preflight(run)
        if result != "PASS_PREFLIGHT":
            return result
    return check_pair(p)

tests = []
def record(name, actual, expected):
    assert actual == expected, (name, actual, expected)
    tests.append((name, actual))

p = pair()
record("nominal_full_source", composed_pair(p), "PASS_LEDGER_COMPLETE_NO_NET_VALUE_CLAIM")

p = pair(); p["candidate"]["budget"]["external_cost_eur"] = False
record("source_boolean_false_false_pass", check_pair(copy.deepcopy(p)), "PASS_LEDGER_COMPLETE_NO_NET_VALUE_CLAIM")
record("composed_boolean_false_unknown", composed_pair(p), "UNKNOWN_BUDGET_CAP")

for name, value in [
    ("boolean_true", True), ("missing", None), ("string_zero", "0"),
    ("nan", float("nan")), ("positive_infinity", float("inf")),
]:
    p = pair()
    if name == "missing":
        del p["candidate"]["budget"]["external_cost_eur"]
    else:
        p["candidate"]["budget"]["external_cost_eur"] = value
    record(f"budget_{name}_unknown", composed_pair(p), "UNKNOWN_BUDGET_CAP")

p = pair(); p["candidate"]["budget"]["external_cost_eur"] = 0.01
record("budget_nonzero_preserves_block", composed_pair(p), "BLOCK_NONZERO_EXTERNAL_COST")

p = pair(); p["candidate"]["total"]["external_cost_eur"] = False
record("total_boolean_false_rejected_by_full_source", composed_pair(p), "UNKNOWN_TOTAL_MEASURE")

for field, value in [
    ("verdict", ["PASS"]), ("verdict", {"value": "PASS"}),
    ("oracle_kind", ["deterministic_test"]), ("oracle_kind", {"value": "deterministic_test"}),
]:
    p = pair(); p["candidate"]["quality"][field] = value
    try:
        check_pair(copy.deepcopy(p))
        raise AssertionError(f"source unexpectedly did not raise for {field}={value!r}")
    except TypeError:
        pass
    record(f"unhashable_{field}_fail_closed", composed_pair(p), "UNKNOWN_INDEPENDENT_QUALITY_ORACLE")

p = pair(); p["candidate"]["quality"]["receipt_sha256"] = "bad"
record("receipt_hash_invalid_delegates_to_full_source", composed_pair(p), "UNKNOWN_INDEPENDENT_QUALITY_ORACLE")

p = pair(); p["candidate"]["total"]["human_ms"] += 1
record("full_arithmetic_mismatch_preserved", composed_pair(p), "BLOCK_LEDGER_ARITHMETIC_MISMATCH")

p = pair(); p["candidate"]["budget"]["human_ms"] += 1
record("full_equal_budget_pairing_preserved", composed_pair(p), "UNKNOWN_NOT_EQUAL_BUDGET")

p = pair(); p["candidate"]["model_sha256"] = h("9")
record("full_identity_pairing_preserved", composed_pair(p), "UNKNOWN_NOT_PAIRED_ABLATION")

p = pair(); del p["candidate"]["components"]["routing"]
record("full_component_completeness_preserved", composed_pair(p), "UNKNOWN_COST_COMPONENTS_INCOMPLETE")

p = pair(); p["candidate"]["components"]["generation"]["external_cost_eur"] = -0.01
record("full_component_cost_domain_preserved", composed_pair(p), "UNKNOWN_COMPONENT_COST")

p = pair(); p["candidate"]["global_score"] = 0.99
record("full_no_compensatory_score_preserved", composed_pair(p), "UNKNOWN_GLOBAL_COMPENSATORY_SCORE")

p = pair(); p["baseline"]["quality"]["verdict"] = []
record("baseline_unhashable_verdict_fail_closed", composed_pair(p), "UNKNOWN_INDEPENDENT_QUALITY_ORACLE")

p = pair(); p["candidate"]["components"]["retries"]["attempted"] = False
p["candidate"]["components"]["retries"]["cpu_ms"] = 1
record("unattempted_component_cost_preserved", composed_pair(p), "BLOCK_UNATTEMPTED_COMPONENT_HAS_COST")

p = pair(); p["candidate"]["network_calls"] = 1
record("network_prohibition_preserved", composed_pair(p), "BLOCK_PROHIBITED_FALLBACK_OR_NETWORK")

record("malformed_pair_shape_unknown", composed_pair({"baseline": make_run("baseline")}), "UNKNOWN_PAIR_SHAPE")

print("SOURCE_BLOB=5747a1a26a902e3fed55b94579002261f622943b")
print("METHOD=full_make_run_check_run_check_pair_bodies_copied_from_exact_source_blob")
print(f"TESTS={len(tests)}/{len(tests)} PASS")
for name, result in tests:
    print(f"{name}={result}")
print("FULL_SOURCE_CHECK_PAIR_DELEGATION=PASS")
print("MODEL_RUNTIME_PRODUCT_CODE=NOT_EXERCISED")
print("C2=STOP_NON_EXECUTED")
print("QUALIFICATION=UNKNOWN")
