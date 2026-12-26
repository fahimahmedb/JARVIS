"""Nominal, boundary and adversarial tests for the F03 baseline gate."""

import ast
import copy
import hashlib
import inspect
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_m03_evaluation_baseline_regression_gate as gate  # noqa: E402


def frozen_baseline():
    return {
        "schema": gate.BASELINE_SCHEMA,
        "frozen": True,
        "baseline_id": "quality-2026-12",
        "metrics": {
            "accuracy": {
                "value": 0.90,
                "direction": "higher_is_better",
                "tolerance": 0.01,
            },
            "latency_ms": {
                "value": 100,
                "direction": "lower_is_better",
                "tolerance": 5,
            },
        },
    }


class NominalGateTests(unittest.TestCase):
    def test_passes_when_both_directions_stay_within_tolerance(self):
        evidence = gate.evaluate_baseline(
            frozen_baseline(), {"accuracy": 0.895, "latency_ms": 103}
        )
        self.assertEqual(evidence["status"], gate.PASS)
        self.assertTrue(evidence["passed"])
        self.assertEqual(evidence["failures"], [])
        self.assertEqual(evidence["regressions"], [])
        self.assertEqual(evidence["summary"], {
            "total": 2,
            "passed": 2,
            "failed": 0,
            "regressions": 0,
            "missing_current_metrics": [],
        })
        by_name = {item["metric"]: item for item in evidence["comparisons"]}
        self.assertEqual(by_name["accuracy"]["delta_exact"], "-0.005")
        self.assertEqual(by_name["latency_ms"]["delta_exact"], "3")

    def test_measured_regression_emits_complete_json_evidence(self):
        evidence = gate.evaluate_baseline(
            frozen_baseline(),
            {"accuracy": 0.87, "latency_ms": 120},
            evaluation_id="eval-0042",
        )
        self.assertEqual(evidence["status"], gate.FAIL)
        self.assertFalse(evidence["passed"])
        self.assertEqual(evidence["evaluation_id"], "eval-0042")
        self.assertEqual(evidence["summary"]["failed"], 2)
        self.assertEqual(evidence["summary"]["regressions"], 2)
        self.assertEqual(
            [item["metric"] for item in evidence["regressions"]],
            ["accuracy", "latency_ms"],
        )
        reasons = {item["metric"]: item["reason"]
                   for item in evidence["regressions"]}
        self.assertEqual(reasons["accuracy"], "BELOW_REGRESSION_THRESHOLD")
        self.assertEqual(reasons["latency_ms"], "ABOVE_REGRESSION_THRESHOLD")
        for item in evidence["regressions"]:
            self.assertIn("baseline", item)
            self.assertIn("current", item)
            self.assertIn("delta_exact", item)
            self.assertIn("regression_threshold_exact", item)
            self.assertTrue(item["regressed"])
        # Strict JSON is sufficient for a pipeline to consume the bundle.
        encoded = json.dumps(evidence, allow_nan=False, sort_keys=True)
        self.assertEqual(json.loads(encoded)["schema"], gate.EVIDENCE_SCHEMA)

    def test_missing_metric_fails_closed_without_inventing_a_delta(self):
        evidence = gate.evaluate_baseline(
            frozen_baseline(), {"accuracy": 0.95}
        )
        self.assertEqual(evidence["status"], gate.FAIL)
        self.assertEqual(evidence["regressions"], [])
        self.assertEqual(evidence["summary"]["missing_current_metrics"],
                         ["latency_ms"])
        failure = evidence["failures"][0]
        self.assertEqual(failure["reason"], "MISSING_CURRENT_METRIC")
        self.assertTrue(failure["missing"])
        self.assertFalse(failure["regressed"])
        self.assertIsNone(failure["current"])
        self.assertIsNone(failure["delta"])

    def test_improvements_pass_and_extra_current_metrics_are_disclosed(self):
        evidence = gate.evaluate_baseline(
            frozen_baseline(),
            {"accuracy": 0.99, "latency_ms": 50, "new_metric": 7},
        )
        self.assertTrue(evidence["passed"])
        self.assertEqual(evidence["uncompared_current_metrics"], ["new_metric"])

    def test_current_artifact_envelope_and_metric_value_wrappers_are_accepted(self):
        evidence = gate.evaluate_baseline(
            frozen_baseline(),
            {"run": "local", "metrics": {
                "accuracy": {"value": 0.91},
                "latency_ms": {"value": 99},
            }},
        )
        self.assertTrue(evidence["passed"])

    def test_numeric_shorthand_uses_explicit_direction_and_tolerance_maps(self):
        artifact = {
            "frozen": True,
            "metrics": {"score": 80, "latency": 100},
            "directions": {"latency": "lower"},
            "tolerances": {"latency": 2},
        }
        passing = gate.evaluate_baseline(
            artifact, {"score": 80, "latency": 102}
        )
        failing = gate.evaluate_baseline(
            artifact, {"score": 79.9, "latency": 102.1}
        )
        self.assertTrue(passing["passed"])
        self.assertEqual(failing["summary"]["regressions"], 2)

    def test_direction_aliases_are_normalized_in_evidence(self):
        artifact = {
            "frozen": True,
            "metrics": {
                "quality": {"value": 1, "direction": "maximize"},
                "cost": {"value": 2, "direction": "minimize"},
            },
        }
        evidence = gate.evaluate_gate(artifact, {"quality": 1, "cost": 2})
        self.assertEqual(
            [item["direction"] for item in evidence["comparisons"]],
            [gate.LOWER_IS_BETTER, gate.HIGHER_IS_BETTER],
        )

    def test_lower_level_compare_api_returns_ordered_records(self):
        comparisons = gate.compare_metrics(
            {"errors": 4, "score": 10},
            {"errors": 3, "score": 11},
            directions={"errors": "lower"},
        )
        self.assertEqual([item["metric"] for item in comparisons],
                         ["errors", "score"])
        self.assertTrue(all(item["passed"] for item in comparisons))

    def test_enforce_returns_pass_and_raises_with_failing_evidence(self):
        passing = gate.enforce_baseline(
            frozen_baseline(), {"accuracy": 0.9, "latency_ms": 100}
        )
        self.assertTrue(passing["passed"])
        with self.assertRaises(gate.BaselineRegressionError) as caught:
            gate.enforce_baseline(
                frozen_baseline(), {"accuracy": 0.8, "latency_ms": 100}
            )
        self.assertEqual(caught.exception.code,
                         "BASELINE_REGRESSION_GATE_FAILED")
        self.assertFalse(caught.exception.evidence["passed"])
        self.assertEqual(caught.exception.evidence["regressions"][0]["metric"],
                         "accuracy")


class ThresholdBoundaryTests(unittest.TestCase):
    def _evidence(self, value, direction, tolerance, current):
        artifact = {
            "frozen": True,
            "metrics": {"m": {
                "value": value,
                "direction": direction,
                "tolerance": tolerance,
            }},
        }
        return gate.evaluate_baseline(artifact, {"m": current})

    def test_exact_higher_is_better_threshold_passes(self):
        evidence = self._evidence(0.8, "higher", 0.01, 0.79)
        self.assertTrue(evidence["passed"])
        comparison = evidence["comparisons"][0]
        self.assertEqual(comparison["regression_threshold_exact"], "0.79")
        self.assertEqual(comparison["delta_exact"], "-0.01")

    def test_just_beyond_higher_is_better_threshold_fails(self):
        evidence = self._evidence(0.8, "higher", 0.01, 0.789999)
        self.assertFalse(evidence["passed"])
        self.assertEqual(evidence["regressions"][0]["reason"],
                         "BELOW_REGRESSION_THRESHOLD")

    def test_exact_lower_is_better_threshold_passes(self):
        evidence = self._evidence(100, "lower", 5, 105)
        self.assertTrue(evidence["passed"])
        self.assertEqual(
            evidence["comparisons"][0]["regression_threshold_exact"], "105"
        )

    def test_just_beyond_lower_is_better_threshold_fails(self):
        evidence = self._evidence(100, "lower", 5, 105.000001)
        self.assertFalse(evidence["passed"])
        self.assertEqual(evidence["regressions"][0]["reason"],
                         "ABOVE_REGRESSION_THRESHOLD")

    def test_zero_tolerance_accepts_exact_equality_only(self):
        self.assertTrue(self._evidence(2.5, "higher", 0, 2.5)["passed"])
        self.assertFalse(self._evidence(2.5, "higher", 0, 2.499999)["passed"])
        self.assertTrue(self._evidence(2.5, "higher", 0, 2.500001)["passed"])

    def test_negative_values_use_numeric_not_absolute_ordering(self):
        self.assertFalse(self._evidence(-10, "higher", 0, -11)["passed"])
        self.assertTrue(self._evidence(-10, "higher", 0, -9)["passed"])
        self.assertFalse(self._evidence(-10, "lower", 0, -9)["passed"])
        self.assertTrue(self._evidence(-10, "lower", 0, -11)["passed"])

    def test_empty_current_mapping_reports_every_metric_missing(self):
        evidence = gate.evaluate_baseline(frozen_baseline(), {})
        self.assertEqual(evidence["summary"]["failed"], 2)
        self.assertEqual(evidence["summary"]["missing_current_metrics"],
                         ["accuracy", "latency_ms"])

    def test_very_large_integer_metrics_do_not_overflow_validation(self):
        baseline = 10 ** 400
        evidence = self._evidence(baseline, "higher", 0, baseline + 1)
        self.assertTrue(evidence["passed"])
        self.assertEqual(evidence["comparisons"][0]["delta_exact"], "1")
        json.dumps(evidence, allow_nan=False)


class InputValidationTests(unittest.TestCase):
    def assert_code(self, expected, callable_, *args, **kwargs):
        with self.assertRaises(gate.BaselineGateError) as caught:
            callable_(*args, **kwargs)
        self.assertEqual(caught.exception.code, expected)
        self.assertEqual(caught.exception.as_dict()["code"], expected)

    def test_baseline_must_be_an_explicitly_frozen_artifact(self):
        for bad in (None, [], "baseline"):
            with self.subTest(bad=bad):
                self.assert_code("BASELINE_ARTIFACT_INVALID",
                                 gate.evaluate_baseline, bad, {})
        for frozen in (False, None, 1, "true"):
            with self.subTest(frozen=frozen):
                artifact = frozen_baseline()
                artifact["frozen"] = frozen
                self.assert_code("BASELINE_NOT_FROZEN",
                                 gate.evaluate_baseline, artifact, {})
        artifact = frozen_baseline()
        del artifact["frozen"]
        self.assert_code("BASELINE_NOT_FROZEN",
                         gate.evaluate_baseline, artifact, {})

    def test_schema_identifier_and_evaluation_id_are_validated(self):
        artifact = frozen_baseline()
        artifact["schema"] = "other/1"
        self.assert_code("BASELINE_SCHEMA_INVALID",
                         gate.evaluate_baseline, artifact, {})
        artifact = frozen_baseline()
        artifact["baseline_id"] = "  "
        self.assert_code("BASELINE_ID_INVALID",
                         gate.evaluate_baseline, artifact, {})
        for evaluation_id in ("", " ", 42, []):
            with self.subTest(evaluation_id=evaluation_id):
                self.assert_code(
                    "EVALUATION_ID_INVALID", gate.evaluate_baseline,
                    frozen_baseline(), {}, evaluation_id,
                )

    def test_empty_or_malformed_baseline_metric_maps_are_rejected(self):
        for metrics in (None, {}, [], "metrics"):
            with self.subTest(metrics=metrics):
                artifact = frozen_baseline()
                artifact["metrics"] = metrics
                self.assert_code("BASELINE_METRICS_INVALID",
                                 gate.evaluate_baseline, artifact, {})
        for name in ("", " leading", "trailing ", "line\nbreak", 4, None):
            with self.subTest(name=name):
                artifact = {"frozen": True, "metrics": {name: 1}}
                self.assert_code("BASELINE_METRIC_NAME_INVALID",
                                 gate.evaluate_baseline, artifact, {})

    def test_baseline_values_must_be_finite_json_numbers_not_booleans(self):
        for value in (True, False, None, "0.9", [], float("nan"),
                      float("inf"), float("-inf")):
            with self.subTest(value=value):
                artifact = {"frozen": True, "metrics": {"m": value}}
                expected = ("JSON_SERIALIZATION_INVALID"
                            if isinstance(value, float)
                            and not math_isfinite(value)
                            else "BASELINE_METRIC_VALUE_INVALID")
                self.assert_code(expected, gate.evaluate_baseline, artifact, {})
        artifact = {"frozen": True, "metrics": {"m": {"tolerance": 0}}}
        self.assert_code("BASELINE_METRIC_VALUE_MISSING",
                         gate.evaluate_baseline, artifact, {})

    def test_tolerance_must_be_numeric_finite_and_non_negative(self):
        for tolerance in (-0.0001, -1, True, None, "0", [], {}):
            with self.subTest(tolerance=tolerance):
                artifact = {"frozen": True, "metrics": {
                    "m": {"value": 1, "tolerance": tolerance},
                }}
                self.assert_code("BASELINE_TOLERANCE_INVALID",
                                 gate.evaluate_baseline, artifact, {})

    def test_unknown_or_malformed_direction_is_rejected(self):
        for direction in ("up", "descending", "", None, 1, True):
            with self.subTest(direction=direction):
                artifact = {"frozen": True, "metrics": {
                    "m": {"value": 1, "direction": direction},
                }}
                self.assert_code("METRIC_DIRECTION_INVALID",
                                 gate.evaluate_baseline, artifact, {})

    def test_override_maps_reject_bad_types_and_unknown_metrics(self):
        for field in ("directions", "tolerances"):
            artifact = {"frozen": True, "metrics": {"m": 1}, field: []}
            expected = ("BASELINE_DIRECTIONS_INVALID" if field == "directions"
                        else "BASELINE_TOLERANCES_INVALID")
            self.assert_code(expected, gate.evaluate_baseline, artifact, {})
            artifact = {"frozen": True, "metrics": {"m": 1},
                        field: {"typo": 0 if field == "tolerances" else "lower"}}
            self.assert_code("BASELINE_OVERRIDE_UNKNOWN_METRIC",
                             gate.evaluate_baseline, artifact, {})

    def test_current_metrics_must_be_a_mapping_of_finite_numbers(self):
        for current in (None, [], "metrics", 1):
            with self.subTest(current=current):
                self.assert_code("CURRENT_METRICS_INVALID",
                                 gate.evaluate_baseline, frozen_baseline(), current)
        for value in (True, False, None, "0.9", [], float("nan"),
                      float("inf"), float("-inf")):
            with self.subTest(value=value):
                self.assert_code(
                    "CURRENT_METRIC_VALUE_INVALID", gate.evaluate_baseline,
                    frozen_baseline(), {"accuracy": value, "latency_ms": 100},
                )

    def test_current_metric_names_are_validated_before_ordering(self):
        for name in ("", " leading", "trailing ", "line\nbreak", 4, None):
            with self.subTest(name=name):
                self.assert_code(
                    "CURRENT_METRIC_NAME_INVALID", gate.evaluate_baseline,
                    frozen_baseline(), {name: 1},
                )

    def test_non_json_artifact_metadata_cannot_poison_digest(self):
        artifact = frozen_baseline()
        artifact["metadata"] = {"set": {1, 2}}
        self.assert_code("JSON_SERIALIZATION_INVALID",
                         gate.evaluate_baseline, artifact, {})
        self.assert_code("JSON_SERIALIZATION_INVALID",
                         gate.canonical_json, {"bad": float("nan")})


class IntegrityAndNegativeAcceptanceTests(unittest.TestCase):
    def test_gate_never_mutates_baseline_or_current_inputs(self):
        baseline = frozen_baseline()
        current = {"accuracy": 0.8, "latency_ms": 120}
        baseline_before = copy.deepcopy(baseline)
        current_before = copy.deepcopy(current)
        gate.evaluate_baseline(baseline, current)
        self.assertEqual(baseline, baseline_before)
        self.assertEqual(current, current_before)
        self.assertFalse(hasattr(gate, "update_baseline"))
        self.assertFalse(hasattr(gate, "write_baseline"))

    def test_failed_validation_also_leaves_baseline_untouched(self):
        baseline = frozen_baseline()
        baseline["metrics"]["accuracy"]["tolerance"] = -1
        before = copy.deepcopy(baseline)
        with self.assertRaises(gate.BaselineGateError):
            gate.evaluate_baseline(baseline, {"accuracy": 1, "latency_ms": 1})
        self.assertEqual(baseline, before)

    def test_evidence_explicitly_records_no_update_and_no_model_calls(self):
        evidence = gate.evaluate_baseline(
            frozen_baseline(), {"accuracy": 0.9, "latency_ms": 100}
        )
        self.assertTrue(evidence["baseline_frozen"])
        self.assertFalse(evidence["baseline_updated"])
        self.assertTrue(evidence["deterministic"])
        self.assertEqual(evidence["model_calls"], 0)
        self.assertEqual(evidence["paid_model_calls"], 0)

    def test_implementation_has_no_io_network_subprocess_or_dynamic_execution(self):
        tree = ast.parse(inspect.getsource(gate))
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0]
                                for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imported.add((node.module or "").split(".")[0])
        self.assertLessEqual(imported, {"decimal", "hashlib", "json", "math"})
        called = {
            node.func.id for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        }
        self.assertTrue(called.isdisjoint({
            "open", "eval", "exec", "compile", "__import__", "input",
        }))

    def test_digests_are_stable_under_mapping_order(self):
        first = frozen_baseline()
        second = {
            "metrics": {
                "latency_ms": first["metrics"]["latency_ms"],
                "accuracy": first["metrics"]["accuracy"],
            },
            "baseline_id": first["baseline_id"],
            "frozen": True,
            "schema": gate.BASELINE_SCHEMA,
        }
        current_a = {"accuracy": 0.9, "latency_ms": 100}
        current_b = {"latency_ms": 100, "accuracy": 0.9}
        evidence_a = gate.evaluate_baseline(first, current_a)
        evidence_b = gate.evaluate_baseline(second, current_b)
        self.assertEqual(evidence_a, evidence_b)
        expected = hashlib.sha256(
            gate.canonical_json(first).encode("utf-8")
        ).hexdigest()
        self.assertEqual(evidence_a["baseline_sha256"], expected)

    def test_identical_evaluation_is_byte_for_byte_deterministic(self):
        args = (frozen_baseline(), {"accuracy": 0.85, "latency_ms": 110})
        first = gate.evaluate_baseline(*args)
        second = gate.evaluate_baseline(*args)
        self.assertEqual(gate.canonical_json(first), gate.canonical_json(second))
        self.assertIsNot(first, second)
        self.assertIsNot(first["comparisons"], second["comparisons"])


def math_isfinite(value):
    """Local helper keeps expected-error selection readable without extra API."""
    return value == value and value not in (float("inf"), float("-inf"))


if __name__ == "__main__":
    unittest.main()
