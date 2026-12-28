"""Nominal, boundary and adversarial tests for rollback-safe drop-in guarding.

All activation and interruption scenarios run against isolated temporary files.
No systemctl, service, network, production path or external state is touched.
"""
from __future__ import annotations

import json
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_host_health_telemetry as h  # noqa: E402
import v27_rollback_guard_health_telemetry as rg  # noqa: E402

NOW = 1_700_000_000.0
OLD = b"[Service]\nRestart=no\n"
NEW = "[Service]\nRestart=on-failure\n"


def nominal_readings(**overrides):
    readings = {
        h.MEM_TOTAL_KIB: 12_211_460,
        h.MEM_AVAILABLE_KIB: 8_000_000,
        h.LOAD1: 0.5,
        h.LOAD5: 0.4,
        h.LOAD15: 0.3,
        h.CPU_COUNT: 2,
        h.DISK_FREE_BYTES: 50_000_000_000,
        h.DISK_TOTAL_BYTES: 100_000_000_000,
        h.CGROUP_MEM_USAGE_BYTES: 1_000_000_000,
        h.CGROUP_MEM_LIMIT_BYTES: 8_000_000_000,
        h.RESTARTS: 0,
    }
    readings.update(overrides)
    return readings


def snapshot(**overrides):
    return h.build_snapshot(
        nominal_readings(**overrides), now=NOW, source="probe:rollback-fixture"
    )


def rebind(payload):
    """Recompute evidence after a structural adversarial fixture mutation."""
    payload["snapshot_sha256"] = h.snapshot_hash(payload)
    return payload


class HealthTelemetryGuardTests(unittest.TestCase):
    def test_nominal_digest_bound_snapshot_allows_application(self):
        decision = rg.assess_health_telemetry(snapshot(), now=NOW)
        self.assertEqual(decision["decision"], rg.DECISION_ALLOW)
        self.assertTrue(decision["allowed"])
        self.assertIsNone(decision["reason"])
        self.assertTrue(rg.is_telemetry_healthy(snapshot(), now=NOW))
        self.assertEqual(rg.evaluate_health_guard(snapshot(), now=NOW), decision)

    def test_freshness_boundary_is_inclusive_then_stale(self):
        snap = snapshot()
        at_boundary = rg.assess_health_telemetry(snap, now=NOW + 60.0)
        self.assertTrue(at_boundary["allowed"])
        beyond = rg.assess_health_telemetry(snap, now=NOW + 60.001)
        self.assertFalse(beyond["allowed"])
        self.assertEqual(beyond["reason"], rg.REASON_STALE_TELEMETRY)
        self.assertIn("age", beyond["detail"])

    def test_individual_probe_staleness_is_not_hidden_by_fresh_collection(self):
        readings = nominal_readings()
        readings[h.LOAD1] = {
            "value": 0.5, "observed_at": NOW - 5.0, "source": "proc/loadavg"
        }
        snap = h.build_snapshot(readings, now=NOW, source="probe:fixture")
        self.assertTrue(rg.assess_health_telemetry(snap, now=NOW + 55.0)["allowed"])
        denied = rg.assess_health_telemetry(snap, now=NOW + 55.01)
        self.assertEqual(denied["reason"], rg.REASON_STALE_TELEMETRY)
        self.assertIn(h.LOAD1, denied["detail"])

    def test_future_timestamp_and_tolerance_boundary(self):
        snap = snapshot()
        allowed = rg.assess_health_telemetry(
            snap, now=NOW - 5.0, future_tolerance_s=5.0
        )
        self.assertTrue(allowed["allowed"])
        denied = rg.assess_health_telemetry(
            snap, now=NOW - 5.001, future_tolerance_s=5.0
        )
        self.assertEqual(denied["reason"], rg.REASON_FUTURE_TIMESTAMP)

    def test_missing_top_level_timestamps_never_look_healthy(self):
        for key in ("now", "observed_at"):
            with self.subTest(key=key):
                snap = snapshot()
                del snap[key]
                decision = rg.assess_health_telemetry(snap, now=NOW)
                self.assertFalse(decision["allowed"])
                self.assertFalse(rg.is_telemetry_healthy(snap, now=NOW))
                self.assertEqual(decision["reason"], rg.REASON_MISSING_TIMESTAMP)
                self.assertIn(key, decision["detail"])

    def test_missing_metric_timestamp_is_explicitly_denied_even_with_new_digest(self):
        snap = snapshot()
        del snap["metrics"][h.LOAD1]["observed_at"]
        rebind(snap)
        decision = rg.assess_health_telemetry(snap, now=NOW)
        self.assertEqual(decision["reason"], rg.REASON_MISSING_TIMESTAMP)
        self.assertIn(h.LOAD1, decision["detail"])

    def test_null_metric_timestamp_is_not_a_fresh_default(self):
        snap = snapshot()
        snap["metrics"][h.RESTARTS]["observed_at"] = None
        rebind(snap)
        decision = rg.assess_health_telemetry(snap, now=NOW)
        self.assertFalse(decision["allowed"])
        self.assertEqual(decision["reason"], rg.REASON_MISSING_TIMESTAMP)

    def test_inconsistent_collection_and_observation_clocks_are_denied(self):
        snap = snapshot()
        # Build an internally inconsistent but hash-valid adversarial payload.
        snap["observed_at"] = NOW + 1.5
        snap["now"] = NOW + 1.0
        for metric in snap["metrics"].values():
            metric["observed_at"] = NOW + 1.0
            metric["age_s"] = 1.0
        rebind(snap)
        decision = rg.assess_health_telemetry(snap, now=NOW + 2.0)
        self.assertEqual(decision["reason"], rg.REASON_INCONSISTENT_TIMESTAMP)

    def test_content_tampering_invalidates_digest(self):
        snap = snapshot()
        snap["metrics"][h.LOAD1]["value"] = 0.0
        decision = rg.assess_health_telemetry(snap, now=NOW)
        self.assertFalse(decision["allowed"])
        self.assertEqual(decision["reason"], rg.REASON_CORRUPT_TELEMETRY)
        self.assertIn("sha256", decision["detail"])

    def test_malformed_hash_and_unhashable_payload_are_corrupt(self):
        bad_hash = snapshot()
        bad_hash["snapshot_sha256"] = "0" * 64
        unhashable = snapshot()
        unhashable["metrics"] = object()
        for snap in (bad_hash, unhashable):
            with self.subTest(kind="hash" if snap is bad_hash else "mapping"):
                decision = rg.assess_health_telemetry(snap, now=NOW)
                self.assertFalse(decision["allowed"])
                self.assertEqual(decision["reason"], rg.REASON_CORRUPT_TELEMETRY)

    def test_non_mapping_wrong_schema_and_bad_status_fail_closed(self):
        cases = (None, [], "OK", {"schema": "other"}, snapshot() | {"status": "YES"})
        for snap in cases:
            with self.subTest(snap=repr(snap)[:60]):
                decision = rg.assess_health_telemetry(snap, now=NOW)
                self.assertFalse(decision["allowed"])
                self.assertTrue(decision["reason"])

    def test_valid_unknown_snapshot_is_not_promoted_to_healthy(self):
        readings = nominal_readings()
        del readings[h.RESTARTS]
        snap = h.build_snapshot(readings, now=NOW, source="probe:fixture")
        self.assertEqual(snap["status"], h.STATUS_UNKNOWN)
        decision = rg.assess_health_telemetry(snap, now=NOW)
        self.assertEqual(decision["reason"], rg.REASON_HEALTH_UNKNOWN)
        self.assertFalse(decision["allowed"])

    def test_elevated_and_critical_pressure_block_application(self):
        cases = (
            (h.TIER_ELEVATED, {h.MEM_TOTAL_KIB: 1_000_000, h.MEM_AVAILABLE_KIB: 250_000}),
            (h.TIER_CRITICAL, {h.MEM_TOTAL_KIB: 1_000_000, h.MEM_AVAILABLE_KIB: 100_000}),
        )
        for expected_tier, overrides in cases:
            with self.subTest(tier=expected_tier):
                snap = snapshot(**overrides)
                self.assertEqual(snap["tier"], expected_tier)
                decision = rg.assess_health_telemetry(snap, now=NOW)
                self.assertEqual(
                    decision["reason"], rg.REASON_HEALTH_THRESHOLD_BREACH
                )
                self.assertFalse(decision["allowed"])

    def test_non_finite_metric_or_timestamp_is_corrupt_not_healthy(self):
        for bad in (float("nan"), float("inf"), True, "1700000000"):
            with self.subTest(bad=bad):
                snap = snapshot()
                snap["metrics"][h.LOAD1]["observed_at"] = bad
                decision = rg.assess_health_telemetry(snap, now=NOW)
                self.assertEqual(decision["reason"], rg.REASON_CORRUPT_TELEMETRY)
                self.assertFalse(decision["allowed"])

    def test_recomputed_hash_cannot_make_impossible_ok_readings_healthy(self):
        mutations = ("negative", "pressure", "factor")
        for mutation in mutations:
            with self.subTest(mutation=mutation):
                snap = snapshot()
                if mutation == "negative":
                    snap["metrics"][h.LOAD1]["value"] = -0.5
                elif mutation == "pressure":
                    snap["tier"] = h.TIER_NOMINAL
                    snap["metrics"][h.LOAD1]["value"] = 99.0
                else:
                    snap["factors"][0]["tier"] = h.TIER_CRITICAL
                rebind(snap)
                decision = rg.assess_health_telemetry(snap, now=NOW)
                self.assertFalse(decision["allowed"])
                self.assertEqual(decision["reason"], rg.REASON_CORRUPT_TELEMETRY)

    def test_invalid_evaluation_clock_and_windows_fail_closed(self):
        cases = (
            {"now": float("nan")},
            {"now": True},
            {"now": NOW, "stale_after_s": -1},
            {"now": NOW, "stale_after_s": float("inf")},
            {"now": NOW, "future_tolerance_s": -0.1},
            {"now": NOW, "future_tolerance_s": True},
        )
        for kwargs in cases:
            with self.subTest(kwargs=kwargs):
                decision = rg.assess_health_telemetry(snapshot(), **kwargs)
                self.assertFalse(decision["allowed"])
                self.assertEqual(decision["reason"], rg.REASON_INVALID_EVALUATION)


class RollbackSafeApplicationTests(unittest.TestCase):
    def setUp(self):
        self._temporary = tempfile.TemporaryDirectory(prefix="v27-rollback-fixture-")
        self.addCleanup(self._temporary.cleanup)
        self.root = pathlib.Path(self._temporary.name)
        self.dropins = self.root / "jarvis-oracle.service.d"
        self.dropins.mkdir()
        self.target = self.dropins / "10-health.conf"
        self.backup = self.dropins / "10-health.conf.bak"
        self.snap = snapshot()
        self.base = "[Unit]\nDescription=JARVIS fixture\n[Service]\nExecStart=/bin/true\n"

    def apply(self, content=NEW, **kwargs):
        arguments = {
            "now": NOW,
            "base_unit_text": self.base,
        }
        arguments.update(kwargs)
        return rg.apply_guarded_dropin(self.target, content, self.snap, **arguments)

    def assert_no_staging_files(self):
        self.assertEqual(list(self.root.rglob("*.tmp")), [])

    def test_nominal_application_commits_and_activates_candidate(self):
        active = []
        result = self.apply(activate=lambda path: active.append(path.read_bytes()))
        self.assertEqual(result["status"], rg.STATUS_APPLIED)
        self.assertEqual(result["exit_code"], 0)
        self.assertTrue(result["ok"])
        self.assertTrue(result["changed"])
        self.assertEqual(result["activation"], rg.ACTIVATION_CANDIDATE)
        self.assertEqual(self.target.read_text(encoding="utf-8"), NEW)
        self.assertEqual(active, [NEW.encode()])
        self.assertFalse(self.backup.exists())  # no previous file to back up
        self.assert_no_staging_files()

    def test_replacement_creates_exact_backup_and_preserves_mode(self):
        self.target.write_bytes(OLD)
        self.target.chmod(0o640)
        result = self.apply()
        self.assertEqual(result["exit_code"], 0)
        self.assertEqual(self.backup.read_bytes(), OLD)
        self.assertEqual(self.target.read_bytes(), NEW.encode())
        self.assertEqual(self.target.stat().st_mode & 0o777, 0o640)
        self.assertEqual(result["guard_report"]["verdict"], "PASS")
        self.assert_no_staging_files()

    def test_repeated_application_is_idempotent_without_duplicate_entries(self):
        self.target.write_bytes(OLD)
        activations = []
        first = self.apply(activate=lambda path: activations.append(path.read_bytes()))
        backup_after_first = self.backup.read_bytes()
        second = self.apply(activate=lambda path: activations.append(path.read_bytes()))
        self.assertEqual(first["status"], rg.STATUS_APPLIED)
        self.assertEqual(second["status"], rg.STATUS_UNCHANGED)
        self.assertEqual(second["exit_code"], 0)
        self.assertFalse(second["changed"])
        self.assertEqual(second["activation"], rg.ACTIVATION_NOT_NEEDED)
        self.assertEqual(activations, [NEW.encode()])
        self.assertEqual(list(self.dropins.glob("*.conf")), [self.target])
        self.assertEqual(self.target.read_text().count("Restart=on-failure"), 1)
        self.assertEqual(self.backup.read_bytes(), backup_after_first)
        self.assert_no_staging_files()

    def test_stale_health_denies_before_touching_last_known_good(self):
        self.target.write_bytes(OLD)
        calls = []
        result = self.apply(now=NOW + 61.0, activate=lambda path: calls.append(path))
        self.assertEqual(result["status"], rg.STATUS_BLOCKED)
        self.assertEqual(result["exit_code"], rg.EXIT_BLOCKED)
        self.assertEqual(result["health_decision"]["reason"], rg.REASON_STALE_TELEMETRY)
        self.assertEqual(self.target.read_bytes(), OLD)
        self.assertFalse(self.backup.exists())
        self.assertEqual(calls, [])

    def test_partial_staged_write_never_replaces_or_activates_last_known_good(self):
        self.target.write_bytes(OLD)
        active = [OLD]

        def activate(path):
            active[0] = path.read_bytes()

        def interrupted_write(stream, data):
            stream.write(data[:4])
            stream.flush()
            raise OSError("simulated interrupted partial write")

        with mock.patch.object(rg, "_write_stream", side_effect=interrupted_write):
            result = self.apply(activate=activate)
        self.assertEqual(result["status"], rg.STATUS_ERROR)
        self.assertNotEqual(result["exit_code"], 0)
        self.assertFalse(result["rollback"]["attempted"])
        self.assertEqual(self.target.read_bytes(), OLD)
        self.assertEqual(active, [OLD])
        self.assertFalse(self.backup.exists())
        self.assert_no_staging_files()

    def test_activation_interruption_restores_previous_bytes_and_active_config(self):
        self.target.write_bytes(OLD)
        active = [OLD]
        calls = []

        def activate(path):
            active[0] = path.read_bytes()
            calls.append(active[0])
            if len(calls) == 1:
                raise RuntimeError("simulated activation interruption")

        result = self.apply(activate=activate)
        self.assertEqual(result["status"], rg.STATUS_ROLLED_BACK)
        self.assertNotEqual(result["exit_code"], 0)
        self.assertTrue(result["rollback"]["attempted"])
        self.assertTrue(result["rollback"]["restored"])
        self.assertTrue(result["rollback"]["backup_preserved"])
        self.assertEqual(result["activation"], rg.ACTIVATION_PREVIOUS_RESTORED)
        self.assertEqual(self.target.read_bytes(), OLD)
        self.assertEqual(self.backup.read_bytes(), OLD)
        self.assertEqual(active, [OLD])
        self.assertEqual(calls, [NEW.encode(), OLD])
        self.assert_no_staging_files()

    def test_keyboard_interrupt_restores_previous_before_propagating(self):
        self.target.write_bytes(OLD)
        active = [OLD]
        calls = 0

        def activate(path):
            nonlocal calls
            calls += 1
            active[0] = path.read_bytes()
            if calls == 1:
                raise KeyboardInterrupt("simulated operator interruption")

        with self.assertRaises(KeyboardInterrupt):
            self.apply(activate=activate)
        self.assertEqual(calls, 2)
        self.assertEqual(self.target.read_bytes(), OLD)
        self.assertEqual(self.backup.read_bytes(), OLD)
        self.assertEqual(active, [OLD])
        self.assert_no_staging_files()

    def test_rollback_replace_failure_preserves_backup_and_returns_nonzero(self):
        self.target.write_bytes(OLD)
        real_replace = os.replace
        target_replacements = 0

        def fail_rollback_replace(src, dst):
            nonlocal target_replacements
            if pathlib.Path(dst) == self.target:
                target_replacements += 1
                if target_replacements == 2:
                    raise OSError("simulated rollback replace refusal")
            return real_replace(src, dst)

        def failed_activation(_path):
            raise RuntimeError("candidate activation failed")

        with mock.patch.object(rg.os, "replace", side_effect=fail_rollback_replace):
            result = self.apply(activate=failed_activation)
        self.assertEqual(result["status"], rg.STATUS_ROLLBACK_FAILED)
        self.assertEqual(result["exit_code"], rg.EXIT_ROLLBACK_FAILED)
        self.assertNotEqual(result["exit_code"], 0)
        self.assertFalse(result["rollback"]["restored"])
        self.assertTrue(result["rollback"]["backup_preserved"])
        self.assertIn("rollback replace refusal", result["rollback"]["rollback_error"])
        self.assertEqual(self.backup.read_bytes(), OLD)
        self.assertEqual(self.target.read_bytes(), NEW.encode())
        self.assert_no_staging_files()

    def test_rollback_activation_failure_preserves_backup_and_restored_file(self):
        self.target.write_bytes(OLD)
        calls = 0

        def activation_fails_twice(_path):
            nonlocal calls
            calls += 1
            raise RuntimeError(f"activation failure {calls}")

        result = self.apply(activate=activation_fails_twice)
        self.assertEqual(calls, 2)
        self.assertEqual(result["status"], rg.STATUS_ROLLBACK_FAILED)
        self.assertNotEqual(result["exit_code"], 0)
        self.assertTrue(result["rollback"]["restored"])
        self.assertTrue(result["rollback"]["backup_preserved"])
        self.assertEqual(result["activation"], rg.ACTIVATION_UNCERTAIN)
        self.assertEqual(self.target.read_bytes(), OLD)
        self.assertEqual(self.backup.read_bytes(), OLD)
        self.assert_no_staging_files()

    def test_first_install_activation_failure_removes_uncommitted_candidate(self):
        activations = 0

        def activate(_path):
            nonlocal activations
            activations += 1
            if activations == 1:
                raise RuntimeError("first activation failed")

        result = self.apply(activate=activate)
        self.assertEqual(result["status"], rg.STATUS_ROLLED_BACK)
        self.assertNotEqual(result["exit_code"], 0)
        self.assertFalse(self.target.exists())
        self.assertFalse(self.backup.exists())
        self.assertEqual(activations, 2)
        self.assert_no_staging_files()

    def test_target_replace_failure_leaves_old_target_active_and_backup_intact(self):
        self.target.write_bytes(OLD)
        real_replace = os.replace
        activations = []

        def fail_target_replace(src, dst):
            if pathlib.Path(dst) == self.target:
                raise OSError("simulated pre-commit replace failure")
            return real_replace(src, dst)

        with mock.patch.object(rg.os, "replace", side_effect=fail_target_replace):
            result = self.apply(activate=lambda path: activations.append(path))
        self.assertEqual(result["status"], rg.STATUS_ERROR)
        self.assertNotEqual(result["exit_code"], 0)
        self.assertFalse(result["rollback"]["attempted"])
        self.assertEqual(self.target.read_bytes(), OLD)
        self.assertEqual(self.backup.read_bytes(), OLD)
        self.assertEqual(activations, [])
        self.assert_no_staging_files()

    def test_forbidden_or_malformed_dropin_is_blocked_before_file_creation(self):
        cases = (
            "[Unit]\nWants=quant-local-model.service\n",
            "[Unit\nWants=other.service\n",
        )
        for content in cases:
            with self.subTest(content=content):
                result = self.apply(content=content)
                self.assertEqual(result["status"], rg.STATUS_BLOCKED)
                self.assertEqual(result["exit_code"], rg.EXIT_BLOCKED)
                self.assertEqual(result["reason"], rg.REASON_GUARD_DRIFT)
                self.assertIn(result["guard_report"]["verdict"], ("BLOCK", "REJECT"))
                self.assertFalse(self.target.exists())
                self.assertFalse(self.backup.exists())

    def test_forbidden_base_unit_cannot_be_hidden_by_clean_dropin(self):
        result = self.apply(base_unit_text="[Unit]\nBindsTo=quant-old.service\n")
        self.assertEqual(result["status"], rg.STATUS_BLOCKED)
        self.assertEqual(result["guard_report"]["verdict"], "BLOCK")
        self.assertFalse(self.target.exists())

    def test_guard_warning_is_not_treated_as_pass(self):
        result = self.apply(
            content="[Unit]\nWants=unapproved.service\n", allowed_units=set()
        )
        self.assertEqual(result["status"], rg.STATUS_BLOCKED)
        self.assertEqual(result["guard_report"]["verdict"], "WARN")
        self.assertFalse(self.target.exists())

    def test_invalid_content_and_path_inputs_return_errors_without_activation(self):
        invalid_utf8 = self.apply(content=b"\xff\xfe")
        self.assertEqual(invalid_utf8["status"], rg.STATUS_ERROR)
        self.assertNotEqual(invalid_utf8["exit_code"], 0)
        same_backup = self.apply(backup_path=self.target)
        self.assertEqual(same_backup["status"], rg.STATUS_ERROR)
        not_callable = self.apply(activate="systemctl")
        self.assertEqual(not_callable["status"], rg.STATUS_ERROR)
        self.assertFalse(self.target.exists())

    def test_symlink_target_is_refused_without_touching_its_destination(self):
        outside = self.root / "outside.conf"
        outside.write_bytes(OLD)
        self.target.symlink_to(outside)
        result = self.apply()
        self.assertEqual(result["status"], rg.STATUS_ERROR)
        self.assertNotEqual(result["exit_code"], 0)
        self.assertEqual(outside.read_bytes(), OLD)
        self.assertTrue(self.target.is_symlink())

    def test_without_activation_callback_no_activation_claim_is_made(self):
        result = self.apply()
        self.assertEqual(result["exit_code"], 0)
        self.assertEqual(result["activation"], rg.ACTIVATION_NOT_REQUESTED)
        self.assertEqual(self.target.read_bytes(), NEW.encode())

    def test_result_is_json_serializable_and_aliases_share_contract(self):
        result = rg.apply_dropin_guard(
            self.target,
            NEW.encode("utf-8"),
            self.snap,
            now=NOW,
            base_unit_text=self.base,
        )
        encoded = json.dumps(result, sort_keys=True, allow_nan=False)
        self.assertIn('"exit_code": 0', encoded)
        self.assertEqual(result["schema"], rg.SCHEMA)
        self.assertEqual(result["source_refs"], list(rg.SOURCE_REFS))


if __name__ == "__main__":
    unittest.main()
