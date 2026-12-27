"""Nominal, crash, rollback, replay and adversarial reconciliation tests.

All readiness, telemetry, guard, inventory and frontier fixtures are produced
by the real sibling V27 modules.  No test skips a negative case or substitutes
a hand-written PASS verdict for the reference readiness composers.
"""
from __future__ import annotations

import copy
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import release_inventory as ri
import v27_context_budget_frontier as cbf
import v27_crash_safe_release_reconcile as reconcile
import v27_host_health_telemetry as hh
import v27_integrate_context_health_release as integrated
import v27_integrate_context_health_release_guard_inventory as gate
import v27_m01_context_health_release_readiness as readiness
import v27_systemd_dropin_guard as dg

NOW = 1760000000.0
CLEAN_UNIT = "[Unit]\nDescription=clean\n\n[Service]\nExecStart=/usr/bin/true\n"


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
    return hh.build_snapshot(_readings(), now=NOW, source="crash-safe-unit-test")


def _guard() -> dict:
    report = dg.analyze_unit_content(
        [("fixture.service", CLEAN_UNIT)], name="fixture.service"
    )
    return report.to_payload()


def _frontier(variant: str = "base") -> dict:
    if variant == "base":
        samples = [{
            "config_id": "cfg-8k", "context_tokens": 8192,
            "quality_score": 0.80, "peak_ram_mib": 2048.0, "latency_ms": 400.0,
        }]
    elif variant == "new":
        samples = [{
            "config_id": "cfg-16k", "context_tokens": 16384,
            "quality_score": 0.85, "peak_ram_mib": 3072.0, "latency_ms": 500.0,
        }]
    elif variant == "none":
        samples = [{
            "config_id": "invalid", "context_tokens": 0,
            "quality_score": 0.5, "peak_ram_mib": 100.0, "latency_ms": 50.0,
        }]
    else:  # pragma: no cover - fixture programmer error
        raise ValueError(variant)
    return cbf.evaluate_frontier(samples)


def _manifest() -> dict:
    art_a = b"artifact-a\n"
    art_b = b"artifact-b\n"
    return {
        "source_version": "2026.12.27",
        "files": [
            {
                "path": "bin/a.py", "sha256": ri.digest(art_a), "size": len(art_a),
                "content": art_a, "containment": "package-contained",
            },
            {
                "path": "ext/b.tgz", "sha256": ri.digest(art_b), "size": len(art_b),
                "content": art_b, "containment": "external-ref",
            },
        ],
    }


def _readiness(frontier_report: dict | None = None) -> dict:
    return readiness.assess_release_readiness(
        _manifest(),
        frontier_report=frontier_report or _frontier(),
        health_snapshot=_health(),
        guard_report=_guard(),
    )


def _integrated_readiness(frontier_report: dict | None = None) -> dict:
    return integrated.integrate_release_readiness(
        _manifest(),
        frontier_report=frontier_report or _frontier(),
        health_snapshot=_health(),
        guard_report=_guard(),
    )


def _gate_readiness(frontier_report: dict | None = None) -> dict:
    manifest = _manifest()
    expected = {entry["path"]: entry["sha256"] for entry in manifest["files"]}
    return gate.evaluate_release_gate(
        manifest,
        frontier_report=frontier_report or _frontier(),
        health_snapshot=_health(),
        guard_report=_guard(),
        expected_files=expected,
    )


def _release(
    receipt: dict,
    frontier_report: dict | None = None,
    release_id: str = "release-1",
    **payload_overrides,
) -> dict:
    current = frontier_report or _frontier()
    if receipt["schema"] == reconcile.READINESS_SCHEMA:
        inventory_sha = receipt["inventory"]["inventory_sha256"]
    elif receipt["schema"] == reconcile.INTEGRATED_READINESS_SCHEMA:
        inventory_sha = receipt["readiness"]["inventory"]["inventory_sha256"]
    elif receipt["schema"] == reconcile.GATE_READINESS_SCHEMA:
        inventory_sha = receipt["inventory_sha256"]
    else:  # pragma: no cover - fixture programmer error
        raise ValueError(receipt["schema"])
    payload = {
        "artifact": "candidate/A",
        "inventory_sha256": inventory_sha,
        "frontier_sha256": current["frontier_sha256"],
    }
    if receipt["schema"] == reconcile.GATE_READINESS_SCHEMA:
        payload["base_readiness_sha256"] = receipt["base_readiness_sha256"]
    payload.update(payload_overrides)
    return {"release_id": release_id, "payload": payload}


def _integrate(
    state: dict | None = None,
    release: dict | None = None,
    receipt: dict | None = None,
    current: dict | None = None,
    crash_after: str | None = None,
) -> dict:
    current = current or _frontier()
    receipt = receipt or _readiness(current)
    release = release or _release(receipt, current)
    return reconcile.integrate_release(
        state if state is not None else reconcile.initial_state(),
        release,
        receipt,
        frontier_report=current,
        crash_after=crash_after,
    )


def _committed() -> dict:
    return _integrate()


class NominalIntegrationTests(unittest.TestCase):
    def test_commit_updates_inventory_and_guard_exactly_once(self):
        result = _committed()
        self.assertEqual(result["status"], reconcile.STATUS_COMMITTED)
        self.assertTrue(result["committed"])
        self.assertIsNone(result["state"]["journal"])
        for component in ("inventory", "guard"):
            releases = result["state"][component]["releases"]
            self.assertEqual(list(releases), ["release-1"])
            entry = releases["release-1"]
            self.assertTrue(entry["readiness_receipt"]["ready"])
            self.assertEqual(
                entry["readiness_receipt_sha256"],
                reconcile.readiness_receipt_hash(_readiness()),
            )
        self.assertEqual(
            result["state"]["inventory"]["releases"],
            result["state"]["guard"]["releases"],
        )

    def test_real_integrated_readiness_receipt_is_accepted(self):
        current = _frontier()
        receipt = _integrated_readiness(current)
        self.assertTrue(receipt["ready"])
        result = _integrate(receipt=receipt, current=current)
        self.assertEqual(result["status"], reconcile.STATUS_COMMITTED)
        entry = result["state"]["inventory"]["releases"]["release-1"]
        self.assertEqual(entry["readiness_receipt"], receipt)
        self.assertEqual(entry["frontier_sha256"], current["frontier_sha256"])

    def test_real_compact_gate_receipt_requires_and_uses_base_binding(self):
        current = _frontier()
        receipt = _gate_readiness(current)
        self.assertTrue(receipt["ready"])
        release = _release(receipt, current)
        result = _integrate(release=release, receipt=receipt, current=current)
        self.assertEqual(result["status"], reconcile.STATUS_COMMITTED)
        entry = result["state"]["guard"]["releases"]["release-1"]
        self.assertEqual(entry["readiness_receipt"]["gate_sha256"], receipt["gate_sha256"])

    def test_uppercase_compact_gate_base_binding_survives_state_validation(self):
        current = _frontier()
        receipt = _gate_readiness(current)
        release = _release(receipt, current)
        release["payload"]["base_readiness_sha256"] = release[
            "payload"
        ]["base_readiness_sha256"].upper()
        first = _integrate(release=release, receipt=receipt, current=current)
        replay = _integrate(
            state=first["state"], release=release, receipt=receipt, current=current
        )
        self.assertEqual(replay["status"], reconcile.STATUS_IDEMPOTENT)
        self.assertEqual(replay["state"], first["state"])

    def test_idempotent_replay_preserves_state_and_readiness_evidence(self):
        first = _committed()
        receipt = _readiness()
        release = _release(receipt)
        second = _integrate(state=first["state"], release=release, receipt=receipt)
        self.assertEqual(second["status"], reconcile.STATUS_IDEMPOTENT)
        self.assertFalse(second["changed"])
        self.assertEqual(second["state"], first["state"])
        self.assertEqual(second["state_sha256"], first["state_sha256"])
        self.assertEqual(
            second["state"]["guard"]["releases"]["release-1"]["readiness_receipt"],
            receipt,
        )

    def test_inputs_are_never_mutated_and_output_does_not_alias_them(self):
        state = reconcile.initial_state()
        current = _frontier()
        receipt = _readiness(current)
        release = _release(receipt, current)
        snapshots = copy.deepcopy((state, receipt, release, current))
        result = reconcile.integrate_release(
            state, release, receipt, frontier_report=current
        )
        self.assertEqual((state, receipt, release, current), snapshots)
        result["state"]["inventory"]["releases"]["release-1"]["release"]["payload"].clear()
        self.assertFalse(state["inventory"]["releases"])
        self.assertIn("artifact", release["payload"])

    def test_determinism_canonical_export_and_inspection(self):
        first = _committed()
        second = _committed()
        self.assertEqual(first, second)
        self.assertEqual(first["result_sha256"], second["result_sha256"])
        exported = reconcile.export_json(first)
        self.assertEqual(json.loads(exported), json.loads(reconcile.export_json(second)))
        inspected = reconcile.inspect_state(first["state"])
        self.assertTrue(inspected["consistent"])
        self.assertFalse(inspected["pending_transaction"])
        self.assertEqual(inspected["release_ids"], ["release-1"])
        self.assertEqual(inspected["state_sha256"], first["state_sha256"])

    def test_empty_state_inspection_is_consistent(self):
        inspected = reconcile.inspect_state(reconcile.initial_state())
        self.assertTrue(inspected["consistent"])
        self.assertEqual(inspected["release_ids"], [])
        self.assertEqual(inspected["inventory_only"], [])


class CrashRecoveryTests(unittest.TestCase):
    def test_crash_between_inventory_and_guard_recovers_without_duplicate(self):
        nominal = _committed()
        crashed = _integrate(crash_after=reconcile.PHASE_INVENTORY)
        self.assertEqual(crashed["status"], reconcile.STATUS_CRASHED)
        self.assertIn("release-1", crashed["state"]["inventory"]["releases"])
        self.assertNotIn("release-1", crashed["state"]["guard"]["releases"])
        inspection = reconcile.inspect_state(crashed["state"])
        self.assertFalse(inspection["consistent"])
        self.assertTrue(inspection["pending_transaction"])
        self.assertEqual(inspection["inventory_only"], ["release-1"])

        recovered = reconcile.recover_release(crashed["state"])
        self.assertEqual(recovered["status"], reconcile.STATUS_RECOVERED)
        self.assertEqual(recovered["state"], nominal["state"])
        self.assertEqual(len(recovered["state"]["inventory"]["releases"]), 1)
        self.assertEqual(len(recovered["state"]["guard"]["releases"]), 1)
        self.assertIsNone(recovered["state"]["journal"])

    def test_crash_after_guard_only_needs_journal_cleanup(self):
        nominal = _committed()
        crashed = _integrate(crash_after=reconcile.PHASE_GUARD)
        self.assertEqual(
            crashed["state"]["inventory"]["releases"],
            crashed["state"]["guard"]["releases"],
        )
        self.assertIsNotNone(crashed["state"]["journal"])
        recovered = reconcile.recover_release(crashed["state"])
        self.assertEqual(recovered["state"], nominal["state"])

    def test_crash_after_journal_recovers_both_entries(self):
        crashed = _integrate(crash_after=reconcile.PHASE_JOURNAL)
        self.assertFalse(crashed["state"]["inventory"]["releases"])
        self.assertFalse(crashed["state"]["guard"]["releases"])
        recovered = reconcile.recover_release(crashed["state"])
        self.assertEqual(recovered["state"], _committed()["state"])

    def test_recovery_is_idempotent_after_journal_cleanup(self):
        crashed = _integrate(crash_after=reconcile.PHASE_INVENTORY)
        recovered = reconcile.recover_release(crashed["state"])
        again = reconcile.recover_release(recovered["state"])
        self.assertEqual(again["status"], reconcile.STATUS_NOOP)
        self.assertFalse(again["changed"])
        self.assertEqual(again["state"], recovered["state"])

    def test_new_integration_is_refused_while_transaction_is_open(self):
        crashed = _integrate(crash_after=reconcile.PHASE_INVENTORY)
        with self.assertRaises(reconcile.ReleaseReconcileError) as caught:
            _integrate(state=crashed["state"])
        self.assertEqual(caught.exception.reason, reconcile.REASON_PENDING_TRANSACTION)


class ExactRollbackTests(unittest.TestCase):
    def test_rollback_after_inventory_crash_restores_prior_state_exactly(self):
        before = reconcile.initial_state()
        crashed = _integrate(state=before, crash_after=reconcile.PHASE_INVENTORY)
        rolled = reconcile.rollback_release(crashed["state"])
        self.assertEqual(rolled["status"], reconcile.STATUS_ROLLED_BACK)
        self.assertEqual(rolled["state"], before)
        self.assertEqual(rolled["state"]["inventory"], before["inventory"])
        self.assertEqual(rolled["state"]["guard"], before["guard"])

    def test_rollback_after_guard_crash_restores_prior_state_exactly(self):
        before = reconcile.initial_state()
        crashed = _integrate(state=before, crash_after=reconcile.PHASE_GUARD)
        rolled = reconcile.rollback_release(crashed["state"])
        self.assertEqual(rolled["state"], before)

    def test_rollback_after_journal_only_is_exact(self):
        before = reconcile.initial_state()
        crashed = _integrate(state=before, crash_after=reconcile.PHASE_JOURNAL)
        rolled = reconcile.rollback_release(crashed["state"])
        self.assertEqual(rolled["state"], before)

    def test_rollback_restores_unrelated_existing_release_and_metadata(self):
        first = _committed()
        before = copy.deepcopy(first["state"])
        before["inventory"]["operator_note"] = {"keep": ["exact", "values"]}
        before["guard"]["operator_note"] = {"keep": ["exact", "values"]}
        current = _frontier()
        receipt = _readiness(current)
        second = _release(receipt, current, release_id="release-2")
        crashed = _integrate(
            state=before, release=second, receipt=receipt, current=current,
            crash_after=reconcile.PHASE_INVENTORY,
        )
        rolled = reconcile.rollback_release(crashed["state"])
        self.assertEqual(rolled["state"], before)
        self.assertIn("release-1", rolled["state"]["inventory"]["releases"])
        self.assertNotIn("release-2", rolled["state"]["inventory"]["releases"])

    def test_partial_rollback_with_orphaned_guard_entry_is_rejected(self):
        crashed = _integrate(crash_after=reconcile.PHASE_GUARD)
        partial = copy.deepcopy(crashed["state"])
        partial["inventory"] = copy.deepcopy(partial["journal"]["before_inventory"])
        original = copy.deepcopy(partial)
        with self.assertRaises(reconcile.ReleaseReconcileError) as caught:
            reconcile.rollback_release(partial)
        self.assertEqual(caught.exception.reason, reconcile.REASON_PARTIAL_ROLLBACK)
        self.assertEqual(partial, original)

    def test_partial_orphan_is_also_rejected_during_recovery(self):
        crashed = _integrate(crash_after=reconcile.PHASE_GUARD)
        partial = copy.deepcopy(crashed["state"])
        partial["inventory"] = copy.deepcopy(partial["journal"]["before_inventory"])
        with self.assertRaises(reconcile.ReleaseReconcileError) as caught:
            reconcile.recover_release(partial)
        self.assertEqual(caught.exception.reason, reconcile.REASON_PARTIAL_ROLLBACK)

    def test_rollback_without_journal_is_rejected(self):
        with self.assertRaises(reconcile.ReleaseReconcileError) as caught:
            reconcile.rollback_release(reconcile.initial_state())
        self.assertEqual(caught.exception.reason, reconcile.REASON_MISSING_JOURNAL)


class NegativeAdmissionTests(unittest.TestCase):
    def assert_refusal(self, reason, action):
        with self.assertRaises(reconcile.ReleaseReconcileError) as caught:
            action()
        self.assertEqual(caught.exception.reason, reason)

    def test_missing_readiness_receipt_is_rejected_without_mutation(self):
        state = reconcile.initial_state()
        current = _frontier()
        release = _release(_readiness(current), current)
        self.assert_refusal(
            reconcile.REASON_MISSING_READINESS,
            lambda: reconcile.integrate_release(
                state, release, None, frontier_report=current
            ),
        )
        self.assertEqual(state, reconcile.initial_state())

    def test_not_ready_receipt_is_rejected(self):
        current = _frontier()
        receipt = _readiness(current)
        receipt["ready"] = False
        self.assert_refusal(
            reconcile.REASON_READINESS_NOT_READY,
            lambda: _integrate(receipt=receipt, current=current),
        )

    def test_tampered_readiness_receipt_hash_is_rejected(self):
        current = _frontier()
        receipt = _readiness(current)
        receipt["gates"]["host_health"]["status"] = "CRITICAL"
        self.assert_refusal(
            reconcile.REASON_READINESS_MISMATCH,
            lambda: _integrate(receipt=receipt, current=current),
        )

    def test_unknown_readiness_schema_is_rejected(self):
        valid = _readiness()
        release = _release(valid)
        receipt = copy.deepcopy(valid)
        receipt["schema"] = "jarvis.forged/1"
        self.assert_refusal(
            reconcile.REASON_READINESS_INVALID,
            lambda: _integrate(release=release, receipt=receipt),
        )

    def test_release_inventory_binding_mismatch_is_rejected(self):
        current = _frontier()
        receipt = _readiness(current)
        release = _release(receipt, current, inventory_sha256="f" * 64)
        self.assert_refusal(
            reconcile.REASON_READINESS_RELEASE_MISMATCH,
            lambda: _integrate(release=release, receipt=receipt, current=current),
        )

    def test_compact_gate_without_explicit_base_binding_is_rejected(self):
        current = _frontier()
        receipt = _gate_readiness(current)
        release = _release(receipt, current)
        del release["payload"]["base_readiness_sha256"]
        self.assert_refusal(
            reconcile.REASON_READINESS_RELEASE_MISMATCH,
            lambda: _integrate(release=release, receipt=receipt, current=current),
        )

    def test_missing_current_frontier_is_rejected(self):
        state = reconcile.initial_state()
        receipt = _readiness()
        release = _release(receipt)
        self.assert_refusal(
            reconcile.REASON_MISSING_FRONTIER,
            lambda: reconcile.integrate_release(
                state, release, receipt, frontier_report=None
            ),
        )

    def test_tampered_current_frontier_hash_is_rejected(self):
        current = _frontier()
        current["frontier_sha256"] = "0" * 64
        self.assert_refusal(
            reconcile.REASON_FRONTIER_MISMATCH,
            lambda: _integrate(current=current),
        )

    def test_non_admissible_current_frontier_is_rejected(self):
        self.assert_refusal(
            reconcile.REASON_FRONTIER_NOT_ADMISSIBLE,
            lambda: _integrate(current=_frontier("none")),
        )

    def test_stale_release_frontier_is_rejected(self):
        old = _frontier("base")
        receipt = _readiness(old)
        release = _release(receipt, old)
        self.assert_refusal(
            reconcile.REASON_STALE_FRONTIER,
            lambda: _integrate(
                release=release, receipt=receipt, current=_frontier("new")
            ),
        )

    def test_readiness_built_for_other_frontier_is_rejected(self):
        old = _frontier("base")
        new = _frontier("new")
        old_receipt = _readiness(old)
        release = _release(old_receipt, new)
        self.assert_refusal(
            reconcile.REASON_STALE_FRONTIER,
            lambda: _integrate(release=release, receipt=old_receipt, current=new),
        )

    def test_malformed_release_id_and_missing_binding_are_rejected(self):
        receipt = _readiness()
        bad_id = _release(receipt, release_id="../escape")
        self.assert_refusal(
            reconcile.REASON_INVALID_RELEASE, lambda: _integrate(release=bad_id)
        )
        missing = _release(receipt)
        del missing["payload"]["frontier_sha256"]
        self.assert_refusal(
            reconcile.REASON_INVALID_RELEASE, lambda: _integrate(release=missing)
        )

    def test_invalid_crash_point_is_rejected(self):
        self.assert_refusal(
            reconcile.REASON_INVALID_CRASH_POINT,
            lambda: _integrate(crash_after="after-everything"),
        )


class ReplayAndDivergenceTests(unittest.TestCase):
    def assert_refusal(self, reason, action):
        with self.assertRaises(reconcile.ReleaseReconcileError) as caught:
            action()
        self.assertEqual(caught.exception.reason, reason)

    def test_duplicate_replay_with_changed_payload_is_rejected(self):
        first = _committed()
        receipt = _readiness()
        changed = _release(receipt, artifact="candidate/B")
        self.assert_refusal(
            reconcile.REASON_DUPLICATE_CONFLICT,
            lambda: _integrate(state=first["state"], release=changed, receipt=receipt),
        )

    def test_duplicate_replay_with_changed_guard_metadata_is_rejected(self):
        first = _committed()
        receipt = _readiness()
        changed = _release(receipt)
        changed["guard"] = {"unexpected": "replacement"}
        self.assert_refusal(
            reconcile.REASON_DUPLICATE_CONFLICT,
            lambda: _integrate(state=first["state"], release=changed, receipt=receipt),
        )

    def test_duplicate_replay_with_stale_frontier_is_rejected(self):
        first = _committed()
        old = _frontier("base")
        receipt = _readiness(old)
        release = _release(receipt, old)
        self.assert_refusal(
            reconcile.REASON_STALE_FRONTIER,
            lambda: _integrate(
                state=first["state"], release=release,
                receipt=receipt, current=_frontier("new"),
            ),
        )

    def test_replay_cannot_replace_original_readiness_evidence(self):
        first = _committed()  # base readiness receipt
        current = _frontier()
        replacement = _integrated_readiness(current)
        release = _release(_readiness(current), current)
        self.assert_refusal(
            reconcile.REASON_READINESS_REPLAY_CONFLICT,
            lambda: _integrate(
                state=first["state"], release=release,
                receipt=replacement, current=current,
            ),
        )

    def test_inventory_and_guard_disagreement_blocks_integration(self):
        first = _committed()
        hybrid = copy.deepcopy(first["state"])
        hybrid["guard"]["releases"] = {}
        self.assert_refusal(
            reconcile.REASON_STATE_DIVERGENCE,
            lambda: _integrate(state=hybrid),
        )

    def test_changed_inventory_and_guard_entries_block_integration(self):
        first = _committed()
        changed = _integrate(release=_release(_readiness(), artifact="candidate/B"))
        hybrid = copy.deepcopy(first["state"])
        hybrid["guard"]["releases"]["release-1"] = copy.deepcopy(
            changed["state"]["guard"]["releases"]["release-1"]
        )
        inspection = reconcile.inspect_state(hybrid)
        self.assertEqual(inspection["changed_entries"], ["release-1"])
        self.assert_refusal(
            reconcile.REASON_STATE_DIVERGENCE,
            lambda: _integrate(state=hybrid),
        )

    def test_divergence_without_journal_cannot_be_recovered_by_guessing(self):
        crashed = _integrate(crash_after=reconcile.PHASE_INVENTORY)
        unjournaled = copy.deepcopy(crashed["state"])
        unjournaled["journal"] = None
        self.assert_refusal(
            reconcile.REASON_STATE_DIVERGENCE,
            lambda: reconcile.recover_release(unjournaled),
        )

    def test_tampered_journal_is_rejected(self):
        crashed = _integrate(crash_after=reconcile.PHASE_INVENTORY)
        tampered = copy.deepcopy(crashed["state"])
        tampered["journal"]["phase"] = reconcile.PHASE_GUARD
        self.assert_refusal(
            reconcile.REASON_JOURNAL_MISMATCH,
            lambda: reconcile.recover_release(tampered),
        )

    def test_unexpected_concurrent_state_change_is_not_overwritten(self):
        crashed = _integrate(crash_after=reconcile.PHASE_INVENTORY)
        drifted = copy.deepcopy(crashed["state"])
        drifted["inventory"]["operator_note"] = "concurrent-change"
        self.assert_refusal(
            reconcile.REASON_JOURNAL_DIVERGENCE,
            lambda: reconcile.recover_release(drifted),
        )

    def test_wrong_requested_transaction_release_is_rejected(self):
        crashed = _integrate(crash_after=reconcile.PHASE_INVENTORY)
        self.assert_refusal(
            reconcile.REASON_TRANSACTION_RELEASE_MISMATCH,
            lambda: reconcile.recover_release(
                crashed["state"], release_id="another-release"
            ),
        )
        self.assert_refusal(
            reconcile.REASON_TRANSACTION_RELEASE_MISMATCH,
            lambda: reconcile.rollback_release(
                crashed["state"], release_id="another-release"
            ),
        )


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
