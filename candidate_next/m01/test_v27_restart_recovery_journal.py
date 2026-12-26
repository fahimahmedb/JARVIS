"""Tests for the V27 restart recovery journal and idempotent resume (M01).

Six dimensions matching the SFD acceptance exactly (ZERO skipped tests):

* N1 nominal   -- "Recover telemetry state after restart without duplicate
                  events": cold-start recovery restores the journalled state
                  (a real ``v27_host_health_telemetry`` snapshot, still honest
                  under ``is_heartbeat_ok`` and under the read-only
                  release-readiness health gate) with an id-deduplicated tail.
* N2 nominal   -- "Ensure repeated restart recovery attempts are idempotent":
                  same journal + same ``now`` => byte-identical result and hash;
                  a further attempt on a previous result keeps the identical
                  state and events (nothing grows).
* N3 nominal   -- "Validate recovery journal checksum before resuming work":
                  any tamper, missing/garbage checksum, wrong schema or
                  unrepresentable payload is refused before a state exists.
* A1 adverse   -- "Do not resume when journal epoch is missing": MISSING_EPOCH
                  before the integrity binding, INVALID_EPOCH for non-integers,
                  INVALID_CURRENT for a live record without a generation.
* A2 adverse   -- "Do not overwrite healthy state with stale recovery data":
                  an older generation is discarded wholesale, a same-generation
                  journal never replaces a healthy state, and both leave the
                  caller's record byte-for-byte untouched.
* A3 adverse   -- "Do not duplicate events when recovery is retried": exact
                  retries collapse across journal/current, an ``id`` reused
                  with different content is refused, malformed events refused.
* B boundary / C purity+determinism -- epoch 0, empty records, tuple tails,
                  invalid clocks/arguments, input immutability, non-aliasing,
                  key-order independence, canonical export.

DEV_CANDIDATE_ONLY: local fixture tests, not product/native/iPhone
qualification. No filesystem write, no network, no subprocess.
"""
from __future__ import annotations

import copy
import hashlib
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_restart_recovery_journal as rj  # noqa: E402
import v27_host_health_telemetry as hh  # noqa: E402
import v27_m01_context_health_release_readiness as ready  # noqa: E402

NOW = 1700000000.0
EPOCH = 5

_ART_A = b"artifact-a\n"


# ---------------------------------------------------------------------------
# Fixture builders.
# ---------------------------------------------------------------------------
def _event(seq: int) -> dict:
    """Deterministic event: two calls with the same seq are the *same* event."""
    return {"id": f"evt-{seq}", "type": "telemetry.sample", "seq": seq}


def _events() -> list:
    return [_event(1), _event(2), _event(3)]


def _state() -> dict:
    return {"metrics": {"load1": 0.42, "mem_total_kib": 12211460},
            "collected_at": NOW, "collector": "probe:fixture"}


def _journal(**overrides) -> dict:
    args = {"epoch": EPOCH, "state": _state(), "health": rj.HEALTH_HEALTHY,
            "now": NOW, "source": "probe:fixture", "events": _events()}
    args.update(overrides)
    return rj.build_journal(**args)


def _current(**overrides) -> dict:
    base = {"epoch": EPOCH - 1, "health": rj.HEALTH_HEALTHY,
            "state": {"marker": "live"}, "events": []}
    base.update(overrides)
    return base


def _tampered(journal, **changes) -> dict:
    """Same journal with stale checksum -- structural shape preserved."""
    out = copy.deepcopy(journal)
    out.update(changes)
    return out


def _rebound(journal) -> dict:
    """Same journal content with a freshly computed (valid) checksum."""
    payload = {k: v for k, v in journal.items() if k != "checksum"}
    payload["checksum"] = rj.journal_hash(payload)
    return payload


def _stripped_epoch(*, rebind: bool) -> dict:
    out = copy.deepcopy(_journal())
    del out["epoch"]
    return _rebound(out) if rebind else out


def _readings() -> dict:
    return {hh.MEM_TOTAL_KIB: 12211460,
            hh.MEM_AVAILABLE_KIB: 8000000,        # 34.5% used -> NOMINAL
            hh.LOAD1: 0.4, hh.LOAD5: 0.3, hh.LOAD15: 0.2,
            hh.CPU_COUNT: 4,
            hh.DISK_FREE_BYTES: 900_000_000,      # 10% used -> NOMINAL
            hh.DISK_TOTAL_BYTES: 1_000_000_000,
            hh.CGROUP_MEM_USAGE_BYTES: 100_000_000,
            hh.CGROUP_MEM_LIMIT_BYTES: 1_000_000_000,
            hh.RESTARTS: 0}


def _manifest() -> dict:
    return {"source_version": "2026.12.26", "files": [
        {"path": "bin/a.py", "sha256": hashlib.sha256(_ART_A).hexdigest(),
         "size": len(_ART_A), "containment": "package-contained"}]}


# ---------------------------------------------------------------------------
# N -- nominal acceptance
# ---------------------------------------------------------------------------
class NominalRecoveryTests(unittest.TestCase):
    def test_N1_recovers_state_after_restart_without_duplicate_events(self):
        # A re-run writer recorded evt-2 and evt-1 twice before the restart.
        journal = _journal(events=[_event(1), _event(2), _event(2),
                                   _event(3), _event(1)])
        result = rj.recover(journal, now=NOW)          # cold start: no current
        self.assertEqual(result["schema"], rj.RESULT_SCHEMA)
        self.assertEqual(result["status"], rj.STATUS_RESUMED)
        self.assertTrue(result["applied"])
        self.assertTrue(result["resumed"])
        self.assertTrue(rj.is_resumable(result))
        self.assertEqual(result["epoch"], EPOCH)
        self.assertEqual(result["health"], rj.HEALTH_HEALTHY)
        self.assertEqual(result["state"], journal["state"])
        self.assertEqual([e["id"] for e in result["events"]],
                         ["evt-1", "evt-2", "evt-3"])
        self.assertEqual(result["duplicate_events_removed"], 2)
        self.assertEqual(result["reasons"], [])
        self.assertEqual(result["recovered_at"], NOW)
        self.assertEqual(result["journal_epoch"], EPOCH)
        self.assertEqual(result["journal_observed_at"], NOW)
        self.assertEqual(result["source_refs"], list(rj.SOURCE_REFS))
        self.assertEqual(result["recovery_sha256"], rj.recovery_hash(result))

    def test_N1_recovers_over_older_current_state_and_merges_events_once(self):
        journal = _journal(events=[_event(1), _event(4)])
        current = _current(events=[_event(1)])          # live state, older epoch
        result = rj.recover(journal, current=current, now=NOW)
        self.assertEqual(result["status"], rj.STATUS_RESUMED)
        self.assertEqual(result["state"], journal["state"])
        self.assertEqual([e["id"] for e in result["events"]], ["evt-1", "evt-4"])
        self.assertEqual(result["duplicate_events_removed"], 1)

    def test_N1_recovered_snapshot_is_honest_telemetry(self):
        snapshot = hh.build_snapshot(_readings(), now=NOW, source="probe:fixture")
        journal = rj.build_journal(epoch=2, state=snapshot,
                                  health=rj.HEALTH_HEALTHY, now=NOW,
                                  source="probe:fixture")
        result = rj.recover(journal, now=NOW + 7)
        self.assertEqual(result["status"], rj.STATUS_RESUMED)
        self.assertTrue(hh.is_heartbeat_ok(result["state"]))
        self.assertEqual(result["state"]["status"], hh.STATUS_OK)
        self.assertEqual(result["state"]["tier"], hh.TIER_NOMINAL)
        self.assertEqual(result["state"]["snapshot_sha256"],
                         snapshot["snapshot_sha256"])

    def test_N1_recovered_snapshot_passes_readiness_health_gate(self):
        # Read-only integration with the second reference target: the restored
        # snapshot is a valid input for the release-readiness health gate, and
        # the absent frontier/guard evidence still fails the other gates closed.
        snapshot = hh.build_snapshot(_readings(), now=NOW, source="probe:fixture")
        journal = rj.build_journal(epoch=3, state=snapshot,
                                  health=rj.HEALTH_HEALTHY, now=NOW,
                                  source="probe:fixture")
        result = rj.recover(journal, now=NOW)
        report = ready.assess_release_readiness(_manifest(),
                                                health_snapshot=result["state"])
        self.assertTrue(report["gates"][ready.GATE_HOST_HEALTH]["passed"])
        self.assertNotIn(ready.GATE_HOST_HEALTH, report["blocking_gates"])
        self.assertFalse(report["ready"])   # frontier + guard evidence absent
        evidence = report["inventory"]["files"][0]["evidence"]["host_health"]
        self.assertEqual(evidence["status"], "OK")
        self.assertEqual(evidence["snapshot_sha256"],
                         result["state"]["snapshot_sha256"])


# ---------------------------------------------------------------------------
# N2 -- idempotent recovery
# ---------------------------------------------------------------------------
class IdempotencyTests(unittest.TestCase):
    def test_N2_repeated_recovery_of_same_journal_is_byte_identical(self):
        journal = _journal()
        first = rj.recover(journal, now=NOW)
        second = rj.recover(journal, now=NOW)
        self.assertEqual(first, second)
        self.assertEqual(first["recovery_sha256"], second["recovery_sha256"])
        self.assertEqual(rj.export_json(first), rj.export_json(second))

    def test_N2_repeated_attempt_keeps_identical_state_and_events(self):
        journal = _journal()
        first = rj.recover(journal, current=_current(), now=NOW)
        again = rj.recover(journal, current=first, now=NOW)
        self.assertEqual(first["status"], rj.STATUS_RESUMED)
        self.assertEqual(again["status"], rj.STATUS_PRESERVED)
        self.assertEqual(again["reasons"], [rj.REASON_HEALTHY_STATE_PRESERVED])
        self.assertFalse(again["applied"])
        self.assertEqual(again["state"], first["state"])
        self.assertEqual(again["epoch"], first["epoch"])
        self.assertEqual(again["events"], first["events"])
        self.assertEqual(len(again["events"]), len(first["events"]))
        self.assertTrue(rj.is_resumable(again))

    def test_N2_retried_recovery_never_grows_the_event_tail(self):
        journal = _journal(events=[_event(1), _event(1), _event(2)])
        first = rj.recover(journal, now=NOW)
        second = rj.recover(journal, current=first, now=NOW)
        third = rj.recover(journal, current=second, now=NOW)
        self.assertEqual(first["duplicate_events_removed"], 1)
        self.assertEqual(len(first["events"]), 2)
        self.assertEqual(second["events"], first["events"])
        self.assertEqual(third["events"], first["events"])
        self.assertEqual(third["state"], first["state"])

    def test_N2_recovered_result_is_a_valid_current_record(self):
        # The result can be handed straight back as ``current`` without loss.
        journal = _journal()
        first = rj.recover(journal, current=_current(), now=NOW)
        again = rj.recover(journal, current=first, now=NOW)
        self.assertEqual(again["epoch"], journal["epoch"])
        self.assertEqual(again["health"], journal["health"])
        self.assertEqual(rj.is_resumable(again), again["resumed"])


# ---------------------------------------------------------------------------
# N3 -- checksum validated before resuming
# ---------------------------------------------------------------------------
class ChecksumValidationTests(unittest.TestCase):
    def test_N3_verify_journal_accepts_intact_journal(self):
        self.assertTrue(rj.verify_journal(_journal()))
        self.assertNotIn("checksum", rj.journal_payload(_journal()))

    def test_N3_tampered_state_refused_before_resume(self):
        with self.assertRaises(rj.RecoveryError) as ctx:
            rj.recover(_tampered(_journal(), state={"marker": "attacker"}),
                       now=NOW)
        self.assertEqual(ctx.exception.reason, rj.REASON_CHECKSUM_MISMATCH)

    def test_N3_tampered_events_refused_before_resume(self):
        broken = copy.deepcopy(_journal())
        del broken["events"][0]                       # still a list of mappings
        with self.assertRaises(rj.RecoveryError) as ctx:
            rj.recover(broken, now=NOW)
        self.assertEqual(ctx.exception.reason, rj.REASON_CHECKSUM_MISMATCH)

    def test_N3_verify_journal_refuses_tamper(self):
        with self.assertRaises(rj.RecoveryError) as ctx:
            rj.verify_journal(_tampered(_journal(), epoch=EPOCH + 1))
        self.assertEqual(ctx.exception.reason, rj.REASON_CHECKSUM_MISMATCH)

    def test_N3_wrong_checksum_value_refused(self):
        with self.assertRaises(rj.RecoveryError) as ctx:
            rj.recover(_tampered(_journal(), checksum="0" * 64), now=NOW)
        self.assertEqual(ctx.exception.reason, rj.REASON_CHECKSUM_MISMATCH)

    def test_N3_missing_checksum_refused(self):
        tampered = copy.deepcopy(_journal())
        del tampered["checksum"]
        with self.assertRaises(rj.RecoveryError) as ctx:
            rj.recover(tampered, now=NOW)
        self.assertEqual(ctx.exception.reason, rj.REASON_MISSING_CHECKSUM)

    def test_N3_non_string_checksum_refused(self):
        with self.assertRaises(rj.RecoveryError) as ctx:
            rj.recover(_tampered(_journal(), checksum=123), now=NOW)
        self.assertEqual(ctx.exception.reason, rj.REASON_INVALID_JOURNAL)

    def test_N3_wrong_schema_refused(self):
        with self.assertRaises(rj.RecoveryError) as ctx:
            rj.recover(_tampered(_journal(), schema="jarvis.other/1"), now=NOW)
        self.assertEqual(ctx.exception.reason, rj.REASON_INVALID_JOURNAL)

    def test_N3_unrepresentable_state_refused(self):
        for bad in ({"x": float("nan")}, {"x": object()}):
            with self.assertRaises(rj.RecoveryError) as ctx:
                rj.recover(_tampered(_journal(), state=bad), now=NOW)
            self.assertEqual(ctx.exception.reason, rj.REASON_INVALID_JOURNAL)

    def test_N3_journal_not_a_mapping_refused(self):
        for bad in ([], "journal", 7, None):
            with self.assertRaises(rj.RecoveryError) as ctx:
                rj.recover(bad, now=NOW)
            self.assertEqual(ctx.exception.reason, rj.REASON_INVALID_JOURNAL)


# ---------------------------------------------------------------------------
# A1 -- no resume without a journal epoch
# ---------------------------------------------------------------------------
class MissingEpochTests(unittest.TestCase):
    def test_A1_stripped_epoch_refused_even_with_stale_checksum(self):
        with self.assertRaises(rj.RecoveryError) as ctx:
            rj.recover(_stripped_epoch(rebind=False), now=NOW)
        self.assertEqual(ctx.exception.reason, rj.REASON_MISSING_EPOCH)

    def test_A1_epoch_less_journal_with_valid_checksum_refused(self):
        with self.assertRaises(rj.RecoveryError) as ctx:
            rj.recover(_stripped_epoch(rebind=True), now=NOW)
        self.assertEqual(ctx.exception.reason, rj.REASON_MISSING_EPOCH)
        with self.assertRaises(rj.RecoveryError) as ctx:
            rj.verify_journal(_stripped_epoch(rebind=True))
        self.assertEqual(ctx.exception.reason, rj.REASON_MISSING_EPOCH)

    def test_A1_none_epoch_refused_at_write_and_read(self):
        with self.assertRaises(rj.RecoveryError) as ctx:
            rj.build_journal(epoch=None, state=_state(),
                             health=rj.HEALTH_HEALTHY, now=NOW, source="s")
        self.assertEqual(ctx.exception.reason, rj.REASON_MISSING_EPOCH)
        with self.assertRaises(rj.RecoveryError) as ctx:
            rj.recover(_rebound(_tampered(_journal(), epoch=None)), now=NOW)
        self.assertEqual(ctx.exception.reason, rj.REASON_MISSING_EPOCH)

    def test_A1_non_integer_epoch_refused(self):
        for bad in ("5", 5.0, True, -1, [5]):
            with self.assertRaises(rj.RecoveryError) as ctx:
                rj.recover(_tampered(_journal(), epoch=bad), now=NOW)
            self.assertEqual(ctx.exception.reason, rj.REASON_INVALID_EPOCH, bad)
        with self.assertRaises(rj.RecoveryError) as ctx:
            rj.build_journal(epoch=-1, state=_state(),
                             health=rj.HEALTH_HEALTHY, now=NOW, source="s")
        self.assertEqual(ctx.exception.reason, rj.REASON_INVALID_EPOCH)

    def test_A1_current_without_epoch_refused(self):
        for bad in ({"health": rj.HEALTH_HEALTHY}, {"epoch": None},
                    {"epoch": "3"}):
            with self.assertRaises(rj.RecoveryError) as ctx:
                rj.recover(_journal(), current=bad, now=NOW)
            self.assertEqual(ctx.exception.reason, rj.REASON_INVALID_CURRENT)


# ---------------------------------------------------------------------------
# A2 -- healthy state is never overwritten by stale recovery data
# ---------------------------------------------------------------------------
class StaleStateGuardTests(unittest.TestCase):
    def test_A2_stale_journal_never_overwrites_healthy_state(self):
        journal = _journal(epoch=EPOCH - 1)            # older generation
        current = _current(epoch=EPOCH + 1, events=[_event(9)])
        result = rj.recover(journal, current=current, now=NOW)
        self.assertEqual(result["status"], rj.STATUS_PRESERVED)
        self.assertFalse(result["applied"])
        self.assertEqual(result["reasons"], [rj.REASON_STALE_JOURNAL])
        self.assertEqual(result["epoch"], EPOCH + 1)
        self.assertEqual(result["health"], rj.HEALTH_HEALTHY)
        self.assertEqual(result["state"], {"marker": "live"})
        self.assertEqual(result["journal_epoch"], EPOCH - 1)
        self.assertTrue(rj.is_resumable(result))

    def test_A2_stale_journal_is_discarded_wholesale(self):
        journal = _journal(epoch=0)
        current = _current(epoch=6, events=[_event(9)])
        result = rj.recover(journal, current=current, now=NOW)
        self.assertEqual([e["id"] for e in result["events"]], ["evt-9"])
        self.assertNotIn("evt-1", [e["id"] for e in result["events"]])
        self.assertNotEqual(result["state"], journal["state"])

    def test_A2_guard_leaves_caller_records_untouched(self):
        journal = _journal(epoch=1)
        current = _current(epoch=9, events=[_event(9)])
        journal_before = copy.deepcopy(journal)
        current_before = copy.deepcopy(current)
        rj.recover(journal, current=current, now=NOW)
        self.assertEqual(journal, journal_before)
        self.assertEqual(current, current_before)

    def test_A2_same_generation_never_overwrites_healthy_state(self):
        journal = _journal(events=[_event(1), _event(4)])
        current = _current(epoch=EPOCH, state={"marker": "live"},
                           events=[_event(1)])
        result = rj.recover(journal, current=current, now=NOW)
        self.assertEqual(result["status"], rj.STATUS_PRESERVED)
        self.assertEqual(result["reasons"], [rj.REASON_HEALTHY_STATE_PRESERVED])
        self.assertEqual(result["state"], {"marker": "live"})
        self.assertEqual([e["id"] for e in result["events"]], ["evt-1", "evt-4"])
        self.assertEqual(result["duplicate_events_removed"], 1)

    def test_A2_stale_journal_over_unhealthy_current_is_not_resumable(self):
        journal = _journal(epoch=1)
        current = _current(epoch=9, health=rj.HEALTH_DEGRADED)
        result = rj.recover(journal, current=current, now=NOW)
        self.assertEqual(result["status"], rj.STATUS_PRESERVED)
        self.assertEqual(result["reasons"], [rj.REASON_STALE_JOURNAL])
        self.assertEqual(result["health"], rj.HEALTH_DEGRADED)
        self.assertFalse(result["resumed"])
        self.assertFalse(rj.is_resumable(result))

    def test_A2_newer_journal_recovers_over_unhealthy_current(self):
        journal = _journal(epoch=EPOCH + 1, health=rj.HEALTH_DEGRADED)
        current = _current(epoch=EPOCH, health=rj.HEALTH_DEGRADED)
        result = rj.recover(journal, current=current, now=NOW)
        self.assertEqual(result["status"], rj.STATUS_RESUMED)
        self.assertEqual(result["state"], journal["state"])
        self.assertTrue(rj.is_resumable(result))

    def test_A2_equal_epoch_over_unhealthy_or_unstated_current_applies(self):
        for current in (_current(epoch=EPOCH, health=rj.HEALTH_DEGRADED),
                        _current(epoch=EPOCH, health=None)):
            result = rj.recover(_journal(), current=current, now=NOW)
            self.assertEqual(result["status"], rj.STATUS_RESUMED)
            self.assertEqual(result["state"], _state())


# ---------------------------------------------------------------------------
# A3 -- retried recovery never duplicates (or forges) an event
# ---------------------------------------------------------------------------
class EventIdentityTests(unittest.TestCase):
    def test_A3_retried_recovery_does_not_duplicate_events(self):
        journal = _journal(events=[_event(1), _event(2)])
        current = _current(events=[_event(1), _event(3)])
        result = rj.recover(journal, current=current, now=NOW)
        self.assertEqual([e["id"] for e in result["events"]],
                         ["evt-1", "evt-3", "evt-2"])
        self.assertEqual(result["duplicate_events_removed"], 1)
        again = rj.recover(journal, current=result, now=NOW)
        self.assertEqual(again["events"], result["events"])

    def test_A3_conflicting_event_id_across_current_and_journal_refused(self):
        journal = _journal(events=[dict(_event(1), seq=999)])
        current = _current(epoch=EPOCH - 1, events=[_event(1)])
        with self.assertRaises(rj.RecoveryError) as ctx:
            rj.recover(journal, current=current, now=NOW)
        self.assertEqual(ctx.exception.reason, rj.REASON_CONFLICTING_EVENT)

    def test_A3_conflicting_event_id_inside_journal_refused(self):
        journal = _tampered(_journal(),
                            events=[_event(1), dict(_event(1), seq=999)])
        journal["checksum"] = rj.journal_hash(journal)   # integrity repaired
        with self.assertRaises(rj.RecoveryError) as ctx:
            rj.recover(journal, now=NOW)
        self.assertEqual(ctx.exception.reason, rj.REASON_CONFLICTING_EVENT)

    def test_A3_conflicting_event_id_refused_at_write_time(self):
        with self.assertRaises(rj.RecoveryError) as ctx:
            rj.build_journal(epoch=EPOCH, state=_state(),
                             health=rj.HEALTH_HEALTHY, now=NOW, source="s",
                             events=[_event(1), dict(_event(1), seq=999)])
        self.assertEqual(ctx.exception.reason, rj.REASON_CONFLICTING_EVENT)

    def test_A3_malformed_events_refused(self):
        for bad in ([{"no_id": 1}], [{"id": ""}], [{"id": 7}], ["evt-1"],
                    [42]):
            journal = _tampered(_journal(), events=bad)
            journal["checksum"] = rj.journal_hash(journal)
            with self.assertRaises(rj.RecoveryError) as ctx:
                rj.recover(journal, now=NOW)
            self.assertEqual(ctx.exception.reason, rj.REASON_INVALID_EVENT)

    def test_A3_event_tail_is_not_list_refused(self):
        with self.assertRaises(rj.RecoveryError) as ctx:
            rj.recover(_tampered(_journal(), events={"id": "evt-1"}), now=NOW)
        self.assertEqual(ctx.exception.reason, rj.REASON_INVALID_JOURNAL)

    def test_A3_event_order_is_first_seen_order(self):
        journal = _journal(events=[_event(3), _event(1), _event(2)])
        result = rj.recover(journal, now=NOW)
        self.assertEqual([e["id"] for e in result["events"]],
                         ["evt-3", "evt-1", "evt-2"])


# ---------------------------------------------------------------------------
# B -- boundaries and typed structural refusals
# ---------------------------------------------------------------------------
class BoundaryTests(unittest.TestCase):
    def test_B1_epoch_zero_and_empty_records(self):
        journal = _journal(epoch=0, state={}, events=[],
                           health=rj.HEALTH_UNKNOWN)
        result = rj.recover(journal, now=NOW)
        self.assertEqual(result["status"], rj.STATUS_RESUMED)
        self.assertEqual(result["epoch"], 0)
        self.assertEqual(result["state"], {})
        self.assertEqual(result["events"], [])

    def test_B1_tuple_event_tail_accepted_at_write_time(self):
        journal = _journal(events=(_event(1), _event(2)))
        self.assertIsInstance(journal["events"], list)
        self.assertEqual(len(rj.recover(journal, now=NOW)["events"]), 2)

    def test_B1_invalid_clock_refused(self):
        for bad in (True, "1700000000", float("nan"), float("inf"), None):
            with self.assertRaises(rj.RecoveryError) as ctx:
                rj.recover(_journal(), now=bad)
            self.assertEqual(ctx.exception.reason, rj.REASON_INVALID_ARGUMENT)

    def test_B1_invalid_writer_arguments_refused(self):
        cases = [
            ({"source": ""}, rj.REASON_INVALID_ARGUMENT),
            ({"source": None}, rj.REASON_INVALID_ARGUMENT),
            ({"now": "x"}, rj.REASON_INVALID_ARGUMENT),
            ({"observed_at": float("inf")}, rj.REASON_INVALID_ARGUMENT),
            ({"health": "GREEN"}, rj.REASON_INVALID_JOURNAL),
            ({"health": None}, rj.REASON_INVALID_JOURNAL),
            ({"state": [1]}, rj.REASON_INVALID_JOURNAL),
            ({"events": "abc"}, rj.REASON_INVALID_JOURNAL),
            ({"events": {"id": "evt-1"}}, rj.REASON_INVALID_JOURNAL),
        ]
        for changes, reason in cases:
            args = {"epoch": EPOCH, "state": _state(),
                    "health": rj.HEALTH_HEALTHY, "now": NOW, "source": "s"}
            args.update(changes)
            with self.assertRaises(rj.RecoveryError) as ctx:
                rj.build_journal(**args)
            self.assertEqual(ctx.exception.reason, reason, changes)

    def test_B1_missing_or_invalid_journal_fields_refused(self):
        cases = [
            ({"state": None}, rj.REASON_INVALID_JOURNAL),
            ({"events": None}, rj.REASON_INVALID_JOURNAL),
            ({"health": "GREEN"}, rj.REASON_INVALID_JOURNAL),
            ({"source": ""}, rj.REASON_INVALID_JOURNAL),
            ({"observed_at": "x"}, rj.REASON_INVALID_JOURNAL),
            ({"observed_at": float("inf")}, rj.REASON_INVALID_JOURNAL),
            ({"schema": None}, rj.REASON_INVALID_JOURNAL),
        ]
        for changes, reason in cases:
            journal = _tampered(_journal(), **changes)
            with self.assertRaises(rj.RecoveryError) as ctx:
                rj.recover(journal, now=NOW)
            self.assertEqual(ctx.exception.reason, reason, changes)

    def test_B1_absent_journal_field_refused(self):
        for key in ("state", "events", "observed_at", "source", "health"):
            journal = copy.deepcopy(_journal())
            del journal[key]
            with self.assertRaises(rj.RecoveryError) as ctx:
                rj.recover(journal, now=NOW)
            self.assertEqual(ctx.exception.reason, rj.REASON_INVALID_JOURNAL, key)

    def test_B1_invalid_current_refused(self):
        cases = [
            ([], rj.REASON_INVALID_CURRENT),
            ({"epoch": 1, "state": [1]}, rj.REASON_INVALID_CURRENT),
            ({"epoch": 1, "state": {"x": float("nan")}}, rj.REASON_INVALID_CURRENT),
            ({"epoch": 1, "health": "GREEN"}, rj.REASON_INVALID_CURRENT),
            ({"epoch": 1, "events": "abc"}, rj.REASON_INVALID_CURRENT),
            ("current", rj.REASON_INVALID_CURRENT),
        ]
        for current, reason in cases:
            with self.assertRaises(rj.RecoveryError) as ctx:
                rj.recover(_journal(), current=current, now=NOW)
            self.assertEqual(ctx.exception.reason, reason, current)


# ---------------------------------------------------------------------------
# C -- purity and determinism
# ---------------------------------------------------------------------------
class PurityDeterminismTests(unittest.TestCase):
    def test_C1_inputs_are_never_mutated(self):
        journal = _journal()
        current = _current(events=[_event(1)])
        journal_before = copy.deepcopy(journal)
        current_before = copy.deepcopy(current)
        rj.recover(journal, current=current, now=NOW)
        self.assertEqual(journal, journal_before)
        self.assertEqual(current, current_before)

    def test_C1_result_does_not_alias_inputs(self):
        journal = _journal()
        result = rj.recover(journal, now=NOW)
        self.assertIsNot(result["state"], journal["state"])
        self.assertIsNot(result["events"], journal["events"])
        self.assertIsNot(result["events"][0], journal["events"][0])

    def test_C1_key_order_independence(self):
        journal = _journal()
        reordered = dict(reversed(list(journal.items())))
        self.assertEqual(rj.journal_hash(reordered), rj.journal_hash(journal))
        self.assertEqual(rj.recover(reordered, now=NOW),
                         rj.recover(journal, now=NOW))

    def test_C1_export_json_is_canonical_and_roundtrips(self):
        result = rj.recover(_journal(), now=NOW)
        exported = rj.export_json(result)
        self.assertEqual(exported, rj.canonical(result))
        self.assertEqual(json.loads(exported), result)
        self.assertEqual(rj.recovery_hash(result), result["recovery_sha256"])

    def test_C1_is_resumable_never_accepts_garbage(self):
        for bad in (None, "RESUMED", {}, {"resumed": 1}):
            self.assertFalse(rj.is_resumable(bad))

    def test_C1_guard_reasons_never_raise_and_refusals_never_return(self):
        self.assertIn(rj.REASON_STALE_JOURNAL, rj.GUARD_REASONS)
        self.assertIn(rj.REASON_MISSING_EPOCH, rj.REFUSAL_REASONS)
        for reason in rj.GUARD_REASONS:
            self.assertNotIn(reason, rj.REFUSAL_REASONS)
        self.assertEqual(rj.recover(_journal(), now=NOW)["reasons"], [])


if __name__ == "__main__":  # pragma: no cover - direct execution convenience
    unittest.main()
