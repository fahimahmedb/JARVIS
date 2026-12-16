from fractions import Fraction
from itertools import combinations_with_replacement
import json
import platform
import sys
import unittest


def _pair_key(left, right):
    return tuple(sorted((left, right)))


def summarize_stratified_binary_risk(target_weights, population_sizes, observations, pairwise_inclusion):
    """Arithmetic-only HT reporting candidate; supplied probabilities are not authenticated."""
    if type(target_weights) is not dict or type(population_sizes) is not dict:
        raise ValueError("weights and population sizes must be dictionaries")
    if set(target_weights) != set(population_sizes) or not target_weights:
        raise ValueError("target strata must match population-size strata")

    for origin in target_weights:
        if type(origin) is not str or not origin:
            raise ValueError("origin identifiers must be non-empty strings")
        weight = target_weights[origin]
        size = population_sizes[origin]
        if type(weight) is not Fraction or weight <= 0:
            raise ValueError("target weights must be positive exact Fractions")
        if type(size) is not int or size <= 0:
            raise ValueError("population sizes must be positive integers")
    if sum(target_weights.values(), Fraction(0, 1)) != Fraction(1, 1):
        raise ValueError("target weights must sum exactly to one")

    if type(observations) not in (list, tuple) or not observations:
        raise ValueError("observations must be a non-empty list or tuple")

    normalized = []
    seen = set()
    for item in observations:
        if type(item) is not tuple or len(item) != 4:
            raise ValueError("each observation must be (unit_id, origin_id, outcome, pi)")
        unit_id, origin, outcome, pi = item
        if type(unit_id) is not str or not unit_id or unit_id in seen:
            raise ValueError("unit identifiers must be unique non-empty strings")
        if type(origin) is not str or not origin or origin not in target_weights:
            raise ValueError("observation origin is outside the target estimand")
        if type(outcome) is not int or outcome not in (0, 1):
            raise ValueError("binary outcome must be integer 0 or 1, not bool")
        if pi is not None and (type(pi) is not Fraction or not (0 < pi <= 1)):
            raise ValueError("first-order inclusion probability must be an exact Fraction in (0, 1]")
        seen.add(unit_id)
        normalized.append((unit_id, origin, outcome, pi))

    counts = {origin: 0 for origin in sorted(target_weights)}
    outcomes = {origin: 0 for origin in sorted(target_weights)}
    for _, origin, outcome, _ in normalized:
        counts[origin] += 1
        outcomes[origin] += outcome
    if any(counts[origin] > population_sizes[origin] for origin in counts):
        raise ValueError("sample count cannot exceed target population size")

    raw_by_origin = {
        origin: (Fraction(outcomes[origin], counts[origin]) if counts[origin] else None)
        for origin in sorted(target_weights)
    }
    raw_pooled = Fraction(sum(item[2] for item in normalized), len(normalized))
    allocation = {
        "sample_counts": counts,
        "sample_fractions": {
            origin: Fraction(counts[origin], population_sizes[origin])
            for origin in sorted(target_weights)
        },
    }

    base = {
        "evidence_scope": "ARITHMETIC_ONLY",
        "estimand": {
            "kind": "target-weighted finite-population binary risk",
            "target_weights": {k: target_weights[k] for k in sorted(target_weights)},
            "population_sizes": {k: population_sizes[k] for k in sorted(population_sizes)},
        },
        "allocation": allocation,
        "raw": {"pooled_rate": raw_pooled, "by_origin": raw_by_origin},
        "inclusion": {
            "first_order_complete_for_observed_units": all(item[3] is not None for item in normalized),
            "sample_pairwise_complete": False,
            "probability_source_attested": False,
            "population_pairwise_positivity_attested": False,
            "design_adherence_attested": False,
        },
        "weighted_estimate": None,
        "pairwise_formula_value": None,
        "uncertainty_status": "UNKNOWN",
    }

    if any(counts[origin] == 0 for origin in target_weights):
        base["status"] = "UNKNOWN_NO_TARGET_STRATUM_COVERAGE"
        return base

    if not base["inclusion"]["first_order_complete_for_observed_units"]:
        base["status"] = "UNKNOWN_FIRST_ORDER_INCLUSION_PROBABILITIES"
        return base

    coefficients = {
        unit_id: target_weights[origin] / population_sizes[origin]
        for unit_id, origin, _, _ in normalized
    }
    by_id = {item[0]: item for item in normalized}
    weighted = sum(
        (
            coefficients[unit_id] * outcome / pi
            for unit_id, origin, outcome, pi in normalized
        ),
        Fraction(0, 1),
    )
    base["status"] = "CONDITIONAL_ESTIMATE_ONLY"
    base["weighted_estimate"] = weighted

    if pairwise_inclusion is None:
        base["uncertainty_status"] = "UNKNOWN_PAIRWISE_INCLUSION_PROBABILITIES"
        return base
    if type(pairwise_inclusion) is not dict:
        raise ValueError("pairwise inclusion probabilities must be a dictionary or None")

    pair_map = {}
    for key, value in pairwise_inclusion.items():
        if type(key) is not tuple or len(key) != 2 or any(type(x) is not str for x in key):
            raise ValueError("pairwise keys must be pairs of unit identifiers")
        if key[0] not in seen or key[1] not in seen:
            raise ValueError("pairwise key refers to an unobserved unit")
        canonical = _pair_key(key[0], key[1])
        if canonical in pair_map:
            raise ValueError("duplicate canonical pairwise key")
        pair_map[canonical] = value

    ids = sorted(seen)
    required_pairs = [_pair_key(a, b) for a, b in combinations_with_replacement(ids, 2)]
    if any(pair not in pair_map for pair in required_pairs):
        base["uncertainty_status"] = "UNKNOWN_PAIRWISE_INCLUSION_PROBABILITIES"
        return base

    invalid_pairwise = False
    for left, right in required_pairs:
        pij = pair_map[(left, right)]
        pi_left = by_id[left][3]
        pi_right = by_id[right][3]
        if type(pij) is not Fraction or not (0 < pij <= 1):
            invalid_pairwise = True
            break
        if left == right:
            if pij != pi_left:
                invalid_pairwise = True
                break
        else:
            lower = max(Fraction(0, 1), pi_left + pi_right - 1)
            upper = min(pi_left, pi_right)
            if pij < lower or pij > upper:
                invalid_pairwise = True
                break

    if invalid_pairwise:
        base["uncertainty_status"] = "UNKNOWN_INVALID_PAIRWISE_INCLUSION_PROBABILITIES"
        return base

    formula_value = Fraction(0, 1)
    for left, right in combinations_with_replacement(ids, 2):
        left_item = by_id[left]
        right_item = by_id[right]
        pi_left = left_item[3]
        pi_right = right_item[3]
        pij = pair_map[_pair_key(left, right)]
        left_term = coefficients[left] * left_item[2] / pi_left
        right_term = coefficients[right] * right_item[2] / pi_right
        factor = (pij - pi_left * pi_right) / pij
        term = factor * left_term * right_term
        formula_value += term if left == right else 2 * term

    base["inclusion"]["sample_pairwise_complete"] = True
    base["pairwise_formula_value"] = formula_value
    if formula_value < 0:
        base["uncertainty_status"] = "UNUSABLE_NEGATIVE_PAIRWISE_FORMULA_VALUE"
    else:
        base["uncertainty_status"] = "CONDITIONAL_PAIRWISE_FORMULA_VALUE_NOT_QUALIFIED"
    return base


def _main_fixture():
    weights = {"A": Fraction(1, 2), "B": Fraction(1, 2)}
    sizes = {"A": 4, "B": 2}
    observations = [
        ("A1", "A", 1, Fraction(1, 4)),
        ("A2", "A", 0, Fraction(1, 2)),
        ("B1", "B", 0, Fraction(1, 2)),
    ]
    pairwise = {
        ("A1", "A1"): Fraction(1, 4),
        ("A1", "A2"): Fraction(1, 8),
        ("A1", "B1"): Fraction(1, 8),
        ("A2", "A2"): Fraction(1, 2),
        ("A2", "B1"): Fraction(1, 4),
        ("B1", "B1"): Fraction(1, 2),
    }
    return weights, sizes, observations, pairwise


class ReportingContractTests(unittest.TestCase):
    def test_raw_weighted_and_uncertainty_are_separate(self):
        weights, sizes, observations, pairwise = _main_fixture()
        result = summarize_stratified_binary_risk(weights, sizes, observations, pairwise)
        self.assertEqual(result["status"], "CONDITIONAL_ESTIMATE_ONLY")
        self.assertEqual(result["raw"]["pooled_rate"], Fraction(1, 3))
        self.assertEqual(result["weighted_estimate"], Fraction(1, 2))
        self.assertEqual(result["pairwise_formula_value"], Fraction(3, 16))
        self.assertEqual(result["uncertainty_status"], "CONDITIONAL_PAIRWISE_FORMULA_VALUE_NOT_QUALIFIED")
        self.assertFalse(result["inclusion"]["probability_source_attested"])
        self.assertFalse(result["inclusion"]["population_pairwise_positivity_attested"])
        self.assertFalse(result["inclusion"]["design_adherence_attested"])

    def test_missing_pairwise_keeps_point_estimate_but_not_uncertainty(self):
        weights, sizes, observations, _ = _main_fixture()
        result = summarize_stratified_binary_risk(weights, sizes, observations, None)
        self.assertEqual(result["weighted_estimate"], Fraction(1, 2))
        self.assertIsNone(result["pairwise_formula_value"])
        self.assertEqual(result["uncertainty_status"], "UNKNOWN_PAIRWISE_INCLUSION_PROBABILITIES")

    def test_zero_target_stratum_coverage_is_unknown(self):
        weights, sizes, observations, _ = _main_fixture()
        result = summarize_stratified_binary_risk(weights, sizes, observations[:2], None)
        self.assertEqual(result["status"], "UNKNOWN_NO_TARGET_STRATUM_COVERAGE")
        self.assertIsNone(result["weighted_estimate"])
        self.assertIsNone(result["raw"]["by_origin"]["B"])

    def test_missing_first_order_probability_blocks_weighted_estimate(self):
        weights, sizes, observations, pairwise = _main_fixture()
        observations[0] = ("A1", "A", 1, None)
        result = summarize_stratified_binary_risk(weights, sizes, observations, pairwise)
        self.assertEqual(result["status"], "UNKNOWN_FIRST_ORDER_INCLUSION_PROBABILITIES")
        self.assertIsNone(result["weighted_estimate"])

    def test_invalid_pairwise_probability_blocks_formula_only(self):
        weights, sizes, observations, pairwise = _main_fixture()
        pairwise[("A1", "A2")] = Fraction(1, 2)
        result = summarize_stratified_binary_risk(weights, sizes, observations, pairwise)
        self.assertEqual(result["weighted_estimate"], Fraction(1, 2))
        self.assertIsNone(result["pairwise_formula_value"])
        self.assertEqual(
            result["uncertainty_status"],
            "UNKNOWN_INVALID_PAIRWISE_INCLUSION_PROBABILITIES",
        )

    def test_observation_order_does_not_change_report(self):
        weights, sizes, observations, pairwise = _main_fixture()
        forward = summarize_stratified_binary_risk(weights, sizes, observations, pairwise)
        reverse = summarize_stratified_binary_risk(weights, sizes, list(reversed(observations)), pairwise)
        self.assertEqual(forward, reverse)

    def test_negative_pairwise_formula_is_not_clamped(self):
        weights = {"A": Fraction(1, 2), "B": Fraction(1, 2)}
        sizes = {"A": 1, "B": 1}
        observations = [
            ("A1", "A", 1, Fraction(1, 2)),
            ("B1", "B", 1, Fraction(1, 2)),
        ]
        pairwise = {
            ("A1", "A1"): Fraction(1, 2),
            ("A1", "B1"): Fraction(1, 10),
            ("B1", "B1"): Fraction(1, 2),
        }
        result = summarize_stratified_binary_risk(weights, sizes, observations, pairwise)
        self.assertEqual(result["pairwise_formula_value"], Fraction(-2, 1))
        self.assertEqual(result["uncertainty_status"], "UNUSABLE_NEGATIVE_PAIRWISE_FORMULA_VALUE")

    def test_boolean_outcome_is_rejected(self):
        weights, sizes, observations, pairwise = _main_fixture()
        observations[0] = ("A1", "A", True, Fraction(1, 4))
        with self.assertRaises(ValueError):
            summarize_stratified_binary_risk(weights, sizes, observations, pairwise)

    def test_float_probability_is_rejected(self):
        weights, sizes, observations, pairwise = _main_fixture()
        observations[0] = ("A1", "A", 1, 0.25)
        with self.assertRaises(ValueError):
            summarize_stratified_binary_risk(weights, sizes, observations, pairwise)

    def test_target_weights_must_sum_exactly_to_one(self):
        weights, sizes, observations, pairwise = _main_fixture()
        weights["B"] = Fraction(2, 3)
        with self.assertRaises(ValueError):
            summarize_stratified_binary_risk(weights, sizes, observations, pairwise)

    def test_sample_cannot_exceed_population_size(self):
        weights = {"A": Fraction(1, 2), "B": Fraction(1, 2)}
        sizes = {"A": 1, "B": 1}
        observations = [
            ("A1", "A", 1, Fraction(1, 2)),
            ("A2", "A", 0, Fraction(1, 2)),
            ("B1", "B", 0, Fraction(1, 2)),
        ]
        with self.assertRaises(ValueError):
            summarize_stratified_binary_risk(weights, sizes, observations, None)


def _jsonable(value):
    if type(value) is Fraction:
        return f"{value.numerator}/{value.denominator}"
    if type(value) is dict:
        return {key: _jsonable(value[key]) for key in sorted(value)}
    if type(value) in (list, tuple):
        return [_jsonable(item) for item in value]
    return value


if __name__ == "__main__":
    print("PYTHON=" + platform.python_version())
    print("PLATFORM=" + platform.platform())
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ReportingContractTests)
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
    weights, sizes, observations, pairwise = _main_fixture()
    report = summarize_stratified_binary_risk(weights, sizes, observations, pairwise)
    print("NOMINAL_RESULT=" + json.dumps(_jsonable(report), sort_keys=True))
    print("RESULT=" + ("PASS" if result.wasSuccessful() else "FAIL"))
    sys.exit(0 if result.wasSuccessful() else 1)
