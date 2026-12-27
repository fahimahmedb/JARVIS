"""Nominal, restart, replay, persistence and adversarial rollback tests."""
from __future__ import annotations

import copy
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_host_health_telemetry as hh  # noqa: E402
import v27_restart_safe_rollback_reconcile as rr  # noqa: E402
import v27_rollback_guard_health_telemetry as rg  # noqa: E402

NOW = 1760000000.0
_DEFAULT = object()


def _readings() -> dict:
    return {
        hh.MEM_TOTAL_KIB: 12211460,
        hh.MEM_AVAILABLE_KIB: 8000000,
        hh.LOAD1: 0.4,
        hh.LOAD5: 0.3,
        hh.LOAD15: 0.2,
        hh.CPU_COUNT: 4,
        hh.DISK_FREE_BYTES: 900_000_000,
        hh.DISK_TOTAL_BYTES: 1_000_000_000,
        hh.CGROUP_MEM_USAGE_BYTES: 100_000_000,
        hh.CGROUP_MEM_LIMIT_BYTES: 1_000_000_000,
        hh.RESTARTS: 0,
    }


def _health() -> dict:
    return hh.build_snapshot(_readings(), now=NOW, source="restart-safe-test")


def _steps() -> list[dict]:
    return [
        {"step_id": "quiesce", "payload": {"order": 0, "mode": "stop-writes"}},
        {"step_id": "restore-guard", "payload": {"order": 1, "mode": "previous"}},
        {"step_id": "verify", "payload": {"order": 2, "mode": "read-only"}},
    ]


def _initial() -> dict:
    return rr.initial_state("release-2026-12-27", _steps())


def _run(
    state=_DEFAULT,
    *,
    evidence=_DEFAULT,
    now=NOW,
    apply_step=None,
    crash_after=None,
    **kwargs,
):
    return rr.reconcile_rollback(
        _initial() if state is _DEFAULT else state,
        _health() if evidence is _DEFAULT else evidence,
        now=now,
        apply_step=apply_step,
        crash_after=crash_after,
        **kwargs,
    )


def _reseal(state: dict) -> dict:
    state["state_sha256"] = rr.state_hash(state)
    return state


def _reseal_audit(audit: dict) -> dict:
    payload = {key: value for key, value in audit.items() if key != "audit_sha256"}
    audit["audit_sha256"] = rr.digest(rr.canonical(payload).encode("utf-8"))
    return audit


class NominalRollbackTests(unittest.TestCase):
    def test_all_steps_commit_in_order_with_one_bound_audit(self):
        calls = []
        result = _run(apply_step=lambda step: calls.append(step["step_id"]))
        self.assertEqual(result["status"], rr.STATUS_ROLLED_BACK)
        self.assertTrue(result["completed"])
        self.assertEqual(calls, ["quiesce", "restore-guard", "verify"])
        self.assertEqual(result["applied_steps"], calls)
        self.assertEqual(result["state"]["completed_steps"], calls)
        self.assertEqual(result["state"]["next_step"], 3)
        self.assertEqual(result["state"]["status"], rr.STATE_ROLLED_BACK)
        self.assertIsNone(result["state"]["recovery"])
        self.assertEqual(len(result["state"]["audit"]), 1)
        self.assertEqual(result["audit_records"], result["state"]["audit"])
        self.assertTrue(result["new_audit"])
        audit = result["audit_record"]
        self.assertEqual(audit["release_id"], "release-2026-12-27")
        self.assertEqual(audit["transaction_id"], result["transaction_id"])
        self.assertEqual(audit["completed_steps"], calls)
        self.assertEqual(audit["guard_evidence_sha256"], rr.digest(rr.canonical(_health()).encode()))
        self.assertEqual(rr.inspect_state(result["state"])["audit_records"], 1)

    def test_interrupted_rollback_skips_every_durable_completion(self):
        first_calls = []
        crashed = _run(
            apply_step=lambda step: first_calls.append(step["step_id"]),
            crash_after="restore-guard",
        )
        self.assertEqual(crashed["status"], rr.STATUS_CRASHED)
        self.assertEqual(first_calls, ["quiesce", "restore-guard"])
        self.assertEqual(crashed["state"]["completed_steps"], first_calls)
        self.assertEqual(crashed["state"]["next_step"], 2)
        self.assertEqual(crashed["state"]["audit"], [])

        resumed_calls = []
        resumed = _run(
            crashed["state"],
            apply_step=lambda step: resumed_calls.append(step["step_id"]),
        )
        self.assertEqual(resumed["status"], rr.STATUS_RECOVERED)
        self.assertEqual(resumed_calls, ["verify"])
        self.assertEqual(resumed["skipped_steps"], ["quiesce", "restore-guard"])
        self.assertEqual(resumed["applied_steps"], ["verify"])
        self.assertEqual(resumed["state"], _run()["state"])
        self.assertEqual(len(resumed["audit_records"]), 1)

    def test_restart_after_last_step_does_not_reapply_it_to_finish_audit(self):
        crashed = _run(crash_after="verify")
        self.assertEqual(crashed["state"]["next_step"], 3)
        self.assertEqual(crashed["state"]["status"], rr.STATE_IN_PROGRESS)
        self.assertEqual(crashed["state"]["audit"], [])
        calls = []
        resumed = _run(
            crashed["state"], apply_step=lambda step: calls.append(step["step_id"])
        )
        self.assertEqual(calls, [])
        self.assertEqual(resumed["applied_steps"], [])
        self.assertEqual(resumed["state"]["status"], rr.STATE_ROLLED_BACK)
        self.assertEqual(len(resumed["state"]["audit"]), 1)

    def test_restart_after_audit_write_never_duplicates_audit(self):
        crashed = _run(crash_after=rr.CRASH_AFTER_AUDIT)
        self.assertEqual(crashed["status"], rr.STATUS_CRASHED)
        self.assertTrue(crashed["new_audit"])
        self.assertEqual(len(crashed["state"]["audit"]), 1)
        self.assertEqual(crashed["state"]["status"], rr.STATE_IN_PROGRESS)
        original_audit = copy.deepcopy(crashed["state"]["audit"])

        resumed = _run(crashed["state"])
        self.assertEqual(resumed["status"], rr.STATUS_RECOVERED)
        self.assertFalse(resumed["new_audit"])
        self.assertEqual(resumed["state"]["audit"], original_audit)
        self.assertEqual(len(resumed["state"]["audit"]), 1)
        self.assertEqual(resumed["state"], _run()["state"])

    def test_repeated_requests_converge_to_identical_state_and_one_audit(self):
        first = _run()
        original_audit = copy.deepcopy(first["state"]["audit"])
        replay = _run(first["state"], now=NOW + 1)
        again = _run(replay["state"], now=NOW + 2)
        for result in (replay, again):
            self.assertEqual(result["status"], rr.STATUS_IDEMPOTENT)
            self.assertFalse(result["changed"])
            self.assertFalse(result["new_audit"])
            self.assertEqual(result["applied_steps"], [])
            self.assertEqual(
                result["skipped_steps"], ["quiesce", "restore-guard", "verify"]
            )
            self.assertEqual(result["state"], first["state"])
            self.assertEqual(result["state"]["audit"], original_audit)
            self.assertEqual(len(result["audit_records"]), 1)

    def test_empty_plan_is_a_valid_pure_audit_transaction(self):
        state = rr.initial_state("empty-release", [])
        result = _run(state)
        self.assertEqual(result["status"], rr.STATUS_ROLLED_BACK)
        self.assertEqual(result["applied_steps"], [])
        self.assertEqual(result["state"]["completed_steps"], [])
        self.assertEqual(result["audit_record"]["completed_steps"], [])
        self.assertEqual(len(result["state"]["audit"]), 1)
        replay = _run(result["state"])
        self.assertEqual(replay["status"], rr.STATUS_IDEMPOTENT)
        self.assertEqual(replay["state"], result["state"])

    def test_inputs_and_stored_steps_are_detached_from_callers(self):
        steps = _steps()
        evidence = _health()
        state = rr.initial_state("release-2026-12-27", steps)
        snapshots = copy.deepcopy((steps, evidence, state))

        def executor(step):
            step["payload"].clear()

        result = rr.reconcile_rollback(state, evidence, now=NOW, apply_step=executor)
        self.assertEqual((steps, evidence, state), snapshots)
        self.assertEqual(result["state"]["plan"], steps)
        result["state"]["plan"][0]["payload"].clear()
        result["audit_record"]["completed_steps"].clear()
        self.assertEqual(state, snapshots[2])
        self.assertEqual(steps[0]["payload"]["mode"], "stop-writes")

    def test_determinism_canonical_export_and_structural_inspection(self):
        first = _run()
        second = _run()
        self.assertEqual(first, second)
        self.assertEqual(first["result_sha256"], second["result_sha256"])
        encoded = rr.export_json(first["state"])
        self.assertEqual(encoded, rr.encode_state(first["state"]))
        self.assertEqual(json.loads(encoded), first["state"])
        self.assertEqual(rr.load_state(encoded), first["state"])
        self.assertEqual(rr.decode_state(encoded), first["state"])
        inspection = rr.inspect_state(first["state"])
        self.assertTrue(inspection["completed"])
        self.assertEqual(inspection["pending_steps"], [])
        self.assertEqual(inspection["completed_steps"], [
            "quiesce", "restore-guard", "verify"
        ])
        self.assertEqual(inspection["state_sha256"], first["state_sha256"])

    def test_json_persisted_intermediate_state_can_be_resumed(self):
        crashed = _run(crash_after="quiesce")
        persisted = rr.export_json(crashed["state"])
        restored = rr.load_state(persisted)
        calls = []
        resumed = _run(
            restored, apply_step=lambda step: calls.append(step["step_id"])
        )
        self.assertEqual(calls, ["restore-guard", "verify"])
        self.assertEqual(resumed["state"], _run()["state"])

    def test_start_and_integration_aliases_use_the_same_contract(self):
        started = rr.start_rollback("release-2026-12-27", _steps(), _health(), now=NOW)
        self.assertEqual(started, _run())
        state = rr.plan_rollback("release-2026-12-27", _steps())
        self.assertEqual(state, _initial())
        self.assertEqual(rr.execute_rollback(state, _health(), now=NOW), started)


class FreshnessBoundaryTests(unittest.TestCase):
    def test_freshness_boundary_is_inclusive_then_stale(self):
        accepted = _run(now=NOW + 30, stale_after_s=30.0)
        self.assertTrue(accepted["completed"])
        with self.assertRaises(rr.RollbackReconcileError) as caught:
            _run(now=NOW + 30.001, stale_after_s=30.0)
        self.assertEqual(caught.exception.reason, rg.REASON_STALE_TELEMETRY)

    def test_stale_evidence_cannot_start_or_mutate_a_plan(self):
        state = _initial()
        before = copy.deepcopy(state)
        calls = []
        with self.assertRaises(rr.RollbackReconcileError) as caught:
            _run(
                state,
                now=NOW + rr.DEFAULT_STALE_AFTER_S + 1,
                apply_step=lambda step: calls.append(step["step_id"]),
            )
        self.assertEqual(caught.exception.reason, rg.REASON_STALE_TELEMETRY)
        self.assertEqual(state, before)
        self.assertEqual(calls, [])

    def test_stale_evidence_cannot_resume_interrupted_steps(self):
        crashed = _run(crash_after="quiesce")
        before = copy.deepcopy(crashed["state"])
        calls = []
        with self.assertRaises(rr.RollbackReconcileError) as caught:
            _run(
                before,
                now=NOW + rr.DEFAULT_STALE_AFTER_S + 1,
                apply_step=lambda step: calls.append(step["step_id"]),
            )
        self.assertEqual(caught.exception.reason, rg.REASON_STALE_TELEMETRY)
        self.assertEqual(before, crashed["state"])
        self.assertEqual(calls, [])

    def test_stale_evidence_cannot_complete_after_final_step(self):
        crashed = _run(crash_after="verify")
        before = copy.deepcopy(crashed["state"])
        with self.assertRaises(rr.RollbackReconcileError) as caught:
            _run(before, now=NOW + rr.DEFAULT_STALE_AFTER_S + 1)
        self.assertEqual(caught.exception.reason, rg.REASON_STALE_TELEMETRY)
        self.assertEqual(before, crashed["state"])
        self.assertEqual(before["audit"], [])
        self.assertNotEqual(before["status"], rr.STATE_ROLLED_BACK)

    def test_stale_evidence_cannot_authorize_terminal_replay(self):
        final = _run()
        before = copy.deepcopy(final["state"])
        with self.assertRaises(rr.RollbackReconcileError) as caught:
            _run(before, now=NOW + rr.DEFAULT_STALE_AFTER_S + 1)
        self.assertEqual(caught.exception.reason, rg.REASON_STALE_TELEMETRY)
        self.assertEqual(before, final["state"])
        self.assertEqual(len(before["audit"]), 1)

    def test_future_tampered_and_missing_evidence_fail_closed(self):
        cases = [
            (NOW - rr.DEFAULT_FUTURE_TOLERANCE_S - 1, _health(), rg.REASON_FUTURE_TIMESTAMP),
            (NOW, None, rg.REASON_CORRUPT_TELEMETRY),
            (NOW, {"status": "OK"}, rg.REASON_CORRUPT_TELEMETRY),
            (float("nan"), _health(), rg.REASON_INVALID_EVALUATION),
        ]
        for now, evidence, reason in cases:
            with self.subTest(reason=reason, evidence=type(evidence).__name__):
                with self.assertRaises(rr.RollbackReconcileError) as caught:
                    _run(evidence=evidence, now=now)
                self.assertEqual(caught.exception.reason, reason)
                self.assertIsNotNone(caught.exception.decision)
                self.assertFalse(caught.exception.decision["allowed"])

    def test_modified_snapshot_with_stale_digest_is_rejected(self):
        evidence = _health()
        evidence["metrics"][hh.MEM_AVAILABLE_KIB]["value"] = 1
        with self.assertRaises(rr.RollbackReconcileError) as caught:
            _run(evidence=evidence)
        self.assertEqual(caught.exception.reason, rg.REASON_CORRUPT_TELEMETRY)

    def test_invalid_freshness_parameters_cannot_turn_into_permission(self):
        for kwargs in ({"stale_after_s": -1}, {"future_tolerance_s": -1}):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(rr.RollbackReconcileError) as caught:
                    _run(**kwargs)
                self.assertEqual(caught.exception.reason, rg.REASON_INVALID_EVALUATION)


class CorruptStateNegativeTests(unittest.TestCase):
    def assert_refusal(self, reason, action):
        with self.assertRaises(rr.RollbackReconcileError) as caught:
            action()
        self.assertEqual(caught.exception.reason, reason)

    def test_missing_and_nonmapping_states_fail_closed(self):
        self.assert_refusal(rr.REASON_MISSING_STATE, lambda: _run(None))
        for state in ({}, [], "state", 0):
            with self.subTest(state=state):
                self.assert_refusal(
                    rr.REASON_INVALID_STATE,
                    lambda state=state: rr.reconcile_rollback(state, _health(), now=NOW),
                )

    def test_empty_corrupt_and_non_utf8_persistence_is_rejected(self):
        for payload in ("", "{", b"\xff", "null"):
            with self.subTest(payload=payload):
                reason = rr.REASON_MISSING_STATE if payload == "null" else rr.REASON_INVALID_JSON
                if payload == "null":
                    # JSON null reaches the same missing-state fail-closed boundary as None.
                    self.assert_refusal(reason, lambda payload=payload: rr.load_state(payload))
                else:
                    self.assert_refusal(reason, lambda payload=payload: rr.load_state(payload))

    def test_hash_tampering_blocks_before_executor_or_input_mutation(self):
        state = _initial()
        state["status"] = rr.STATE_ROLLED_BACK
        before = copy.deepcopy(state)
        calls = []
        self.assert_refusal(
            rr.REASON_STATE_HASH_MISMATCH,
            lambda: _run(state, apply_step=lambda step: calls.append(step["step_id"])),
        )
        self.assertEqual(state, before)
        self.assertEqual(calls, [])

    def test_resealed_false_terminal_claim_is_semantically_rejected(self):
        state = _initial()
        state["status"] = rr.STATE_ROLLED_BACK
        _reseal(state)
        self.assert_refusal(rr.REASON_INVALID_STATE, lambda: _run(state))

    def test_changed_plan_cannot_reuse_original_transaction_identity(self):
        state = _initial()
        state["plan"][0]["payload"]["mode"] = "forged"
        _reseal(state)
        self.assert_refusal(rr.REASON_INVALID_STATE, lambda: _run(state))

    def test_completed_steps_must_be_the_exact_plan_prefix(self):
        crashed = _run(crash_after="restore-guard")
        state = crashed["state"]
        state["completed_steps"] = ["restore-guard", "quiesce"]
        _reseal(state)
        self.assert_refusal(rr.REASON_INVALID_STATE, lambda: _run(state))

    def test_next_step_cannot_skip_pending_work_even_with_reseal(self):
        state = _initial()
        state["next_step"] = 3
        state["completed_steps"] = ["quiesce", "restore-guard", "verify"]
        _reseal(state)
        # No audit and a false IN_PROGRESS phase is legal; adding a terminal
        # claim without the required audit is not.
        state["status"] = rr.STATE_ROLLED_BACK
        _reseal(state)
        self.assert_refusal(rr.REASON_INVALID_STATE, lambda: _run(state))

    def test_duplicate_terminal_audit_is_rejected(self):
        state = _run()["state"]
        state["audit"].append(copy.deepcopy(state["audit"][0]))
        _reseal(state)
        self.assert_refusal(rr.REASON_INVALID_STATE, lambda: _run(state))

    def test_tampered_audit_cannot_be_hidden_by_resealing_outer_state(self):
        state = _run()["state"]
        state["audit"][0]["completed_steps"] = []
        _reseal(state)
        self.assert_refusal(rr.REASON_AUDIT_MISMATCH, lambda: _run(state))

    def test_resealed_forged_audit_identity_is_rejected(self):
        state = _run()["state"]
        state["audit"][0]["release_id"] = "another-release"
        _reseal_audit(state["audit"][0])
        _reseal(state)
        self.assert_refusal(rr.REASON_AUDIT_MISMATCH, lambda: _run(state))

    def test_extra_or_missing_state_fields_are_rejected(self):
        extra = _initial()
        extra["unexpected"] = "concurrent-write"
        _reseal(extra)
        self.assert_refusal(rr.REASON_INVALID_STATE, lambda: _run(extra))
        missing = _initial()
        del missing["transaction_id"]
        self.assert_refusal(rr.REASON_INVALID_STATE, lambda: _run(missing))

    def test_invalid_plan_shapes_and_duplicate_ids_are_rejected(self):
        bad_ids = ("", "../escape", "has space", "a" * 129, None, 7)
        for release_id in bad_ids:
            with self.subTest(release_id=release_id):
                self.assert_refusal(
                    rr.REASON_INVALID_PLAN,
                    lambda release_id=release_id: rr.initial_state(release_id, _steps()),
                )
        duplicate = [{"step_id": "same"}, {"step_id": "same"}]
        self.assert_refusal(rr.REASON_INVALID_PLAN, lambda: rr.initial_state("r", duplicate))
        self.assert_refusal(rr.REASON_INVALID_PLAN, lambda: rr.initial_state("r", "not-a-plan"))
        self.assert_refusal(
            rr.REASON_INVALID_PLAN,
            lambda: rr.initial_state("r", [{"step_id": "bad", "data": {1, 2}}]),
        )

    def test_invalid_crash_point_and_executor_are_refused_before_mutation(self):
        state = _initial()
        before = copy.deepcopy(state)
        self.assert_refusal(rr.REASON_INVALID_CRASH_POINT, lambda: _run(state, crash_after="unknown"))
        self.assert_refusal(rr.REASON_INVALID_PLAN, lambda: _run(state, apply_step="not-callable"))
        self.assertEqual(state, before)


class StepFailureAndRecoveryTests(unittest.TestCase):
    def _failed(self):
        calls = []

        def executor(step):
            calls.append(step["step_id"])
            if step["step_id"] == "restore-guard":
                raise OSError("fixture restoration failed")

        result = _run(apply_step=executor)
        return result, calls

    def test_step_failure_preserves_completions_and_requires_recovery(self):
        result, calls = self._failed()
        self.assertEqual(result["status"], rr.STATUS_RECOVERY_REQUIRED)
        self.assertFalse(result["ok"])
        self.assertEqual(calls, ["quiesce", "restore-guard"])
        self.assertEqual(result["applied_steps"], ["quiesce"])
        self.assertEqual(result["state"]["completed_steps"], ["quiesce"])
        self.assertEqual(result["state"]["next_step"], 1)
        self.assertEqual(result["state"]["status"], rr.STATE_RECOVERY_REQUIRED)
        self.assertEqual(result["state"]["recovery"]["step_id"], "restore-guard")
        self.assertIn("OSError", result["state"]["recovery"]["error"])
        self.assertEqual(result["state"]["audit"], [])
        self.assertTrue(rr.inspect_state(result["state"])["recovery_required"])

    def test_normal_replay_cannot_suppress_required_recovery(self):
        failed, calls = self._failed()
        state = failed["state"]
        before = copy.deepcopy(state)
        with self.assertRaises(rr.RollbackReconcileError) as caught:
            _run(state, apply_step=lambda step: calls.append(step["step_id"]))
        self.assertEqual(caught.exception.reason, rr.REASON_RECOVERY_REQUIRED)
        self.assertEqual(calls, ["quiesce", "restore-guard"])
        self.assertEqual(state, before)

    def test_stale_evidence_cannot_authorize_explicit_recovery(self):
        failed, _calls = self._failed()
        state = failed["state"]
        before = copy.deepcopy(state)
        recovered_calls = []
        with self.assertRaises(rr.RollbackReconcileError) as caught:
            rr.resolve_recovery(
                state,
                _health(),
                now=NOW + rr.DEFAULT_STALE_AFTER_S + 1,
                recover_step=lambda step: recovered_calls.append(step["step_id"]),
            )
        self.assertEqual(caught.exception.reason, rg.REASON_STALE_TELEMETRY)
        self.assertEqual(recovered_calls, [])
        self.assertEqual(state, before)

    def test_explicit_recovery_then_retry_skips_earlier_completed_steps(self):
        failed, _calls = self._failed()
        recovered_calls = []
        recovered = rr.resolve_recovery(
            failed["state"],
            _health(),
            now=NOW,
            recover_step=lambda step: recovered_calls.append(step["step_id"]),
        )
        self.assertEqual(recovered_calls, ["restore-guard"])
        self.assertEqual(recovered["status"], rr.STATUS_RECOVERED)
        self.assertFalse(recovered["recovery_required"])
        self.assertEqual(recovered["state"]["completed_steps"], ["quiesce"])
        self.assertEqual(recovered["state"]["next_step"], 1)

        retry_calls = []
        final = _run(
            recovered["state"],
            apply_step=lambda step: retry_calls.append(step["step_id"]),
        )
        self.assertEqual(retry_calls, ["restore-guard", "verify"])
        self.assertEqual(final["state"], _run()["state"])
        self.assertEqual(len(final["audit_records"]), 1)

    def test_failed_recovery_action_does_not_clear_blocking_state(self):
        failed, _calls = self._failed()
        before = copy.deepcopy(failed["state"])

        def fail_recovery(_step):
            raise RuntimeError("still unsafe")

        with self.assertRaises(rr.RollbackReconcileError) as caught:
            rr.resolve_recovery(
                before, _health(), now=NOW, recover_step=fail_recovery
            )
        self.assertEqual(caught.exception.reason, rr.REASON_RECOVERY_FAILED)
        self.assertEqual(before, failed["state"])

    def test_recovery_requires_descriptor_and_callable(self):
        final = _run()["state"]
        with self.assertRaises(rr.RollbackReconcileError) as caught:
            rr.resolve_recovery(final, _health(), now=NOW, recover_step=lambda step: None)
        self.assertEqual(caught.exception.reason, rr.REASON_INVALID_RECOVERY)
        failed, _calls = self._failed()
        with self.assertRaises(rr.RollbackReconcileError) as caught:
            rr.resolve_recovery(
                failed["state"], _health(), now=NOW, recover_step=None
            )
        self.assertEqual(caught.exception.reason, rr.REASON_INVALID_RECOVERY)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
