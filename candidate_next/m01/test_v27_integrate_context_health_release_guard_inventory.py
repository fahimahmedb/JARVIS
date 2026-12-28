"""Tests for the V27-M01 context-health + dropin-guard + inventory gate.

Covers the SFD V27-AI-M01-INTEGRATE-CONTEXT-HEALTH-R acceptance set:

* nominal: one gate aggregates context health, drop-in guard and inventory;
* cross-module: a missing drop-in guard blocks readiness while the inventory
  trace is still emitted;
* negative: an inventory mismatch cannot be waived by healthy telemetry, and
  a failing (or tampered) drop-in guard fails closed with no ready status.

Guard payloads are produced by the real ``v27_systemd_dropin_guard`` module
(genuine cross-module evidence), inventories by the real
``release_inventory`` builder, and the base readiness by the real
``v27_m01_context_health_release_readiness`` composer.
"""
from __future__ import annotations

import hashlib
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import release_inventory as ri
import v27_integrate_context_health_release_guard_inventory as gate
import v27_m01_context_health_release_readiness as chrr
import v27_systemd_dropin_guard as guard


def _file(path: str, content: str, containment: str = "package-contained") -> dict:
    data = content.encode("utf-8")
    return {
        "path": path,
        "sha256": hashlib.sha256(data).hexdigest(),
        "size": len(data),
        "content": data,
        "containment": containment,
    }


def _manifest() -> dict:
    return {
        "source_version": "v27-integrate-1",
        "files": [
            _file("pkg/beta.txt", "beta payload"),
            _file("pkg/alpha.txt", "alpha payload"),
            _file("vendor/pin.json", '{"pin": 1}', containment="external-ref"),
        ],
    }


def _expected(manifest: dict) -> dict:
    return {entry["path"]: entry["sha256"] for entry in manifest["files"]}


def _health(tier: str = "NOMINAL", status: str = "OK") -> dict:
    factor_tier = tier if tier in ("ELEVATED", "CRITICAL") else "NOMINAL"
    return {
        "schema": "jarvis.v27_host_health_telemetry/1",
        "status": status,
        "tier": tier,
        "snapshot_sha256": "a" * 64,
        "observed_at": "2026-12-27T00:00:00Z",
        "factors": [
            {"dimension": "mem", "value": 0.1 if factor_tier == "NOMINAL" else 0.95,
             "tier": factor_tier, "elevated_at": 0.70, "critical_at": 0.90},
        ],
    }


def _frontier() -> dict:
    return {
        "schema": "jarvis.v27_context_budget_frontier/1",
        "status": "ADMISSIBLE",
        "frontier": [{"cpu_pct": 80, "ram_mib": 512, "context_tokens": 4096, "p95_s": 60.0}],
        "frontier_sha256": "b" * 64,
    }


CLEAN_UNIT = (
    "[Unit]\n"
    "Description=JARVIS worker\n"
    "Wants=network-online.target\n"
    "[Service]\n"
    "ExecStart=/usr/bin/true\n"
)

QUANT_PULLIN_UNIT = (
    "[Unit]\n"
    "Description=JARVIS worker\n"
    "Wants=quant-worker-01.service\n"
    "[Service]\n"
    "ExecStart=/usr/bin/true\n"
)

MALFORMED_UNIT = "[Unit\nDescription=broken\n"


def _guard_payload(text: str = CLEAN_UNIT) -> dict:
    """A genuine guard payload from the real analyzer (never hand-faked)."""
    report = guard.analyze_unit_content([("jarvis-worker.service", text)])
    return report.to_payload()


def _evaluate(**overrides) -> dict:
    kwargs = {
        "health_snapshot": _health(),
        "guard_report": _guard_payload(),
        "frontier_report": _frontier(),
        "expected_files": _expected(_manifest()),
    }
    kwargs.update(overrides)
    manifest = kwargs.pop("manifest", None)
    if manifest is None:
        manifest = _manifest()
    return gate.evaluate_release_gate(manifest, **kwargs)


class NominalGateTests(unittest.TestCase):
    def test_nominal_all_gates_pass_and_ready(self):
        report = _evaluate()
        self.assertTrue(report["ready"])
        self.assertIs(gate.is_gate_ready(report), True)
        self.assertEqual(report["blocking_gates"], [])
        self.assertEqual(sorted(report["gates"]), sorted(gate.INTEGRATED_GATES))
        for name in gate.INTEGRATED_GATES:
            self.assertTrue(report["gates"][name]["passed"], name)
        self.assertTrue(report["base_ready"])

    def test_inventory_trace_lists_every_artifact_with_digest(self):
        report = _evaluate()
        trace = report["inventory_trace"]
        self.assertEqual([entry["path"] for entry in trace],
                         ["pkg/alpha.txt", "pkg/beta.txt", "vendor/pin.json"])
        by_path = {entry["path"]: entry for entry in trace}
        for entry in _manifest()["files"]:
            self.assertEqual(by_path[entry["path"]]["sha256"], entry["sha256"])
        self.assertEqual({entry["containment"] for entry in trace},
                         {ri.CONTAINMENT_PACKAGE, ri.CONTAINMENT_EXTERNAL})

    def test_inventory_hash_bindings_are_exact(self):
        report = _evaluate()
        base_inventory = ri.build_inventory(_manifest())
        self.assertEqual(report["base_inventory_sha256"], base_inventory["inventory_sha256"])
        self.assertNotEqual(report["inventory_sha256"], base_inventory["inventory_sha256"])

    def test_report_is_deterministic_and_hash_is_reproducible(self):
        first = _evaluate()
        second = _evaluate()
        self.assertEqual(first["gate_sha256"], second["gate_sha256"])
        self.assertEqual(first["gate_sha256"], gate.gate_hash(first))
        exported = gate.export_json(first)
        self.assertEqual(exported, gate.canonical(second))
        import json
        self.assertEqual(json.loads(exported)["ready"], True)

    def test_input_ordering_does_not_change_verdict(self):
        forward = _evaluate()
        manifest = _manifest()
        manifest["files"] = list(reversed(manifest["files"]))
        expected = dict(reversed(list(_expected(_manifest()).items())))
        backward = _evaluate(manifest=manifest, expected_files=expected)
        self.assertTrue(backward["ready"])
        self.assertEqual(forward["gate_sha256"], backward["gate_sha256"])

    def test_empty_manifest_is_ready_with_empty_trace(self):
        manifest = {"source_version": "empty-1", "files": []}
        report = _evaluate(manifest=manifest, expected_files={})
        self.assertTrue(report["ready"])
        self.assertEqual(report["inventory_trace"], [])
        self.assertEqual(report["inventory_counts"]["total"], 0)

    def test_uppercase_expected_digest_and_path_normalization_match(self):
        manifest = _manifest()
        expected = {"./pkg//alpha.txt": _expected(manifest)["pkg/alpha.txt"].upper(),
                    "pkg/beta.txt": _expected(manifest)["pkg/beta.txt"],
                    "vendor/pin.json": _expected(manifest)["vendor/pin.json"]}
        report = _evaluate(manifest=manifest, expected_files=expected)
        self.assertTrue(report["ready"])

    def test_expected_as_list_of_paths_checks_presence_only(self):
        report = _evaluate(expected_files=["pkg/alpha.txt", "pkg/beta.txt", "vendor/pin.json"])
        self.assertTrue(report["ready"])
        self.assertEqual(report["gates"][gate.GATE_INVENTORY_VERIFICATION]["issues"], [])


class MissingGuardCrossModuleTests(unittest.TestCase):
    def test_missing_guard_blocks_readiness(self):
        report = _evaluate(guard_report=None)
        self.assertFalse(report["ready"])
        self.assertIs(gate.is_gate_ready(report), False)
        self.assertIn(gate.chrr.GATE_DROPIN_GUARD, report["blocking_gates"])
        self.assertIn(gate.GATE_GUARD_INTEGRITY, report["blocking_gates"])
        self.assertEqual(report["gates"][gate.chrr.GATE_DROPIN_GUARD]["reason"], gate.REASON_MISSING_EVIDENCE)
        self.assertEqual(report["gates"][gate.GATE_GUARD_INTEGRITY]["reason"], gate.REASON_MISSING_EVIDENCE)

    def test_missing_guard_still_emits_inventory_trace(self):
        report = _evaluate(guard_report=None)
        trace = report["inventory_trace"]
        self.assertEqual(len(trace), 3)
        manifest_by_path = {entry["path"]: entry["sha256"] for entry in _manifest()["files"]}
        for entry in trace:
            self.assertEqual(entry["sha256"], manifest_by_path[entry["path"]])
        # Exact blocking set: the guard is the only missing evidence.
        self.assertEqual(report["blocking_gates"],
                         [gate.chrr.GATE_DROPIN_GUARD, gate.GATE_GUARD_INTEGRITY])

    def test_missing_guard_with_other_missing_evidence_blocks_all(self):
        report = _evaluate(guard_report=None, health_snapshot=None, frontier_report=None)
        self.assertFalse(report["ready"])
        # inventory_verification still passes on its own declared set: missing
        # context evidence is never "compensated" and never extends to gates
        # whose evidence is fine.
        self.assertEqual(
            report["blocking_gates"],
            [gate.chrr.GATE_CONTEXT_BUDGET, gate.chrr.GATE_HOST_HEALTH,
             gate.chrr.GATE_DROPIN_GUARD, gate.GATE_GUARD_INTEGRITY],
        )


class GuardFailureFailClosedTests(unittest.TestCase):
    def test_real_guard_block_verdict_blocks_readiness(self):
        payload = _guard_payload(QUANT_PULLIN_UNIT)
        self.assertEqual(payload["verdict"], guard.VERDICT_BLOCK)
        report = _evaluate(guard_report=payload)
        self.assertFalse(report["ready"])
        blocking = report["gates"][gate.chrr.GATE_DROPIN_GUARD]
        self.assertFalse(blocking["passed"])
        self.assertEqual(blocking["reason"], chrr.REASON_GUARD_DRIFT)
        self.assertIn("FORBIDDEN_DEPENDENCY", blocking["detail"])
        # Integrity is honest here: the payload admits its own BLOCK verdict.
        self.assertTrue(report["gates"][gate.GATE_GUARD_INTEGRITY]["passed"])

    def test_real_guard_reject_verdict_blocks_readiness(self):
        payload = _guard_payload(MALFORMED_UNIT)
        self.assertEqual(payload["verdict"], guard.VERDICT_REJECT)
        report = _evaluate(guard_report=payload)
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"][gate.chrr.GATE_DROPIN_GUARD]["reason"], chrr.REASON_GUARD_DRIFT)
        self.assertEqual(report["gates"][gate.GATE_GUARD_INTEGRITY]["passed"], True)

    def test_forged_pass_payload_with_block_findings_never_emits_ready(self):
        forged = dict(_guard_payload())  # claims PASS ...
        forged["findings"] = [{
            "code": guard.CODE_FORBIDDEN_DEPENDENCY, "severity": guard.SEVERITY_BLOCK,
            "path": "jarvis-worker.service", "detail": "hidden pull-in", "line": 3,
            "section": "Unit", "directive": "Wants", "value": "quant-worker-01.service",
        }]
        # ... while its counts still claim a clean report: tampering.
        report = _evaluate(guard_report=forged)
        self.assertFalse(report["ready"])
        integrity = report["gates"][gate.GATE_GUARD_INTEGRITY]
        self.assertFalse(integrity["passed"])
        self.assertEqual(integrity["reason"], gate.REASON_GUARD_INTEGRITY)
        self.assertIn("GUARD_VERDICT_MISMATCH", integrity["detail"])
        self.assertIn("GUARD_COUNTS_MISMATCH", integrity["detail"])
        self.assertIn(gate.GATE_GUARD_INTEGRITY, report["blocking_gates"])

    def test_downgraded_guard_verdict_blocks(self):
        downgraded = dict(_guard_payload())
        downgraded["verdict"] = guard.VERDICT_WARN  # clean content, dishonest claim
        report = _evaluate(guard_report=downgraded)
        self.assertFalse(report["ready"])
        self.assertIn(gate.GATE_GUARD_INTEGRITY, report["blocking_gates"])
        self.assertIn("GUARD_VERDICT_MISMATCH", report["gates"][gate.GATE_GUARD_INTEGRITY]["detail"])

    def test_tampered_counts_block(self):
        tampered = _guard_payload()
        tampered["counts"] = dict(tampered["counts"], findings=99)
        report = _evaluate(guard_report=tampered)
        self.assertFalse(report["ready"])
        self.assertIn("GUARD_COUNTS_MISMATCH: findings claimed 99, derived 0",
                      report["gates"][gate.GATE_GUARD_INTEGRITY]["detail"])

    def test_missing_counts_block(self):
        payload = _guard_payload()
        payload.pop("counts")
        report = _evaluate(guard_report=payload)
        self.assertFalse(report["ready"])
        self.assertIn("GUARD_COUNTS_MISSING", report["gates"][gate.GATE_GUARD_INTEGRITY]["detail"])

    def test_systemctl_executed_true_blocks(self):
        payload = _guard_payload()
        payload["systemctl_executed"] = True
        report = _evaluate(guard_report=payload)
        self.assertFalse(report["ready"])
        self.assertIn("GUARD_SYSTEMCTL_EXECUTED", report["gates"][gate.GATE_GUARD_INTEGRITY]["detail"])

    def test_foreign_guard_schema_blocks(self):
        payload = _guard_payload()
        payload["schema"] = "jarvis.not_a_guard/9"
        report = _evaluate(guard_report=payload)
        self.assertFalse(report["ready"])
        self.assertIn("GUARD_SCHEMA_MISMATCH", report["gates"][gate.GATE_GUARD_INTEGRITY]["detail"])

    def test_derive_guard_state_matrix(self):
        clean = _guard_payload()
        self.assertEqual(gate.derive_guard_state(clean)[0], "PASS")
        self.assertEqual(gate.derive_guard_state(clean)[2], [])
        blocky = _guard_payload(QUANT_PULLIN_UNIT)
        self.assertEqual(gate.derive_guard_state(blocky)[0], "BLOCK")
        self.assertEqual(gate.derive_guard_state(blocky)[2], [])
        rejected = _guard_payload(MALFORMED_UNIT)
        self.assertEqual(gate.derive_guard_state(rejected)[0], "REJECT")
        self.assertEqual(gate.derive_guard_state(rejected)[2], [])
        warnish = _guard_payload(CLEAN_UNIT + "Description=monitors quant-archive.service\n")
        derived, _counts, issues = gate.derive_guard_state(warnish)
        self.assertEqual(derived, "WARN")
        self.assertEqual(issues, [])


class InventoryMismatchNotWaivedTests(unittest.TestCase):
    def test_expected_digest_mismatch_blocks_despite_healthy_telemetry(self):
        expected = _expected(_manifest())
        expected["pkg/alpha.txt"] = "f" * 64
        report = _evaluate(expected_files=expected)  # health OK/NOMINAL, guard PASS
        self.assertFalse(report["ready"])
        verification = report["gates"][gate.GATE_INVENTORY_VERIFICATION]
        self.assertEqual(verification["reason"], gate.REASON_INVENTORY_MISMATCH)
        self.assertIn("DIGEST_MISMATCH:pkg/alpha.txt", verification["detail"])
        kinds = {(issue["kind"], issue["path"]) for issue in verification["issues"]}
        self.assertIn((gate.ISSUE_DIGEST_MISMATCH, "pkg/alpha.txt"), kinds)
        # the healthy telemetry gate itself passed -- and still did not waive
        self.assertTrue(report["gates"][gate.chrr.GATE_HOST_HEALTH]["passed"])

    def test_missing_expected_entry_blocks_despite_healthy_telemetry(self):
        expected = _expected(_manifest())
        expected["pkg/never-shipped.txt"] = "e" * 64
        report = _evaluate(expected_files=expected)
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_gates"], [gate.GATE_INVENTORY_VERIFICATION])
        kinds = {issue["kind"] for issue in report["gates"][gate.GATE_INVENTORY_VERIFICATION]["issues"]}
        self.assertEqual(kinds, {gate.ISSUE_MISSING_ENTRY})

    def test_unexpected_inventory_entry_blocks(self):
        manifest = _manifest()
        manifest["files"].append(_file("pkg/smuggled.bin", "not declared"))
        report = _evaluate(manifest=manifest, expected_files=_expected(_manifest()))
        self.assertFalse(report["ready"])
        verification = report["gates"][gate.GATE_INVENTORY_VERIFICATION]
        self.assertIn("UNEXPECTED_INVENTORY_ENTRY:pkg/smuggled.bin", verification["detail"])
        self.assertIn("pkg/smuggled.bin", [entry["path"] for entry in report["inventory_trace"]])

    def test_content_digest_contradiction_raises_even_with_healthy_telemetry(self):
        manifest = _manifest()
        manifest["files"][0]["sha256"] = "c" * 64  # content no longer matches
        with self.assertRaises(ri.InventoryError) as caught:
            _evaluate(manifest=manifest)
        self.assertEqual(caught.exception.reason, ri.REASON_INCONSISTENT_DIGEST)

    def test_inventory_verification_merges_multiple_issues_sorted(self):
        expected = _expected(_manifest())
        expected["pkg/alpha.txt"] = "f" * 64
        expected["zzz/absent.txt"] = "e" * 64
        report = _evaluate(expected_files=expected)
        issues = report["gates"][gate.GATE_INVENTORY_VERIFICATION]["issues"]
        self.assertEqual([(issue["kind"], issue["path"]) for issue in issues],
                         [(gate.ISSUE_DIGEST_MISMATCH, "pkg/alpha.txt"),
                          (gate.ISSUE_MISSING_ENTRY, "zzz/absent.txt")])  # sorted by (kind, path)

    def test_expected_files_without_declared_set_still_requires_valid_inventory(self):
        report = _evaluate(expected_files=None)
        self.assertTrue(report["ready"])
        self.assertEqual(report["gates"][gate.GATE_INVENTORY_VERIFICATION]["issues"], [])
        manifest = _manifest()
        manifest["files"][1]["size"] = -5
        with self.assertRaises(ri.InventoryError):
            _evaluate(manifest=manifest, expected_files=None)


class DegradedContextHealthTests(unittest.TestCase):
    def test_elevated_host_health_blocks(self):
        report = _evaluate(health_snapshot=_health(tier="ELEVATED"))
        self.assertFalse(report["ready"])
        self.assertIn(gate.chrr.GATE_HOST_HEALTH, report["blocking_gates"])
        self.assertEqual(report["gates"][gate.chrr.GATE_HOST_HEALTH]["reason"],
                         chrr.REASON_HEALTH_THRESHOLD_BREACH)

    def test_unknown_host_health_blocks(self):
        report = _evaluate(health_snapshot=_health(status="UNKNOWN"))
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"][gate.chrr.GATE_HOST_HEALTH]["reason"],
                         chrr.REASON_HEALTH_UNKNOWN)

    def test_missing_frontier_blocks_context_budget(self):
        report = _evaluate(frontier_report=None)
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"][gate.chrr.GATE_CONTEXT_BUDGET]["reason"],
                         gate.REASON_MISSING_EVIDENCE)

    def test_unwaived_combination_all_negative_axes(self):
        report = _evaluate(
            health_snapshot=_health(tier="CRITICAL"),
            guard_report=_guard_payload(QUANT_PULLIN_UNIT),
        )
        self.assertFalse(report["ready"])
        self.assertIn(gate.chrr.GATE_HOST_HEALTH, report["blocking_gates"])
        self.assertIn(gate.chrr.GATE_DROPIN_GUARD, report["blocking_gates"])


class StructuralRefusalTests(unittest.TestCase):
    def test_non_mapping_manifest_refused(self):
        with self.assertRaises(chrr.ReadinessInputError) as caught:
            gate.evaluate_release_gate(["not", "a", "manifest"])
        self.assertEqual(caught.exception.reason, chrr.ERROR_INVALID_MANIFEST)

    def test_non_mapping_guard_report_refused(self):
        with self.assertRaises(chrr.ReadinessInputError):
            gate.evaluate_release_gate(_manifest(), guard_report="PASS")

    def test_invalid_expected_files_type_refused(self):
        with self.assertRaises(gate.IntegrationInputError) as caught:
            _evaluate(expected_files=42)
        self.assertEqual(caught.exception.reason, gate.ERROR_INVALID_EXPECTED)

    def test_invalid_expected_entry_refused(self):
        with self.assertRaises(gate.IntegrationInputError):
            _evaluate(expected_files=[123])
        with self.assertRaises(gate.IntegrationInputError):
            _evaluate(expected_files=[{"sha256": "a" * 64}])  # no path
        with self.assertRaises(gate.IntegrationInputError):
            _evaluate(expected_files=["pkg/alpha.txt", "pkg/alpha.txt"])  # duplicate

    def test_invalid_expected_digest_refused(self):
        with self.assertRaises(gate.IntegrationInputError):
            _evaluate(expected_files={"pkg/alpha.txt": "not-hex"})

    def test_traversing_expected_path_keeps_inventory_error(self):
        with self.assertRaises(ri.InventoryError) as caught:
            _evaluate(expected_files={"../escape.txt": "a" * 64})
        self.assertEqual(caught.exception.reason, ri.REASON_INVALID_PATH)

    def test_duplicate_manifest_entry_keeps_inventory_error(self):
        manifest = _manifest()
        manifest["files"].append(dict(manifest["files"][0]))
        with self.assertRaises(ri.InventoryError) as caught:
            _evaluate(manifest=manifest)
        self.assertEqual(caught.exception.reason, ri.REASON_DUPLICATE_PATH)


class ReportIntegrityTests(unittest.TestCase):
    def test_blocking_gates_follow_declared_order(self):
        report = _evaluate(
            frontier_report=None,
            guard_report=None,
            expected_files={"pkg/alpha.txt": "f" * 64},
        )
        self.assertEqual(report["blocking_gates"], [
            gate.chrr.GATE_CONTEXT_BUDGET,
            gate.chrr.GATE_DROPIN_GUARD,
            gate.GATE_GUARD_INTEGRITY,
            gate.GATE_INVENTORY_VERIFICATION,
        ])

    def test_report_hash_binds_degraded_evidence(self):
        ready = _evaluate()
        degraded = _evaluate(health_snapshot=_health(tier="ELEVATED"))
        self.assertNotEqual(ready["gate_sha256"], degraded["gate_sha256"])
        # tampering with a report (here: flipping ready to True) invalidates
        # its own binding hash: recomputation no longer matches gate_sha256
        forged = dict(degraded)
        forged["ready"] = True
        self.assertNotEqual(gate.gate_hash(forged), forged["gate_sha256"])

    def test_base_readiness_binding_present(self):
        report = _evaluate()
        self.assertEqual(len(report["base_readiness_sha256"]), 64)
        self.assertEqual(len(report["gate_sha256"]), 64)
        self.assertTrue(report["schema"].startswith("jarvis.m01.integrate_"))
        self.assertEqual(report["source_refs"], ["PRODUCT:F05", "PRODUCT:F06"])

    def test_export_roundtrip_is_byte_reproducible(self):
        report = _evaluate()
        first = gate.export_json(report)
        report_copy = __import__("json").loads(first)
        self.assertEqual(gate.export_json(report_copy), first)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
