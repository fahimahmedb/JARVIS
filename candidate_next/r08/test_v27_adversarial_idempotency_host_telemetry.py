"""Tests for V27 adversarial failure handling and idempotency (R08).

Seven dimensions mapped onto the SFD acceptance criteria (zero skips by design):

* D1 nominal/negative -- strict sample-envelope validation and the snapshot
  honesty core (status/tier consistency, fresh ``snapshot_sha256`` binding),
  proven byte-compatible with the read-only M01 collector fixture pins.
* D2 nominal acceptance 1 -- a duplicate telemetry sample with the same
  sequence id is deduplicated without state drift (no hash change, no frontier
  change, no log growth).
* D3 nominal acceptance 2 -- restart after an interrupted flush preserves the
  last committed health snapshot (dangling ``flush_begin`` and torn trailing
  records are never applied; landed commits are).
* D4 negative acceptance 3 -- out-of-order or schema-invalid telemetry is
  rejected without overwriting newer state (no log write, no mutation).
* D5 negative acceptance 4 -- a conflicting duplicate sequence id is
  quarantined and never mutates the committed snapshot.
* D6 -- replay is fail-closed: corrupt, duplicate-keyed, dishonest or
  out-of-order log records raise ``LOG_CORRUPT`` instead of silently drifting.
* D7 -- determinism, injected-clock stamping, defensive copies, stable outcome
  shape and declared source refs.

DEV_CANDIDATE_ONLY: local in-memory fixtures only -- no I/O, no network, no
production mutation, and not product/native/iPhone qualification
(PRODUCT:F07, PRODUCT:F08).  Zero skipped tests by design.
"""
from __future__ import annotations

import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_adversarial_idempotency_host_telemetry as adv  # noqa: E402

NOW = 1700000000.0
SOURCE = "probe:fixture"

# Pinned digests produced by the read-only M01 collector for its own fixtures
# (candidate_next/m01/test_v27_host_health_telemetry.py).  Matching them here
# proves this module's canonical/binding semantics without importing M01.
M01_OK_PIN = "3142f9cd0f56c5d8244637de9734cc9c77af34f58353df6b005f213f2dc69a2f"
M01_UNKNOWN_PIN = "401d60084d6a6aa04f728b7f78d52dddffd59c66d9cdcf16b858cb6d80e3dfc8"

# Frozen Oracle-ARM-shaped probe fixture (identical values to the M01 fixture).
_PROBE_VALUES = {
    "mem_total_kib": 12211460,
    "mem_available_kib": 8000000,
    "load1": 0.5,
    "load5": 0.4,
    "load15": 0.3,
    "cpu_count": 2,
    "disk_free_bytes": 50_000_000_000,
    "disk_total_bytes": 100_000_000_000,
    "cgroup_mem_usage_bytes": 1_000_000_000,
    "cgroup_mem_limit_bytes": 8_000_000_000,
    "restarts": 0,
}

_THRESHOLDS = {
    "memory": (0.75, 0.90),
    "load": (1.0, 2.0),
    "disk": (0.85, 0.95),
    "cgroup": (0.85, 0.95),
    "restarts": (1, 4),
}

_RANK = {adv.TIER_NOMINAL: 0, adv.TIER_ELEVATED: 1, adv.TIER_CRITICAL: 2}


def _tier(value, elevated_at, critical_at):
    if value >= critical_at:
        return adv.TIER_CRITICAL
    if value >= elevated_at:
        return adv.TIER_ELEVATED
    return adv.TIER_NOMINAL


def _worst(tiers):
    return max(tiers, key=lambda tier: _RANK[tier])


def _ok_snapshot(overrides=None):
    """M01-shaped OK snapshot with a fresh binding (mirrors build_snapshot)."""
    values = dict(_PROBE_VALUES)
    if overrides:
        values.update(overrides)
    metrics = {
        name: {"value": value, "observed_at": NOW, "source": None, "age_s": 0.0}
        for name, value in values.items()
    }
    derived = {
        "memory_used_fraction": (values["mem_total_kib"] - values["mem_available_kib"])
        / values["mem_total_kib"],
        "load1_per_cpu": values["load1"] / values["cpu_count"],
        "disk_used_fraction": (values["disk_total_bytes"] - values["disk_free_bytes"])
        / values["disk_total_bytes"],
        "cgroup_used_fraction": min(
            values["cgroup_mem_usage_bytes"] / values["cgroup_mem_limit_bytes"], 1.0
        ),
        "restarts": values["restarts"],
    }
    specs = (
        ("memory", derived["memory_used_fraction"]),
        ("load", derived["load1_per_cpu"]),
        ("disk", derived["disk_used_fraction"]),
        ("cgroup", derived["cgroup_used_fraction"]),
        ("restarts", derived["restarts"]),
    )
    factors = []
    for dimension, value in specs:
        elevated_at, critical_at = _THRESHOLDS[dimension]
        factors.append({
            "dimension": dimension,
            "value": value,
            "elevated_at": elevated_at,
            "critical_at": critical_at,
            "tier": _tier(value, elevated_at, critical_at),
        })
    snapshot = {
        "schema": "jarvis.host_health/1",
        "status": adv.STATUS_OK,
        "tier": _worst(factor["tier"] for factor in factors),
        "factors": factors,
        "derived": derived,
        "now": NOW,
        "observed_at": NOW,
        "source": SOURCE,
        "metrics": metrics,
        "unknown_reasons": [],
    }
    snapshot["snapshot_sha256"] = adv.snapshot_binding(snapshot)
    return snapshot


def _unknown_snapshot():
    """M01-shaped UNKNOWN snapshot (missing probe: the restarts counter)."""
    snapshot = _ok_snapshot()
    snapshot["metrics"]["restarts"] = {
        "value": None, "observed_at": None, "source": None, "age_s": None,
    }
    snapshot["status"] = adv.STATUS_UNKNOWN
    snapshot["tier"] = None
    snapshot["factors"] = []
    snapshot["derived"] = None
    snapshot["unknown_reasons"] = [{"probe": "restarts", "reason": "MISSING_PROBE"}]
    del snapshot["snapshot_sha256"]
    snapshot["snapshot_sha256"] = adv.snapshot_binding(snapshot)
    return snapshot


def _sample(sequence_id, snapshot=None, **extra):
    """One envelope sample; snapshots are rebuilt fresh on every call."""
    sample = {
        "sequence_id": sequence_id,
        "snapshot": _ok_snapshot() if snapshot is None else snapshot,
    }
    sample.update(extra)
    return sample


def _payload_sha(sample, now=NOW):
    """Canonical payload hash of a sample through the real validation path."""
    return adv.validate_sample(sample, now=now)["payload_sha256"]


class FailingLog(adv.TelemetryFlushLog):
    """Log stub simulating a durability failure on the Nth record write."""

    def __init__(self, fail_on):
        super().__init__()
        self.fail_on = fail_on
        self.attempts = 0

    def write(self, record):
        attempt = self.attempts
        self.attempts += 1
        if attempt == self.fail_on:
            raise OSError("simulated durability failure")
        super().write(record)


class _StoreCase(unittest.TestCase):
    """Shared fixture: one store over a fresh in-memory flush log."""

    def setUp(self):
        self.log = adv.TelemetryFlushLog()
        self.store = adv.IdempotentTelemetryStore(self.log)

    def assertCommitted(self, store, snapshot, sequence_id):
        self.assertEqual(store.committed, snapshot)
        self.assertEqual(store.committed_sequence_id, sequence_id)
        self.assertEqual(store.committed_sha256,
                         None if snapshot is None else adv.snapshot_binding(snapshot))


# ---------------------------------------------------------------------------
# D1 -- envelope validation and snapshot honesty core.
# ---------------------------------------------------------------------------
class D1SchemaValidationTests(unittest.TestCase):
    def test_valid_sample_returns_sequence_and_payload_hash(self):
        sample = _sample(1)
        validated = adv.validate_sample(sample, now=NOW)
        self.assertEqual(validated["sequence_id"], 1)
        self.assertEqual(validated["snapshot"], sample["snapshot"])
        self.assertRegex(validated["payload_sha256"], r"^[0-9a-f]{64}$")

    def test_sequence_id_zero_is_accepted(self):
        self.assertEqual(adv.validate_sample(_sample(0), now=NOW)["sequence_id"], 0)

    def test_payload_hash_is_canonical_over_key_order(self):
        sample = _sample(3, observed_at=NOW)
        shuffled = dict(reversed(list(sample.items())))
        self.assertEqual(_payload_sha(sample), _payload_sha(shuffled))
        other = _sample(3, observed_at=NOW - 1)
        self.assertNotEqual(_payload_sha(sample), _payload_sha(other))

    def test_m01_ok_fixture_snapshot_matches_reference_pin(self):
        self.assertEqual(_ok_snapshot()["snapshot_sha256"], M01_OK_PIN)

    def test_m01_unknown_fixture_snapshot_matches_reference_pin(self):
        self.assertEqual(_unknown_snapshot()["snapshot_sha256"], M01_UNKNOWN_PIN)

    def test_unknown_status_snapshot_is_valid_honest_telemetry(self):
        snapshot = _unknown_snapshot()
        validated = adv.validate_sample(_sample(9, snapshot), now=NOW)
        self.assertEqual(validated["snapshot"]["status"], adv.STATUS_UNKNOWN)

    def test_extra_snapshot_field_allowed_when_binding_is_fresh(self):
        # The collector owns its inner schema; unknown fields must not break us.
        snapshot = _ok_snapshot()
        snapshot["collector_note"] = "future M01 field"
        snapshot["snapshot_sha256"] = adv.snapshot_binding(snapshot)
        adv.validate_sample(_sample(1, snapshot), now=NOW)  # no raise

    def test_extra_envelope_field_is_rejected(self):
        sample = _sample(1)
        sample["injected"] = "not part of the envelope"
        with self.assertRaises(adv.IdempotencyError) as ctx:
            adv.validate_sample(sample, now=NOW)
        self.assertEqual(ctx.exception.reason, adv.REASON_SCHEMA_INVALID)

    def test_non_mapping_sample_rejected(self):
        for bad in (None, [], "x", 5, object()):
            with self.subTest(bad=bad):
                with self.assertRaises(adv.IdempotencyError) as ctx:
                    adv.validate_sample(bad, now=NOW)
                self.assertEqual(ctx.exception.reason, adv.REASON_SCHEMA_INVALID)

    def test_missing_required_envelope_fields_rejected(self):
        with self.assertRaises(adv.IdempotencyError) as ctx:
            adv.validate_sample({"snapshot": _ok_snapshot()}, now=NOW)
        self.assertIn("sequence_id", str(ctx.exception))
        with self.assertRaises(adv.IdempotencyError) as ctx:
            adv.validate_sample({"sequence_id": 1}, now=NOW)
        self.assertIn("snapshot", str(ctx.exception))

    def test_non_string_envelope_keys_rejected(self):
        with self.assertRaises(adv.IdempotencyError) as ctx:
            adv.validate_sample({1: "sneaky"}, now=NOW)
        self.assertEqual(ctx.exception.reason, adv.REASON_SCHEMA_INVALID)

    def test_sequence_id_type_boundaries(self):
        for bad in (True, -1, 1.0, "1", None, [1]):
            with self.subTest(bad=bad):
                with self.assertRaises(adv.IdempotencyError) as ctx:
                    adv.validate_sample(_sample(bad), now=NOW)
                self.assertEqual(ctx.exception.reason, adv.REASON_SCHEMA_INVALID)

    def test_snapshot_core_fields_are_required(self):
        for field in adv.REQUIRED_SNAPSHOT_FIELDS:
            with self.subTest(field=field):
                snapshot = _ok_snapshot()
                del snapshot[field]
                with self.assertRaises(adv.IdempotencyError) as ctx:
                    adv.validate_sample(_sample(1, snapshot), now=NOW)
                self.assertEqual(ctx.exception.reason, adv.REASON_SCHEMA_INVALID)
                self.assertIn(field, str(ctx.exception))

    def test_status_enum_and_tier_consistency(self):
        bad_snapshots = []
        fabricated_status = _ok_snapshot()
        fabricated_status["status"] = "DEGRADED"
        bad_snapshots.append(fabricated_status)
        fake_heartbeat = _ok_snapshot()
        fake_heartbeat["tier"] = None  # OK with no tier == fabricated heartbeat
        bad_snapshots.append(fake_heartbeat)
        bogus_tier = _ok_snapshot()
        bogus_tier["tier"] = "FINE"
        bad_snapshots.append(bogus_tier)
        fabricated_tier = _unknown_snapshot()
        fabricated_tier["tier"] = adv.TIER_CRITICAL  # tier on UNKNOWN is a lie
        bad_snapshots.append(fabricated_tier)
        for snapshot in bad_snapshots:
            with self.subTest(status=snapshot["status"], tier=snapshot["tier"]):
                with self.assertRaises(adv.IdempotencyError) as ctx:
                    adv.validate_sample(_sample(1, snapshot), now=NOW)
                self.assertEqual(ctx.exception.reason, adv.REASON_SCHEMA_INVALID)

    def test_unknown_snapshot_without_schema_field_rejected(self):
        snapshot = _unknown_snapshot()
        del snapshot["schema"]
        with self.assertRaises(adv.IdempotencyError):
            adv.validate_sample(_sample(1, snapshot), now=NOW)

    def test_empty_schema_string_rejected(self):
        snapshot = _ok_snapshot()
        snapshot["schema"] = ""
        with self.assertRaises(adv.IdempotencyError) as ctx:
            adv.validate_sample(_sample(1, snapshot), now=NOW)
        self.assertEqual(ctx.exception.reason, adv.REASON_SCHEMA_INVALID)

    def test_broken_binding_rejected(self):
        snapshot = _ok_snapshot()
        snapshot["metrics"]["load1"]["value"] = 9.9  # tampered, hash not refreshed
        with self.assertRaises(adv.IdempotencyError) as ctx:
            adv.validate_sample(_sample(1, snapshot), now=NOW)
        self.assertEqual(ctx.exception.reason, adv.REASON_SCHEMA_INVALID)
        self.assertIn("binding mismatch", str(ctx.exception))

    def test_binding_detects_mismatched_hash_field_type(self):
        snapshot = _ok_snapshot()
        snapshot["snapshot_sha256"] = 123
        with self.assertRaises(adv.IdempotencyError):
            adv.validate_sample(_sample(1, snapshot), now=NOW)

    def test_non_finite_snapshot_value_rejected(self):
        snapshot = _ok_snapshot()
        snapshot["metrics"]["load1"]["value"] = float("nan")
        with self.assertRaises(adv.IdempotencyError) as ctx:
            adv.validate_sample(_sample(1, snapshot), now=NOW)
        self.assertEqual(ctx.exception.reason, adv.REASON_SCHEMA_INVALID)

    def test_non_json_snapshot_value_rejected(self):
        snapshot = _ok_snapshot()
        snapshot["collector_note"] = object()
        with self.assertRaises(adv.IdempotencyError) as ctx:
            adv.validate_sample(_sample(1, snapshot), now=NOW)
        self.assertEqual(ctx.exception.reason, adv.REASON_SCHEMA_INVALID)

    def test_producer_type_checks(self):
        adv.validate_sample(_sample(1, producer="r08-probe"), now=NOW)  # accepted
        for bad in ("", 3, None):
            with self.subTest(bad=bad):
                with self.assertRaises(adv.IdempotencyError) as ctx:
                    adv.validate_sample(_sample(1, producer=bad), now=NOW)
                self.assertEqual(ctx.exception.reason, adv.REASON_SCHEMA_INVALID)

    def test_observed_at_type_and_future_boundary(self):
        adv.validate_sample(_sample(1, observed_at=NOW), now=NOW)  # equal to now: fresh
        adv.validate_sample(_sample(1, observed_at=NOW - 0.5), now=NOW)  # past: fine
        with self.assertRaises(adv.IdempotencyError) as ctx:
            adv.validate_sample(_sample(1, observed_at=NOW + 0.001), now=NOW)
        self.assertEqual(ctx.exception.reason, adv.REASON_FUTURE_TIMESTAMP)
        for bad in ("1700000000", True, float("nan")):
            with self.subTest(bad=bad):
                with self.assertRaises(adv.IdempotencyError) as ctx:
                    adv.validate_sample(_sample(1, observed_at=bad), now=NOW)
                self.assertEqual(ctx.exception.reason, adv.REASON_SCHEMA_INVALID)

    def test_future_check_skipped_when_no_clock_is_injected(self):
        adv.validate_sample(_sample(1, observed_at=NOW + 10_000.0))  # now omitted

    def test_invalid_clock_rejected(self):
        # now=None means "clock omitted" (future check skipped); anything else
        # must be a finite number.
        adv.validate_sample(_sample(1), now=None)
        for bad in (True, float("nan"), float("inf"), "1700000000"):
            with self.subTest(bad=bad):
                with self.assertRaises(adv.IdempotencyError) as ctx:
                    adv.validate_sample(_sample(1), now=bad)
                self.assertEqual(ctx.exception.reason, adv.REASON_INVALID_CLOCK)

    def test_binding_limit_is_documented_not_overstated(self):
        # A binding is integrity, not a signature: recomputing it after an edit
        # validates -- the sequence/quarantine layer, not a MAC, is the guard.
        snapshot = _ok_snapshot()
        snapshot["metrics"]["load1"]["value"] = 0.7
        snapshot["snapshot_sha256"] = adv.snapshot_binding(snapshot)
        adv.validate_sample(_sample(1, snapshot), now=NOW)  # accepted by design


# ---------------------------------------------------------------------------
# D2 -- nominal acceptance 1: duplicate deduplicated without state drift.
# ---------------------------------------------------------------------------
class D2DeduplicationTests(_StoreCase):
    def test_commit_then_identical_duplicate_is_deduplicated_without_drift(self):
        sample = _sample(1)
        commit = self.store.submit(sample, now=NOW)
        self.assertEqual(commit["verdict"], adv.VERDICT_COMMIT)
        before = (self.store.committed_sha256, self.store.committed_sequence_id,
                  len(self.log), len(self.store.quarantined))

        duplicate = self.store.submit(_sample(1), now=NOW)  # equal payload, new dict
        self.assertEqual(duplicate["verdict"], adv.VERDICT_DEDUPLICATED)
        self.assertIsNone(duplicate["reason"])
        self.assertEqual(duplicate["sequence_id"], 1)
        self.assertEqual(duplicate["payload_sha256"], commit["payload_sha256"])
        after = (self.store.committed_sha256, self.store.committed_sequence_id,
                 len(self.log), len(self.store.quarantined))
        self.assertEqual(after, before)  # zero state drift
        self.assertCommitted(self.store, sample["snapshot"], 1)

    def test_repeated_duplicates_stay_idempotent(self):
        self.store.submit(_sample(1), now=NOW)
        lengths = [len(self.log)]
        for _ in range(3):
            outcome = self.store.submit(_sample(1), now=NOW)
            self.assertEqual(outcome["verdict"], adv.VERDICT_DEDUPLICATED)
            lengths.append(len(self.log))
        self.assertEqual(lengths, [2, 2, 2, 2])  # only the original begin+commit

    def test_shuffled_key_order_is_the_same_payload(self):
        self.store.submit(_sample(1, observed_at=NOW), now=NOW)
        shuffled = dict(reversed(list(_sample(1, observed_at=NOW).items())))
        outcome = self.store.submit(shuffled, now=NOW)
        self.assertEqual(outcome["verdict"], adv.VERDICT_DEDUPLICATED)

    def test_duplicate_of_older_sequence_beats_out_of_order(self):
        snap1 = _ok_snapshot()
        snap2 = _ok_snapshot({"load1": 0.6})
        self.store.submit(_sample(1, snap1), now=NOW)
        self.store.submit(_sample(2, snap2), now=NOW)
        outcome = self.store.submit(_sample(1, snap1), now=NOW)
        self.assertEqual(outcome["verdict"], adv.VERDICT_DEDUPLICATED)
        # the outcome still reports the newer frontier: nothing moved backward
        self.assertEqual(outcome["committed_sequence_id"], 2)
        self.assertEqual(outcome["committed_sha256"], adv.snapshot_binding(snap2))

    def test_dedup_survives_restart(self):
        self.store.submit(_sample(1), now=NOW)
        reopened = adv.IdempotentTelemetryStore(self.log)
        outcome = reopened.submit(_sample(1), now=NOW)  # dedup memory replayed
        self.assertEqual(outcome["verdict"], adv.VERDICT_DEDUPLICATED)
        self.assertEqual(len(self.log), 2)  # still no new records
        self.assertCommitted(reopened, _ok_snapshot(), 1)

    def test_commit_writes_exactly_begin_and_commit_records(self):
        self.store.submit(_sample(1), now=NOW)
        self.assertEqual(len(self.log), 2)
        kinds = [json.loads(line)["kind"] for line in self.log.records]
        self.assertEqual(kinds, [adv.KIND_FLUSH_BEGIN, adv.KIND_FLUSH_COMMIT])


# ---------------------------------------------------------------------------
# D3 -- nominal acceptance 2: restart after interrupted flush.
# ---------------------------------------------------------------------------
class D3RestartAfterInterruptedFlushTests(_StoreCase):
    def test_interrupted_commit_write_raises_and_keeps_previous_snapshot(self):
        snap1 = _ok_snapshot()
        log = FailingLog(fail_on=3)  # begin(1)=0, commit(1)=1, begin(2)=2, commit(2)=3
        store = adv.IdempotentTelemetryStore(log)
        store.submit(_sample(1, snap1), now=NOW)
        with self.assertRaises(adv.IdempotencyError) as ctx:
            store.submit(_sample(2, _ok_snapshot({"load1": 0.6})), now=NOW)
        self.assertEqual(ctx.exception.reason, adv.REASON_FLUSH_INTERRUPTED)
        self.assertIn("FLUSH_INTERRUPTED", str(ctx.exception))
        self.assertIsInstance(ctx.exception, ValueError)
        # in-memory state never moved past the durable frontier
        self.assertCommitted(store, snap1, 1)
        self.assertEqual(len(log), 3)
        self.assertEqual(json.loads(log.records[2])["kind"], adv.KIND_FLUSH_BEGIN)

    def test_restart_after_interrupted_flush_preserves_last_committed_snapshot(self):
        snap1 = _ok_snapshot()
        log = FailingLog(fail_on=3)
        store = adv.IdempotentTelemetryStore(log)
        store.submit(_sample(1, snap1), now=NOW)
        with self.assertRaises(adv.IdempotencyError):
            store.submit(_sample(2), now=NOW)  # dangling begin only

        reopened = adv.IdempotentTelemetryStore(log)  # the restart
        self.assertCommitted(reopened, snap1, 1)
        self.assertEqual(reopened.quarantined, ())
        self.assertIsNone(reopened.payload_sha(2))  # pending intent was discarded

    def test_recovery_continues_after_interrupted_flush(self):
        snap1, snap2 = _ok_snapshot(), _ok_snapshot({"load1": 0.6})
        log = FailingLog(fail_on=3)
        store = adv.IdempotentTelemetryStore(log)
        store.submit(_sample(1, snap1), now=NOW)
        with self.assertRaises(adv.IdempotencyError):
            store.submit(_sample(2, snap2), now=NOW)

        reopened = adv.IdempotentTelemetryStore(log)
        retry = reopened.submit(_sample(2, snap2), now=NOW)
        self.assertEqual(retry["verdict"], adv.VERDICT_COMMIT)
        second_restart = adv.IdempotentTelemetryStore(log)
        self.assertCommitted(second_restart, snap2, 2)

    def test_dangling_begin_record_is_never_applied(self):
        snap1, snap2 = _ok_snapshot(), _ok_snapshot({"load1": 0.6})
        self.store.submit(_sample(1, snap1), now=NOW)
        self.log.write({
            "kind": adv.KIND_FLUSH_BEGIN,
            "schema": adv.SCHEMA,
            "sequence_id": 2,
            "payload_sha256": _payload_sha(_sample(2, snap2)),
            "snapshot": snap2,
            "started_at": NOW,
        })
        reopened = adv.IdempotentTelemetryStore(self.log)
        self.assertCommitted(reopened, snap1, 1)
        self.assertIsNone(reopened.payload_sha(2))

    def test_torn_trailing_record_is_discarded_on_restart(self):
        snap1 = _ok_snapshot()
        self.store.submit(_sample(1, snap1), now=NOW)
        torn = self.log.text + self.log.records[1][:40]  # partial rewrite of a commit
        reopened = adv.IdempotentTelemetryStore(adv.TelemetryFlushLog.from_text(torn))
        self.assertCommitted(reopened, snap1, 1)
        self.assertEqual(reopened.submit(_sample(2), now=NOW)["verdict"],
                         adv.VERDICT_COMMIT)

    def test_landed_commit_is_preserved_across_restart(self):
        snap1 = _ok_snapshot()
        self.store.submit(_sample(1, snap1), now=NOW)
        reopened = adv.IdempotentTelemetryStore(self.log)
        self.assertCommitted(reopened, snap1, 1)
        self.assertEqual(reopened.payload_sha(1), _payload_sha(_sample(1, snap1)))

    def test_interrupted_quarantine_write_leaves_no_partial_state(self):
        snap_a, snap_b = _ok_snapshot(), _ok_snapshot({"load1": 0.6})
        log = FailingLog(fail_on=2)  # begin(1)=0, commit(1)=1, quarantine=2
        store = adv.IdempotentTelemetryStore(log)
        store.submit(_sample(1, snap_a), now=NOW)
        with self.assertRaises(adv.IdempotencyError) as ctx:
            store.submit(_sample(1, snap_b), now=NOW)
        self.assertEqual(ctx.exception.reason, adv.REASON_FLUSH_INTERRUPTED)
        self.assertEqual(store.quarantined, ())  # nothing recorded yet
        self.assertCommitted(store, snap_a, 1)
        reopened = adv.IdempotentTelemetryStore(log)
        self.assertEqual(reopened.quarantined, ())
        self.assertCommitted(reopened, snap_a, 1)

    def test_live_and_reopened_state_match_after_normal_use(self):
        snap1, snap2 = _ok_snapshot(), _ok_snapshot({"load1": 0.6})
        conflict = _ok_snapshot({"load1": 0.7})
        self.store.submit(_sample(1, snap1), now=NOW)
        self.store.submit(_sample(2, snap2), now=NOW)
        self.store.submit(_sample(1, conflict), now=NOW)
        reopened = adv.IdempotentTelemetryStore(self.log)
        self.assertEqual(self.store.committed, reopened.committed)
        self.assertEqual(self.store.committed_sha256, reopened.committed_sha256)
        self.assertEqual(self.store.committed_sequence_id,
                         reopened.committed_sequence_id)
        self.assertEqual(self.store.quarantined, reopened.quarantined)
        self.assertEqual(self.store.payload_sha(1), reopened.payload_sha(1))
        self.assertEqual(self.store.payload_sha(2), reopened.payload_sha(2))


# ---------------------------------------------------------------------------
# D4 -- negative acceptance 3: out-of-order / schema-invalid rejection.
# ---------------------------------------------------------------------------
class D4RejectionTests(_StoreCase):
    def _assert_unchanged(self, before):
        self.assertEqual(
            (self.store.committed_sha256, self.store.committed_sequence_id,
             len(self.log), len(self.store.quarantined)),
            before,
        )

    def test_out_of_order_sequence_rejected_without_state_change(self):
        snap5 = _ok_snapshot()
        self.store.submit(_sample(5, snap5), now=NOW)
        before = (self.store.committed_sha256, self.store.committed_sequence_id,
                  len(self.log), len(self.store.quarantined))
        outcome = self.store.submit(_sample(3), now=NOW)
        self.assertEqual(outcome["verdict"], adv.VERDICT_REJECTED)
        self.assertEqual(outcome["reason"], adv.REASON_OUT_OF_ORDER)
        self._assert_unchanged(before)
        self.assertCommitted(self.store, snap5, 5)

    def test_out_of_order_rejected_after_restart(self):
        self.store.submit(_sample(5), now=NOW)
        reopened = adv.IdempotentTelemetryStore(self.log)
        before = (reopened.committed_sha256, reopened.committed_sequence_id,
                  len(self.log), 0)
        outcome = reopened.submit(_sample(4), now=NOW)
        self.assertEqual(outcome["reason"], adv.REASON_OUT_OF_ORDER)
        self.assertEqual(
            (reopened.committed_sha256, reopened.committed_sequence_id,
             len(self.log), len(reopened.quarantined)),
            before,
        )

    def test_forward_gap_is_committed_not_rejected(self):
        self.store.submit(_sample(5), now=NOW)
        outcome = self.store.submit(_sample(9), now=NOW)
        self.assertEqual(outcome["verdict"], adv.VERDICT_COMMIT)
        self.assertEqual(self.store.committed_sequence_id, 9)

    def test_schema_invalid_samples_rejected_without_state_change(self):
        self.store.submit(_sample(7), now=NOW)
        before = (self.store.committed_sha256, self.store.committed_sequence_id,
                  len(self.log), len(self.store.quarantined))
        fake_heartbeat = _ok_snapshot()
        fake_heartbeat["tier"] = None
        tampered = _ok_snapshot()
        tampered["metrics"]["load1"]["value"] = 9.9
        nan_snapshot = _ok_snapshot()
        nan_snapshot["metrics"]["load1"]["value"] = float("nan")
        unknown_field = _sample(8)
        unknown_field["extra"] = 1
        cases = (
            (None, adv.REASON_SCHEMA_INVALID),
            ({}, adv.REASON_SCHEMA_INVALID),
            (_sample(8, fake_heartbeat), adv.REASON_SCHEMA_INVALID),
            (_sample(8, tampered), adv.REASON_SCHEMA_INVALID),
            (_sample(8, nan_snapshot), adv.REASON_SCHEMA_INVALID),
            (unknown_field, adv.REASON_SCHEMA_INVALID),
            (_sample(True), adv.REASON_SCHEMA_INVALID),
            (_sample(8, observed_at=NOW + 60.0), adv.REASON_FUTURE_TIMESTAMP),
        )
        for sample, reason in cases:
            with self.subTest(reason=reason, sample=type(sample).__name__):
                outcome = self.store.submit(sample, now=NOW)
                self.assertEqual(outcome["verdict"], adv.VERDICT_REJECTED)
                self.assertEqual(outcome["reason"], reason)
                self._assert_unchanged(before)

    def test_rejections_never_write_to_the_log(self):
        self.store.submit(_sample(2), now=NOW)
        length = len(self.log)
        self.store.submit(_sample(1), now=NOW)      # out of order
        self.store.submit("junk", now=NOW)           # schema invalid
        self.store.submit({"sequence_id": 3, "snapshot": None}, now=NOW)  # incomplete
        self.assertEqual(len(self.log), length)

    def test_newer_state_is_not_overwritten_by_older_or_invalid_input(self):
        snap7 = _ok_snapshot({"load1": 0.5})
        snap8 = _ok_snapshot({"load1": 0.6})
        broken = _ok_snapshot()
        broken["snapshot_sha256"] = "0" * 64
        self.store.submit(_sample(7, snap7), now=NOW)
        before = (self.store.committed_sha256, self.store.committed_sequence_id)
        self.store.submit(_sample(3, snap8), now=NOW)      # older, never seen
        self.store.submit(_sample(8, broken), now=NOW)     # invalid payload
        self.store.submit({"sequence_id": 9}, now=NOW)     # incomplete envelope
        self.assertEqual(
            (self.store.committed_sha256, self.store.committed_sequence_id), before
        )
        self.assertEqual(self.store.submit(_sample(8, snap8), now=NOW)["verdict"],
                         adv.VERDICT_COMMIT)  # a rejection does not burn the id
        self.assertCommitted(self.store, snap8, 8)

    def test_invalid_clock_raises_instead_of_deciding(self):
        for bad in (True, float("nan"), "1700000000", None, []):
            with self.subTest(bad=bad):
                with self.assertRaises(adv.IdempotencyError) as ctx:
                    self.store.submit(_sample(1), now=bad)
                self.assertEqual(ctx.exception.reason, adv.REASON_INVALID_CLOCK)
        self.assertEqual(len(self.log), 0)  # a caller bug decides nothing

    def test_rejected_outcome_reports_the_unchanged_frontier(self):
        self.store.submit(_sample(6), now=NOW)
        frontier = (self.store.committed_sequence_id, self.store.committed_sha256)
        invalid = self.store.submit({"sequence_id": 3, "snapshot": None}, now=NOW)
        self.assertIsNone(invalid["sequence_id"])  # schema-invalid: nothing trusted
        self.assertIsNone(invalid["payload_sha256"])
        named = self.store.submit(_sample(5), now=NOW)  # well-formed, out of order
        self.assertEqual(named["sequence_id"], 5)
        self.assertEqual(named["payload_sha256"], _payload_sha(_sample(5)))
        for outcome in (invalid, named):
            self.assertEqual(outcome["committed_sequence_id"], frontier[0])
            self.assertEqual(outcome["committed_sha256"], frontier[1])


# ---------------------------------------------------------------------------
# D5 -- negative acceptance 4: conflicting duplicate quarantined.
# ---------------------------------------------------------------------------
class D5QuarantineTests(_StoreCase):
    def test_conflicting_duplicate_quarantined_without_mutating_committed_snapshot(self):
        snap_a = _ok_snapshot()
        snap_b = _ok_snapshot({"load1": 0.6})
        self.store.submit(_sample(1, snap_a), now=NOW)
        committed_before = self.store.committed
        length_before = len(self.log)

        outcome = self.store.submit(_sample(1, snap_b), now=NOW)
        self.assertEqual(outcome["verdict"], adv.VERDICT_QUARANTINED)
        self.assertEqual(outcome["reason"], adv.REASON_SEQUENCE_CONFLICT)
        self.assertEqual(len(self.log), length_before + 1)  # one quarantine record
        self.assertCommitted(self.store, snap_a, 1)  # snapshot untouched
        self.assertEqual(self.store.committed, committed_before)

    def test_quarantine_record_names_expected_and_offender_hashes(self):
        sample_a = _sample(1, _ok_snapshot())
        snap_b = _ok_snapshot({"load1": 0.6})
        self.store.submit(sample_a, now=NOW)
        sample_b = _sample(1, snap_b)
        self.store.submit(sample_b, now=NOW)

        record = json.loads(self.log.records[-1])
        self.assertEqual(record["kind"], adv.KIND_QUARANTINE)
        self.assertEqual(record["expected_sha256"],
                         adv.validate_sample(sample_a, now=NOW)["payload_sha256"])
        self.assertEqual(record["offender_sha256"],
                         adv.validate_sample(sample_b, now=NOW)["payload_sha256"])
        self.assertEqual(record["reason"], adv.REASON_SEQUENCE_CONFLICT)
        entry = self.store.quarantined[0]
        self.assertEqual(set(entry), set(adv.QUARANTINE_FIELDS))
        self.assertEqual(entry["expected_sha256"], record["expected_sha256"])
        self.assertEqual(entry["offender_sha256"], record["offender_sha256"])

    def test_original_payload_still_deduplicates_after_quarantine(self):
        snap_a, snap_b = _ok_snapshot(), _ok_snapshot({"load1": 0.6})
        self.store.submit(_sample(1, snap_a), now=NOW)
        self.store.submit(_sample(1, snap_b), now=NOW)
        outcome = self.store.submit(_sample(1, snap_a), now=NOW)
        self.assertEqual(outcome["verdict"], adv.VERDICT_DEDUPLICATED)
        self.assertEqual(len(self.store.quarantined), 1)  # no new quarantine

    def test_repeated_conflict_requarantines_deterministically(self):
        snap_a, snap_b = _ok_snapshot(), _ok_snapshot({"load1": 0.6})
        self.store.submit(_sample(1, snap_a), now=NOW)
        first = self.store.submit(_sample(1, snap_b), now=NOW)
        second = self.store.submit(_sample(1, snap_b), now=NOW)
        self.assertEqual(first["verdict"], adv.VERDICT_QUARANTINED)
        self.assertEqual(second["verdict"], adv.VERDICT_QUARANTINED)
        self.assertEqual(self.store.committed, snap_a)
        self.assertEqual(self.store.committed_sequence_id, 1)
        self.assertEqual(len(self.store.quarantined), 2)

    def test_quarantine_survives_restart(self):
        snap_a, snap_b = _ok_snapshot(), _ok_snapshot({"load1": 0.6})
        self.store.submit(_sample(1, snap_a), now=NOW)
        self.store.submit(_sample(1, snap_b), now=NOW)
        reopened = adv.IdempotentTelemetryStore(self.log)
        self.assertEqual(reopened.quarantined, self.store.quarantined)
        self.assertCommitted(reopened, snap_a, 1)
        self.assertEqual(reopened.submit(_sample(1, snap_a), now=NOW)["verdict"],
                         adv.VERDICT_DEDUPLICATED)
        self.assertEqual(reopened.submit(_sample(1, snap_b), now=NOW)["verdict"],
                         adv.VERDICT_QUARANTINED)
        self.assertCommitted(reopened, snap_a, 1)

    def test_conflict_on_frontier_sequence_keeps_the_frontier(self):
        snap1, snap2 = _ok_snapshot(), _ok_snapshot({"load1": 0.6})
        snap2_conflict = _ok_snapshot({"load1": 0.7})
        self.store.submit(_sample(1, snap1), now=NOW)
        self.store.submit(_sample(2, snap2), now=NOW)
        outcome = self.store.submit(_sample(2, snap2_conflict), now=NOW)
        self.assertEqual(outcome["verdict"], adv.VERDICT_QUARANTINED)
        self.assertEqual(self.store.committed_sequence_id, 2)
        self.assertEqual(self.store.committed_sha256, adv.snapshot_binding(snap2))

    def test_envelope_only_difference_is_a_conflict(self):
        snap = _ok_snapshot()
        self.store.submit(_sample(1, snap, observed_at=NOW), now=NOW)
        outcome = self.store.submit(_sample(1, snap, observed_at=NOW - 1.0), now=NOW)
        self.assertEqual(outcome["verdict"], adv.VERDICT_QUARANTINED)
        self.assertEqual(self.store.committed, snap)  # snapshot itself unchanged


# ---------------------------------------------------------------------------
# D6 -- replay is fail-closed on corrupt logs.
# ---------------------------------------------------------------------------
class D6ReplayCorruptionTests(unittest.TestCase):
    @staticmethod
    def _committed_line():
        log = adv.TelemetryFlushLog()
        adv.IdempotentTelemetryStore(log).submit(_sample(1), now=NOW)
        return log

    def _assert_corrupt(self, records):
        with self.assertRaises(adv.IdempotencyError) as ctx:
            adv.IdempotentTelemetryStore(adv.TelemetryFlushLog(records))
        self.assertEqual(ctx.exception.reason, adv.REASON_LOG_CORRUPT)
        return ctx.exception

    def test_fresh_store_is_empty(self):
        store = adv.IdempotentTelemetryStore()
        self.assertIsNone(store.committed)
        self.assertIsNone(store.committed_sequence_id)
        self.assertIsNone(store.committed_sha256)
        self.assertEqual(store.quarantined, ())
        self.assertIsNone(store.payload_sha(1))
        self.assertIsInstance(store.log, adv.TelemetryFlushLog)
        self.assertEqual(len(store.log), 0)

    def test_unknown_record_kind_is_corrupt(self):
        line = adv.canonical({"kind": "mystery", "schema": adv.SCHEMA})
        self._assert_corrupt([line])

    def test_foreign_schema_record_is_corrupt(self):
        log = self._committed_line()
        record = json.loads(log.records[1])
        record["schema"] = "jarvis.other/1"
        self._assert_corrupt([log.records[0], adv.canonical(record)])

    def test_duplicate_object_key_record_is_corrupt(self):
        # Fail closed even as the trailing record: not an interrupted write.
        self._assert_corrupt(['{"kind":"flush_begin","kind":"flush_commit"}'])

    def test_duplicate_committed_sequence_is_corrupt(self):
        log = self._committed_line()
        self._assert_corrupt([log.records[0], log.records[1], log.records[1]])

    def test_unparsable_interior_record_is_corrupt(self):
        line = self._committed_line().records[1]
        self._assert_corrupt(["garbage-not-json", line])

    def test_unparsable_tail_record_is_tolerated(self):
        # The tail rule: only the final record may be a torn write.
        store = adv.IdempotentTelemetryStore(adv.TelemetryFlushLog(["garbage-not-json"]))
        self.assertIsNone(store.committed)

    def test_structurally_broken_tail_record_is_corrupt(self):
        # Valid JSON but not a complete record: corruption, not interruption.
        self._assert_corrupt([adv.canonical({"kind": adv.KIND_FLUSH_BEGIN})])

    def test_non_object_and_non_text_records_are_corrupt(self):
        self._assert_corrupt(["[1,2]"])
        self._assert_corrupt(['"just-a-string"'])
        self._assert_corrupt([{"kind": adv.KIND_FLUSH_BEGIN}])  # not a text record

    def test_quarantine_before_commit_is_corrupt(self):
        line = adv.canonical({
            "kind": adv.KIND_QUARANTINE,
            "schema": adv.SCHEMA,
            "sequence_id": 1,
            "expected_sha256": "a" * 64,
            "offender_sha256": "b" * 64,
            "reason": adv.REASON_SEQUENCE_CONFLICT,
            "recorded_at": NOW,
        })
        self._assert_corrupt([line])

    def test_self_equal_quarantine_is_corrupt(self):
        log = self._committed_line()
        line = adv.canonical({
            "kind": adv.KIND_QUARANTINE,
            "schema": adv.SCHEMA,
            "sequence_id": 1,
            "expected_sha256": "a" * 64,
            "offender_sha256": "a" * 64,
            "reason": adv.REASON_SEQUENCE_CONFLICT,
            "recorded_at": NOW,
        })
        self._assert_corrupt([log.records[0], log.records[1], line])

    def test_begin_only_log_commits_nothing(self):
        line = adv.canonical({
            "kind": adv.KIND_FLUSH_BEGIN,
            "schema": adv.SCHEMA,
            "sequence_id": 2,
            "payload_sha256": "c" * 64,
            "snapshot": _ok_snapshot(),
            "started_at": NOW,
        })
        store = adv.IdempotentTelemetryStore(adv.TelemetryFlushLog([line]))
        self.assertIsNone(store.committed)
        self.assertIsNone(store.payload_sha(2))

    def test_dishonest_snapshot_in_log_is_corrupt(self):
        log = self._committed_line()
        record = json.loads(log.records[1])
        record["snapshot"]["status"] = "DEGRADED"
        self._assert_corrupt([log.records[0], adv.canonical(record)])

    def test_from_text_roundtrip_and_str_constructor_guard(self):
        log = self._committed_line()
        roundtrip = adv.TelemetryFlushLog.from_text(log.text)
        self.assertEqual(roundtrip.records, log.records)
        self.assertEqual(
            adv.IdempotentTelemetryStore(roundtrip).committed_sha256,
            adv.IdempotentTelemetryStore(log).committed_sha256,
        )
        with self.assertRaises(TypeError):
            adv.TelemetryFlushLog(log.text)  # use from_text instead
        with self.assertRaises(adv.IdempotencyError) as ctx:
            adv.TelemetryFlushLog.from_text(None)
        self.assertEqual(ctx.exception.reason, adv.REASON_LOG_CORRUPT)


# ---------------------------------------------------------------------------
# D7 -- determinism, clock injection, defensive copies, declared refs.
# ---------------------------------------------------------------------------
class D7DeterminismInterfaceTests(unittest.TestCase):
    @staticmethod
    def _run(log):
        store = adv.IdempotentTelemetryStore(log)
        snap1 = _ok_snapshot()
        snap2 = _ok_snapshot({"load1": 0.6})
        conflict = _ok_snapshot({"load1": 0.7})
        outcomes = [
            store.submit(_sample(1, snap1), now=NOW),
            store.submit(_sample(1, snap1), now=NOW),                       # duplicate
            store.submit(_sample(1, conflict), now=NOW),                   # conflict
            store.submit(_sample(2, snap2), now=NOW),
            store.submit(_sample(0), now=NOW),                             # out of order
            store.submit({"sequence_id": 3, "snapshot": None}, now=NOW),    # schema invalid
        ]
        return store, outcomes

    def test_same_inputs_produce_identical_logs_and_outcomes(self):
        log_a, log_b = adv.TelemetryFlushLog(), adv.TelemetryFlushLog()
        store_a, outcomes_a = self._run(log_a)
        store_b, outcomes_b = self._run(log_b)
        self.assertEqual(log_a.text, log_b.text)
        self.assertEqual(outcomes_a, outcomes_b)
        self.assertEqual(store_a.committed_sha256, store_b.committed_sha256)

    def test_outcome_shape_is_stable(self):
        store = adv.IdempotentTelemetryStore()
        expected = {"verdict", "reason", "sequence_id", "payload_sha256",
                    "committed_sequence_id", "committed_sha256"}
        self.assertEqual(set(store.submit(_sample(1), now=NOW)), expected)
        self.assertEqual(set(store.submit(_sample(1), now=NOW)), expected)   # dedup
        self.assertEqual(set(store.submit(_sample(1), now=NOW)), expected)  # again
        self.assertEqual(set(store.submit("junk", now=NOW)), expected)      # reject

    def test_flush_records_carry_the_injected_clock(self):
        store = adv.IdempotentTelemetryStore()
        stamp = NOW + 7.0
        store.submit(_sample(1), now=stamp)
        begin = json.loads(store.log.records[0])
        commit = json.loads(store.log.records[1])
        self.assertEqual(begin["started_at"], stamp)
        self.assertEqual(commit["committed_at"], stamp)
        self.assertEqual(commit["sequence_id"], 1)
        self.assertEqual(commit["schema"], adv.SCHEMA)

    def test_committed_and_quarantine_views_are_defensive_copies(self):
        log = adv.TelemetryFlushLog()
        store = adv.IdempotentTelemetryStore(log)
        snap = _ok_snapshot()
        store.submit(_sample(1, snap), now=NOW)
        store.submit(_sample(1, _ok_snapshot({"load1": 0.6})), now=NOW)

        view = store.committed
        view["tier"] = adv.TIER_CRITICAL
        view["metrics"]["load1"]["value"] = 9.9
        self.assertEqual(store.committed, snap)
        self.assertEqual(store.committed_sha256, adv.snapshot_binding(snap))

        ledger = store.quarantined
        ledger[0]["offender_sha256"] = "f" * 64
        self.assertNotEqual(store.quarantined[0]["offender_sha256"], "f" * 64)

    def test_verdict_and_reason_constants(self):
        self.assertEqual(set(adv.VERDICTS),
                         {adv.VERDICT_COMMIT, adv.VERDICT_DEDUPLICATED,
                          adv.VERDICT_QUARANTINED, adv.VERDICT_REJECTED})
        self.assertEqual(set(adv.REJECTIONS),
                         {adv.REASON_SCHEMA_INVALID, adv.REASON_FUTURE_TIMESTAMP,
                          adv.REASON_OUT_OF_ORDER, adv.REASON_SEQUENCE_CONFLICT})
        reasons = [adv.REASON_SCHEMA_INVALID, adv.REASON_FUTURE_TIMESTAMP,
                   adv.REASON_OUT_OF_ORDER, adv.REASON_SEQUENCE_CONFLICT,
                   adv.REASON_FLUSH_INTERRUPTED, adv.REASON_LOG_CORRUPT,
                   adv.REASON_INVALID_CLOCK]
        self.assertEqual(len(set(reasons)), len(reasons))  # stable, distinct codes

    def test_source_refs_declared(self):
        self.assertEqual(adv.SOURCE_REFS, ("PRODUCT:F07", "PRODUCT:F08"))
        self.assertEqual(adv.SCHEMA, "jarvis.host_health_idempotency/1")
        self.assertEqual(set(adv.RECORD_KINDS),
                         {adv.KIND_FLUSH_BEGIN, adv.KIND_FLUSH_COMMIT,
                          adv.KIND_QUARANTINE})

    def test_canonical_and_digest_semantics(self):
        self.assertEqual(adv.canonical({"b": 1, "a": 2}), '{"a":2,"b":1}')
        with self.assertRaises(ValueError):
            adv.canonical({"x": float("nan")})  # never serialize a fake number
        self.assertEqual(adv.digest(b"a"),
                         "ca978112ca1bbdcafac231b39a23dc4da786eff8147c4e72b9807785afee48bb")

    def test_snapshot_payload_excludes_only_the_binding_field(self):
        snapshot = _ok_snapshot()
        payload = adv.snapshot_payload(snapshot)
        self.assertNotIn("snapshot_sha256", payload)
        self.assertEqual(len(payload), len(snapshot) - 1)
        self.assertEqual(adv.snapshot_binding(snapshot), snapshot["snapshot_sha256"])

    def test_errors_subclass_valueerror_with_stable_reason(self):
        error = adv.IdempotencyError(adv.REASON_LOG_CORRUPT, "detail")
        self.assertIsInstance(error, ValueError)
        self.assertEqual(error.reason, adv.REASON_LOG_CORRUPT)
        self.assertEqual(error.detail, "detail")
        self.assertIn("LOG_CORRUPT", str(error))


if __name__ == "__main__":
    unittest.main()
