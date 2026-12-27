"""Nominal, boundary, crash, replay and adversarial recovery tests.

Every healthy or degraded snapshot is produced by the real sibling collector;
the reused health guard is never replaced by a hand-written PASS verdict.
All release actions and crashes are in-memory fixtures with no external effect.
"""
from __future__ import annotations

import copy
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_adversarial_health_failover_recovery as recovery  # noqa: E402
import v27_host_health_telemetry as health  # noqa: E402
import v27_rollback_guard_health_telemetry as guard  # noqa: E402

NOW = 1_760_000_000.0


def nominal_readings(**overrides):
    readings = {
        health.MEM_TOTAL_KIB: 12_211_460,
        health.MEM_AVAILABLE_KIB: 8_000_000,
        health.LOAD1: 0.4,
        health.LOAD5: 0.3,
        health.LOAD15: 0.2,
        health.CPU_COUNT: 4,
        health.DISK_FREE_BYTES: 900_000_000,
        health.DISK_TOTAL_BYTES: 1_000_000_000,
        health.CGROUP_MEM_USAGE_BYTES: 100_000_000,
        health.CGROUP_MEM_LIMIT_BYTES: 1_000_000_000,
        health.RESTARTS: 0,
    }
    readings.update(overrides)
    return readings


def snapshot(*, at=NOW, source="probe:adversarial-recovery", **overrides):
    return health.build_snapshot(nominal_readings(**overrides), now=at, source=source)


def release(release_id="release-a", **payload):
    return {"release_id": release_id, "payload": payload or {"artifact": "candidate/A"}}


def rebind(snapshot_payload):
    snapshot_payload["snapshot_sha256"] = health.snapshot_hash(snapshot_payload)
    return snapshot_payload


_DEFAULT = object()


def integrate(state, snap=_DEFAULT, release_payload=_DEFAULT, **kwargs):
    kwargs.setdefault("now", NOW)
    if release_payload is _DEFAULT:
        release_payload = release()
    if snap is _DEFAULT:
        snap = snapshot()
    return recovery.integrate_release(
        state, release_payload, snap, **kwargs,
    )


class NominalFailoverRecoveryTests(unittest.TestCase):
    def test_nominal_commit_binds_health_and_records_one_action(self):
        snap = snapshot()
        result = integrate(recovery.initial_state(), snap)
        self.assertEqual(result["status"], recovery.STATUS_COMMITTED)
        self.assertTrue(result["release_authorized"])
        self.assertTrue(result["changed"])
        self.assertEqual(result["release_action_count"], 1)
        self.assertIsNone(result["state"]["journal"])
        self.assertFalse(result["state"]["failover"]["active"])
        self.assertEqual(result["state"]["last_verified_health"], snap)
        action = result["state"]["release_actions"]["release-a"]
        self.assertEqual(action["health_sha256"], snap["snapshot_sha256"])
        self.assertEqual(action["action"], "RELEASE")
        self.assertEqual(result["source_refs"], ["PRODUCT:F05", "PRODUCT:F06"])

    def test_outage_failover_then_restart_has_no_duplicate_release(self):
        failed = integrate(
            recovery.initial_state(), snapshot(), now=NOW + 60.001,
            release_payload=release("release-outage"),
        )
        self.assertEqual(failed["status"], recovery.STATUS_FAILOVER)
        self.assertTrue(failed["state"]["failover"]["active"])
        self.assertEqual(failed["release_action_count"], 0)

        restart_health = snapshot(at=NOW + 61.0)
        crashed = integrate(
            failed["state"], restart_health, release("release-outage"),
            now=NOW + 61.0, crash_after=recovery.PHASE_ACTION_RECORDED,
        )
        self.assertEqual(crashed["status"], recovery.STATUS_CRASHED)
        self.assertFalse(crashed["release_authorized"])
        self.assertEqual(crashed["release_action_count"], 1)

        recovered = recovery.recover_after_restart(
            crashed["state"], snapshot(at=NOW + 62.0), now=NOW + 62.0,
            attempt_id="restart-1",
        )
        self.assertEqual(recovered["status"], recovery.STATUS_RECOVERED)
        self.assertTrue(recovered["release_authorized"])
        self.assertEqual(recovered["release_action_count"], 1)
        self.assertIsNone(recovered["state"]["journal"])
        original_action = recovered["state"]["release_actions"]["release-outage"]

        replay = recovery.recover_after_restart(
            recovered["state"], snapshot(at=NOW + 62.0), now=NOW + 62.0,
            attempt_id="restart-1",
        )
        self.assertEqual(replay["status"], recovery.STATUS_IDEMPOTENT)
        self.assertFalse(replay["changed"])
        self.assertEqual(replay["state"], recovered["state"])
        noop = recovery.recover_after_restart(
            replay["state"], snapshot(at=NOW + 63.0), now=NOW + 63.0,
            attempt_id="restart-2",
        )
        self.assertEqual(noop["status"], recovery.STATUS_NOOP)
        self.assertEqual(noop["release_action_count"], 1)
        self.assertEqual(noop["state"]["release_actions"]["release-outage"], original_action)

    def test_partial_integration_rolls_back_to_last_verified_health(self):
        verified = snapshot()
        crashed = integrate(
            recovery.initial_state(), verified,
            crash_after=recovery.PHASE_PARTIAL,
        )
        self.assertEqual(crashed["state"]["journal"]["phase"], recovery.PHASE_PARTIAL)

        rolled = recovery.observe_health(crashed["state"], verified, now=NOW + 60.001)
        self.assertEqual(rolled["status"], recovery.STATUS_ROLLED_BACK)
        self.assertEqual(rolled["reason"], guard.REASON_STALE_TELEMETRY)
        self.assertFalse(rolled["release_authorized"])
        self.assertEqual(rolled["release_action_count"], 0)
        self.assertIsNone(rolled["state"]["journal"])
        self.assertEqual(rolled["state"]["last_verified_health"], verified)
        self.assertTrue(rolled["state"]["failover"]["active"])
        boundary = rolled["recovery_boundary"]
        self.assertEqual(boundary["from_phase"], recovery.PHASE_PARTIAL)
        self.assertEqual(boundary["restored_health_sha256"], verified["snapshot_sha256"])
        self.assertEqual(boundary["transaction_id"], crashed["state"]["journal"]["transaction_id"])
        self.assertFalse(boundary["removed_release_action"])

        restarted = recovery.recover_after_restart(
            rolled["state"], snapshot(at=NOW + 61.0), now=NOW + 61.0,
            attempt_id="after-rollback",
        )
        self.assertEqual(restarted["status"], recovery.STATUS_RECOVERED)
        self.assertFalse(restarted["release_authorized"])
        self.assertEqual(restarted["release_action_count"], 0)
        self.assertFalse(restarted["state"]["failover"]["active"])

    def test_every_crash_phase_has_a_valid_bounded_restart_path(self):
        for phase in recovery.CRASH_POINTS:
            with self.subTest(phase=phase):
                crashed = integrate(recovery.initial_state(), crash_after=phase)
                inspection = recovery.inspect_state(crashed["state"])
                self.assertTrue(inspection["pending_transaction"])
                self.assertEqual(inspection["pending_phase"], phase)
                result = recovery.recover_after_restart(
                    crashed["state"], snapshot(at=NOW + 1.0), now=NOW + 1.0,
                    attempt_id=f"recover-{phase}",
                )
                self.assertEqual(result["status"], recovery.STATUS_RECOVERED)
                self.assertTrue(result["release_authorized"])
                self.assertEqual(result["release_action_count"], 1)
                self.assertEqual(result["recovery_attempts"], 1)

    def test_healthy_observation_does_not_complete_open_transaction(self):
        crashed = integrate(recovery.initial_state(), crash_after=recovery.PHASE_PARTIAL)
        observed = recovery.observe_health(
            crashed["state"], snapshot(at=NOW + 1.0), now=NOW + 1.0,
        )
        self.assertEqual(observed["status"], recovery.STATUS_NOOP)
        self.assertEqual(observed["reason"], recovery.REASON_PENDING_TRANSACTION)
        self.assertFalse(observed["changed"])
        self.assertEqual(observed["release_action_count"], 0)
        self.assertIsNotNone(observed["state"]["journal"])

    def test_idempotent_release_replay_preserves_original_action(self):
        committed = integrate(recovery.initial_state())
        original = copy.deepcopy(committed["state"])
        replayed = integrate(
            committed["state"], snapshot(at=NOW + 1.0), now=NOW + 1.0,
        )
        self.assertEqual(replayed["status"], recovery.STATUS_IDEMPOTENT)
        self.assertTrue(replayed["release_authorized"])
        self.assertFalse(replayed["changed"])
        self.assertEqual(replayed["state"], original)
        self.assertEqual(replayed["release_action_count"], 1)


class FreshnessAndAdversarialTelemetryTests(unittest.TestCase):
    def test_freshness_boundary_is_inclusive_then_fails_closed(self):
        at_boundary = integrate(recovery.initial_state(), snapshot(), now=NOW + 60.0)
        self.assertEqual(at_boundary["status"], recovery.STATUS_COMMITTED)
        beyond = integrate(recovery.initial_state(), snapshot(), now=NOW + 60.001)
        self.assertEqual(beyond["status"], recovery.STATUS_FAILOVER)
        self.assertEqual(beyond["reason"], guard.REASON_STALE_TELEMETRY)
        self.assertFalse(beyond["release_authorized"])
        self.assertEqual(beyond["release_action_count"], 0)

    def test_stale_and_future_evidence_cannot_authorize_release(self):
        cases = (
            (NOW + 61.0, guard.REASON_STALE_TELEMETRY),
            (NOW - 0.001, guard.REASON_FUTURE_TIMESTAMP),
        )
        for now, expected in cases:
            with self.subTest(reason=expected):
                result = integrate(recovery.initial_state(), now=now)
                self.assertEqual(result["status"], recovery.STATUS_FAILOVER)
                self.assertEqual(result["reason"], expected)
                self.assertFalse(result["release_authorized"])
                self.assertEqual(result["release_action_count"], 0)

    def test_content_tampering_invalidates_digest_and_denies_release(self):
        forged = snapshot()
        forged["metrics"][health.LOAD1]["value"] = 0.0
        result = integrate(recovery.initial_state(), forged)
        self.assertEqual(result["status"], recovery.STATUS_FAILOVER)
        self.assertEqual(result["reason"], guard.REASON_CORRUPT_TELEMETRY)
        self.assertFalse(result["release_authorized"])
        self.assertIsNone(result["state"]["last_verified_health"])

    def test_recomputed_hash_cannot_forge_collector_healthy_semantics(self):
        forged = snapshot(**{health.LOAD1: 99.0})
        self.assertEqual(forged["tier"], health.TIER_CRITICAL)
        forged["tier"] = health.TIER_NOMINAL
        forged["factors"] = []
        forged["derived"] = {}
        rebind(forged)
        result = integrate(recovery.initial_state(), forged)
        self.assertEqual(result["status"], recovery.STATUS_FAILOVER)
        self.assertEqual(result["reason"], guard.REASON_CORRUPT_TELEMETRY)
        self.assertFalse(result["release_authorized"])
        self.assertEqual(result["release_action_count"], 0)

    def test_unknown_and_pressure_snapshots_never_authorize_progression(self):
        unknown_readings = nominal_readings()
        del unknown_readings[health.RESTARTS]
        unknown = health.build_snapshot(unknown_readings, now=NOW, source="probe:unknown")
        elevated = snapshot(**{health.LOAD1: 4.0})
        critical = snapshot(**{health.LOAD1: 99.0})
        for snap, expected in (
            (unknown, guard.REASON_HEALTH_UNKNOWN),
            (elevated, guard.REASON_HEALTH_THRESHOLD_BREACH),
            (critical, guard.REASON_HEALTH_THRESHOLD_BREACH),
        ):
            with self.subTest(tier=snap["tier"]):
                result = integrate(recovery.initial_state(), snap)
                self.assertEqual(result["status"], recovery.STATUS_FAILOVER)
                self.assertEqual(result["reason"], expected)
                self.assertFalse(result["release_authorized"])

    def test_malformed_health_and_invalid_evaluation_parameters_fail_closed(self):
        cases = (
            (None, NOW), ([], NOW), ("OK", NOW), (object(), NOW),
            (snapshot(), float("nan")), (snapshot(), True),
        )
        for snap, now in cases:
            with self.subTest(kind=type(snap).__name__, now=repr(now)):
                result = integrate(recovery.initial_state(), snap, now=now)
                self.assertEqual(result["status"], recovery.STATUS_FAILOVER)
                self.assertFalse(result["release_authorized"])
                self.assertEqual(result["release_action_count"], 0)
                json.dumps(result, allow_nan=False)

    def test_invalid_health_during_restart_rolls_back_and_replay_is_idempotent(self):
        crashed = integrate(recovery.initial_state(), crash_after=recovery.PHASE_PARTIAL)
        rolled = recovery.recover_after_restart(
            crashed["state"], snapshot(), now=NOW + 61.0, attempt_id="bad-health-1",
        )
        self.assertEqual(rolled["status"], recovery.STATUS_ROLLED_BACK)
        self.assertEqual(rolled["recovery_attempts"], 1)
        self.assertEqual(rolled["release_action_count"], 0)
        self.assertEqual(rolled["recovery_boundary"]["attempt_id"], "bad-health-1")

        replay = recovery.recover_after_restart(
            rolled["state"], snapshot(), now=NOW + 61.0, attempt_id="bad-health-1",
        )
        self.assertEqual(replay["status"], recovery.STATUS_IDEMPOTENT)
        self.assertFalse(replay["changed"])
        self.assertEqual(replay["recovery_attempts"], 1)

        restarted = recovery.recover_after_restart(
            replay["state"], snapshot(at=NOW + 62.0), now=NOW + 62.0,
            attempt_id="good-health-2",
        )
        self.assertEqual(restarted["status"], recovery.STATUS_RECOVERED)
        self.assertFalse(restarted["release_authorized"])
        self.assertEqual(restarted["release_action_count"], 0)
        self.assertEqual(restarted["recovery_attempts"], 2)


class BoundedRetryAndTamperTests(unittest.TestCase):
    def test_repeated_crash_replays_are_idempotent_and_bounded(self):
        crashed = integrate(
            recovery.initial_state(max_recovery_attempts=2),
            crash_after=recovery.PHASE_PARTIAL,
        )
        first = recovery.recover_after_restart(
            crashed["state"], snapshot(at=NOW + 1.0), now=NOW + 1.0,
            attempt_id="retry-1", crash_after=recovery.PHASE_PARTIAL,
        )
        self.assertEqual(first["status"], recovery.STATUS_CRASHED)
        self.assertEqual(first["recovery_attempts"], 1)
        self.assertEqual(first["release_action_count"], 0)

        replay = recovery.recover_after_restart(
            first["state"], snapshot(at=NOW + 1.0), now=NOW + 1.0,
            attempt_id="retry-1", crash_after=recovery.PHASE_ACTION_RECORDED,
        )
        self.assertEqual(replay["status"], recovery.STATUS_IDEMPOTENT)
        self.assertEqual(replay["recovery_attempts"], 1)
        self.assertFalse(replay["changed"])

        second = recovery.recover_after_restart(
            first["state"], snapshot(at=NOW + 2.0), now=NOW + 2.0,
            attempt_id="retry-2", crash_after=recovery.PHASE_ACTION_RECORDED,
        )
        self.assertEqual(second["status"], recovery.STATUS_CRASHED)
        self.assertEqual(second["recovery_attempts"], 2)
        self.assertEqual(second["remaining_recovery_attempts"], 0)
        self.assertEqual(second["release_action_count"], 1)
        self.assertFalse(second["release_authorized"])

        blocked = recovery.recover_after_restart(
            second["state"], snapshot(at=NOW + 3.0), now=NOW + 3.0,
            attempt_id="retry-3",
        )
        self.assertEqual(blocked["status"], recovery.STATUS_BLOCKED)
        self.assertEqual(blocked["reason"], recovery.REASON_RETRY_LIMIT_EXHAUSTED)
        self.assertFalse(blocked["release_authorized"])
        self.assertEqual(blocked["recovery_attempts"], 2)
        self.assertEqual(blocked["release_action_count"], 1)
        self.assertIsNotNone(blocked["state"]["journal"])

        second_replay = recovery.recover_after_restart(
            blocked["state"], snapshot(at=NOW + 2.0), now=NOW + 2.0,
            attempt_id="retry-2",
        )
        self.assertEqual(second_replay["status"], recovery.STATUS_IDEMPOTENT)
        self.assertEqual(second_replay["state"], second["state"])

    def test_retry_exhaustion_cannot_be_waived_by_new_integration(self):
        crashed = integrate(
            recovery.initial_state(max_recovery_attempts=1),
            crash_after=recovery.PHASE_PARTIAL,
        )
        rolled = recovery.recover_after_restart(
            crashed["state"], snapshot(), now=NOW + 61.0, attempt_id="only-retry",
        )
        self.assertEqual(rolled["status"], recovery.STATUS_ROLLED_BACK)
        self.assertEqual(rolled["remaining_recovery_attempts"], 0)

        blocked_restart = recovery.recover_after_restart(
            rolled["state"], snapshot(at=NOW + 62.0), now=NOW + 62.0,
            attempt_id="extra-retry",
        )
        self.assertEqual(blocked_restart["status"], recovery.STATUS_BLOCKED)
        self.assertTrue(blocked_restart["state"]["failover"]["active"])

        bypass = integrate(
            blocked_restart["state"], snapshot(at=NOW + 62.0), now=NOW + 62.0,
        )
        self.assertEqual(bypass["status"], recovery.STATUS_BLOCKED)
        self.assertEqual(bypass["reason"], recovery.REASON_RETRY_LIMIT_EXHAUSTED)
        self.assertFalse(bypass["release_authorized"])
        self.assertEqual(bypass["release_action_count"], 0)

    def test_zero_retry_budget_allows_initial_commit_but_no_crash_recovery(self):
        committed = integrate(recovery.initial_state(max_recovery_attempts=0))
        self.assertEqual(committed["status"], recovery.STATUS_COMMITTED)
        crashed = integrate(
            recovery.initial_state(max_recovery_attempts=0),
            release_payload=release("release-crash"), crash_after=recovery.PHASE_PREPARED,
        )
        blocked = recovery.recover_after_restart(
            crashed["state"], snapshot(at=NOW + 1.0), now=NOW + 1.0,
            attempt_id="not-admitted",
        )
        self.assertEqual(blocked["status"], recovery.STATUS_BLOCKED)
        self.assertEqual(blocked["recovery_attempts"], 0)
        self.assertEqual(blocked["release_action_count"], 0)

    def test_attempt_id_cannot_be_rebound_to_different_evidence(self):
        crashed = integrate(recovery.initial_state(), crash_after=recovery.PHASE_PARTIAL)
        first = recovery.recover_after_restart(
            crashed["state"], snapshot(at=NOW + 1.0), now=NOW + 1.0,
            attempt_id="stable-attempt", crash_after=recovery.PHASE_PREPARED,
        )
        original = copy.deepcopy(first["state"])
        with self.assertRaises(recovery.RecoveryError) as caught:
            recovery.recover_after_restart(
                first["state"], snapshot(at=NOW + 2.0), now=NOW + 2.0,
                attempt_id="stable-attempt",
            )
        self.assertEqual(caught.exception.reason, recovery.REASON_ATTEMPT_CONFLICT)
        self.assertEqual(first["state"], original)

    def test_open_transaction_and_duplicate_conflict_are_refused(self):
        crashed = integrate(recovery.initial_state(), crash_after=recovery.PHASE_PARTIAL)
        with self.assertRaises(recovery.RecoveryError) as pending:
            integrate(crashed["state"], release_payload=release("release-b"))
        self.assertEqual(pending.exception.reason, recovery.REASON_PENDING_TRANSACTION)

        committed = integrate(recovery.initial_state())
        with self.assertRaises(recovery.RecoveryError) as duplicate:
            integrate(committed["state"], release_payload=release("release-a", artifact="other"))
        self.assertEqual(duplicate.exception.reason, recovery.REASON_DUPLICATE_CONFLICT)

    def test_tampered_journal_action_and_boundary_are_rejected(self):
        crashed = integrate(
            recovery.initial_state(), crash_after=recovery.PHASE_ACTION_RECORDED,
        )
        journal_tamper = copy.deepcopy(crashed["state"])
        journal_tamper["journal"]["phase"] = recovery.PHASE_PARTIAL
        with self.assertRaises(recovery.RecoveryError) as journal_error:
            recovery.inspect_state(journal_tamper)
        self.assertEqual(journal_error.exception.reason, recovery.REASON_JOURNAL_MISMATCH)

        action_tamper = copy.deepcopy(crashed["state"])
        action_tamper["release_actions"]["release-a"]["release_sha256"] = "0" * 64
        with self.assertRaises(recovery.RecoveryError) as action_error:
            recovery.inspect_state(action_tamper)
        self.assertEqual(action_error.exception.reason, recovery.REASON_ACTION_MISMATCH)

        partial = integrate(recovery.initial_state(), crash_after=recovery.PHASE_PARTIAL)
        rolled = recovery.observe_health(partial["state"], snapshot(), now=NOW + 61.0)
        boundary_tamper = copy.deepcopy(rolled["state"])
        boundary_tamper["recovery_boundary"]["from_phase"] = recovery.PHASE_PREPARED
        with self.assertRaises(recovery.RecoveryError) as boundary_error:
            recovery.inspect_state(boundary_tamper)
        self.assertEqual(boundary_error.exception.reason, recovery.REASON_BOUNDARY_MISMATCH)

    def test_invalid_limits_releases_crash_points_and_attempt_ids(self):
        for bad_limit in (-1, 1.5, True, "3", None):
            with self.subTest(limit=bad_limit):
                with self.assertRaises(recovery.RecoveryError):
                    recovery.initial_state(max_recovery_attempts=bad_limit)
        for bad_release in (
            None, {}, {"release_id": "", "payload": {}},
            {"release_id": "bad id", "payload": {}},
            {"release_id": "ok", "payload": None},
        ):
            with self.subTest(release=bad_release):
                with self.assertRaises(recovery.RecoveryError):
                    integrate(recovery.initial_state(), release_payload=bad_release)
        with self.assertRaises(recovery.RecoveryError) as crash_error:
            integrate(recovery.initial_state(), crash_after="AFTER_RELEASE")
        self.assertEqual(crash_error.exception.reason, recovery.REASON_INVALID_CRASH_POINT)
        for bad_attempt in (None, "", "bad id", 3, True):
            with self.subTest(attempt=bad_attempt):
                with self.assertRaises(recovery.RecoveryError):
                    recovery.recover_after_restart(
                        recovery.initial_state(), snapshot(), now=NOW, attempt_id=bad_attempt,
                    )


class StateContractTests(unittest.TestCase):
    def test_caller_owned_inputs_are_never_mutated(self):
        state = recovery.initial_state()
        snap = snapshot()
        release_payload = release("release-immutable", nested={"values": [1, 2]})
        original_state = copy.deepcopy(state)
        original_snap = copy.deepcopy(snap)
        original_release = copy.deepcopy(release_payload)
        crashed = integrate(
            state, snap, release_payload, crash_after=recovery.PHASE_PARTIAL,
        )
        self.assertEqual(state, original_state)
        self.assertEqual(snap, original_snap)
        self.assertEqual(release_payload, original_release)
        crashed_copy = copy.deepcopy(crashed["state"])
        recovered = recovery.recover_after_restart(
            crashed["state"], snap, now=NOW, attempt_id="immutable-restart",
        )
        self.assertEqual(crashed["state"], crashed_copy)
        self.assertEqual(snap, original_snap)
        self.assertIsNot(recovered["state"], crashed["state"])

    def test_inspection_export_and_result_hashes_are_deterministic(self):
        crashed = integrate(recovery.initial_state(), crash_after=recovery.PHASE_PARTIAL)
        inspection = recovery.inspect_state(crashed["state"])
        self.assertEqual(inspection["release_action_count"], 0)
        self.assertEqual(inspection["recovery_attempts"], 0)
        self.assertEqual(inspection["state_sha256"], recovery.state_hash(crashed["state"]))
        exported = recovery.export_json(crashed)
        self.assertEqual(exported, recovery.canonical(crashed))
        self.assertEqual(json.loads(exported)["status"], recovery.STATUS_CRASHED)
        recomputed = recovery._hash({k: v for k, v in crashed.items() if k != "result_sha256"})
        self.assertEqual(crashed["result_sha256"], recomputed)

    def test_attempt_ledger_cannot_be_inflated_or_reset(self):
        crashed = integrate(recovery.initial_state(), crash_after=recovery.PHASE_PREPARED)
        recovered = recovery.recover_after_restart(
            crashed["state"], snapshot(at=NOW + 1.0), now=NOW + 1.0,
            attempt_id="ledger-1",
        )
        reset = copy.deepcopy(recovered["state"])
        reset["recovery_attempts"] = 0
        with self.assertRaises(recovery.RecoveryError):
            recovery.inspect_state(reset)
        inflated = copy.deepcopy(recovered["state"])
        inflated["recovery_attempts"] = 99
        with self.assertRaises(recovery.RecoveryError):
            recovery.inspect_state(inflated)


if __name__ == "__main__":
    unittest.main()
