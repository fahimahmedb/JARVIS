"""Tests for the synthetic M03 S01/T1 fixture completeness guard."""

import importlib.util
import unittest
from pathlib import Path

_spec = importlib.util.spec_from_file_location("fixture_guard", Path(__file__).with_name("fixture_guard.py"))
_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)
validate_fixture = _module.validate_fixture
validate_schedule = _module.validate_schedule


def case(**overrides):
    value = {
        "case_id": "T1-NOMINAL-EXPLICIT",
        "blocked": False,
        "a1_release": 0,
        "b1_release": 0,
        "capacity": 1,
        "preemption_policy": {"A1": False, "A2": False, "B1": False},
        "a_deadline": 5,
        "b_deadline": 8,
        "durations": {"A1": 2, "A2": 2, "B1": 2},
    }
    value.update(overrides)
    return value


class FixtureCompletenessTests(unittest.TestCase):
    def test_missing_release_time_is_unknown(self):
        value = case()
        del value["a1_release"]
        self.assertEqual(validate_fixture(value), ("UNKNOWN_FIXTURE_INPUTS", ("a1_release",)))

    def test_unknown_release_time_is_unknown(self):
        self.assertEqual(validate_fixture(case(a1_release=None)), ("UNKNOWN_FIXTURE_INPUTS", ("a1_release",)))

    def test_missing_b1_release_time_is_unknown(self):
        value = case()
        del value["b1_release"]
        self.assertEqual(validate_fixture(value), ("UNKNOWN_FIXTURE_INPUTS", ("b1_release",)))

    def test_missing_capacity_is_unknown(self):
        value = case()
        del value["capacity"]
        self.assertEqual(validate_fixture(value), ("UNKNOWN_FIXTURE_INPUTS", ("capacity",)))

    def test_unknown_capacity_is_unknown(self):
        self.assertEqual(validate_fixture(case(capacity=None)), ("UNKNOWN_FIXTURE_INPUTS", ("capacity",)))

    def test_other_capacity_is_out_of_scope(self):
        self.assertEqual(validate_fixture(case(capacity=2)), ("UNSUPPORTED_FIXTURE_SCOPE", ("capacity",)))

    def test_missing_preemption_policy_is_unknown(self):
        value = case()
        del value["preemption_policy"]
        self.assertEqual(validate_fixture(value), ("UNKNOWN_FIXTURE_INPUTS", ("preemption_policy",)))

    def test_missing_task_preemption_policy_is_unknown(self):
        value = case()
        del value["preemption_policy"]["A1"]
        self.assertEqual(validate_fixture(value), ("UNKNOWN_FIXTURE_INPUTS", ("preemption_policy.A1",)))

    def test_unknown_preemption_policy_is_not_defaulted(self):
        policy = {"A1": False, "A2": False, "B1": None}
        self.assertEqual(validate_fixture(case(preemption_policy=policy)), ("UNKNOWN_FIXTURE_INPUTS", ("preemption_policy.B1",)))

    def test_boolean_is_not_accepted_as_time(self):
        self.assertEqual(validate_fixture(case(a1_release=True))[0], "INVALID_FIXTURE")

    def test_boolean_is_not_accepted_as_b1_release_time(self):
        self.assertEqual(validate_fixture(case(b1_release=True))[0], "INVALID_FIXTURE")

    def test_missing_task_duration_is_unknown(self):
        value = case()
        del value["durations"]["A2"]
        self.assertEqual(validate_fixture(value), ("UNKNOWN_FIXTURE_INPUTS", ("durations.A2",)))

    def test_unknown_deadline_is_unknown(self):
        self.assertEqual(validate_fixture(case(a_deadline=None)), ("UNKNOWN_FIXTURE_INPUTS", ("a_deadline",)))

    def test_nominal_nonpreemptive_schedule_is_valid(self):
        schedule = {"A1": [(0, 2)], "A2": [(2, 4)], "B1": [(4, 6)]}
        self.assertEqual(validate_schedule(case(), schedule), ("SCHEDULE_VALID", ()))

    def test_blocked_nonpreemptive_best_effort_does_not_claim_deadline_success(self):
        blocked = case(case_id="T1-BLOCKED-NONPREEMPTIVE", blocked=True, a1_release=2)
        best_effort = {"B1": [(0, 2)], "A1": [(2, 4)], "A2": [(4, 6)]}
        self.assertEqual(validate_schedule(blocked, best_effort), ("DEADLINE_MISS", ("A2",)))

    def test_explicit_preemptive_counterfactual_schedule_is_valid(self):
        counterfactual = case(
            case_id="T1-EARLY-RELEASE-PREEMPTIVE-ILLUSTRATIVE",
            blocked=True,
            a1_release=1,
            preemption_policy={"A1": False, "A2": False, "B1": True},
        )
        schedule = {"B1": [(0, 1), (5, 6)], "A1": [(1, 3)], "A2": [(3, 5)]}
        self.assertEqual(validate_schedule(counterfactual, schedule), ("SCHEDULE_VALID", ()))

    def test_split_b1_is_rejected_when_nonpreemptive(self):
        schedule = {"B1": [(0, 1), (5, 6)], "A1": [(1, 3)], "A2": [(3, 5)]}
        self.assertEqual(
            validate_schedule(case(blocked=True, a1_release=1), schedule),
            ("PREEMPTION_POLICY_VIOLATION", ("B1",)),
        )

    def test_overlapping_tasks_are_rejected(self):
        schedule = {"A1": [(0, 2)], "A2": [(2, 4)], "B1": [(1, 3)]}
        self.assertEqual(validate_schedule(case(), schedule)[0], "RESOURCE_OVERLAP")

    def test_dependency_violation_is_rejected(self):
        schedule = {"A1": [(2, 4)], "A2": [(0, 2)], "B1": [(4, 6)]}
        self.assertEqual(validate_schedule(case(), schedule), ("DEPENDENCY_VIOLATION", ("A1", "A2")))

    def test_b1_release_time_is_enforced(self):
        schedule = {"A1": [(2, 4)], "A2": [(4, 6)], "B1": [(0, 2)]}
        self.assertEqual(validate_schedule(case(blocked=True, a1_release=2, b1_release=1), schedule), ("RELEASE_VIOLATION", ("B1",)))

    def test_segments_must_be_chronological(self):
        value = case(blocked=True, a1_release=1, preemption_policy={"A1": False, "A2": False, "B1": True})
        schedule = {"B1": [(5, 6), (0, 1)], "A1": [(1, 3)], "A2": [(3, 5)]}
        self.assertEqual(validate_schedule(value, schedule), ("INVALID_SCHEDULE_ORDER", ("B1",)))

    def test_duration_mismatch_is_rejected(self):
        schedule = {"A1": [(0, 1)], "A2": [(1, 3)], "B1": [(3, 5)]}
        self.assertEqual(validate_schedule(case(), schedule), ("DURATION_MISMATCH", ("A1",)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
