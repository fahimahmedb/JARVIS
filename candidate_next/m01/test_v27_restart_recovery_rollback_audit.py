"""Nominal, boundary and adversarial tests for restart/recovery/rollback audit.

All filesystem scenarios use isolated temporary directories. No network,
subprocess, systemctl, production path or secret is touched. Zero skips.
"""
from __future__ import annotations

import copy
import hashlib
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import release_inventory as inv  # noqa: E402
import v27_host_health_telemetry as h  # noqa: E402
import v27_restart_recovery_rollback_audit as audit  # noqa: E402

NOW = 1_700_000_000.0


def make_inventory(*entries: tuple[str, str], source_version: str = "v1") -> dict:
    """Build a real release inventory from (path, content) pairs."""
    files = []
    for path, content in entries:
        data = content.encode("utf-8")
        files.append(
            {
                "path": path,
                "sha256": hashlib.sha256(data).hexdigest(),
                "size": len(data),
                "containment": "package-contained",
                "content": data,
            }
        )
    return inv.build_inventory({"source_version": source_version, "files": files})


def snapshot(**overrides) -> dict:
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
    return h.build_snapshot(readings, now=NOW, source="probe:restart-audit-fixture")


def committed_record(inventory: dict, seq: int = 1) -> dict:
    return audit.seal_record(
        {
            "schema": audit.RECORD_SCHEMA,
            "event": audit.EVENT_COMMITTED,
            "seq": seq,
            "restart_event_id": None,
            "source_version": inventory["source_version"],
            "inventory_sha256": inventory["inventory_sha256"],
            "previous_sha256": None,
            "inventory": inventory,
        }
    )


def begin_record(inventory: dict, seq: int) -> dict:
    return audit.seal_record(
        {
            "schema": audit.RECORD_SCHEMA,
            "event": audit.EVENT_BEGIN,
            "seq": seq,
            "restart_event_id": None,
            "source_version": inventory["source_version"],
            "inventory_sha256": inventory["inventory_sha256"],
            "previous_sha256": None,
            "inventory": None,
        }
    )


class GuardRecordSchemaBoundaryTests(unittest.TestCase):
    """Schema boundary checks reject malformed guard records up front."""

    def setUp(self):
        self.inventory = make_inventory(("pkg/mod.py", "print(1)\n"))
        self.record = committed_record(self.inventory)

    def test_nominal_committed_record_validates(self):
        validated = audit.validate_guard_record(self.record)
        self.assertEqual(validated["seq"], 1)
        self.assertEqual(validated["event"], audit.EVENT_COMMITTED)

    def test_rejections_happen_without_touching_any_state_file(self):
        with tempfile.TemporaryDirectory(prefix="v27-schema-fixture-") as tmp:
            state = pathlib.Path(tmp) / "state.json"
            sentinel = b'{"schema":"jarvis.release_inventory/1","committed":true}\n'
            state.write_bytes(sentinel)

            cases = [
                (None, audit.REASON_INVALID_FIELD),
                ([1, 2], audit.REASON_INVALID_FIELD),
                ({}, audit.REASON_MISSING_FIELD),
                (dict(self.record, schema="other/9"), audit.REASON_SCHEMA_MISMATCH),
                (dict(self.record, event="FLY"), audit.REASON_INVALID_FIELD),
                (dict(self.record, seq=True), audit.REASON_INVALID_FIELD),
                (dict(self.record, seq=0), audit.REASON_INVALID_FIELD),
                (dict(self.record, seq="1"), audit.REASON_INVALID_FIELD),
                (dict(self.record, source_version="  "), audit.REASON_INVALID_FIELD),
                (dict(self.record, inventory_sha256="deadbeef"), audit.REASON_INVALID_FIELD),
                (dict(self.record, previous_sha256=12), audit.REASON_INVALID_FIELD),
                (dict(self.record, restart_event_id=7), audit.REASON_INVALID_FIELD),
                (dict(self.record, record_sha256="0" * 64), audit.REASON_SEAL_MISMATCH),
                (dict(self.record, seq=2), audit.REASON_SEAL_MISMATCH),
                (
                    dict(self.record, inventory=None),
                    audit.REASON_INVALID_FIELD,
                ),
            ]
            for bad, expected_reason in cases:
                with self.subTest(reason=expected_reason, kind=repr(bad)[:50]):
                    with self.assertRaises(audit.GuardRecordError) as ctx:
                        audit.validate_guard_record(bad)
                    self.assertEqual(ctx.exception.reason, expected_reason)
            # No state change was ever attempted by any rejection above.
            self.assertEqual(state.read_bytes(), sentinel)

    def test_restart_record_requires_restart_event_id(self):
        record = dict(
            committed_record(self.inventory),
            event=audit.EVENT_RESTART,
            restart_event_id=None,
            inventory=None,
        )
        # re-sealing after the structural change is irrelevant: the missing
        # RESTART identifier must be refused before any seal check.
        with self.assertRaises(audit.GuardRecordError) as ctx:
            audit.validate_guard_record(record)
        self.assertEqual(ctx.exception.reason, audit.REASON_MISSING_FIELD)

    def test_non_committed_event_may_not_carry_inventory(self):
        record = dict(begin_record(self.inventory, seq=1))
        record["inventory"] = self.inventory
        record = audit.seal_record(record)
        with self.assertRaises(audit.GuardRecordError) as ctx:
            audit.validate_guard_record(record)
        self.assertEqual(ctx.exception.reason, audit.REASON_INVALID_FIELD)

    def test_committed_inventory_digest_mismatch_is_rejected(self):
        record = committed_record(self.inventory)
        record["inventory"] = dict(self.inventory)
        record["inventory"]["inventory_sha256"] = "a" * 64
        record = audit.seal_record(record)
        with self.assertRaises(audit.GuardRecordError) as ctx:
            audit.validate_guard_record(record)
        self.assertEqual(ctx.exception.reason, audit.REASON_INVENTORY_MISMATCH)

    def test_committed_source_version_mismatch_is_rejected(self):
        record = committed_record(self.inventory)
        record["source_version"] = "other-version"
        record = audit.seal_record(record)
        with self.assertRaises(audit.GuardRecordError) as ctx:
            audit.validate_guard_record(record)
        self.assertEqual(ctx.exception.reason, audit.REASON_INVENTORY_MISMATCH)

    def test_partial_or_truncated_record_text_is_rejected(self):
        line = inv.canonical(self.record)
        for cut in (0, 1, 10, len(line) // 2, len(line) - 1):
            with self.subTest(cut=cut):
                with self.assertRaises(audit.GuardRecordError) as ctx:
                    audit.parse_guard_record(line[:cut])
                self.assertEqual(ctx.exception.reason, audit.REASON_TRUNCATED_RECORD)
        with self.assertRaises(audit.GuardRecordError) as ctx:
            audit.parse_guard_record("")
        self.assertEqual(ctx.exception.reason, audit.REASON_TRUNCATED_RECORD)
        with self.assertRaises(audit.GuardRecordError) as ctx:
            audit.parse_guard_record(line + "\n{}")
        self.assertEqual(ctx.exception.reason, audit.REASON_TRUNCATED_RECORD)


class RestartRecoveryTests(unittest.TestCase):
    """Restart after an interrupted release-guard update (PRODUCT:F01)."""

    def setUp(self):
        self._temporary = tempfile.TemporaryDirectory(prefix="v27-restart-fixture-")
        self.addCleanup(self._temporary.cleanup)
        self.root = pathlib.Path(self._temporary.name)
        self.journal = self.root / "guard.jsonl"
        self.state = self.root / "inventory.json"
        self.inventory_a = make_inventory(
            ("pkg/core.py", "CORE=v1\n"), source_version="v1"
        )
        self.inventory_b = make_inventory(
            ("pkg/core.py", "CORE=v1\n"), ("pkg/extra.py", "EXTRA=v2\n"),
            source_version="v2",
        )
        self.assertNotEqual(
            self.inventory_a["inventory_sha256"],
            self.inventory_b["inventory_sha256"],
        )
        self.journal.write_text("", encoding="utf-8")
        audit.GuardJournal(self.journal).append(committed_record(self.inventory_a, seq=1))
        # Durable committed state on disk.
        inv.emit_scratch(self.inventory_a, self.state)
        self.committed_bytes = self.state.read_bytes()

    def state_sha(self) -> str:
        return hashlib.sha256(self.state.read_bytes()).hexdigest()

    def test_interrupted_update_restores_last_committed_inventory_once(self):
        # Update to B began (BEGIN) and the process died before COMMITTED,
        # leaving a half-written candidate state file behind.
        audit.GuardJournal(self.journal).append(begin_record(self.inventory_b, seq=2))
        self.state.write_bytes(b'{"schema":"jarvis.release_inv')
        activations = []
        result = audit.recover_release_guard(
            self.journal, self.state,
            restart_event_id="restart-1",
            activate=lambda path: activations.append(path),
        )
        self.assertEqual(result["status"], audit.STATUS_RESTORED)
        self.assertEqual(len(result["mutations"]), 1)
        self.assertEqual(
            result["mutations"][0]["action"], audit.ACTION_RESTORE_INVENTORY
        )
        self.assertEqual(
            result["mutations"][0]["inventory_sha256"],
            self.inventory_a["inventory_sha256"],
        )
        self.assertEqual(result["duplicate_mutations"], 0)
        self.assertEqual(result["inventory_sha256"], self.inventory_a["inventory_sha256"])
        self.assertEqual(activations, [self.state])
        self.assertTrue(result["activation_emitted"])
        self.assertEqual(self.state.read_bytes(), self.committed_bytes)
        self.assertEqual(result["rejected"], [])

    def test_uncommitted_interrupted_state_never_uses_the_new_inventory(self):
        audit.GuardJournal(self.journal).append(begin_record(self.inventory_b, seq=2))
        # Simulate the crash leaving a half-written candidate state file.
        self.state.write_bytes(self.committed_bytes[:8])
        result = audit.recover_release_guard(
            self.journal, self.state, restart_event_id="restart-partial"
        )
        self.assertEqual(result["status"], audit.STATUS_RESTORED)
        self.assertEqual(self.state.read_bytes(), self.committed_bytes)
        self.assertEqual(result["mutations"][0]["inventory_sha256"],
                         self.inventory_a["inventory_sha256"])

    def test_replayed_restart_event_is_idempotent(self):
        audit.GuardJournal(self.journal).append(begin_record(self.inventory_b, seq=2))
        self.state.write_bytes(b'{"schema":"jarvis.release_inv')
        first = audit.recover_release_guard(
            self.journal, self.state, restart_event_id="restart-same"
        )
        state_after_first = self.state.read_bytes()
        activations = []
        second = audit.recover_release_guard(
            self.journal, self.state,
            restart_event_id="restart-same",
            activate=lambda path: activations.append(path),
        )
        third = audit.recover_release_guard(
            self.journal, self.state, restart_event_id="restart-same"
        )
        self.assertEqual(first["status"], audit.STATUS_RESTORED)
        self.assertEqual(second["status"], audit.STATUS_REPLAYED)
        self.assertEqual(third["status"], audit.STATUS_REPLAYED)
        for replay in (second, third):
            self.assertEqual(replay["mutations"], [])
            self.assertEqual(replay["duplicate_mutations"], 0)
            self.assertTrue(replay["replayed"])
            self.assertFalse(replay["activation_emitted"])
        self.assertEqual(activations, [])
        self.assertEqual(self.state.read_bytes(), state_after_first)
        # Exactly one restore mutation and one RESTART record overall.
        records, rejected = audit.GuardJournal(self.journal).load()
        self.assertEqual(rejected, [])
        restarts = [r for r in records if r["event"] == audit.EVENT_RESTART]
        self.assertEqual(len(restarts), 1)
        total_mutations = len(first["mutations"]) + len(second["mutations"]) + len(third["mutations"])
        self.assertEqual(total_mutations, 1)

    def test_partial_truncated_record_is_rejected_inventory_untouched(self):
        # Truncated COMMITTED line for B: an interrupted append mid-record.
        committed_a_line = inv.canonical(committed_record(self.inventory_a, seq=1))
        partial = inv.canonical(committed_record(self.inventory_b, seq=3))
        with open(self.journal, "a", encoding="utf-8") as handle:
            handle.write(partial[: len(partial) // 2])
        before = self.state.read_bytes()
        result = audit.recover_release_guard(
            self.journal, self.state, restart_event_id="restart-truncated"
        )
        self.assertEqual(len(result["rejected"]), 1)
        self.assertEqual(
            result["rejected"][0]["reason"], audit.REASON_TRUNCATED_RECORD
        )
        self.assertEqual(self.state.read_bytes(), before)
        self.assertIn(
            result["status"], (audit.STATUS_UNCHANGED, audit.STATUS_RESTORED)
        )
        self.assertNotEqual(
            result["inventory_sha256"], self.inventory_b["inventory_sha256"]
        )
        # The last valid committed record survives the quarantine.
        self.assertIn(committed_a_line, self.journal.read_text(encoding="utf-8"))

    def test_truncated_tail_plus_restart_stays_loadable(self):
        partial = inv.canonical(committed_record(self.inventory_b, seq=3))
        with open(self.journal, "a", encoding="utf-8") as handle:
            handle.write(partial[: 40])
        audit.recover_release_guard(
            self.journal, self.state, restart_event_id="restart-tail"
        )
        records, rejected = audit.GuardJournal(self.journal).load()
        self.assertEqual(rejected, [])
        self.assertEqual(
            [r["event"] for r in records],
            [audit.EVENT_COMMITTED, audit.EVENT_RESTART],
        )

    def test_invalid_record_in_the_middle_of_the_journal_hard_refuses(self):
        with open(self.journal, "a", encoding="utf-8") as handle:
            handle.write(inv.canonical(committed_record(self.inventory_b, seq=2)) + "\n")
            handle.write('{"schema":"%s","event":"BEGIN"}\n' % audit.RECORD_SCHEMA)
            handle.write(inv.canonical(begin_record(self.inventory_b, seq=4)) + "\n")
        before = self.state.read_bytes()
        with self.assertRaises(audit.GuardRecordError):
            audit.GuardJournal(self.journal).load()
        with self.assertRaises(audit.GuardRecordError):
            audit.recover_release_guard(
                self.journal, self.state, restart_event_id="restart-hard"
            )
        self.assertEqual(self.state.read_bytes(), before)

    def test_seq_regression_is_refused(self):
        audit.GuardJournal(self.journal).append(begin_record(self.inventory_b, seq=1))
        with self.assertRaises(audit.GuardRecordError) as ctx:
            audit.GuardJournal(self.journal).load()
        self.assertEqual(ctx.exception.reason, audit.REASON_SEQ_REGRESSION)

    def test_tampered_record_is_refused_and_state_untouched(self):
        line = inv.canonical(committed_record(self.inventory_b, seq=2))
        tampered = line.replace(self.inventory_b["inventory_sha256"], "b" * 64)
        with open(self.journal, "a", encoding="utf-8") as handle:
            handle.write(tampered + "\n")
        before = self.state.read_bytes()
        records, rejected = audit.GuardJournal(self.journal).load()
        # A tampered *tail* record is quarantined as a rejected append, never
        # applied to release inventory.
        self.assertEqual(len(records), 1)
        self.assertEqual(len(rejected), 1)
        self.assertIn(
            rejected[0]["reason"],
            (audit.REASON_SEAL_MISMATCH, audit.REASON_INVENTORY_MISMATCH),
        )
        result = audit.recover_release_guard(
            self.journal, self.state, restart_event_id="restart-tampered"
        )
        self.assertEqual(len(result["rejected"]), 1)
        self.assertEqual(
            result["inventory_sha256"], self.inventory_a["inventory_sha256"]
        )
        self.assertEqual(self.state.read_bytes(), before)

    def test_tampered_record_before_valid_records_hard_refuses(self):
        # Tampering in the *middle* of the journal can never be quarantined.
        good_line = inv.canonical(committed_record(self.inventory_b, seq=2))
        tampered = good_line.replace(
            self.inventory_b["inventory_sha256"], "b" * 64
        )
        with open(self.journal, "a", encoding="utf-8") as handle:
            handle.write(tampered + "\n")
            handle.write(inv.canonical(begin_record(self.inventory_b, seq=3)) + "\n")
        before = self.state.read_bytes()
        with self.assertRaises(audit.GuardRecordError):
            audit.GuardJournal(self.journal).load()
        with self.assertRaises(audit.GuardRecordError):
            audit.recover_release_guard(
                self.journal, self.state, restart_event_id="restart-mid-tamper"
            )
        self.assertEqual(self.state.read_bytes(), before)

    def test_empty_journal_reports_no_committed_inventory_without_mutation(self):
        empty_journal = self.root / "empty.jsonl"
        untouched_state = self.root / "untouched.json"
        untouched_state.write_bytes(b"{}")
        result = audit.recover_release_guard(
            empty_journal, untouched_state, restart_event_id="restart-none"
        )
        self.assertEqual(result["status"], audit.STATUS_NO_COMMITTED)
        self.assertEqual(result["mutations"], [])
        self.assertEqual(untouched_state.read_bytes(), b"{}")
        self.assertFalse(empty_journal.exists())

    def test_committed_but_identical_state_emits_no_mutation(self):
        result = audit.recover_release_guard(
            self.journal, self.state, restart_event_id="restart-clean"
        )
        self.assertEqual(result["status"], audit.STATUS_UNCHANGED)
        self.assertEqual(result["mutations"], [])
        self.assertEqual(result["duplicate_mutations"], 0)

    def test_invalid_restart_arguments_are_refused(self):
        for bad_id in ("", "   ", 42, None):
            with self.subTest(bad_id=bad_id):
                with self.assertRaises(audit.GuardRecordError):
                    audit.recover_release_guard(
                        self.journal, self.state, restart_event_id=bad_id
                    )
        with self.assertRaises(audit.GuardRecordError):
            audit.recover_release_guard(
                self.journal, self.state,
                restart_event_id="ok",
                activate="systemctl",
            )
        self.assertEqual(self.state.read_bytes(), self.committed_bytes)

    def test_result_is_json_serializable_and_aliases_match(self):
        self.state.write_bytes(b'{"schema":"jarvis.release_inv')
        result = audit.restart_recovery(
            self.journal, self.state, restart_event_id="restart-json"
        )
        encoded = json.dumps(result, sort_keys=True, allow_nan=False)
        self.assertIn(audit.STATUS_RESTORED, encoded)
        self.assertEqual(result["schema"], audit.SCHEMA)
        self.assertEqual(result["source_refs"], list(audit.SOURCE_REFS))
        self.assertIs(audit.restart_recovery, audit.recover_release_guard)


class RollbackSafetyTests(unittest.TestCase):
    """Rollback guard: unsafe downgrade refused, prior health state preserved."""

    def setUp(self):
        self.current = make_inventory(
            ("pkg/core.py", "CORE=v1\n"), ("pkg/lib.py", "LIB=v1\n"),
            source_version="v2",
        )
        self.dropped = make_inventory(
            ("pkg/core.py", "CORE=v1\n"), source_version="v1"
        )
        self.rewritten = make_inventory(
            ("pkg/core.py", "CORE=v2-HACK\n"), ("pkg/lib.py", "LIB=v1\n"),
            source_version="v1",
        )
        self.added = make_inventory(
            ("pkg/core.py", "CORE=v1\n"), ("pkg/lib.py", "LIB=v1\n"),
            ("pkg/new.py", "NEW=v3\n"),
            source_version="v3",
        )
        self.identical = make_inventory(
            ("pkg/core.py", "CORE=v1\n"), ("pkg/lib.py", "LIB=v1\n"),
            source_version="v1",
        )
        self.snap = snapshot()

    def assess(self, current, target, snap=None, **kwargs):
        return audit.assess_rollback_safety(
            current,
            target,
            self.snap if snap is None else snap,
            now=NOW,
            **kwargs,
        )

    def test_nominal_equivalent_and_forward_targets_are_allowed(self):
        for target in (self.identical, self.added):
            with self.subTest(target=target["source_version"]):
                decision = self.assess(self.current, target)
                self.assertTrue(decision["allowed"])
                self.assertEqual(decision["decision"], "ALLOW")
                self.assertIsNone(decision["reason"])
                self.assertTrue(decision["health_state"]["preserved"])
                self.assertEqual(
                    decision["health_state"]["snapshot_sha256"],
                    self.snap["snapshot_sha256"],
                )

    def test_unsafe_downgrade_dropping_committed_path_is_rejected(self):
        decision = self.assess(self.current, self.dropped)
        self.assertFalse(decision["allowed"])
        self.assertEqual(decision["reason"], audit.REASON_UNSAFE_DOWNGRADE)
        self.assertIn("pkg/lib.py", decision["detail"])

    def test_unsafe_rewrite_of_committed_artifact_is_rejected(self):
        decision = self.assess(self.current, self.rewritten)
        self.assertFalse(decision["allowed"])
        self.assertEqual(decision["reason"], audit.REASON_UNSAFE_DOWNGRADE)
        self.assertIn("pkg/core.py", decision["detail"])

    def test_explicit_downgrade_authorization_drops_but_never_rewrites(self):
        drop = self.assess(self.current, self.dropped, allow_downgrade=True)
        self.assertTrue(drop["allowed"])
        rewrite = self.assess(self.current, self.rewritten, allow_downgrade=True)
        self.assertFalse(rewrite["allowed"])
        self.assertEqual(rewrite["reason"], audit.REASON_UNSAFE_DOWNGRADE)

    def test_tampered_target_digest_is_rejected(self):
        tampered = dict(self.identical)
        tampered["inventory_sha256"] = "c" * 64
        decision = self.assess(self.current, tampered)
        self.assertFalse(decision["allowed"])
        self.assertEqual(
            decision["reason"], audit.REASON_TARGET_DIGEST_MISMATCH
        )

    def test_non_mapping_inventories_are_rejected(self):
        for bad in (None, [], "x"):
            with self.subTest(bad=bad):
                decision = self.assess(bad, self.identical)
                self.assertFalse(decision["allowed"])
                self.assertEqual(decision["reason"], audit.REASON_INVALID_TARGET)

    def test_unknown_health_snapshot_blocks_and_is_not_promoted(self):
        readings = dict(self.snap["metrics"])
        unknown_readings = {
            probe: readings[probe]["value"] for probe in readings
        }
        del unknown_readings[h.RESTARTS]
        unknown_snap = h.build_snapshot(unknown_readings, now=NOW, source="probe:x")
        self.assertEqual(unknown_snap["status"], h.STATUS_UNKNOWN)
        frozen = copy.deepcopy(unknown_snap)
        decision = audit.assess_rollback_safety(
            self.current, self.identical, unknown_snap, now=NOW
        )
        self.assertFalse(decision["allowed"])
        self.assertEqual(decision["reason"], "HEALTH_UNKNOWN")
        self.assertEqual(unknown_snap, frozen)
        self.assertTrue(decision["health_state"]["preserved"])

    def test_stale_health_snapshot_blocks_before_downgrade_reasoning(self):
        decision = audit.assess_rollback_safety(
            self.current, self.dropped, self.snap, now=NOW + 61.0
        )
        self.assertFalse(decision["allowed"])
        self.assertEqual(decision["reason"], "STALE_TELEMETRY")
        self.assertNotEqual(decision["reason"], audit.REASON_UNSAFE_DOWNGRADE)

    def test_prior_health_state_is_preserved_on_every_path(self):
        frozen = copy.deepcopy(self.snap)
        cases = (
            (self.current, self.identical),
            (self.current, self.dropped),
            (self.current, self.rewritten),
            (None, self.identical),
        )
        for current, target in cases:
            with self.subTest(current=current is not None,
                              target=target and target["source_version"]):
                audit.assess_rollback_safety(
                    current, target, self.snap, now=NOW
                )
                self.assertEqual(self.snap, frozen)
                self.assertEqual(
                    self.snap["snapshot_sha256"], h.snapshot_hash(frozen)
                )

    def test_invalid_health_evaluation_parameters_fail_closed(self):
        decision = audit.assess_rollback_safety(
            self.current, self.identical, self.snap, now=float("nan")
        )
        self.assertFalse(decision["allowed"])
        self.assertEqual(decision["reason"], "INVALID_EVALUATION_PARAMETERS")

    def test_alias_matches_primary_entry_point(self):
        self.assertIs(audit.assess_rollback_guard, audit.assess_rollback_safety)


if __name__ == "__main__":
    unittest.main()
