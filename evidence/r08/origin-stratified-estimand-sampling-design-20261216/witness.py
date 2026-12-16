from fractions import Fraction
from hashlib import sha1, sha256
from json import dumps, loads
from math import comb, sqrt
from pathlib import Path
import platform

ROOT = Path(__file__).resolve().parent
pre_bytes = (ROOT / "PRE_REGISTERED.json").read_bytes()
pre_sha256 = sha256(pre_bytes).hexdigest()
pre_git_blob = sha1(b"blob " + str(len(pre_bytes)).encode("ascii") + b"\0" + pre_bytes).hexdigest()
pre = loads(pre_bytes.decode("utf-8"))

EXPECTED_PRE_SHA256 = "2a106d8daee1496076f6f2e5f43c07ca32ff5a5c811a61c0c10c8d9cca82073f"
EXPECTED_PRE_GIT_BLOB = "e205d18061d6746c37a8ed56dc226c554bf70bbc"
assert pre_sha256 == EXPECTED_PRE_SHA256, (pre_sha256, EXPECTED_PRE_SHA256)
assert pre_git_blob == EXPECTED_PRE_GIT_BLOB, (pre_git_blob, EXPECTED_PRE_GIT_BLOB)
assert pre["status"] == "PRE_REGISTERED_NOT_RUN"

pop = pre["population"]
N = {h: int(pop[h]["N"]) for h in ("A", "B")}
K = {h: int(pop[h]["errors"]) for h in ("A", "B")}
P = {h: Fraction(K[h], N[h]) for h in ("A", "B")}
N_total = sum(N.values())
K_total = sum(K.values())
W = {h: Fraction(*pre["target_weights"][h]) for h in ("A", "B")}
true_risk = Fraction(K_total, N_total)


def summarize(design):
    n = {h: int(design["n"][h]) for h in ("A", "B")}
    errors = {h: int(design["errors"][h]) for h in ("A", "B")}
    sample_n = sum(n.values())
    sample_errors = sum(errors.values())
    raw = Fraction(sample_errors, sample_n) if sample_n else None
    if any(n[h] == 0 and W[h] > 0 for h in ("A", "B")):
        weighted = None
    else:
        weighted = sum((W[h] * Fraction(errors[h], n[h]) for h in ("A", "B")), Fraction(0, 1))
    allocation_weights = {h: Fraction(n[h], sample_n) if sample_n else None for h in ("A", "B")}
    return {
        "n": n,
        "errors": errors,
        "sample_n": sample_n,
        "sample_errors": sample_errors,
        "raw": raw,
        "weighted": weighted,
        "allocation_weights": allocation_weights,
        "budget_remaining": int(pre["budget"]) - sample_n,
    }


def fraction_pair(value):
    if value is None:
        return None
    return [value.numerator, value.denominator]


def fraction_decimal(value, digits=12):
    if value is None:
        return None
    return round(float(value), digits)


D = {name: summarize(design) for name, design in pre["designs"].items()}

# Exact expectation and variance under independent SRS without replacement in each stratum.
srs_n = {h: int(pre["srs"]["n"][h]) for h in ("A", "B")}
srs_expected = sum((W[h] * P[h] for h in ("A", "B")), Fraction(0, 1))
srs_variance = sum((
    W[h] ** 2 * P[h] * (1 - P[h]) * Fraction(N[h] - srs_n[h], srs_n[h] * (N[h] - 1))
    for h in ("A", "B")
), Fraction(0, 1))

# Probability under SRS(B, n=50) of including all 30 errors and 20 of the 30 successes.
prob_all_B_errors = Fraction(comb(K["B"], K["B"]) * comb(N["B"] - K["B"], srs_n["B"] - K["B"]), comb(N["B"], srs_n["B"]))

# Frozen design arithmetic.
alt = D["proportional_alternating"]
sorted_order = D["proportional_outcome_ordered"]
b_census = D["B_census_oversampled"]
a_only = D["A_only"]

passed = []
def check(name, condition):
    if not condition:
        raise AssertionError(f"FAILED: {name}")
    passed.append(name)

check("preregistration_blob_and_sha256", pre_git_blob == EXPECTED_PRE_GIT_BLOB and pre_sha256 == EXPECTED_PRE_SHA256)
check("population_finite_oracle", N_total == 600 and K_total == 84 and true_risk == Fraction(7, 50) and P == {"A": Fraction(1, 10), "B": Fraction(1, 2)})
check("same_quota_different_within_origin_order", alt["n"] == sorted_order["n"] == {"A": 450, "B": 50} and alt["weighted"] == Fraction(7, 50) and sorted_order["weighted"] == Fraction(3, 20) and sorted_order["weighted"] - alt["weighted"] == Fraction(1, 100))
check("b_census_allocation_weights_differ_from_target", b_census["allocation_weights"] == {"A": Fraction(22, 25), "B": Fraction(3, 25)} and W == {"A": Fraction(9, 10), "B": Fraction(1, 10)})
check("b_census_raw_vs_target_weighted", b_census["raw"] == Fraction(37, 250) and b_census["weighted"] == Fraction(7, 50) and b_census["raw"] - b_census["weighted"] == Fraction(1, 125))
check("uncovered_origin_is_unknown", a_only["raw"] == Fraction(1, 10) and a_only["weighted"] is None)
check("srs_weighted_expectation_unbiased", srs_expected == true_risk == Fraction(7, 50))
check("srs_finite_population_variance_positive", srs_variance > 0)
check("outcome_ordered_extreme_under_srs_is_rare", prob_all_B_errors < Fraction(1, 1000))
check("all_designs_respect_fixed_budget", all(D[name]["sample_n"] <= pre["budget"] and D[name]["budget_remaining"] >= 0 for name in D))
check("budgeted_designs_have_exact_500_or_less", all(D[name]["sample_n"] == sum(D[name]["n"].values()) for name in D))
check("no_execution_authority_or_promotion", pre["execution_authorized"] is False and pre["promotion"] is False)

results = {
    "verdict": "PASS_SCOPE_WITHIN_ORIGIN_ORDER_CAN_BIAS_STRATIFIED_ESTIMAND",
    "hypotheses": {
        "H0_sufficiency_of_quotas_and_target_weights": "REFUTED_IN_THIS_FINITE_FIXTURE",
        "H1_within_origin_selection_design_matters": "SUPPORTED_IN_THIS_FINITE_FIXTURE",
    },
    "pre_registration": {
        "git_blob": pre_git_blob,
        "sha256": pre_sha256,
        "bytes": len(pre_bytes),
        "status_before_run": pre["status"],
    },
    "source_pins": pre["source_pins"],
    "runtime": {"python": platform.python_version(), "platform": "Linux", "execution": "exact rational arithmetic; no Monte Carlo"},
    "population": {
        "N": N,
        "errors": K,
        "risk_by_origin": {h: fraction_pair(P[h]) for h in P},
        "target_weights": {h: fraction_pair(W[h]) for h in W},
        "total_N": N_total,
        "total_errors": K_total,
        "target_risk": fraction_pair(true_risk),
        "target_risk_decimal": fraction_decimal(true_risk),
    },
    "designs": {
        name: {
            "n": D[name]["n"],
            "errors": D[name]["errors"],
            "sample_n": D[name]["sample_n"],
            "raw_estimate": fraction_pair(D[name]["raw"]),
            "raw_estimate_decimal": fraction_decimal(D[name]["raw"]),
            "target_weighted_estimate": fraction_pair(D[name]["weighted"]),
            "target_weighted_estimate_decimal": fraction_decimal(D[name]["weighted"]),
            "allocation_weights": {h: fraction_pair(D[name]["allocation_weights"][h]) for h in D[name]["allocation_weights"]},
            "budget_remaining": D[name]["budget_remaining"],
        }
        for name in D
    },
    "srs_stratified": {
        "n": srs_n,
        "expected_errors": {h: fraction_pair(Fraction(srs_n[h]) * P[h]) for h in srs_n},
        "expected_target_weighted_estimate": fraction_pair(srs_expected),
        "variance_exact": fraction_pair(srs_variance),
        "variance_decimal": fraction_decimal(srs_variance, 15),
        "standard_error_decimal": round(sqrt(float(srs_variance)), 12),
        "probability_B_sample_contains_all_30_errors": fraction_pair(prob_all_B_errors),
        "probability_B_sample_contains_all_30_errors_decimal": fraction_decimal(prob_all_B_errors, 12),
    },
    "finding": {
        "same_quota_weighted_estimate_delta": fraction_pair(sorted_order["weighted"] - alt["weighted"]),
        "oversampled_raw_minus_target_weighted": fraction_pair(b_census["raw"] - b_census["weighted"]),
        "A_only_target_estimate": "UNKNOWN_NO_B_COVERAGE",
        "interpretation": "target population weights and sample allocation weights are distinct; fixed quotas do not correct outcome-correlated within-origin selection",
    },
    "tests": {"passed": len(passed), "failed": 0, "names": passed},
    "decision": {
        "minimal_candidate_requirement": "report target estimand weights, per-origin allocation quotas, and within-origin selection/inclusion mechanism separately; report raw and weighted estimates with uncertainty; no target stratum coverage means UNKNOWN",
        "allocation_policy_selected": False,
        "schema_or_product_change": False,
        "promotion": False,
    },
    "limits": [
        "synthetic finite population only; non-confirmatory and not a real calibration estimate",
        "deterministic outcome-ordered prefix is a counterexample, not evidence that a production caller uses this ordering",
        "SRS expectation/variance are design-based calculations, not an executed random sample",
        "no model, real corpus, real holdout, Oracle, Quant, runtime, scheduler, service, or project integration",
        "no allocation policy, quota, threshold, schema, product code, permission, cost, STOP, or activation changed",
    ],
    "execution_authorized": False,
    "promotion": False,
}

(ROOT / "RESULTS.json").write_text(dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8")
print(dumps(results, indent=2, sort_keys=True))
