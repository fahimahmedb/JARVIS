import hashlib
import json
import platform
from pathlib import Path

pre_bytes = Path("PRE_REGISTERED.json").read_bytes()
pre_sha256 = hashlib.sha256(pre_bytes).hexdigest()
pre_git_blob = hashlib.sha1(b"blob " + str(len(pre_bytes)).encode() + b"\0" + pre_bytes).hexdigest()
pre = json.loads(pre_bytes.decode("utf-8"))

helpers_source = '''def require(condition, reason="unrepresentable"):
    if not condition:
        raise ValueError(reason)


def natural(x):
    return type(x) is int and 0 <= x <= 10**9


def label(x):
    return type(x) is str and 0 < len(x) <= 256 and bool(x.strip())
'''

fits_source = '''def fits(remaining, reserve, cost):
    """Tokens, calls, wall ms, all inclusive of coordination. No implied conversion."""
    require(
        all(
            type(v) is tuple and len(v) == 3 and all(map(natural, v))
            for v in (remaining, reserve, cost)
        )
    )
    return all(r >= s + c for r, s, c in zip(remaining, reserve, cost))
'''

route_source = '''def route(
    stage,
    costs,
    remaining,
    reserve,
    *,
    running,
    current,
    seen,
    signature,
    benefit_floor=None,
    cost_ceiling=None,
):
    """Single advisory next method, from observed controller signals. 'seen' is
    native history of (goal, evidence, candidate, method) digests. Cost/benefit
    comparison is only for optional extra compute in the same utility unit."""
    if running is False:
        return "STOP"
    if running is not True or current is not True:
        return "UNKNOWN"
    fixed = {
        "verified": "KEEP",
        "ambiguous_material": "CLARIFY",
        "irreversible": "HUMAN",
        "conflict": "VERIFY",
        "missing": "SEARCH",
        "exact": "SOLVE",
        "decomposable": "DECOMPOSE",
        "linguistic": "DIRECT",
        "tool": "TOOL",
        "repairable": "REVISE",
        "rival_predictions": "DISCRIMINATE",
        "exploration": "EXPLORE",
    }
    method = fixed.get(stage)
    if method is None:
        return "UNKNOWN"
    if method in ("KEEP", "CLARIFY", "HUMAN"):
        return method
    if not label(signature) or type(seen) not in (tuple, frozenset):
        return "UNKNOWN"
    if signature in seen:
        return "NO_PROGRESS"
    if method in ("REVISE", "EXPLORE", "DECOMPOSE"):
        if not natural(benefit_floor) or not natural(cost_ceiling) or benefit_floor <= cost_ceiling:
            return "ABSTAIN"
    if method not in costs or not fits(remaining, reserve, costs[method]):
        return "BLOCK"
    return method
'''

fragments = {
    "strategy.require_natural_label": helpers_source,
    "reasoning.fits": fits_source,
    "reasoning.route": route_source,
}
for name, source in fragments.items():
    actual = hashlib.sha256(source.encode("utf-8")).hexdigest()
    assert actual == pre["source_fragment_sha256"][name], (name, actual, pre["source_fragment_sha256"][name])

namespace = {}
exec(helpers_source, namespace)
exec(fits_source, namespace)
exec(route_source, namespace)
route = namespace["route"]

fixture = pre["fixture"]
route_cfg = pre["route"]
A_n = fixture["candidate_counts"]["A"]
B_n = fixture["candidate_counts"]["B"]
A = [{"id": f"A{i:04d}", "origin": "A", "correct": (i % 10 != 9)} for i in range(A_n)]
B = [{"id": f"B{i:04d}", "origin": "B", "correct": (i % 2 == 0)} for i in range(B_n)]
assert sum(c["correct"] for c in A) == fixture["success_counts"]["A"]
assert sum(c["correct"] for c in B) == fixture["success_counts"]["B"]

A_FIRST = A + B
B_FIRST = B + A
INTERLEAVED = []
for i in range(B_n):
    INTERLEAVED.extend(A[i * 9:(i + 1) * 9])
    INTERLEAVED.append(B[i])
orders = {
    "A_FIRST": A_FIRST,
    "B_FIRST": B_FIRST,
    "INTERLEAVED_9A_1B": INTERLEAVED,
}

COSTS = {k: tuple(v) for k, v in route_cfg["costs"].items()}
INITIAL = tuple(route_cfg["budget"])
RESERVE = tuple(route_cfg["reserve"])


def run_order(order):
    remaining = INITIAL
    selected = []
    blocked = []
    for case in order:
        decision = route(
            route_cfg["stage"], COSTS, remaining, RESERVE,
            running=route_cfg["running"], current=route_cfg["current"], seen=(), signature=case["id"],
            benefit_floor=route_cfg["benefit_floor"], cost_ceiling=route_cfg["cost_ceiling"],
        )
        if decision == "EXPLORE":
            selected.append(case)
            remaining = tuple(r - c for r, c in zip(remaining, COSTS["EXPLORE"]))
        elif decision == "BLOCK":
            blocked.append(case)
        else:
            raise AssertionError(f"unexpected decision {decision!r} for {case['id']}")
    by_origin = lambda items: {o: sum(c["origin"] == o for c in items) for o in ("A", "B")}
    errors = sum(not c["correct"] for c in selected)
    risk_by_origin = {}
    for origin in ("A", "B"):
        rows = [c for c in selected if c["origin"] == origin]
        risk_by_origin[origin] = (sum(not c["correct"] for c in rows) / len(rows)) if rows else None
    return {
        "explore": by_origin(selected),
        "block": by_origin(blocked),
        "selected_n": len(selected),
        "blocked_n": len(blocked),
        "selected_errors": errors,
        "selected_risk": errors / len(selected),
        "selected_risk_by_origin": risk_by_origin,
        "budget_spent": tuple(i - r for i, r in zip(INITIAL, remaining)),
        "budget_remaining": remaining,
    }

observed = {name: run_order(orders[name]) for name in pre["orders"]}

# Ten named test groups: the expected values come from the frozen JSON, not from post-run edits.
test_groups = []
def group(name, condition):
    if not condition:
        raise AssertionError(f"test group failed: {name}")
    test_groups.append(name)

expected_pre_blob = "4376b24adbe1137a62bdc3562bfd81dc037b60a9"
expected_pre_sha256 = "27b75dae516a22a5e45c7e8c5432ee9f4fb4cf2e1b3fcb2ff5988c81629fea57"
group("frozen_preregistration_identity", pre_git_blob == expected_pre_blob and pre_sha256 == expected_pre_sha256 and pre["status"] == "PRE_REGISTERED_NOT_RUN")
group("source_fragment_pins", all(hashlib.sha256(v.encode()).hexdigest() == pre["source_fragment_sha256"][k] for k, v in fragments.items()))
all_ids = [c["id"] for c in A_FIRST]
group("same_unique_case_set", len(all_ids) == 600 and len(set(all_ids)) == 600 and all({c["id"] for c in orders[k]} == set(all_ids) for k in orders))
for order_name in pre["orders"]:
    actual = observed[order_name]
    exp = pre["expected"][order_name]
    group(f"{order_name}_allocation_and_risk", actual["explore"] == exp["explore"] and actual["block"] == exp["block"] and abs(actual["selected_risk"] - exp["selected_risk"]) < 1e-12 and actual["selected_n"] == 500 and actual["blocked_n"] == 100)
group("budget_conservation", all(observed[k]["budget_spent"] == INITIAL and observed[k]["budget_remaining"] == (0, 0, 0) for k in observed))
full_errors = sum(not c["correct"] for c in A + B)
full_risk = full_errors / (A_n + B_n)
risk_A = sum(not c["correct"] for c in A) / A_n
risk_B = sum(not c["correct"] for c in B) / B_n
full_expected = pre["full_pool"]
group("full_pool_oracle", full_errors == 84 and abs(full_risk - full_expected["risk"]) < 1e-12 and abs(risk_A - full_expected["risk_by_origin"]["A"]) < 1e-12 and abs(risk_B - full_expected["risk_by_origin"]["B"]) < 1e-12)
group("origin_allocation_order_dependence", len({observed[k]["explore"]["B"] for k in observed}) == 3)
group("selected_risk_order_dependence", len({round(observed[k]["selected_risk"], 12) for k in observed}) == 3)

results = {
    "verdict": "PASS_SCOPE_SYNTHETIC_ORDER_DEPENDENCE_UNDER_OVERSUBSCRIPTION",
    "hypotheses": {
        "H0_order_invariance_under_oversubscription": "REFUTED_IN_THIS_FIXTURE",
        "H1_caller_global_ledger_order_dependence": "SUPPORTED_IN_THIS_FIXTURE",
    },
    "pre_registered_json": {
        "git_blob": pre_git_blob,
        "sha256": pre_sha256,
        "bytes": len(pre_bytes),
        "status": pre["status"],
    },
    "source_snapshot": pre["source_snapshot"],
    "source_blobs": pre["source_blobs"],
    "source_fragment_sha256": pre["source_fragment_sha256"],
    "python_version": platform.python_version(),
    "candidate_counts": fixture["candidate_counts"],
    "success_counts": fixture["success_counts"],
    "orders": observed,
    "full_pool": {"risk": full_risk, "risk_by_origin": {"A": risk_A, "B": risk_B}},
    "test_groups": {"passed": len(test_groups), "failed": 0, "names": test_groups},
    "execution_authorized": False,
    "promotion": False,
    "limits": [
        "synthetic fixed fixture only; not confirmatory and not a real calibration estimate",
        "caller-side sequential budget ledger; route() itself does not mutate or own the budget",
        "route() receives no origin_id; no origin-aware allocation is implemented",
        "no model, real data, Oracle, Quant, runtime, project integration, or exploration execution",
    ],
}
with open("RESULTS.json", "w", encoding="utf-8", newline="\n") as f:
    json.dump(results, f, indent=2, sort_keys=True)
    f.write("\n")
print(json.dumps(results, indent=2, sort_keys=True))
