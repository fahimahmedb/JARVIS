from fractions import Fraction
from hashlib import sha1, sha256
from json import dumps, loads
from math import isclose, isfinite
from pathlib import Path
from statistics import mean


ROOT = Path(__file__).resolve().parent
pre_bytes = (ROOT / "PRE_REGISTERED.json").read_bytes()
pre_sha256 = sha256(pre_bytes).hexdigest()
pre_git_blob = sha1(b"blob " + str(len(pre_bytes)).encode("ascii") + b"\0" + pre_bytes).hexdigest()
pre = loads(pre_bytes.decode("utf-8"))
calibration_source = (ROOT / "calibration_source.py").read_bytes()
require_source = (ROOT / "require_source.py").read_bytes()
pool_source = (ROOT / "pool_metrics.py").read_bytes()
calibration_sha = sha256(calibration_source).hexdigest()
require_sha = sha256(require_source).hexdigest()
pool_sha = sha256(pool_source).hexdigest()

EXPECTED_PRE_SHA256 = "cbe5502dfae50680499cbbc2464386439833c038cb759d7dfde474e2ac32137f"
EXPECTED_PRE_GIT_BLOB = "6c160eaf335b277fb09bd0c939aed37496c2cbb0"
EXPECTED_POOL_SHA256 = "42adfbc4053fa81da05785ef4ec20e7146d042c243490c4bb02d049d4c1406b1"
assert pre_sha256 == EXPECTED_PRE_SHA256, (pre_sha256, EXPECTED_PRE_SHA256)
assert pre_git_blob == EXPECTED_PRE_GIT_BLOB, (pre_git_blob, EXPECTED_PRE_GIT_BLOB)
assert pre["status"] == "PRE_REGISTERED_NOT_RUN"
assert calibration_sha == pre["source_pins"]["calibration_function_sha256"]
assert require_sha == pre["source_pins"]["require_function_sha256"]
assert pool_sha == EXPECTED_POOL_SHA256

namespace = {"mean": mean, "isfinite": isfinite}
exec(compile(require_source.decode("utf-8"), "pinned:strategy.require", "exec"), namespace)
exec(compile(calibration_source.decode("utf-8"), "pinned:evaluation.calibration", "exec"), namespace)
exec(compile(pool_source.decode("utf-8"), "candidate:pool_metrics", "exec"), namespace)
calibration = namespace["calibration"]
pool_metrics = namespace["pool_metrics"]


def make_rows(n, answered, correct, p_answered=0.8, p_abstain=0.2):
    if not (0 <= correct <= answered <= n):
        raise ValueError("invalid row fixture")
    return tuple(
        [(p_answered, True, True)] * correct
        + [(p_answered, False, True)] * (answered - correct)
        + [(p_abstain, False, True)] * (n - answered)
    )


def exact_stats(origin, rows, threshold=0.7):
    brier_sum = sum(
        ((Fraction(str(p)) - int(correct)) ** 2 for p, correct, _ in rows),
        Fraction(0, 1),
    )
    answered = sum(p >= threshold for p, _, _ in rows)
    errors = sum(p >= threshold and not correct for p, correct, _ in rows)
    return (origin, len(rows), brier_sum, answered, errors)


def frac_pair(value):
    return None if value is None else [value.numerator, value.denominator]


def close(actual, expected):
    return isclose(float(actual), float(expected), rel_tol=0.0, abs_tol=1e-12)


thresholds = (0.7,)
A = make_rows(900, 810, 729)
B = make_rows(100, 20, 10)
POOL = A + B
A_metric = calibration(A, thresholds)
B_metric = calibration(B, thresholds)
POOL_metric = calibration(POOL, thresholds)
A_curve = A_metric["curve"][0]
B_curve = B_metric["curve"][0]
POOL_curve = POOL_metric["curve"][0]

A_stats = exact_stats("A", A)
B_stats = exact_stats("B", B)
summary = pool_metrics((A_stats, B_stats))

population_weights = {"A": Fraction(9, 10), "B": Fraction(1, 10)}
naive_population_risk = population_weights["A"] * Fraction(1, 10) + population_weights["B"] * Fraction(1, 2)
naive_answered_brier = Fraction(810, 830) * Fraction(47, 500) + Fraction(20, 830) * Fraction(1, 10)

# Negative control: same conditional risks, equal 50% coverage in both origins.
A_equal = make_rows(900, 450, 405)
B_equal = make_rows(100, 50, 25)
EQ_pool_metric = calibration(A_equal + B_equal, thresholds)["curve"][0]
EQ_A_metric = calibration(A_equal, thresholds)["curve"][0]
EQ_B_metric = calibration(B_equal, thresholds)["curve"][0]
EQ_naive_population_risk = population_weights["A"] * Fraction(1, 10) + population_weights["B"] * Fraction(1, 2)

# Permutation control: source function and candidate aggregator should be order-invariant.
A_rev_metric = calibration(tuple(reversed(A)), thresholds)
B_rev_metric = calibration(tuple(reversed(B)), thresholds)
POOL_rev_metric = calibration(tuple(reversed(POOL)), thresholds)
summary_rev = pool_metrics((B_stats, A_stats))

# Zero-answer control: per-origin and pooled conditional risk remain UNKNOWN, never zero.
zero_summary = pool_metrics((
    ("A", 10, Fraction(1, 5), 0, 0),
    ("B", 5, Fraction(1, 10), 0, 0),
))

passed = []
def check(name, condition):
    if not condition:
        raise AssertionError(f"FAILED: {name}")
    passed.append(name)

check("preregistration_blob_and_sha256", pre_git_blob == EXPECTED_PRE_GIT_BLOB and pre_sha256 == EXPECTED_PRE_SHA256)
check("pinned_calibration_and_require_source_hashes", calibration_sha == pre["source_pins"]["calibration_function_sha256"] and require_sha == pre["source_pins"]["require_function_sha256"])
check("candidate_pool_helper_hash", pool_sha == EXPECTED_POOL_SHA256)
check("origin_A_exact_source_metrics", close(A_metric["brier"], Fraction(47, 500)) and close(A_curve["risk"], Fraction(1, 10)) and close(A_curve["coverage"], Fraction(9, 10)))
check("origin_B_exact_source_metrics", close(B_metric["brier"], Fraction(1, 10)) and close(B_curve["risk"], Fraction(1, 2)) and close(B_curve["coverage"], Fraction(1, 5)))
check("pooled_exact_source_metrics", close(POOL_metric["brier"], Fraction(473, 5000)) and close(POOL_curve["risk"], Fraction(91, 830)) and close(POOL_curve["coverage"], Fraction(83, 100)))
check("candidate_helper_matches_exact_source_pool", summary["brier"] == Fraction(473, 5000) and summary["risk"] == Fraction(91, 830) and summary["coverage"] == Fraction(83, 100))
check("population_weights_are_correct_for_brier", close(Fraction(9, 10) * Fraction(47, 500) + Fraction(1, 10) * Fraction(1, 10), POOL_metric["brier"]))
check("population_weights_are_correct_for_coverage", close(Fraction(9, 10) * Fraction(9, 10) + Fraction(1, 10) * Fraction(1, 5), POOL_curve["coverage"]))
check("answered_weights_are_correct_for_conditional_risk", close(Fraction(81, 83) * Fraction(1, 10) + Fraction(2, 83) * Fraction(1, 2), POOL_curve["risk"]))
check("naive_population_weighted_risk_is_wrong", naive_population_risk == Fraction(7, 50) and naive_population_risk - Fraction(91, 830) == Fraction(63, 2075) and float(naive_population_risk - Fraction(91, 830)) >= 0.02)
check("answered_weighted_brier_is_wrong", naive_answered_brier == Fraction(3907, 41500) and Fraction(473, 5000) - naive_answered_brier == Fraction(189, 415000) and float(Fraction(189, 415000)) >= 0.0004)
check("equal_coverage_negative_control", close(EQ_pool_metric["risk"], EQ_naive_population_risk) and close(EQ_A_metric["coverage"], EQ_B_metric["coverage"]))
check("candidate_helper_permutation_invariance", summary["brier"] == summary_rev["brier"] and summary["coverage"] == summary_rev["coverage"] and summary["risk"] == summary_rev["risk"])
check("source_function_permutation_invariance", A_metric == A_rev_metric and B_metric == B_rev_metric and POOL_metric == POOL_rev_metric)
check("zero_answered_returns_unknown", zero_summary["risk"] is None and zero_summary["by_origin"]["A"]["risk"] is None and zero_summary["by_origin"]["B"]["risk"] is None)

invalid_cases = [
    lambda: pool_metrics([A_stats, B_stats]),
    lambda: pool_metrics((A_stats, A_stats)),
    lambda: pool_metrics((("bad", 10, Fraction(1, 10), 11, 0),)),
    lambda: pool_metrics((("bad", 10, Fraction(1, 10), 5, 6),)),
]
for index, case in enumerate(invalid_cases):
    try:
        case()
    except ValueError:
        passed.append(f"invalid_candidate_input_{index + 1}_rejected")
    else:
        raise AssertionError(f"invalid candidate input {index + 1} accepted")

try:
    calibration(list(A), thresholds)
except ValueError:
    passed.append("source_rejects_non_tuple_rows")
else:
    raise AssertionError("source accepted non-tuple rows")

try:
    calibration(((0.8, True, False),), thresholds)
except ValueError:
    passed.append("source_rejects_correct_unanswerable_row")
else:
    raise AssertionError("source accepted correct but unanswerable row")

results = {
    "verdict": "PASS_SCOPE_METRIC_SPECIFIC_DENOMINATORS_REQUIRED",
    "hypotheses": {"H0_single_population_weight_vector": "REFUTED_FOR_CONDITIONAL_RISK", "H1_metric_denominators_differ": "SUPPORTED"},
    "pre_registration": {"git_blob": pre_git_blob, "sha256": pre_sha256, "status_before_run": pre["status"]},
    "source": {
        "snapshot": pre["source_pins"]["astra_snapshot"],
        "evaluation_py_blob": pre["source_pins"]["evaluation_py_blob"],
        "calibration_function_sha256": calibration_sha,
        "strategy_py_blob": pre["source_pins"]["strategy_py_blob"],
        "require_function_sha256": require_sha,
        "candidate_pool_helper_sha256": pool_sha,
    },
    "fixture": {
        "A": {"n": 900, "answered": 810, "correct_answered": 729, "errors_answered": 81, "brier": frac_pair(summary["by_origin"]["A"]["brier"]), "coverage": frac_pair(summary["by_origin"]["A"]["coverage"]), "risk": frac_pair(summary["by_origin"]["A"]["risk"])},
        "B": {"n": 100, "answered": 20, "correct_answered": 10, "errors_answered": 10, "brier": frac_pair(summary["by_origin"]["B"]["brier"]), "coverage": frac_pair(summary["by_origin"]["B"]["coverage"]), "risk": frac_pair(summary["by_origin"]["B"]["risk"])},
    },
    "pooled": {
        "n": summary["n"], "answered": summary["answered"], "errors": summary["errors"],
        "brier": frac_pair(summary["brier"]), "coverage": frac_pair(summary["coverage"]), "risk": frac_pair(summary["risk"]),
        "exact_source_brier": POOL_metric["brier"], "exact_source_coverage": POOL_curve["coverage"], "exact_source_risk": POOL_curve["risk"],
    },
    "naive_aggregation": {
        "population_weighted_risk": frac_pair(naive_population_risk), "pooled_risk": frac_pair(Fraction(91, 830)),
        "risk_overstatement": frac_pair(naive_population_risk - Fraction(91, 830)),
        "answered_weighted_brier": frac_pair(naive_answered_brier), "pooled_brier": frac_pair(Fraction(473, 5000)),
        "brier_understatement": frac_pair(Fraction(473, 5000) - naive_answered_brier),
    },
    "equal_coverage_negative_control": {
        "A_coverage": EQ_A_metric["coverage"], "B_coverage": EQ_B_metric["coverage"],
        "pooled_risk": EQ_pool_metric["risk"], "population_weighted_risk": frac_pair(EQ_naive_population_risk),
        "matches": close(EQ_pool_metric["risk"], EQ_naive_population_risk),
    },
    "tests": {"passed": len(passed), "failed": 0, "names": passed},
    "decision": {
        "minimal_candidate": "Brier and coverage use all-assigned denominator N; conditional risk uses answered denominator; pool raw rows and call calibration once or pool exact sufficient statistics with metric-specific denominators",
        "candidate_helper_only": True, "source_change": False, "integration": False, "promotion": False,
    },
    "limits": [
        "synthetic rows only; no model, real corpus, real holdout, Oracle, Quant, runtime, scheduler, service, or project integration",
        "source calibration fragment is pinned and executed, not a full package import or current-main product test",
        "candidate helper is evidence-only and does not establish origin identity, source independence, or production caller behavior",
        "no threshold, policy, schema, product code, permission, cost, STOP, or activation changed",
    ],
    "execution_authorized": False,
    "promotion": False,
}

(ROOT / "RESULTS.json").write_text(dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(dumps(results, indent=2, sort_keys=True))
