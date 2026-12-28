"""Tests for the V27-M01 context-health failure handling and restart recovery.

Dimensions (nominal, boundary, adversarial; ZERO skipped tests):

* N nominal   -- in-order healthy stream applies, budget frontier accumulates,
                 gap events are reconciled in seq order, and release authorizes
                 exactly once (with and without composed integration evidence).
* X negative  -- degraded, UNKNOWN, missing, receipt-less or tampered telemetry
                 fails the health gate closed, bounded by max_attempts, and the
                 ``release`` record is never mutated by a denial.
* X negative  -- missing health telemetry can never authorize release (never-
                 evaluated gate, integration-layer denial); duplicate replay
                 neither double-counts budget nor repeats the release action;
                 out-of-order events are rejected without touching budget or
                 health, and structural problems raise typed refusals.
* M boundary  -- latch at max_attempts, budget ceiling refusal + recovery,
                 bounded reconciliation buffer, invalid seq/delta/clock/config.
* R recovery  -- checkpoint commit + restart resumes idempotently (exact state
                 equality), committed replays are no-ops, latches and pending
                 buffers survive restart, tampered checkpoints are refused,
                 explicit latch reset re-opens evaluation.
* C determinism -- identical or differently-ordered healthy streams yield the
                   same state hash; canonical JSON export round-trips NaN-free;
                   repeated checkpoints are identical.

Fixtures use the real integration targets (v27_host_health_telemetry,
v27_context_budget_frontier, v27_systemd_dropin_guard,
v27_integrate_context_health_release), never hand-faked verdicts.

DEV_CANDIDATE_ONLY: local fixture tests, not product/native/iPhone
qualification. No filesystem write, no network, no subprocess.
"""
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import release_inventory as ri  # noqa: E402
import v27_context_budget_frontier as cbf  # noqa: E402
import v27_host_health_telemetry as hh  # noqa: E402
import v27_systemd_dropin_guard as dg  # noqa: E402
import v27_health_failure_recovery_balanced as rec  # noqa: E402

NOW = 1760000000.0

CLEAN_UNIT = "[Unit]\nDescription=clean\n\n[Service]\nExecStart=/usr/bin/true\n"

_ART_A = b"artifact-a\n"
_ART_B = b"artifact-b\n"


# ---------------------------------------------------------------------------
# Fixture builders (real target-module outputs, never hand-faked verdicts).
# ---------------------------------------------------------------------------
def _readings(**overrides):
    readings = {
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
    readings.update(overrides)
    return readings


def _health(**overrides):
    return hh.build_snapshot(_readings(**overrides), now=NOW, source="unit-test")


def _unknown_health():
    """Telemetry with a missing probe -> honest UNKNOWN status, valid receipt."""
    readings = _readings()
    del readings[hh.RESTARTS]
    return hh.build_snapshot(readings, now=NOW, source="unit-test")


def _degraded_health():
    """Real CRITICAL pressure snapshot (memory used >= 0.90 of MemTotal)."""
    return hh.build_snapshot(
        _readings(**{hh.MEM_AVAILABLE_KIB: 1_000_000}), now=NOW, source="unit-test"
    )


def _tampered_health():
    """Healthy snapshot mutated after collection -> receipt mismatch."""
    snapshot = _health()
    snapshot["source"] = "attacker"
    return snapshot


def _receiptless_health():
    """Healthy snapshot stripped of its collector receipt."""
    snapshot = _health()
    del snapshot["snapshot_sha256"]
    return snapshot


def _unknown_tier_health():
    """Matching receipt but a non-standard tier -> cannot demonstrate NOMINAL."""
    snapshot = dict(_health())
    snapshot["tier"] = "WEIRD"
    snapshot["snapshot_sha256"] = hh.snapshot_hash(snapshot)
    return snapshot


def _guard():
    report = dg.analyze_unit_content(
        [("fixture.service", CLEAN_UNIT)],
        name="fixture.service",
    )
    return report.to_payload()


def _samples():
    return [
        {"config_id": "cfg-8k", "context_tokens": 8192, "quality_score": 0.80,
         "peak_ram_mib": 2048.0, "latency_ms": 400.0},
        {"config_id": "cfg-32k", "context_tokens": 32768, "quality_score": 0.90,
         "peak_ram_mib": 4096.0, "latency_ms": 900.0},
    ]


def _frontier():
    return cbf.evaluate_frontier(_samples())


def _manifest():
    entries = [
        {"path": "bin/a.py", "sha256": ri.digest(_ART_A), "size": len(_ART_A),
         "containment": "package-contained"},
        {"path": "ext/b.tgz", "sha256": ri.digest(_ART_B), "size": len(_ART_B),
         "containment": "external-ref"},
    ]
    return {"source_version": "2026.12.26", "files": entries}


def _event(event_id, seq, telemetry, *, delta=10.0, observed_at=None):
    return {
        "event_id": event_id,
        "seq": seq,
        "observed_at": NOW if observed_at is None else observed_at,
        "budget_delta_mib": delta,
        "telemetry": telemetry,
    }


def _state(**kwargs):
    return rec.initial_state(run_id="unit-run", **kwargs)


def _apply(state, event):
    return rec.apply_event(state, event)


# ---------------------------------------------------------------------------
# N -- nominal acceptance
# ---------------------------------------------------------------------------
class NominalTests(unittest.TestCase):
    def test_N1_in_order_healthy_stream_applies_and_accumulates_budget(self):
        state = _state()
        events = [_event("e1", 1, _health(), delta=10.0),
                  _event("e2", 2, _health(), delta=15.5),
                  _event("e3", 3, _health(), delta=4.5)]
        outcomes, state = rec.apply_events(state, events)
        self.assertEqual([o["outcome"] for o in outcomes], [rec.OUTCOME_APPLIED] * 3)
        self.assertEqual(state["last_seq"], 3)
        self.assertEqual(state["budget_consumed_mib"], 30.0)
        self.assertEqual(state["applied_event_ids"], ["e1", "e2", "e3"])
        self.assertEqual(state["health"]["status"], rec.HEALTH_HEALTHY)
        self.assertIsNone(state["health"]["reason"])
        self.assertEqual(state["health"]["attempts"], 0)
        self.assertEqual(state["health"]["evaluations"], 3)
        self.assertFalse(rec.is_fail_closed(state))
        self.assertEqual(state["last_applied_observed_at"], NOW)

    def test_N2_gap_event_reconciled_in_seq_order_when_gap_fills(self):
        state = _state()
        outcome, state = _apply(state, _event("e1", 1, _health()))
        self.assertEqual(outcome["outcome"], rec.OUTCOME_APPLIED)
        outcome, state = _apply(state, _event("e3", 3, _health(), delta=30.0))
        self.assertEqual(outcome["outcome"], rec.OUTCOME_GAP_BUFFERED)
        self.assertEqual(state["last_seq"], 1)
        self.assertEqual(state["budget_consumed_mib"], 10.0)  # deferred, not counted
        self.assertEqual(len(state["pending"]), 1)
        outcome, state = _apply(state, _event("e2", 2, _health(), delta=20.0))
        self.assertEqual(outcome["outcome"], rec.OUTCOME_APPLIED)
        self.assertEqual(outcome["reconciled"], ["e3"])
        self.assertEqual(state["last_seq"], 3)
        self.assertEqual(state["pending"], [])
        self.assertEqual(state["budget_consumed_mib"], 60.0)  # 10 + 20 + 30
        self.assertEqual(state["applied_event_ids"], ["e1", "e2", "e3"])

    def test_N3_release_authorizes_once_on_healthy_stream(self):
        state = _state()
        state = rec.apply_events(state, [_event("e1", 1, _health())])[1]
        outcome, authorized = rec.authorize_release(state, action_id="rel-1", at=NOW)
        self.assertEqual(outcome["outcome"], rec.OUTCOME_RELEASE_AUTHORIZED)
        self.assertTrue(rec.is_authorized(authorized))
        self.assertEqual(authorized["release"]["action_id"], "rel-1")
        self.assertEqual(authorized["release"]["authorized_at"], NOW)
        self.assertEqual(authorized["release"]["execution_count"], 1)
        self.assertIsNone(authorized["release"]["integration_sha256"])

    def test_N4_release_authorizes_with_composed_integration_evidence(self):
        state = _state()
        state = rec.apply_events(state, [_event("e1", 1, _health())])[1]
        snapshot = _health()
        outcome, authorized = rec.authorize_release(
            state,
            action_id="rel-int",
            at=NOW,
            manifest=_manifest(),
            frontier_report=_frontier(),
            health_snapshot=snapshot,
            guard_report=_guard(),
        )
        self.assertEqual(outcome["outcome"], rec.OUTCOME_RELEASE_AUTHORIZED)
        sha = authorized["release"]["integration_sha256"]
        self.assertIsInstance(sha, str)
        self.assertEqual(len(sha), 64)
        self.assertTrue(all(c in "0123456789abcdef" for c in sha))

    def test_N5_arrival_order_does_not_change_committed_state(self):
        e1, e2, e3 = (_event("e1", 1, _health()), _event("e2", 2, _health()),
                      _event("e3", 3, _health()))
        forward = rec.apply_events(_state(), [e1, e2, e3])[1]
        reordered = rec.apply_events(_state(), [e1, e3, e2])[1]
        self.assertEqual(forward, reordered)
        self.assertEqual(rec.state_hash(forward), rec.state_hash(reordered))
        self.assertEqual(reordered["applied_event_ids"], ["e1", "e2", "e3"])
        self.assertEqual(reordered["rejected"], [])


# ---------------------------------------------------------------------------
# M -- boundary tests
# ---------------------------------------------------------------------------
class BoundaryTests(unittest.TestCase):
    def test_M1_latch_bound_at_max_attempts(self):
        state = _state(max_attempts=1)
        outcome, state = _apply(state, _event("e1", 1, None))
        self.assertEqual(outcome["outcome"], rec.OUTCOME_APPLIED)
        self.assertEqual(state["health"]["reason"], rec.REASON_HEALTH_MISSING)
        self.assertTrue(state["health"]["latched"])
        self.assertEqual(state["health"]["attempts"], 1)

    def test_M2_attempts_capped_at_bound_then_latch(self):
        state = _state(max_attempts=3)
        for index in range(3):
            _, state = _apply(state, _event(f"m{index}", index + 1, None))
            self.assertEqual(state["health"]["attempts"], index + 1)
        self.assertTrue(state["health"]["latched"])
        # A further failure keeps attempts at the bound (no unbounded growth).
        _, state = _apply(state, _event("m4", 4, None))
        self.assertEqual(state["health"]["attempts"], 3)
        self.assertEqual(state["health"]["reason"], rec.REASON_FAIL_CLOSED_LATCHED)

    def test_M3_budget_ceiling_refuses_without_counting_then_stream_continues(self):
        state = _state(budget_ceiling_mib=150.0)
        outcome, state = _apply(state, _event("b1", 1, _health(), delta=100.0))
        self.assertEqual(outcome["outcome"], rec.OUTCOME_APPLIED)
        outcome, state = _apply(state, _event("b2", 2, _health(), delta=100.0))
        self.assertEqual(outcome["outcome"], rec.OUTCOME_REJECTED)
        self.assertEqual(outcome["reason"], rec.REASON_BUDGET_CEILING_EXCEEDED)
        self.assertEqual(state["budget_consumed_mib"], 100.0)
        self.assertEqual(state["last_seq"], 2)  # seq consumed, stream not wedged
        self.assertEqual(state["rejected"][0]["reason"], rec.REASON_BUDGET_CEILING_EXCEEDED)
        # Replay of the refused event is a pure no-op, budget untouched.
        outcome, again = _apply(state, _event("b2", 2, _health(), delta=100.0))
        self.assertEqual(outcome["outcome"], rec.OUTCOME_DUPLICATE)
        self.assertIs(again, state)
        # Stream keeps working under the ceiling.
        outcome, state = _apply(state, _event("b3", 3, _health(), delta=40.0))
        self.assertEqual(outcome["outcome"], rec.OUTCOME_APPLIED)
        self.assertEqual(state["budget_consumed_mib"], 140.0)
        self.assertLessEqual(state["budget_consumed_mib"], 150.0)

    def test_M4_reconciliation_buffer_is_bounded(self):
        state = _state(max_pending=1)
        state = rec.apply_events(state, [_event("g1", 1, _health())])[1]
        outcome, state = _apply(state, _event("g3", 3, _health()))
        self.assertEqual(outcome["outcome"], rec.OUTCOME_GAP_BUFFERED)
        outcome, state = _apply(state, _event("g4", 4, _health()))
        self.assertEqual(outcome["outcome"], rec.OUTCOME_REJECTED)
        self.assertEqual(outcome["reason"], rec.REASON_PENDING_LIMIT_EXCEEDED)
        self.assertEqual(len(state["pending"]), 1)
        # The buffered event still reconciles when the gap fills.
        outcome, state = _apply(state, _event("g2", 2, _health()))
        self.assertEqual(outcome["reconciled"], ["g3"])
        self.assertEqual(state["pending"], [])
        self.assertEqual(state["last_seq"], 3)
        self.assertEqual(state["rejected"][-1]["reason"], rec.REASON_PENDING_LIMIT_EXCEEDED)

    def test_M5_zero_seq_bool_seq_and_negative_delta_are_typed_refusals(self):
        state = _state()
        for bad in (
            _event("x1", 0, _health()),
            _event("x2", True, _health()),
            _event("x3", -1, _health()),
        ):
            with self.assertRaises(rec.RecoveryInputError) as ctx:
                _apply(state, bad)
            self.assertEqual(ctx.exception.reason, rec.ERROR_INVALID_EVENT)
        with self.assertRaises(rec.RecoveryInputError) as ctx:
            _apply(state, _event("x4", 1, _health(), delta=-5.0))
        self.assertEqual(ctx.exception.reason, rec.ERROR_INVALID_EVENT)
        with self.assertRaises(rec.RecoveryInputError) as ctx:
            _apply(state, _event("x5", 1, _health(), observed_at=float("nan")))
        self.assertEqual(ctx.exception.reason, rec.ERROR_INVALID_EVENT)
        with self.assertRaises(rec.RecoveryInputError) as ctx:
            _apply(state, {"seq": 1, "observed_at": 0.0})
        self.assertEqual(ctx.exception.reason, rec.ERROR_INVALID_EVENT)
        with self.assertRaises(rec.RecoveryInputError) as ctx:
            _apply(state, "not-an-event")
        self.assertEqual(ctx.exception.reason, rec.ERROR_INVALID_EVENT)

    def test_M6_initial_state_configuration_is_validated(self):
        bad_configs = (
            {"run_id": ""},
            {"run_id": "ok", "max_attempts": 0},
            {"run_id": "ok", "max_pending": -1},
            {"run_id": "ok", "budget_ceiling_mib": -1.0},
            {"run_id": "ok", "budget_ceiling_mib": float("inf")},
        )
        for kwargs in bad_configs:
            with self.assertRaises(rec.RecoveryInputError) as ctx:
                rec.initial_state(**kwargs)
            self.assertEqual(ctx.exception.reason, rec.ERROR_INVALID_CONFIG)
        # Unbounded ceiling (None) is accepted.
        state = rec.initial_state(run_id="ok", budget_ceiling_mib=None)
        self.assertIsNone(state["budget_ceiling_mib"])

    def test_M7_unknown_tier_and_breach_tier_fail_closed(self):
        for telemetry, expected in (
            (_unknown_tier_health(), rec.REASON_HEALTH_TIER_UNKNOWN),
            (_degraded_health(), rec.REASON_HEALTH_TIER_BREACH),
        ):
            state = _state()
            outcome, state = _apply(state, _event("t1", 1, telemetry))
            self.assertEqual(outcome["outcome"], rec.OUTCOME_APPLIED)
            self.assertEqual(state["health"]["status"], rec.HEALTH_FAIL_CLOSED)
            self.assertEqual(state["health"]["reason"], expected)


# ---------------------------------------------------------------------------
# X -- negative acceptance and adversarial cases
# ---------------------------------------------------------------------------
class NegativeTests(unittest.TestCase):
    def test_X1_missing_telemetry_is_bounded_fail_closed_without_release_mutation(self):
        state = _state(max_attempts=3)
        release_before = json.loads(json.dumps(state["release"]))
        for index in range(3):
            outcome, state = _apply(state, _event(f"n{index}", index + 1, None))
            self.assertEqual(outcome["outcome"], rec.OUTCOME_APPLIED)
            self.assertEqual(state["health"]["status"], rec.HEALTH_FAIL_CLOSED)
            self.assertEqual(state["release"], release_before)
            self.assertFalse(state["release"]["authorized"])
        self.assertTrue(state["health"]["latched"])
        self.assertEqual(state["health"]["attempts"], 3)
        # Even healthy evidence after the latch cannot re-open the gate by itself.
        _, state = _apply(state, _event("n3", 4, _health()))
        self.assertEqual(state["health"]["reason"], rec.REASON_FAIL_CLOSED_LATCHED)
        self.assertEqual(state["health"]["status"], rec.HEALTH_FAIL_CLOSED)
        self.assertEqual(state["release"], release_before)

    def test_X2_degraded_unknown_missing_receiptless_telemetry_never_healthy(self):
        cases = (
            (_degraded_health(), rec.REASON_HEALTH_TIER_BREACH),
            (_unknown_health(), rec.REASON_HEALTH_UNKNOWN),
            (_tampered_health(), rec.REASON_TELEMETRY_RECEIPT_MISMATCH),
            (_receiptless_health(), rec.REASON_MISSING_TELEMETRY_RECEIPT),
            (None, rec.REASON_HEALTH_MISSING),
        )
        for telemetry, reason in cases:
            state = _state()
            _, state = _apply(state, _event("neg", 1, telemetry))
            self.assertEqual(state["health"]["status"], rec.HEALTH_FAIL_CLOSED, reason)
            self.assertEqual(state["health"]["reason"], reason)
            self.assertTrue(rec.is_fail_closed(state))

    def test_X3_missing_health_telemetry_cannot_authorize_release(self):
        state = _state()  # never evaluated
        outcome, returned = rec.authorize_release(state)
        self.assertEqual(outcome["outcome"], rec.OUTCOME_RELEASE_DENIED)
        self.assertEqual(outcome["reason"], rec.REASON_HEALTH_NOT_EVALUATED)
        self.assertIs(returned, state)  # original object: zero release mutation
        self.assertFalse(state["release"]["authorized"])
        # Evaluated-but-missing telemetry also denies.
        _, state = _apply(state, _event("m1", 1, None))
        outcome, returned = rec.authorize_release(state)
        self.assertEqual(outcome["outcome"], rec.OUTCOME_RELEASE_DENIED)
        self.assertEqual(outcome["reason"], rec.REASON_HEALTH_MISSING)
        self.assertIs(returned, state)

    def test_X4_latched_stream_cannot_authorize_release(self):
        state = _state(max_attempts=1)
        _, state = _apply(state, _event("l1", 1, None))
        outcome, returned = rec.authorize_release(state)
        self.assertEqual(outcome["outcome"], rec.OUTCOME_RELEASE_DENIED)
        self.assertEqual(outcome["reason"], rec.REASON_FAIL_CLOSED_LATCHED)
        self.assertIs(returned, state)

    def test_X5_integration_layer_denies_release_when_telemetry_missing(self):
        state = _state()
        state = rec.apply_events(state, [_event("h1", 1, _health())])[1]
        self.assertEqual(state["health"]["status"], rec.HEALTH_HEALTHY)
        release_before = dict(state["release"])
        outcome, returned = rec.authorize_release(
            state,
            manifest=_manifest(),
            frontier_report=_frontier(),
            health_snapshot=None,  # missing telemetry at the integration layer
            guard_report=_guard(),
        )
        self.assertEqual(outcome["outcome"], rec.OUTCOME_RELEASE_DENIED)
        self.assertEqual(outcome["reason"], rec.REASON_RELEASE_INTEGRATION_DENIED)
        self.assertIn(rec.REASON_MISSING_TELEMETRY_RECEIPT, outcome["blocking_reasons"])
        self.assertIs(returned, state)
        self.assertEqual(state["release"], release_before)

    def test_X6_duplicate_replay_never_double_counts_budget(self):
        state = _state()
        event = _event("dup", 1, _health(), delta=50.0)
        _, state = _apply(state, event)
        self.assertEqual(state["budget_consumed_mib"], 50.0)
        outcome, state_after = _apply(state, event)
        self.assertEqual(outcome["outcome"], rec.OUTCOME_DUPLICATE)
        self.assertEqual(outcome["reason"], rec.REASON_DUPLICATE_HEALTH_EVENT)
        self.assertIs(state_after, state)  # pure no-op
        self.assertEqual(state["budget_consumed_mib"], 50.0)
        # A hostile replay with the same id but different payload is still ignored.
        outcome, state_after = _apply(state, _event("dup", 2, None, delta=9999.0))
        self.assertEqual(outcome["outcome"], rec.OUTCOME_DUPLICATE)
        self.assertIs(state_after, state)
        self.assertEqual(state["budget_consumed_mib"], 50.0)
        self.assertEqual(state["health"]["evaluations"], 1)
        # The next distinct event continues from the committed frontier.
        _, state = _apply(state, _event("next", 2, _health(), delta=5.0))
        self.assertEqual(state["budget_consumed_mib"], 55.0)

    def test_X7_release_action_is_never_repeated(self):
        state = _state()
        state = rec.apply_events(state, [_event("r1", 1, _health())])[1]
        first, authorized = rec.authorize_release(state, action_id="rel", at=NOW)
        self.assertEqual(first["outcome"], rec.OUTCOME_RELEASE_AUTHORIZED)
        outcome, returned = rec.authorize_release(authorized, action_id="rel-2", at=NOW + 5)
        self.assertEqual(outcome["outcome"], rec.OUTCOME_RELEASE_IDEMPOTENT)
        self.assertEqual(outcome["reason"], rec.REASON_RELEASE_ALREADY_AUTHORIZED)
        self.assertIs(returned, authorized)
        self.assertEqual(authorized["release"]["execution_count"], 1)
        self.assertEqual(authorized["release"]["action_id"], "rel")
        self.assertEqual(authorized["release"]["authorized_at"], NOW)

    def test_X8_out_of_order_event_is_rejected_without_corrupting_frontier(self):
        state = _state()
        state = rec.apply_events(
            state, [_event("o1", 1, _health()), _event("o2", 2, _health(), delta=10.0)]
        )[1]
        evaluations_before = state["health"]["evaluations"]
        budget_before = state["budget_consumed_mib"]
        outcome, state = _apply(
            state, _event("late", 1, _degraded_health(), delta=10_000.0)
        )
        self.assertEqual(outcome["outcome"], rec.OUTCOME_OUT_OF_ORDER)
        self.assertEqual(outcome["reason"], rec.REASON_OUT_OF_ORDER_HEALTH_EVENT)
        self.assertEqual(state["budget_consumed_mib"], budget_before)
        self.assertEqual(state["last_seq"], 2)
        self.assertEqual(state["rejected"][-1]["event_id"], "late")
        # Rejected health evidence never influences the gate or the ledger.
        self.assertEqual(state["health"]["evaluations"], evaluations_before)
        self.assertEqual(state["health"]["status"], rec.HEALTH_HEALTHY)
        self.assertEqual(state["applied_event_ids"], ["o1", "o2"])

    def test_X9_structural_problems_raise_typed_refusals(self):
        state = _state()
        broken = dict(state)
        broken.pop("pending")
        with self.assertRaises(rec.RecoveryInputError) as ctx:
            rec.apply_event(broken, _event("s1", 1, _health()))
        self.assertEqual(ctx.exception.reason, rec.ERROR_INVALID_STATE)
        wrong = dict(state)
        wrong["schema"] = "other/1"
        with self.assertRaises(rec.RecoveryInputError) as ctx:
            rec.authorize_release(wrong)
        self.assertEqual(ctx.exception.reason, rec.ERROR_INVALID_STATE)
        corrupt = dict(state)
        corrupt["health"] = dict(state["health"])
        corrupt["health"]["status"] = "SOMETHING_ELSE"
        with self.assertRaises(rec.RecoveryInputError) as ctx:
            rec.state_hash(corrupt)
        self.assertEqual(ctx.exception.reason, rec.ERROR_INVALID_STATE)
        with self.assertRaises(rec.RecoveryInputError) as ctx:
            rec.apply_events(state, "not-a-list")
        self.assertEqual(ctx.exception.reason, rec.ERROR_INVALID_EVENT)


# ---------------------------------------------------------------------------
# R -- restart recovery from committed checkpoints
# ---------------------------------------------------------------------------
class RecoveryTests(unittest.TestCase):
    def test_R1_restart_resumes_idempotently_from_last_checkpoint(self):
        events = [_event("e1", 1, _health(), delta=10.0),
                  _event("e2", 2, _health(), delta=20.0),
                  _event("e3", 3, _health(), delta=30.0),
                  _event("e4", 4, _health(), delta=40.0)]
        uninterrupted = rec.apply_events(_state(), events)[1]

        head = rec.apply_events(_state(), events[:2])[1]
        checkpoint = rec.checkpoint_state(head)
        del head  # simulated crash: pre-checkpoint memory is gone
        resumed = rec.resume_state(checkpoint)
        final = rec.apply_events(resumed, events[2:])[1]

        self.assertEqual(final, uninterrupted)
        self.assertEqual(rec.state_hash(final), rec.state_hash(uninterrupted))
        self.assertEqual(final["budget_consumed_mib"], 100.0)
        self.assertEqual(final["last_seq"], 4)

    def test_R2_replay_after_restart_is_pure_noop(self):
        events = [_event("e1", 1, _health(), delta=10.0),
                  _event("e2", 2, _health(), delta=20.0),
                  _event("e3", 3, _health(), delta=30.0)]
        uninterrupted = rec.apply_events(_state(), events)[1]
        checkpoint = rec.checkpoint_state(
            rec.apply_events(_state(), events[:2])[1]
        )
        resumed = rec.resume_state(checkpoint)
        for stale in events[:2]:  # committed events replayed after restart
            outcome, resumed_before = _apply(resumed, stale)
            self.assertEqual(outcome["outcome"], rec.OUTCOME_DUPLICATE)
            self.assertIs(resumed_before, resumed)
        final = rec.apply_events(resumed, events[2:])[1]
        self.assertEqual(final, uninterrupted)

    def test_R3_restart_during_release_integration_does_not_repeat_action(self):
        state = rec.apply_events(_state(), [_event("e1", 1, _health())])[1]
        evidence = {
            "manifest": _manifest(),
            "frontier_report": _frontier(),
            "health_snapshot": _health(),
            "guard_report": _guard(),
        }
        _, authorized = rec.authorize_release(state, action_id="rel", at=NOW, **evidence)
        checkpoint = rec.checkpoint_state(authorized)
        del authorized
        resumed = rec.resume_state(checkpoint)
        self.assertTrue(rec.is_authorized(resumed))
        release_before = dict(resumed["release"])
        outcome, returned = rec.authorize_release(resumed, action_id="rel", at=NOW + 9, **evidence)
        self.assertEqual(outcome["outcome"], rec.OUTCOME_RELEASE_IDEMPOTENT)
        self.assertIs(returned, resumed)
        self.assertEqual(resumed["release"], release_before)
        self.assertEqual(resumed["release"]["execution_count"], 1)

    def test_R4_tampered_or_malformed_checkpoints_are_refused(self):
        state = rec.apply_events(_state(), [_event("e1", 1, _health())])[1]
        checkpoint = rec.checkpoint_state(state)
        tampered = json.loads(json.dumps(checkpoint))
        tampered["state"]["budget_consumed_mib"] = 999.0
        with self.assertRaises(rec.RecoveryInputError) as ctx:
            rec.resume_state(tampered)
        self.assertEqual(ctx.exception.reason, rec.REASON_CHECKPOINT_HASH_MISMATCH)
        no_receipt = {k: v for k, v in checkpoint.items() if k != "checkpoint_sha256"}
        with self.assertRaises(rec.RecoveryInputError) as ctx:
            rec.resume_state(no_receipt)
        self.assertEqual(ctx.exception.reason, rec.ERROR_INVALID_CHECKPOINT)
        wrong_schema = dict(checkpoint)
        wrong_schema["schema"] = "other/1"
        with self.assertRaises(rec.RecoveryInputError) as ctx:
            rec.resume_state(wrong_schema)
        self.assertEqual(ctx.exception.reason, rec.ERROR_INVALID_CHECKPOINT)
        with self.assertRaises(rec.RecoveryInputError) as ctx:
            rec.resume_state(["not", "a", "checkpoint"])
        self.assertEqual(ctx.exception.reason, rec.ERROR_INVALID_CHECKPOINT)

    def test_R5_latch_and_pending_buffer_survive_restart(self):
        state = _state(max_attempts=1, max_pending=4)
        _, state = _apply(state, _event("l1", 1, None))  # latches the gate
        checkpoint = rec.checkpoint_state(state)
        resumed = rec.resume_state(checkpoint)
        self.assertTrue(resumed["health"]["latched"])
        # Pending reconciliation buffer also survives the restart.
        resumed = rec.apply_events(resumed, [_event("p2", 2, _health())])[1]
        checkpoint = rec.checkpoint_state(resumed)
        resumed = rec.resume_state(checkpoint)
        outcome, resumed = _apply(resumed, _event("p4", 4, _health()))
        self.assertEqual(outcome["outcome"], rec.OUTCOME_GAP_BUFFERED)
        checkpoint = rec.checkpoint_state(resumed)
        resumed = rec.resume_state(checkpoint)
        self.assertEqual(len(resumed["pending"]), 1)
        outcome, resumed = _apply(resumed, _event("p3", 3, _health()))
        self.assertEqual(outcome["reconciled"], ["p4"])
        self.assertEqual(resumed["last_seq"], 4)
        self.assertEqual(resumed["pending"], [])

    def test_R6_explicit_latch_reset_reopens_evaluation(self):
        state = _state(max_attempts=1)
        _, state = _apply(state, _event("l1", 1, None))
        self.assertTrue(state["health"]["latched"])
        reset = rec.reset_fail_latch(state)
        self.assertFalse(reset["health"]["latched"])
        self.assertEqual(reset["health"]["attempts"], 0)
        self.assertEqual(reset["health"]["reason"], rec.REASON_HEALTH_NOT_EVALUATED)
        self.assertEqual(reset["health"]["status"], rec.HEALTH_FAIL_CLOSED)
        # Budget and release are untouched by the reset.
        self.assertEqual(reset["budget_consumed_mib"], state["budget_consumed_mib"])
        self.assertEqual(reset["release"], state["release"])
        # A healthy event now re-opens the gate.
        outcome, state = _apply(reset, _event("l2", 2, _health()))
        self.assertEqual(outcome["outcome"], rec.OUTCOME_APPLIED)
        self.assertEqual(state["health"]["status"], rec.HEALTH_HEALTHY)
        self.assertFalse(rec.is_fail_closed(state))


# ---------------------------------------------------------------------------
# C -- determinism, export and canonical round-trips
# ---------------------------------------------------------------------------
class DeterminismTests(unittest.TestCase):
    def test_C1_identical_operations_produce_identical_state_hash(self):
        def run():
            state = _state()
            state = rec.apply_events(
                state,
                [_event("d1", 1, _health(), delta=1.5),
                 _event("d2", 2, _health(), delta=2.5),
                 _event("d3", 3, _health(), delta=3.5)],
            )[1]
            return rec.state_hash(state)

        self.assertEqual(run(), run())

    def test_C2_export_json_round_trips_nan_free(self):
        state = _state(budget_ceiling_mib=1000.0)
        state = rec.apply_events(
            state,
            [_event("d1", 1, _health(), delta=1.5),
             _event("d3", 3, _health(), delta=3.5),
             _event("d2", 2, _health(), delta=2.5)],
        )[1]
        exported = rec.export_json(state)
        self.assertNotIn("NaN", exported)
        self.assertNotIn("Infinity", exported)
        self.assertEqual(json.loads(exported), state)
        json.dumps(state, allow_nan=False)  # must not raise

    def test_C3_repeated_checkpoints_are_identical(self):
        state = rec.apply_events(_state(), [_event("e1", 1, _health())])[1]
        first = rec.checkpoint_state(state)
        second = rec.checkpoint_state(state)
        self.assertEqual(first, second)
        self.assertEqual(rec.checkpoint_hash(first), rec.checkpoint_hash(second))
        self.assertEqual(len(first["checkpoint_sha256"]), 64)
        # Resume is deterministic too.
        self.assertEqual(rec.resume_state(first), rec.resume_state(second))

    def test_C4_source_refs_and_schema_are_stable(self):
        self.assertEqual(rec.SCHEMA, "jarvis.m01.health_failure_recovery/1")
        self.assertEqual(
            list(rec.SOURCE_REFS),
            ["PRODUCT:F08", "PRODUCT:F09", "PRODUCT:F10", "PRODUCT:F11"],
        )
        state = _state()
        self.assertEqual(state["schema"], rec.SCHEMA)
        self.assertEqual(
            rec.checkpoint_state(state)["schema"], rec.CHECKPOINT_SCHEMA
        )
        # Every advertised outcome constant is a stable uppercase literal.
        for outcome in rec.OUTCOMES:
            self.assertEqual(outcome, outcome.upper())


if __name__ == "__main__":  # pragma: no cover - direct execution convenience
    unittest.main()
