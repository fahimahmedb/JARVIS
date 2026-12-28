"""Acceptance tests for the F25 observability evidence calibration baseline.

All fixtures are synthetic in-memory values.  No network, model, wall clock,
registry, secret or production surface is used.  Run from the repository root
with the Controller's exact unittest discovery command:

    python3 -m unittest discover -s candidate_next/m02 \
        -p test_v27_f25_obs_calibration_baseline.py
"""

from __future__ import annotations

from dataclasses import replace
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_f25_obs_calibration_baseline as mod  # noqa: E402


REFERENCE_TIME = 1_000.0


def base_identity() -> mod.Identity:
    return mod.Identity(release="v27.1.0", store="oracle-arm", model="qwen-f25")


def full_fixture(**overrides):
    """A complete, fresh, exactly identified, authorized baseline fixture."""
    identity = base_identity()
    kwargs = dict(
        identity=identity,
        fields=mod.complete_fields(identity),
        verification=mod.verification_for(identity),
        reference_time=REFERENCE_TIME,
        probe_time=REFERENCE_TIME,
        authorized=True,
        timers={"heartbeat": 1.0, "probe": 2.0},
        service_state={"service": "running"},
    )
    kwargs.update(overrides)
    return mod.make_fixture(**kwargs)


# ---------------------------------------------------------------------------
# Nominal acceptance
# ---------------------------------------------------------------------------


class TestNominalPass(unittest.TestCase):
    def test_complete_observation_emits_pass(self):
        report = mod.evaluate_baseline(full_fixture())
        self.assertEqual(report.verdict, mod.PASS)
        self.assertEqual(report.reasons, ())
        self.assertFalse(report.fail_closed)
        self.assertEqual(report.missing_fields, ())
        self.assertEqual(
            report.observed_fields, mod.REQUIRED_RESOURCE_FIELDS
        )
        self.assertTrue(report.risky_action_allowed)
        self.assertIsNone(report.incident_action)
        self.assertEqual(report.state_mutations, ())

    def test_pass_requires_authority_for_risky_action(self):
        report = mod.evaluate_baseline(full_fixture(authorized=False))
        self.assertEqual(report.verdict, mod.PASS)
        self.assertFalse(report.risky_action_allowed)
        self.assertIsNone(report.incident_action)

    def test_report_is_deterministic(self):
        fixture = full_fixture()
        first = mod.evaluate_baseline(fixture)
        second = mod.evaluate_baseline(fixture)
        self.assertEqual(first, second)
        self.assertEqual(mod.format_report(first), mod.format_report(second))

    def test_report_snapshots_match_fixture_state(self):
        fixture = full_fixture()
        report = mod.evaluate_baseline(fixture)
        self.assertEqual(
            report.timer_snapshot,
            (("heartbeat", 1.0), ("probe", 2.0)),
        )
        self.assertEqual(
            report.service_state_snapshot, (("service", "running"),)
        )
        self.assertEqual(report.state_mutations, ())


# ---------------------------------------------------------------------------
# Nominal acceptance: collection vs missing verification
# ---------------------------------------------------------------------------


class TestCollectionVersusVerification(unittest.TestCase):
    def test_collection_without_verification_maps_to_unknown(self):
        report = mod.evaluate_baseline(full_fixture(verification=None))
        self.assertEqual(report.verdict, mod.UNKNOWN)
        self.assertIn(mod.MISSING_VERIFICATION, report.reasons)
        # Telemetry collection still exists and is reported as observed.
        self.assertIn("cpu", report.observed_fields)
        self.assertIn("budget", report.observed_fields)
        self.assertNotIn(mod.MISSING_TELEMETRY_COLLECTION, report.reasons)
        self.assertTrue(report.fail_closed)
        self.assertFalse(report.risky_action_allowed)

    def test_verification_field_present_but_unobserved_is_unknown(self):
        verification = mod.FieldObservation(
            name="verification", observed=False, value=True
        )
        report = mod.evaluate_baseline(full_fixture(verification=verification))
        self.assertEqual(report.verdict, mod.UNKNOWN)
        self.assertIn(mod.MISSING_VERIFICATION, report.reasons)

    def test_absent_telemetry_collection_is_unknown(self):
        report = mod.evaluate_baseline(
            full_fixture(
                telemetry_collected=False,
                fields=(),
                verification=None,
            )
        )
        self.assertEqual(report.verdict, mod.UNKNOWN)
        self.assertIn(mod.MISSING_TELEMETRY_COLLECTION, report.reasons)
        self.assertIn(mod.MISSING_VERIFICATION, report.reasons)
        self.assertNotIn(mod.SYNTHETIC_ACTIVITY, report.reasons)
        self.assertNotIn(mod.CONFLATED_EVIDENCE, report.reasons)

    def test_missing_verification_is_never_rejected_as_conflation(self):
        report = mod.evaluate_baseline(full_fixture(verification=None))
        for reason in report.reasons:
            self.assertNotIn(reason, mod.REJECT_REASONS)


# ---------------------------------------------------------------------------
# Boundary: probe freshness
# ---------------------------------------------------------------------------


class TestProbeFreshness(unittest.TestCase):
    def test_probe_at_maximum_age_still_passes(self):
        fixture = full_fixture(
            reference_time=REFERENCE_TIME + mod.MAX_PROBE_AGE_SECONDS,
            probe_time=REFERENCE_TIME,
        )
        report = mod.evaluate_baseline(fixture)
        self.assertEqual(report.verdict, mod.PASS)
        self.assertNotIn(mod.STALE_PROBE, report.reasons)

    def test_probe_past_maximum_age_maps_to_unknown(self):
        fixture = full_fixture(
            reference_time=REFERENCE_TIME + mod.MAX_PROBE_AGE_SECONDS + 1e-6,
            probe_time=REFERENCE_TIME,
        )
        report = mod.evaluate_baseline(fixture)
        self.assertEqual(report.verdict, mod.UNKNOWN)
        self.assertIn(mod.STALE_PROBE, report.reasons)
        self.assertTrue(report.fail_closed)
        self.assertFalse(report.risky_action_allowed)
        self.assertIsNone(report.incident_action)

    def test_future_probe_maps_to_invalid_not_pass(self):
        report = mod.evaluate_baseline(
            full_fixture(probe_time=REFERENCE_TIME + 1.0)
        )
        self.assertEqual(report.verdict, mod.UNKNOWN)
        self.assertIn(mod.INVALID_PROBE, report.reasons)
        self.assertNotIn(mod.STALE_PROBE, report.reasons)

    def test_stale_probe_records_no_state_mutation(self):
        fixture = full_fixture(
            reference_time=REFERENCE_TIME + mod.MAX_PROBE_AGE_SECONDS * 2,
            probe_time=REFERENCE_TIME,
        )
        report = mod.evaluate_baseline(fixture)
        self.assertEqual(report.state_mutations, ())
        self.assertEqual(report.timer_snapshot, (("heartbeat", 1.0), ("probe", 2.0)))
        self.assertEqual(
            report.service_state_snapshot, (("service", "running"),)
        )


# ---------------------------------------------------------------------------
# Negative acceptance: absent resource data fails closed
# ---------------------------------------------------------------------------


class TestAbsentResourceDataFailsClosed(unittest.TestCase):
    def test_single_absent_metric_is_unknown_and_fail_closed(self):
        fields = tuple(
            field_obs
            for field_obs in mod.complete_fields(base_identity())
            if field_obs.name != mod.CPU
        )
        report = mod.evaluate_baseline(full_fixture(fields=fields))
        self.assertEqual(report.verdict, mod.UNKNOWN)
        self.assertIn(f"{mod.ABSENT_METRIC}:cpu", report.reasons)
        self.assertEqual(report.missing_fields, (mod.CPU,))
        self.assertTrue(report.fail_closed)
        self.assertFalse(report.risky_action_allowed)
        self.assertIsNone(report.incident_action)

    def test_all_resource_metrics_absent_fails_closed(self):
        report = mod.evaluate_baseline(
            full_fixture(
                fields=(),
                verification=mod.verification_for(base_identity()),
            )
        )
        self.assertEqual(report.verdict, mod.UNKNOWN)
        self.assertEqual(report.missing_fields, mod.REQUIRED_RESOURCE_FIELDS)
        for name in mod.REQUIRED_RESOURCE_FIELDS:
            self.assertIn(f"{mod.ABSENT_METRIC}:{name}", report.reasons)
        self.assertTrue(report.fail_closed)
        self.assertFalse(report.risky_action_allowed)
        self.assertIsNone(report.incident_action)

    def test_field_marked_unobserved_is_absent_even_with_a_value(self):
        # Adversarial: a value exists, but the field was never observed.
        fields = tuple(
            replace(field_obs, observed=False, value=42.0)
            if field_obs.name == mod.CALL
            else field_obs
            for field_obs in mod.complete_fields(base_identity())
        )
        report = mod.evaluate_baseline(full_fixture(fields=fields))
        self.assertEqual(report.verdict, mod.UNKNOWN)
        self.assertIn(f"{mod.ABSENT_METRIC}:call", report.reasons)
        self.assertNotIn("call", report.observed_fields)

    def test_authorized_fixture_still_denies_risky_action_when_absent(self):
        fields = tuple(
            field_obs
            for field_obs in mod.complete_fields(base_identity())
            if field_obs.name != mod.BUDGET
        )
        report = mod.evaluate_baseline(full_fixture(fields=fields))
        self.assertEqual(report.verdict, mod.UNKNOWN)
        self.assertFalse(report.risky_action_allowed)
        self.assertIsNone(report.incident_action)

    def test_absent_field_helper_yields_unknown(self):
        fields = tuple(
            mod.absent_field(field_obs.name)
            if field_obs.name in (mod.RAM, mod.DISK_IO)
            else field_obs
            for field_obs in mod.complete_fields(base_identity())
        )
        report = mod.evaluate_baseline(full_fixture(fields=fields))
        self.assertEqual(report.verdict, mod.UNKNOWN)
        self.assertEqual(
            report.missing_fields, (mod.RAM, mod.DISK_IO)
        )
        for name in (mod.RAM, mod.DISK_IO):
            self.assertNotIn(name, report.observed_fields)

    def test_missing_fields_is_a_tuple_not_a_string(self):
        report = mod.evaluate_baseline(full_fixture(fields=()))
        self.assertIsInstance(report.missing_fields, tuple)
        self.assertEqual(len(report.missing_fields), len(mod.REQUIRED_RESOURCE_FIELDS))


# ---------------------------------------------------------------------------
# Exact release/store/model identity
# ---------------------------------------------------------------------------


class TestIdentityCalibration(unittest.TestCase):
    def test_divergent_field_identity_maps_to_unknown(self):
        other = mod.Identity(release="v27.1.0", store="oracle-arm", model="other-model")
        fields = tuple(
            replace(field_obs, identity=other)
            if field_obs.name == mod.RAM
            else field_obs
            for field_obs in mod.complete_fields(base_identity())
        )
        report = mod.evaluate_baseline(full_fixture(fields=fields))
        self.assertEqual(report.verdict, mod.UNKNOWN)
        self.assertIn(mod.DIVERGENT_IDENTITY, report.reasons)
        self.assertTrue(report.fail_closed)

    def test_divergent_verification_identity_maps_to_unknown(self):
        other = mod.Identity(release="v9.9.9", store="oracle-arm", model="qwen-f25")
        report = mod.evaluate_baseline(
            full_fixture(verification=mod.verification_for(other))
        )
        self.assertEqual(report.verdict, mod.UNKNOWN)
        self.assertIn(mod.DIVERGENT_IDENTITY, report.reasons)
        self.assertNotIn(mod.MISSING_VERIFICATION, report.reasons)

    def test_identity_less_field_maps_to_unknown(self):
        fields = tuple(
            replace(field_obs, identity=mod.UNBOUND_IDENTITY)
            if field_obs.name == mod.DISK_IO
            else field_obs
            for field_obs in mod.complete_fields(base_identity())
        )
        report = mod.evaluate_baseline(full_fixture(fields=fields))
        self.assertEqual(report.verdict, mod.UNKNOWN)
        self.assertIn(mod.DIVERGENT_IDENTITY, report.reasons)

    def test_fixture_identity_override_makes_every_field_divergent(self):
        override = mod.Identity(release="v27.2.0", store="oracle-arm", model="qwen-f25")
        report = mod.evaluate_baseline(full_fixture(identity=override))
        self.assertEqual(report.verdict, mod.UNKNOWN)
        self.assertIn(mod.DIVERGENT_IDENTITY, report.reasons)

    def test_identity_tuple_is_release_store_model(self):
        self.assertEqual(
            base_identity().as_tuple(), ("v27.1.0", "oracle-arm", "qwen-f25")
        )
        self.assertEqual(
            mod.IDENTITY_KEYS, ("release", "store", "model")
        )


# ---------------------------------------------------------------------------
# Negative acceptance: synthetic activity and evidence conflation
# ---------------------------------------------------------------------------


class TestSyntheticActivityRejected(unittest.TestCase):
    def test_synthetic_heartbeat_is_rejected(self):
        fields = tuple(
            replace(field_obs, activity_kind=mod.ACTIVITY_SYNTHETIC_HEARTBEAT)
            if field_obs.name == mod.CALL
            else field_obs
            for field_obs in mod.complete_fields(base_identity())
        )
        report = mod.evaluate_baseline(full_fixture(fields=fields))
        self.assertEqual(report.verdict, mod.REJECT)
        self.assertIn(mod.SYNTHETIC_ACTIVITY, report.reasons)
        self.assertTrue(report.fail_closed)
        self.assertFalse(report.risky_action_allowed)
        self.assertIsNone(report.incident_action)

    def test_test_count_is_rejected(self):
        fields = tuple(
            replace(field_obs, activity_kind=mod.ACTIVITY_TEST_COUNT, value=17)
            if field_obs.name == mod.CPU
            else field_obs
            for field_obs in mod.complete_fields(base_identity())
        )
        report = mod.evaluate_baseline(full_fixture(fields=fields))
        self.assertEqual(report.verdict, mod.REJECT)
        self.assertIn(mod.SYNTHETIC_ACTIVITY, report.reasons)

    def test_synthetic_activity_reject_dominates_missing_metric(self):
        fields = tuple(
            replace(field_obs, activity_kind=mod.ACTIVITY_SYNTHETIC_HEARTBEAT)
            if field_obs.name == mod.CALL
            else field_obs
            for field_obs in mod.complete_fields(base_identity())
            if field_obs.name != mod.CPU
        )
        report = mod.evaluate_baseline(full_fixture(fields=fields))
        self.assertEqual(report.verdict, mod.REJECT)
        self.assertIn(mod.SYNTHETIC_ACTIVITY, report.reasons)
        self.assertIn(f"{mod.ABSENT_METRIC}:cpu", report.reasons)

    def test_unobserved_synthetic_field_is_not_an_activity_claim(self):
        fields = tuple(
            replace(field_obs, observed=False, activity_kind=mod.ACTIVITY_TEST_COUNT)
            if field_obs.name == mod.CALL
            else field_obs
            for field_obs in mod.complete_fields(base_identity())
        )
        report = mod.evaluate_baseline(full_fixture(fields=fields))
        self.assertIn(f"{mod.ABSENT_METRIC}:call", report.reasons)
        self.assertNotIn(mod.SYNTHETIC_ACTIVITY, report.reasons)


class TestEvidenceConflationRejected(unittest.TestCase):
    def test_mixed_historical_and_candidate_fields_are_rejected(self):
        fields = tuple(
            replace(field_obs, evidence_class=mod.EVIDENCE_HISTORICAL)
            if field_obs.name == mod.BUDGET
            else field_obs
            for field_obs in mod.complete_fields(base_identity())
        )
        report = mod.evaluate_baseline(full_fixture(fields=fields))
        self.assertEqual(report.verdict, mod.REJECT)
        self.assertIn(mod.CONFLATED_EVIDENCE, report.reasons)
        self.assertTrue(report.fail_closed)

    def test_historical_verification_with_candidate_fields_is_rejected(self):
        verification = replace(
            mod.verification_for(base_identity()),
            evidence_class=mod.EVIDENCE_HISTORICAL,
        )
        report = mod.evaluate_baseline(full_fixture(verification=verification))
        self.assertEqual(report.verdict, mod.REJECT)
        self.assertIn(mod.CONFLATED_EVIDENCE, report.reasons)

    def test_homogeneous_historical_baseline_is_not_conflated(self):
        fields = tuple(
            replace(field_obs, evidence_class=mod.EVIDENCE_HISTORICAL)
            for field_obs in mod.complete_fields(base_identity())
        )
        verification = replace(
            mod.verification_for(base_identity()),
            evidence_class=mod.EVIDENCE_HISTORICAL,
        )
        report = mod.evaluate_baseline(
            full_fixture(fields=fields, verification=verification)
        )
        self.assertNotIn(mod.CONFLATED_EVIDENCE, report.reasons)
        self.assertEqual(report.verdict, mod.PASS)

    def test_unobserved_historical_field_does_not_conflate(self):
        fields = tuple(
            replace(field_obs, observed=False, evidence_class=mod.EVIDENCE_HISTORICAL)
            if field_obs.name == mod.OWNER_TIME
            else field_obs
            for field_obs in mod.complete_fields(base_identity())
        )
        report = mod.evaluate_baseline(full_fixture(fields=fields))
        self.assertEqual(report.verdict, mod.UNKNOWN)
        self.assertIn(f"{mod.ABSENT_METRIC}:{mod.OWNER_TIME}", report.reasons)
        self.assertNotIn(mod.CONFLATED_EVIDENCE, report.reasons)


# ---------------------------------------------------------------------------
# State preservation and reporting guarantees
# ---------------------------------------------------------------------------


class TestStatePreservation(unittest.TestCase):
    def test_evaluation_does_not_mutate_fixture_state(self):
        fixture = full_fixture()
        timers_before = dict(fixture.timers)
        state_before = dict(fixture.service_state)
        report = mod.evaluate_baseline(fixture)
        self.assertEqual(dict(fixture.timers), timers_before)
        self.assertEqual(dict(fixture.service_state), state_before)
        self.assertEqual(report.state_mutations, ())
        self.assertEqual(dict(report.timer_snapshot), timers_before)
        self.assertEqual(dict(report.service_state_snapshot), state_before)

    def test_snapshot_is_independent_of_later_mutation(self):
        fixture = full_fixture()
        report = mod.evaluate_baseline(fixture)
        fixture.timers["injected"] = 99.0
        self.assertNotIn("injected", dict(report.timer_snapshot))

    def test_empty_state_still_reported(self):
        fixture = full_fixture(timers={}, service_state={})
        report = mod.evaluate_baseline(fixture)
        self.assertEqual(report.timer_snapshot, ())
        self.assertEqual(report.service_state_snapshot, ())
        self.assertEqual(report.state_mutations, ())

    def test_no_incident_action_ever_emitted(self):
        fixtures = [
            full_fixture(),
            full_fixture(verification=None),
            full_fixture(fields=()),
            full_fixture(probe_time=REFERENCE_TIME - 10_000.0),
        ]
        for fixture in fixtures:
            report = mod.evaluate_baseline(fixture)
            self.assertIsNone(report.incident_action)

    def test_format_report_is_bounded_and_deterministic(self):
        report = mod.evaluate_baseline(full_fixture(fields=()))
        text = mod.format_report(report)
        self.assertLessEqual(len(text), mod.MAX_REPORT_LENGTH)
        self.assertIn(f"verdict={report.verdict}", text)
        self.assertIn("incident_action=None", text)
        self.assertEqual(text, mod.format_report(report))

    def test_reason_taxonomy_is_disjoint(self):
        self.assertEqual(
            frozenset(mod.UNKNOWN_REASONS) & frozenset(mod.REJECT_REASONS), frozenset()
        )
        self.assertIn(mod.ABSENT_METRIC, mod.UNKNOWN_REASONS)
        self.assertIn(mod.SYNTHETIC_ACTIVITY, mod.REJECT_REASONS)
        self.assertIn(mod.CONFLATED_EVIDENCE, mod.REJECT_REASONS)


if __name__ == "__main__":
    unittest.main()
