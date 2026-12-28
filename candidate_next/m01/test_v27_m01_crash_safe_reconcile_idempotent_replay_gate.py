"""Nominal, crash, restart-recovery, manifest-boundary and adversarial tests.

All readiness, health, guard and frontier fixtures are produced by the real
sibling V27 modules; the replay gate is exercised against the public
``v27_crash_safe_release_reconcile`` entrypoints.  No test skips a negative
case, and every refusal asserts that the release state was left untouched.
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
import v27_integrate_context_health_release_guard_inventory as guardmod
import v27_m01_context_health_release_readiness as readiness
import v27_m01_crash_safe_reconcile_idempotent_replay_gate as gate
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
    return hh.build_snapshot(_readings(), now=NOW, source="replay-gate-unit-test")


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


def _files_manifest() -> dict:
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


def _receipt(current: dict | None = None) -> dict:
    return readiness.assess_release_readiness(
        _files_manifest(),
        frontier_report=current or _frontier(),
        health_snapshot=_health(),
        guard_report=_guard(),
    )


def _integrated_receipt(current: dict | None = None) -> dict:
    return integrated.integrate_release_readiness(
        _files_manifest(),
        frontier_report=current or _frontier(),
        health_snapshot=_health(),
        guard_report=_guard(),
    )


def _gate_receipt(current: dict | None = None) -> dict:
    manifest = _files_manifest()
    expected = {entry["path"]: entry["sha256"] for entry in manifest["files"]}
    return guardmod.evaluate_release_gate(
        manifest,
        frontier_report=current or _frontier(),
        health_snapshot=_health(),
        guard_report=_guard(),
        expected_files=expected,
    )


def _manifest_dict(
    epoch: int = 1,
    release_id: str = "release-1",
    entries: dict | None = None,
    **overrides,
) -> dict:
    manifest = {
        "schema": gate.MANIFEST_SCHEMA,
        "release_id": release_id,
        "epoch": epoch,
        "entries": entries if entries is not None else {
            "bin/a.py": {"sha256": ri.digest(b"artifact-a\n"), "size": 11},
            "ext/b.tgz": {"sha256": ri.digest(b"artifact-b\n"), "size": 11},
        },
    }
    manifest.update(overrides)
    return manifest


def _sealed(**overrides) -> dict:
    return gate.seal_manifest(_manifest_dict(**overrides))


def _attach_stale_seal(manifest: dict) -> dict:
    """Attach a plausible seal without recomputing it (simulated corruption)."""
    tampered = copy.deepcopy(manifest)
    tampered[gate.MANIFEST_FIELD] = "0" * 64
    return tampered


def _apply(
    state: dict | None = None,
    manifest: dict | None = None,
    receipt: dict | None = None,
    current: dict | None = None,
    crash_after: str | None = None,
) -> dict:
    current = current or _frontier()
    receipt = receipt if receipt is not None else _receipt(current)
    manifest = manifest if manifest is not None else _sealed()
    return gate.apply_manifest(
        state if state is not None else reconcile.initial_state(),
        manifest,
        receipt,
        frontier_report=current,
        crash_after=crash_after,
    )


def _committed(epoch: int = 1) -> dict:
    return _apply(manifest=_sealed(epoch=epoch))


class ManifestBoundaryTests(unittest.TestCase):
    def assert_refusal(self, reason, action):
        with self.assertRaises(gate.ReplayGateError) as caught:
            action()
        self.assertEqual(caught.exception.reason, reason)

    def test_sealed_manifest_is_deterministic_and_self_verified(self):
        first = _sealed()
        second = _sealed()
        self.assertEqual(first, second)
        self.assertEqual(gate.validate_manifest(first), first)
        self.assertEqual(gate.manifest_sha256(first), first[gate.MANIFEST_FIELD])
        self.assertEqual(gate.manifest_sha256(first), gate.manifest_sha256(second))
        self.assertEqual(len(first[gate.MANIFEST_FIELD]), 64)

    def test_epoch_and_release_id_boundaries_are_accepted(self):
        zero = gate.validate_manifest(_sealed(epoch=0))
        self.assertEqual(zero["epoch"], 0)
        large = gate.validate_manifest(_sealed(epoch=2**62))
        self.assertEqual(large["epoch"], 2**62)
        long_id = "r" + "0" * 127
        self.assertEqual(gate.validate_manifest(_sealed(release_id=long_id))["release_id"], long_id)

    def test_unsealed_or_missing_field_manifests_are_partial_refusals(self):
        self.assert_refusal(
            gate.REASON_PARTIAL_MANIFEST,
            lambda: gate.validate_manifest(_manifest_dict()),
        )
        sealed = _sealed()
        partial = copy.deepcopy(sealed)
        del partial["epoch"]
        self.assert_refusal(
            gate.REASON_PARTIAL_MANIFEST, lambda: gate.validate_manifest(partial)
        )
        self.assert_refusal(
            gate.REASON_PARTIAL_MANIFEST,
            lambda: gate.validate_manifest(_manifest_dict(entries={})),
        )

    def test_partial_manifest_refused_before_state_is_read(self):
        state = reconcile.initial_state()
        before = copy.deepcopy(state)
        broken = _manifest_dict()
        self.assert_refusal(
            gate.REASON_PARTIAL_MANIFEST,
            lambda: gate.apply_manifest(state, broken, _receipt(), frontier_report=_frontier()),
        )
        self.assertEqual(state, before)
        self.assertEqual(state, reconcile.initial_state())

    def test_stale_seal_is_hash_mismatch_without_state_mutation(self):
        state = reconcile.initial_state()
        before = copy.deepcopy(state)
        tampered = _sealed()
        tampered["entries"]["bin/a.py"]["sha256"] = "0" * 64
        self.assert_refusal(
            gate.REASON_MANIFEST_HASH_MISMATCH,
            lambda: gate.apply_manifest(state, tampered, _receipt(), frontier_report=_frontier()),
        )
        self.assertEqual(state, before)

    def test_corrupt_entry_is_corrupt_refusal(self):
        corrupt = _manifest_dict(entries={
            "bin/a.py": {"sha256": "not-a-digest", "size": 11},
        })
        self.assert_refusal(
            gate.REASON_CORRUPT_MANIFEST,
            lambda: gate.validate_manifest(_attach_stale_seal(corrupt)),
        )
        bad_size = _manifest_dict(entries={
            "bin/a.py": {"sha256": ri.digest(b"artifact-a\n"), "size": -5},
        })
        self.assert_refusal(
            gate.REASON_CORRUPT_MANIFEST,
            lambda: gate.validate_manifest(_attach_stale_seal(bad_size)),
        )
        state = reconcile.initial_state()
        before = copy.deepcopy(state)
        self.assert_refusal(
            gate.REASON_CORRUPT_MANIFEST,
            lambda: gate.apply_manifest(
                state, _attach_stale_seal(corrupt), _receipt(), frontier_report=_frontier()
            ),
        )
        self.assertEqual(state, before)

    def test_non_canonical_manifest_value_is_invalid_refusal(self):
        non_canonical = _manifest_dict()
        non_canonical["blob"] = {1, 2}
        non_canonical[gate.MANIFEST_FIELD] = "0" * 64
        self.assert_refusal(
            gate.REASON_INVALID_MANIFEST,
            lambda: gate.validate_manifest(non_canonical),
        )

    def test_epoch_type_violations_and_bad_ids_are_invalid_refusals(self):
        for bad_epoch in ("3", True, -1, 1.5):
            self.assert_refusal(
                gate.REASON_INVALID_MANIFEST,
                lambda epoch=bad_epoch: gate.seal_manifest(_manifest_dict(epoch=epoch)),
            )
        self.assert_refusal(
            gate.REASON_INVALID_MANIFEST,
            lambda: gate.seal_manifest(_manifest_dict(release_id="../escape")),
        )
        self.assert_refusal(
            gate.REASON_INVALID_MANIFEST,
            lambda: gate.validate_manifest(["not", "a", "mapping"]),
        )
        self.assert_refusal(
            gate.REASON_INVALID_MANIFEST,
            lambda: gate.validate_manifest(None),
        )
        self.assert_refusal(
            gate.REASON_INVALID_MANIFEST,
            lambda: gate.seal_manifest(_manifest_dict(schema="jarvis.forged/1")),
        )

    def test_manifest_none_refusal_leaves_state_untouched(self):
        state = reconcile.initial_state()
        before = copy.deepcopy(state)
        self.assert_refusal(
            gate.REASON_INVALID_MANIFEST,
            lambda: gate.apply_manifest(state, None, _receipt(), frontier_report=_frontier()),
        )
        self.assertEqual(state, before)


class NominalApplyTests(unittest.TestCase):
    def test_apply_commits_exactly_once_with_a_sealed_report(self):
        current = _frontier()
        receipt = _receipt(current)
        manifest = _sealed()
        result = _apply(manifest=manifest, receipt=receipt, current=current)
        self.assertEqual(result["status"], reconcile.STATUS_COMMITTED)
        self.assertTrue(result["committed"])
        self.assertTrue(result["changed"])
        self.assertFalse(result["duplicate_side_effects"])
        self.assertEqual(result["epoch"], 1)
        self.assertEqual(result["manifest_sha256"], manifest[gate.MANIFEST_FIELD])
        self.assertEqual(result["release_ids"], ["release-1"])
        self.assertEqual(
            result["readiness_receipt_sha256"],
            reconcile.readiness_receipt_hash(receipt),
        )
        self.assertEqual(
            len(result["state"]["inventory"]["releases"]), 1
        )
        self.assertEqual(
            len(result["state"]["guard"]["releases"]), 1
        )
        self.assertIsNone(result["state"]["journal"])
        self.assertEqual(len(result["report_sha256"]), 64)

    def test_reports_are_deterministic_and_json_exportable(self):
        first = _apply()
        second = _apply()
        self.assertEqual(first, second)
        self.assertEqual(first["report_sha256"], second["report_sha256"])
        exported = json.loads(reconcile.export_json(first))
        self.assertEqual(exported["report_sha256"], first["report_sha256"])
        self.assertEqual(exported["schema"], gate.REPORT_SCHEMA)

    def test_build_release_binds_manifest_epoch_and_inventory(self):
        current = _frontier()
        receipt = _receipt(current)
        manifest = _sealed(epoch=4)
        release = gate.build_release(manifest, receipt, frontier_report=current)
        self.assertEqual(release["release_id"], "release-1")
        payload = release["payload"]
        self.assertEqual(payload[gate.MANIFEST_FIELD], manifest[gate.MANIFEST_FIELD])
        self.assertEqual(payload[gate.EPOCH_FIELD], 4)
        self.assertEqual(payload["frontier_sha256"], current["frontier_sha256"])
        self.assertEqual(
            payload["inventory_sha256"],
            receipt["inventory"]["inventory_sha256"],
        )
        self.assertNotIn("base_readiness_sha256", payload)

    def test_integrated_readiness_receipt_is_bound_and_committed(self):
        current = _frontier()
        receipt = _integrated_receipt(current)
        result = _apply(receipt=receipt, current=current)
        self.assertEqual(result["status"], reconcile.STATUS_COMMITTED)
        entry = result["state"]["inventory"]["releases"]["release-1"]
        self.assertEqual(entry["readiness_receipt"], receipt)
        self.assertEqual(
            result["readiness_receipt_sha256"],
            reconcile.readiness_receipt_hash(receipt),
        )

    def test_compact_gate_receipt_carries_its_base_binding(self):
        current = _frontier()
        receipt = _gate_receipt(current)
        manifest = _sealed()
        result = _apply(manifest=manifest, receipt=receipt, current=current)
        self.assertEqual(result["status"], reconcile.STATUS_COMMITTED)
        payload = result["state"]["inventory"]["releases"]["release-1"]["release"]["payload"]
        self.assertEqual(
            payload["base_readiness_sha256"], receipt["base_readiness_sha256"]
        )
        self.assertEqual(payload[gate.MANIFEST_FIELD], manifest[gate.MANIFEST_FIELD])

    def test_inputs_are_never_mutated_by_commit_crash_recover_replay(self):
        state = reconcile.initial_state()
        manifest = _sealed()
        current = _frontier()
        receipt = _receipt(current)
        snapshots = copy.deepcopy((state, manifest, receipt, current))
        gate.apply_manifest(state, manifest, receipt, frontier_report=current)
        crashed = gate.apply_manifest(
            state, manifest, receipt, frontier_report=current,
            crash_after=reconcile.PHASE_INVENTORY,
        )
        self.assertEqual((state, manifest, receipt, current), snapshots)
        self.assertIsNotNone(crashed["state"]["journal"])
        gate.recover_restart(crashed["state"], manifest=manifest)
        gate.apply_manifest(state, manifest, receipt, frontier_report=current)
        self.assertEqual((state, manifest, receipt, current), snapshots)


class CrashReplayTests(unittest.TestCase):
    """Nominal acceptance: identical-manifest replay after a simulated crash."""

    def test_identical_manifest_replay_after_crash_has_no_duplicate_side_effects(self):
        current = _frontier()
        receipt = _receipt(current)
        manifest = _sealed()
        nominal = _apply(manifest=manifest, receipt=receipt, current=current)
        self.assertEqual(nominal["status"], reconcile.STATUS_COMMITTED)

        crashed = _apply(
            manifest=manifest, receipt=receipt, current=current,
            crash_after=reconcile.PHASE_INVENTORY,
        )
        self.assertEqual(crashed["status"], reconcile.STATUS_CRASHED)
        self.assertIn("release-1", crashed["state"]["inventory"]["releases"])
        self.assertNotIn("release-1", crashed["state"]["guard"]["releases"])
        self.assertIsNotNone(crashed["state"]["journal"])

        recovered = gate.recover_restart(crashed["state"], manifest=manifest)
        self.assertEqual(recovered["status"], reconcile.STATUS_RECOVERED)
        self.assertEqual(recovered["state"], nominal["state"])

        replay = _apply(
            state=recovered["state"], manifest=manifest, receipt=receipt,
            current=current,
        )
        self.assertEqual(replay["status"], reconcile.STATUS_IDEMPOTENT)
        self.assertFalse(replay["changed"])
        self.assertFalse(replay["duplicate_side_effects"])
        self.assertEqual(replay["state"], recovered["state"])
        self.assertEqual(replay["state_sha256"], recovered["state_sha256"])
        self.assertEqual(replay["release_ids"], ["release-1"])
        self.assertEqual(len(replay["state"]["inventory"]["releases"]), 1)
        self.assertEqual(len(replay["state"]["guard"]["releases"]), 1)
        self.assertEqual(
            replay["state"]["inventory"]["releases"],
            replay["state"]["guard"]["releases"],
        )
        self.assertEqual(
            replay["readiness_receipt_sha256"],
            nominal["readiness_receipt_sha256"],
        )
        self.assertEqual(replay["epoch"], 1)

    def test_recovery_at_every_crash_phase_matches_the_nominal_outcome(self):
        current = _frontier()
        receipt = _receipt(current)
        manifest = _sealed()
        nominal = _apply(manifest=manifest, receipt=receipt, current=current)
        for phase in (
            reconcile.PHASE_JOURNAL,
            reconcile.PHASE_INVENTORY,
            reconcile.PHASE_GUARD,
        ):
            with self.subTest(crash_after=phase):
                crashed = _apply(
                    manifest=manifest, receipt=receipt, current=current,
                    crash_after=phase,
                )
                self.assertEqual(crashed["status"], reconcile.STATUS_CRASHED)
                self.assertEqual(crashed["manifest_sha256"], manifest[gate.MANIFEST_FIELD])
                recovered = gate.recover_restart(crashed["state"], manifest=manifest)
                self.assertEqual(recovered["status"], reconcile.STATUS_RECOVERED)
                self.assertEqual(recovered["state"], nominal["state"])
                self.assertEqual(recovered["epoch"], 1)
                replay = _apply(
                    state=recovered["state"], manifest=manifest,
                    receipt=receipt, current=current,
                )
                self.assertEqual(replay["status"], reconcile.STATUS_IDEMPOTENT)
                self.assertEqual(replay["state"], nominal["state"])


class RestartRecoveryTests(unittest.TestCase):
    """Nominal acceptance: restart recovery preserves epoch and receipt idempotency."""

    def test_restart_recovery_preserves_epoch_and_receipt_idempotency(self):
        current = _frontier()
        receipt = _receipt(current)
        manifest = _sealed(epoch=7)
        crashed = _apply(
            manifest=manifest, receipt=receipt, current=current,
            crash_after=reconcile.PHASE_GUARD,
        )
        recovered = gate.recover_restart(crashed["state"], manifest=manifest)
        self.assertEqual(recovered["status"], reconcile.STATUS_RECOVERED)
        self.assertEqual(recovered["epoch"], 7)
        self.assertEqual(
            recovered["readiness_receipt_sha256"],
            reconcile.readiness_receipt_hash(receipt),
        )
        self.assertIsNone(recovered["state"]["journal"])

        replay = _apply(
            state=recovered["state"], manifest=manifest, receipt=receipt,
            current=current,
        )
        self.assertEqual(replay["status"], reconcile.STATUS_IDEMPOTENT)
        self.assertEqual(replay["epoch"], 7)
        self.assertEqual(
            replay["readiness_receipt_sha256"],
            recovered["readiness_receipt_sha256"],
        )
        self.assertEqual(replay["state"], recovered["state"])
        self.assertFalse(replay["duplicate_side_effects"])

    def test_recovery_without_manifest_reports_preserved_bindings(self):
        crashed = _apply(crash_after=reconcile.PHASE_JOURNAL)
        recovered = gate.recover_restart(crashed["state"])
        self.assertEqual(recovered["status"], reconcile.STATUS_RECOVERED)
        self.assertEqual(recovered["epoch"], 1)
        self.assertEqual(recovered["manifest_sha256"], _sealed()[gate.MANIFEST_FIELD])
        self.assertEqual(
            recovered["readiness_receipt_sha256"],
            reconcile.readiness_receipt_hash(_receipt()),
        )

    def test_recovery_on_reconciled_state_is_noop_with_preserved_epoch(self):
        committed = _committed()
        result = gate.recover_restart(
            committed["state"], release_id="release-1", manifest=_sealed()
        )
        self.assertEqual(result["status"], reconcile.STATUS_NOOP)
        self.assertFalse(result["changed"])
        self.assertEqual(result["epoch"], 1)
        self.assertEqual(
            result["readiness_receipt_sha256"],
            reconcile.readiness_receipt_hash(_receipt()),
        )
        self.assertEqual(result["state"], committed["state"])

    def test_manifest_epoch_mismatch_blocks_recovery_without_mutation(self):
        crashed = _apply(crash_after=reconcile.PHASE_INVENTORY)
        before = copy.deepcopy(crashed["state"])
        with self.assertRaises(gate.ReplayGateError) as caught:
            gate.recover_restart(crashed["state"], manifest=_sealed(epoch=2))
        self.assertEqual(caught.exception.reason, gate.REASON_EPOCH_MISMATCH)
        self.assertEqual(crashed["state"], before)
        self.assertIsNotNone(crashed["state"]["journal"])

    def test_manifest_seal_mismatch_blocks_recovery_without_mutation(self):
        crashed = _apply(crash_after=reconcile.PHASE_INVENTORY)
        before = copy.deepcopy(crashed["state"])
        other = _manifest_dict(entries={
            "bin/a.py": {"sha256": ri.digest(b"other\n"), "size": 6},
        })
        with self.assertRaises(gate.ReplayGateError) as caught:
            gate.recover_restart(crashed["state"], manifest=gate.seal_manifest(other))
        self.assertEqual(caught.exception.reason, gate.REASON_MANIFEST_MISMATCH)
        self.assertEqual(crashed["state"], before)

    def test_wrong_requested_release_is_refused_by_reconcile(self):
        crashed = _apply(crash_after=reconcile.PHASE_INVENTORY)
        before = copy.deepcopy(crashed["state"])
        with self.assertRaises(reconcile.ReleaseReconcileError) as caught:
            gate.recover_restart(
                crashed["state"], release_id="another-release", manifest=_sealed()
            )
        self.assertEqual(
            caught.exception.reason, reconcile.REASON_TRANSACTION_RELEASE_MISMATCH
        )
        self.assertEqual(crashed["state"], before)

    def test_tampered_journal_is_refused_by_reconcile(self):
        crashed = _apply(crash_after=reconcile.PHASE_INVENTORY)
        tampered = copy.deepcopy(crashed["state"])
        tampered["journal"]["phase"] = reconcile.PHASE_GUARD
        with self.assertRaises(reconcile.ReleaseReconcileError) as caught:
            gate.recover_restart(tampered, manifest=_sealed())
        self.assertEqual(caught.exception.reason, reconcile.REASON_JOURNAL_MISMATCH)


class AdversarialReplayTests(unittest.TestCase):
    def assert_refusal(self, reason, action):
        with self.assertRaises(reconcile.ReleaseReconcileError) as caught:
            action()
        self.assertEqual(caught.exception.reason, reason)

    def test_corrupt_partial_manifest_refuses_before_any_commit(self):
        current = _frontier()
        receipt = _receipt(current)
        corrupt_entries = _manifest_dict(entries={
            "bin/a.py": {"sha256": "zz", "size": 11},
        })
        missing_entries = _sealed()
        del missing_entries["entries"]
        cases = (
            (_manifest_dict(), gate.REASON_PARTIAL_MANIFEST),
            (missing_entries, gate.REASON_PARTIAL_MANIFEST),
            (_attach_stale_seal(_sealed()), gate.REASON_MANIFEST_HASH_MISMATCH),
            (_attach_stale_seal(corrupt_entries), gate.REASON_CORRUPT_MANIFEST),
        )
        for bad_manifest, reason in cases:
            with self.subTest(reason=reason):
                state = reconcile.initial_state()
                before = copy.deepcopy(state)
                self.assert_refusal(
                    reason,
                    lambda bad=bad_manifest: gate.apply_manifest(
                        state, bad, receipt, frontier_report=current
                    ),
                )
                self.assertEqual(state, before)
                self.assertIsNone(state["journal"])
                self.assertFalse(state["inventory"]["releases"])
                self.assertFalse(state["guard"]["releases"])

    def test_corrupt_manifest_never_partially_commits_a_live_state(self):
        committed = _committed()
        before = copy.deepcopy(committed["state"])
        bad = _attach_stale_seal(_sealed())
        with self.assertRaises(reconcile.ReleaseReconcileError) as caught:
            gate.apply_manifest(
                committed["state"], bad, _receipt(), frontier_report=_frontier()
            )
        self.assertEqual(caught.exception.reason, gate.REASON_MANIFEST_HASH_MISMATCH)
        self.assertEqual(committed["state"], before)
        inspected = reconcile.inspect_state(committed["state"])
        self.assertTrue(inspected["consistent"])
        self.assertFalse(inspected["pending_transaction"])

    def test_duplicate_replay_with_changed_epoch_is_rejected_without_mutation(self):
        committed = _committed(epoch=3)
        before = copy.deepcopy(committed["state"])
        changed = _sealed(epoch=4)
        with self.assertRaises(reconcile.ReleaseReconcileError) as caught:
            gate.apply_manifest(
                committed["state"], changed, _receipt(), frontier_report=_frontier()
            )
        self.assertEqual(caught.exception.reason, gate.REASON_EPOCH_MISMATCH)
        self.assertEqual(committed["state"], before)
        inspected = reconcile.inspect_state(committed["state"])
        self.assertTrue(inspected["consistent"])
        self.assertEqual(inspected["release_ids"], ["release-1"])
        self.assertEqual(
            committed["state"]["inventory"]["releases"],
            committed["state"]["guard"]["releases"],
        )

    def test_duplicate_replay_with_changed_manifest_is_rejected(self):
        committed = _committed()
        before = copy.deepcopy(committed["state"])
        other = _manifest_dict(entries={
            "bin/a.py": {"sha256": ri.digest(b"other\n"), "size": 6},
        })
        with self.assertRaises(reconcile.ReleaseReconcileError) as caught:
            gate.apply_manifest(
                committed["state"], gate.seal_manifest(other), _receipt(),
                frontier_report=_frontier(),
            )
        self.assertEqual(caught.exception.reason, gate.REASON_MANIFEST_MISMATCH)
        self.assertEqual(committed["state"], before)

    def test_missing_readiness_receipt_is_delegated_refusal(self):
        state = reconcile.initial_state()
        before = copy.deepcopy(state)
        self.assert_refusal(
            reconcile.REASON_MISSING_READINESS,
            lambda: gate.apply_manifest(
                state, _sealed(), None, frontier_report=_frontier()
            ),
        )
        self.assertEqual(state, before)

    def test_tampered_readiness_receipt_is_delegated_refusal(self):
        state = reconcile.initial_state()
        before = copy.deepcopy(state)
        receipt = _receipt()
        receipt["gates"]["host_health"]["status"] = "CRITICAL"
        self.assert_refusal(
            reconcile.REASON_READINESS_MISMATCH,
            lambda: gate.apply_manifest(
                state, _sealed(), receipt, frontier_report=_frontier()
            ),
        )
        self.assertEqual(state, before)

    def test_missing_current_frontier_is_delegated_refusal(self):
        state = reconcile.initial_state()
        before = copy.deepcopy(state)
        self.assert_refusal(
            reconcile.REASON_MISSING_FRONTIER,
            lambda: gate.apply_manifest(
                state, _sealed(), _receipt(), frontier_report=None
            ),
        )
        self.assertEqual(state, before)

    def test_invalid_crash_point_is_delegated_refusal(self):
        state = reconcile.initial_state()
        before = copy.deepcopy(state)
        self.assert_refusal(
            reconcile.REASON_INVALID_CRASH_POINT,
            lambda: gate.apply_manifest(
                state, _sealed(), _receipt(), frontier_report=_frontier(),
                crash_after="after-everything",
            ),
        )
        self.assertEqual(state, before)

    def test_pending_transaction_blocks_a_new_manifest_apply(self):
        crashed = _apply(crash_after=reconcile.PHASE_INVENTORY)
        before = copy.deepcopy(crashed["state"])
        self.assert_refusal(
            reconcile.REASON_PENDING_TRANSACTION,
            lambda: gate.apply_manifest(
                crashed["state"], _sealed(), _receipt(),
                frontier_report=_frontier(),
            ),
        )
        self.assertEqual(crashed["state"], before)

    def test_diverged_state_is_delegated_refusal_without_mutation(self):
        committed = _committed()
        hybrid = copy.deepcopy(committed["state"])
        hybrid["guard"]["releases"] = {}
        before = copy.deepcopy(hybrid)
        self.assert_refusal(
            reconcile.REASON_STATE_DIVERGENCE,
            lambda: gate.apply_manifest(
                hybrid, _sealed(), _receipt(), frontier_report=_frontier()
            ),
        )
        self.assertEqual(hybrid, before)

    def test_stale_frontier_replay_is_delegated_refusal(self):
        old = _frontier("base")
        new = _frontier("new")
        receipt = _receipt(old)
        crashed = _apply(
            manifest=_sealed(), receipt=receipt, current=old,
            crash_after=reconcile.PHASE_JOURNAL,
        )
        recovered = gate.recover_restart(crashed["state"], manifest=_sealed())
        committed_state = recovered["state"]
        before = copy.deepcopy(committed_state)
        self.assert_refusal(
            reconcile.REASON_STALE_FRONTIER,
            lambda: gate.apply_manifest(
                committed_state, _sealed(), _receipt(old), frontier_report=new
            ),
        )
        self.assertEqual(committed_state, before)

    def test_seal_manifest_rejects_corrupt_entries_before_they_are_used(self):
        with self.assertRaises(gate.ReplayGateError) as caught:
            gate.seal_manifest(_manifest_dict(entries={"": {"sha256": "0" * 64, "size": 1}}))
        self.assertEqual(caught.exception.reason, gate.REASON_CORRUPT_MANIFEST)
        with self.assertRaises(gate.ReplayGateError) as caught:
            gate.seal_manifest(_manifest_dict(entries={"bin/a.py": "not-a-mapping"}))
        self.assertEqual(caught.exception.reason, gate.REASON_CORRUPT_MANIFEST)
        with self.assertRaises(gate.ReplayGateError) as caught:
            gate.seal_manifest(_manifest_dict(entries={"bin/a.py": {"sha256": "0" * 64}}))
        self.assertEqual(caught.exception.reason, gate.REASON_CORRUPT_MANIFEST)
        with self.assertRaises(gate.ReplayGateError) as caught:
            gate.seal_manifest(_manifest_dict(entries="files"))
        self.assertEqual(caught.exception.reason, gate.REASON_CORRUPT_MANIFEST)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
