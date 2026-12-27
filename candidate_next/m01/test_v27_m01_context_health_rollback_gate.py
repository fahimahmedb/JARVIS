"""Nominal, boundary and adversarial tests for the V27-M01 context-health +
rollback-guard release readiness gate.

Covers the SFD V27-AI-M01-M01-CONTEXT-HEALTH-ROLLBAC acceptance set:

* nominal: the combined readiness report carries context budget, host health,
  rollback guard and inventory verification status blocks plus per-gate records;
* fail-closed: any degraded integrated module blocks readiness;
* negative: missing host health telemetry is never treated as healthy;
* negative: rollback guard inventory mismatch blocks release readiness even
  with healthy context telemetry and an allowing rollback guard.

All evidence is pure in-memory data: no network, subprocess, systemctl or
production mutation. Rollback health decisions are produced by the real
``v27_rollback_guard_health_telemetry.assess_health_telemetry`` module and guard
payloads by the real ``v27_systemd_dropin_guard`` analyzer.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import release_inventory as ri  # noqa: E402
import v27_host_health_telemetry as health  # noqa: E402
import v27_integrate_context_health_release_guard_inventory as base_gate  # noqa: E402
import v27_m01_context_health_rollback_gate as gate  # noqa: E402
import v27_rollback_guard_health_telemetry as rb  # noqa: E402
import v27_systemd_dropin_guard as unit_guard  # noqa: E402

NOW = 1_700_000_000.0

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
        "source_version": "v27-rollback-gate-1",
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


def _frontier(status: str = "ADMISSIBLE", points: int = 1) -> dict:
    return {
        "schema": "jarvis.v27_context_budget_frontier/1",
        "status": status,
        "frontier": [
            {"cpu_pct": 80, "ram_mib": 512, "context_tokens": 4096, "p95_s": 60.0}
            for _ in range(points)
        ],
        "frontier_sha256": "b" * 64,
    }


def _guard_payload(text: str = CLEAN_UNIT) -> dict:
    report = unit_guard.analyze_unit_content([("jarvis-worker.service", text)])
    return report.to_payload()


def _nominal_readings() -> dict:
    return {
        health.MEM_TOTAL_KIB: 12_211_460,
        health.MEM_AVAILABLE_KIB: 8_000_000,
        health.LOAD1: 0.5,
        health.LOAD5: 0.4,
        health.LOAD15: 0.3,
        health.CPU_COUNT: 2,
        health.DISK_FREE_BYTES: 50_000_000_000,
        health.DISK_TOTAL_BYTES: 100_000_000_000,
        health.CGROUP_MEM_USAGE_BYTES: 1_000_000_000,
        health.CGROUP_MEM_LIMIT_BYTES: 8_000_000_000,
        health.RESTARTS: 0,
    }


def _health_snapshot() -> dict:
    return health.build_snapshot(
        _nominal_readings(), now=NOW, source="probe:rollback-gate-fixture"
    )


def _allow_decision() -> dict:
    decision = rb.assess_health_telemetry(_health_snapshot(), now=NOW)
    assert decision["decision"] == rb.DECISION_ALLOW, decision
    assert decision["allowed"] is True, decision
    return dict(decision)


def _block_decision() -> dict:
    decision = rb.assess_health_telemetry(None, now=NOW)
    assert decision["decision"] == rb.DECISION_BLOCK, decision
    return dict(decision)


def _result_payload(
    status: str = rb.STATUS_APPLIED,
    *,
    ok: bool = True,
    exit_code: int = 0,
    activation: str = rb.ACTIVATION_NOT_REQUESTED,
    rollback: dict | None = None,
    health_decision: dict | None = None,
    guard_report: dict | None = None,
    reason: str | None = None,
    schema: str = gate.ROLLBACK_SCHEMA,
) -> dict:
    payload = {
        "schema": schema,
        "status": status,
        "ok": ok,
        "exit_code": exit_code,
        "reason": reason,
        "activation": activation,
        "health_decision": health_decision if health_decision is not None else _allow_decision(),
        "guard_report": guard_report if guard_report is not None else _guard_payload(),
        "rollback": rollback if rollback is not None else {
            "attempted": False,
            "restored": False,
            "backup_preserved": False,
            "original_error": None,
            "rollback_error": None,
        },
    }
    return payload


def _evaluate(**overrides) -> dict:
    kwargs = {
        "health_snapshot": _health(),
        "guard_report": _guard_payload(),
        "frontier_report": _frontier(),
        "rollback_guard": _allow_decision(),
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
        self.assertIs(gate.is_release_ready(report), True)
        self.assertEqual(report["blocking_gates"], [])
        self.assertEqual(report["blocking_reasons"], [])
        self.assertEqual(report["gates"].keys(), set(gate.GATES))
        for name in gate.GATES:
            self.assertTrue(report["gates"][name]["passed"], name)
        self.assertTrue(report["readiness"]["ready"])

    def test_report_includes_three_required_status_blocks(self):
        report = _evaluate()
        self.assertEqual(report["schema"], gate.SCHEMA)
        self.assertEqual(report["source_refs"], list(gate.SOURCE_REFS))
        self.assertTrue(report["context_budget"]["passed"])
        self.assertEqual(report["context_budget"]["status"], "ADMISSIBLE")
        self.assertTrue(report["host_health"]["passed"])
        self.assertEqual(report["host_health"]["status"], "OK")
        self.assertEqual(report["host_health"]["tier"], "NOMINAL")
        self.assertIs(report["rollback_guard"]["present"], True)
        self.assertEqual(report["rollback_guard"]["kind"], "decision")
        self.assertEqual(report["rollback_guard"]["decision"], rb.DECISION_ALLOW)
        self.assertIs(report["rollback_guard"]["allowed"], True)
        self.assertIs(report["rollback_guard"]["passed"], True)
        self.assertIsNone(report["rollback_guard"]["details"])
        self.assertTrue(report["inventory_verification"]["passed"])
        self.assertEqual(report["gates"][gate.GATE_ROLLBACK_GUARD]["status"], rb.DECISION_ALLOW)
        self.assertIsNone(report["gates"][gate.GATE_ROLLBACK_GUARD]["reason"])

    def test_report_is_deterministic_and_hash_reproducible(self):
        first = _evaluate()
        second = _evaluate()
        self.assertEqual(first["gate_sha256"], second["gate_sha256"])
        self.assertEqual(first["gate_sha256"], gate.gate_hash(first))
        self.assertEqual(gate.gate_hash(first), gate_hash_without_field(first))
        exported = gate.export_json(first)
        self.assertEqual(exported, gate.canonical(second))
        self.assertEqual(json.loads(exported)["ready"], True)

    def test_convenience_alias_is_same_entry_point(self):
        self.assertIs(gate.evaluate_context_health_rollback_gate, gate.evaluate_release_gate)

    def test_input_ordering_does_not_change_verdict(self):
        forward = _evaluate()
        manifest = _manifest()
        manifest["files"] = list(reversed(manifest["files"]))
        expected = dict(reversed(list(_expected(_manifest()).items())))
        backward = _evaluate(manifest=manifest, expected_files=expected)
        self.assertTrue(backward["ready"])
        self.assertEqual(forward["gate_sha256"], backward["gate_sha256"])

    def test_applied_result_payload_passes_and_embedding_supplies_guard(self):
        payload = _result_payload(
            rb.STATUS_APPLIED,
            activation=rb.ACTIVATION_CANDIDATE,
            rollback={"attempted": False, "restored": False, "backup_preserved": False},
        )
        report = _evaluate(rollback_guard=payload, guard_report=None)
        self.assertTrue(report["ready"])
        self.assertEqual(report["rollback_guard"]["kind"], "result")
        self.assertEqual(report["rollback_guard"]["status"], rb.STATUS_APPLIED)
        self.assertIs(report["rollback_guard"]["ok"], True)
        self.assertEqual(report["rollback_guard"]["exit_code"], 0)
        self.assertEqual(report["rollback_guard"]["activation"], rb.ACTIVATION_CANDIDATE)
        self.assertEqual(report["rollback_guard"]["rollback"]["attempted"], False)

    def test_unchanged_result_payload_passes(self):
        report = _evaluate(rollback_guard=_result_payload(rb.STATUS_UNCHANGED))
        self.assertTrue(report["ready"])
        self.assertEqual(report["gates"][gate.GATE_ROLLBACK_GUARD]["status"], rb.STATUS_UNCHANGED)

    def test_rolled_back_but_restored_result_passes(self):
        payload = _result_payload(
            rb.STATUS_APPLIED,
            rollback={"attempted": True, "restored": True, "backup_preserved": True},
        )
        report = _evaluate(rollback_guard=payload)
        self.assertTrue(report["ready"])
        self.assertEqual(report["rollback_guard"]["rollback"]["restored"], True)

    def test_empty_manifest_is_ready_with_empty_trace(self):
        manifest = {"source_version": "empty-1", "files": []}
        report = _evaluate(manifest=manifest, expected_files={})
        self.assertTrue(report["ready"])
        self.assertEqual(report["inventory_trace"], [])
        self.assertEqual(report["inventory_counts"]["total"], 0)


def gate_hash_without_field(report: dict) -> str:
    payload = {k: v for k, v in report.items() if k != "gate_sha256"}
    return ri.digest(ri.canonical(payload).encode("utf-8"))


class MissingAndDegradedContextTests(unittest.TestCase):
    def test_missing_host_health_telemetry_is_never_healthy(self):
        report = _evaluate(health_snapshot=None)
        self.assertFalse(report["ready"])
        self.assertIs(gate.is_release_ready(report), False)
        self.assertIn(base_gate.chrr.GATE_HOST_HEALTH, report["blocking_gates"])
        self.assertEqual(report["host_health"]["reason"], gate.REASON_MISSING_EVIDENCE)
        self.assertIs(report["host_health"]["passed"], False)
        self.assertIsNone(report["host_health"]["status"])
        self.assertIsNone(report["host_health"]["tier"])
        # Healthy rollback and context budget do not waive missing telemetry.
        self.assertTrue(report["gates"][base_gate.chrr.GATE_CONTEXT_BUDGET]["passed"])
        self.assertTrue(report["gates"][gate.GATE_ROLLBACK_GUARD]["passed"])
        self.assertEqual(report["blocking_gates"], [base_gate.chrr.GATE_HOST_HEALTH])
        self.assertIn(gate.REASON_MISSING_EVIDENCE, report["blocking_reasons"])

    def test_degraded_host_health_blocks(self):
        report = _evaluate(health_snapshot=_health(tier="ELEVATED", status="OK"))
        self.assertFalse(report["ready"])
        self.assertIn(base_gate.chrr.GATE_HOST_HEALTH, report["blocking_gates"])
        self.assertEqual(report["host_health"]["reason"], base_gate.chrr.REASON_HEALTH_THRESHOLD_BREACH)
        self.assertEqual(len(report["host_health"]["breaches"]), 1)

    def test_unknown_host_health_status_blocks(self):
        report = _evaluate(health_snapshot=_health(tier="NOMINAL", status="UNKNOWN"))
        self.assertFalse(report["ready"])
        self.assertEqual(report["host_health"]["reason"], base_gate.chrr.REASON_HEALTH_UNKNOWN)

    def test_missing_frontier_blocks(self):
        report = _evaluate(frontier_report=None)
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_gates"], [base_gate.chrr.GATE_CONTEXT_BUDGET])
        self.assertEqual(report["context_budget"]["reason"], gate.REASON_MISSING_EVIDENCE)

    def test_degraded_frontier_status_blocks(self):
        report = _evaluate(frontier_report=_frontier(status="INADMISSIBLE", points=1))
        self.assertFalse(report["ready"])
        self.assertEqual(report["context_budget"]["reason"], base_gate.chrr.REASON_FRONTIER_NOT_ADMISSIBLE)

    def test_empty_admissible_frontier_blocks(self):
        report = _evaluate(frontier_report=_frontier(status="ADMISSIBLE", points=0))
        self.assertFalse(report["ready"])
        self.assertEqual(report["context_budget"]["reason"], base_gate.chrr.REASON_FRONTIER_EMPTY)

    def test_dropin_guard_drift_blocks(self):
        report = _evaluate(guard_report=_guard_payload(QUANT_PULLIN_UNIT))
        self.assertFalse(report["ready"])
        self.assertIn(base_gate.chrr.GATE_DROPIN_GUARD, report["blocking_gates"])
        self.assertIn("GUARD_DRIFT", report["blocking_reasons"])

    def test_missing_guard_blocks(self):
        report = _evaluate(guard_report=None, rollback_guard=_allow_decision())
        self.assertFalse(report["ready"])
        self.assertIn(base_gate.chrr.GATE_DROPIN_GUARD, report["blocking_gates"])
        self.assertIn(base_gate.GATE_GUARD_INTEGRITY, report["blocking_gates"])

    def test_tampered_guard_report_fails_integrity_gate(self):
        tampered = _guard_payload()
        tampered["verdict"] = "WARN"
        report = _evaluate(guard_report=tampered)
        self.assertFalse(report["ready"])
        self.assertIn(base_gate.GATE_GUARD_INTEGRITY, report["blocking_gates"])
        self.assertEqual(report["gates"][base_gate.GATE_GUARD_INTEGRITY]["reason"], gate.REASON_GUARD_INTEGRITY)

    def test_multiple_degraded_modules_are_all_named(self):
        report = _evaluate(
            health_snapshot=None,
            frontier_report=None,
            guard_report=None,
            rollback_guard=None,
        )
        self.assertFalse(report["ready"])
        self.assertEqual(
            report["blocking_gates"],
            [base_gate.chrr.GATE_CONTEXT_BUDGET, base_gate.chrr.GATE_HOST_HEALTH,
             base_gate.chrr.GATE_DROPIN_GUARD, base_gate.GATE_GUARD_INTEGRITY,
             gate.GATE_ROLLBACK_GUARD],
        )
        self.assertIn(gate.REASON_MISSING_ROLLBACK_GUARD, report["blocking_reasons"])
        self.assertIn(gate.REASON_MISSING_EVIDENCE, report["blocking_reasons"])


class InventoryMismatchTests(unittest.TestCase):
    def test_missing_inventory_entry_blocks_even_with_healthy_rollback(self):
        expected = _expected(_manifest())
        expected["pkg/gamma.txt"] = "c" * 64
        report = _evaluate(expected_files=expected)
        self.assertFalse(report["ready"])
        self.assertIs(gate.is_release_ready(report), False)
        self.assertEqual(report["blocking_gates"], [base_gate.GATE_INVENTORY_VERIFICATION])
        self.assertEqual(
            report["inventory_verification"]["reason"], gate.REASON_INVENTORY_MISMATCH
        )
        self.assertEqual(
            [issue["kind"] for issue in report["inventory_verification"]["issues"]],
            [base_gate.ISSUE_MISSING_ENTRY],
        )
        self.assertTrue(report["rollback_guard"]["passed"])
        self.assertTrue(report["host_health"]["passed"])

    def test_digest_mismatch_blocks(self):
        expected = _expected(_manifest())
        expected["pkg/alpha.txt"] = "d" * 64
        report = _evaluate(expected_files=expected)
        self.assertFalse(report["ready"])
        self.assertIn(base_gate.GATE_INVENTORY_VERIFICATION, report["blocking_gates"])
        self.assertEqual(
            [issue["kind"] for issue in report["inventory_verification"]["issues"]],
            [base_gate.ISSUE_DIGEST_MISMATCH],
        )

    def test_unexpected_inventory_entry_blocks(self):
        expected = _expected(_manifest())
        del expected["vendor/pin.json"]
        report = _evaluate(expected_files=expected)
        self.assertFalse(report["ready"])
        self.assertEqual(
            [issue["kind"] for issue in report["inventory_verification"]["issues"]],
            [base_gate.ISSUE_UNEXPECTED_ENTRY],
        )

    def test_inventory_trace_still_emitted_when_mismatch_blocks(self):
        expected = _expected(_manifest())
        expected["pkg/alpha.txt"] = "d" * 64
        report = _evaluate(expected_files=expected)
        self.assertFalse(report["ready"])
        self.assertEqual(len(report["inventory_trace"]), 3)
        self.assertEqual(report["inventory_trace"][0]["path"], "pkg/alpha.txt")
        self.assertEqual(report["inventory_trace"][0]["sha256"], _expected(_manifest())["pkg/alpha.txt"])

    def test_contradictory_manifest_raises_inventory_error(self):
        manifest = _manifest()
        manifest["files"][0]["sha256"] = "0" * 64
        with self.assertRaises(ri.InventoryError):
            gate.evaluate_release_gate(
                manifest,
                health_snapshot=_health(),
                guard_report=_guard_payload(),
                frontier_report=_frontier(),
                rollback_guard=_allow_decision(),
            )


class RollbackDecisionTests(unittest.TestCase):
    def test_missing_rollback_guard_blocks(self):
        report = _evaluate(rollback_guard=None)
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_gates"], [gate.GATE_ROLLBACK_GUARD])
        self.assertEqual(
            report["gates"][gate.GATE_ROLLBACK_GUARD]["reason"], gate.REASON_MISSING_ROLLBACK_GUARD
        )
        self.assertIs(report["rollback_guard"]["present"], False)
        self.assertIs(report["rollback_guard"]["passed"], False)

    def test_blocked_health_decision_fails(self):
        decision = _block_decision()
        report = _evaluate(rollback_guard=decision)
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_gates"], [gate.GATE_ROLLBACK_GUARD])
        self.assertEqual(
            report["gates"][gate.GATE_ROLLBACK_GUARD]["reason"], gate.REASON_ROLLBACK_HEALTH_DENIED
        )
        self.assertEqual(report["rollback_guard"]["reason"], decision["reason"])
        self.assertEqual(report["rollback_guard"]["decision"], rb.DECISION_BLOCK)
        self.assertIs(report["rollback_guard"]["allowed"], False)

    def test_allow_decision_with_failure_reason_is_inconsistent(self):
        payload = _allow_decision()
        payload["reason"] = "STALE_TELEMETRY"
        report = _evaluate(rollback_guard=payload)
        self.assertFalse(report["ready"])
        self.assertEqual(
            report["gates"][gate.GATE_ROLLBACK_GUARD]["reason"],
            gate.REASON_ROLLBACK_GUARD_INCONSISTENT,
        )

    def test_allow_decision_without_schema_is_accepted(self):
        payload = _allow_decision()
        self.assertNotIn("schema", payload)
        report = _evaluate(rollback_guard=payload)
        self.assertTrue(report["ready"])

    def test_unexpected_schema_fails_closed(self):
        payload = _result_payload(schema="jarvis.wrong/1")
        report = _evaluate(rollback_guard=payload)
        self.assertFalse(report["ready"])
        self.assertEqual(
            report["gates"][gate.GATE_ROLLBACK_GUARD]["reason"], gate.REASON_ROLLBACK_GUARD_INVALID
        )
        self.assertEqual(report["rollback_guard"]["kind"], "unknown")

    def test_payload_with_neither_decision_nor_status_fails(self):
        report = _evaluate(rollback_guard={"schema": gate.ROLLBACK_SCHEMA})
        self.assertFalse(report["ready"])
        self.assertEqual(
            report["gates"][gate.GATE_ROLLBACK_GUARD]["reason"], gate.REASON_ROLLBACK_GUARD_INVALID
        )
        self.assertEqual(report["rollback_guard"]["kind"], "unknown")


class RollbackResultTests(unittest.TestCase):
    def test_blocked_result_fails(self):
        payload = _result_payload(
            rb.STATUS_BLOCKED, ok=False, exit_code=2,
            health_decision=_block_decision(), reason="HEALTH_UNKNOWN",
            guard_report=None,
        )
        report = _evaluate(rollback_guard=payload, guard_report=_guard_payload())
        self.assertFalse(report["ready"])
        self.assertEqual(
            report["gates"][gate.GATE_ROLLBACK_GUARD]["reason"], gate.REASON_ROLLBACK_GUARD_BLOCKED
        )

    def test_error_result_fails_degraded(self):
        payload = _result_payload(
            rb.STATUS_ERROR, ok=False, exit_code=1, reason="APPLICATION_FAILED"
        )
        report = _evaluate(rollback_guard=payload)
        self.assertFalse(report["ready"])
        self.assertEqual(
            report["gates"][gate.GATE_ROLLBACK_GUARD]["reason"], gate.REASON_ROLLBACK_GUARD_DEGRADED
        )

    def test_rolled_back_status_fails_degraded(self):
        payload = _result_payload(
            rb.STATUS_ROLLED_BACK, ok=False, exit_code=1,
            rollback={"attempted": True, "restored": True, "backup_preserved": True},
        )
        report = _evaluate(rollback_guard=payload)
        self.assertFalse(report["ready"])
        self.assertEqual(
            report["gates"][gate.GATE_ROLLBACK_GUARD]["reason"], gate.REASON_ROLLBACK_GUARD_DEGRADED
        )

    def test_rollback_failed_status_fails(self):
        payload = _result_payload(
            rb.STATUS_ROLLBACK_FAILED, ok=False, exit_code=3,
            rollback={"attempted": True, "restored": False, "backup_preserved": True},
        )
        report = _evaluate(rollback_guard=payload)
        self.assertFalse(report["ready"])
        self.assertEqual(
            report["gates"][gate.GATE_ROLLBACK_GUARD]["reason"], gate.REASON_ROLLBACK_FAILED
        )

    def test_unknown_status_fails_degraded(self):
        payload = _result_payload("PARTIAL")
        report = _evaluate(rollback_guard=payload)
        self.assertFalse(report["ready"])
        self.assertEqual(
            report["gates"][gate.GATE_ROLLBACK_GUARD]["reason"], gate.REASON_ROLLBACK_GUARD_DEGRADED
        )

    def test_applied_with_not_ok_or_nonzero_exit_is_inconsistent(self):
        for ok, exit_code in ((False, 0), (True, 1), (False, 2)):
            with self.subTest(ok=ok, exit_code=exit_code):
                payload = _result_payload(rb.STATUS_APPLIED, ok=ok, exit_code=exit_code)
                report = _evaluate(rollback_guard=payload)
                self.assertFalse(report["ready"])
                self.assertEqual(
                    report["gates"][gate.GATE_ROLLBACK_GUARD]["reason"],
                    gate.REASON_ROLLBACK_GUARD_INCONSISTENT,
                )

    def test_uncertain_activation_blocks(self):
        payload = _result_payload(
            rb.STATUS_APPLIED, activation=rb.ACTIVATION_UNCERTAIN
        )
        report = _evaluate(rollback_guard=payload)
        self.assertFalse(report["ready"])
        self.assertEqual(
            report["gates"][gate.GATE_ROLLBACK_GUARD]["reason"], gate.REASON_ACTIVATION_UNCERTAIN
        )

    def test_attempted_rollback_not_restored_blocks(self):
        payload = _result_payload(
            rb.STATUS_APPLIED,
            rollback={"attempted": True, "restored": False, "backup_preserved": True},
        )
        report = _evaluate(rollback_guard=payload)
        self.assertFalse(report["ready"])
        self.assertEqual(
            report["gates"][gate.GATE_ROLLBACK_GUARD]["reason"], gate.REASON_ROLLBACK_FAILED
        )

    def test_embedded_denied_health_decision_blocks(self):
        payload = _result_payload(
            rb.STATUS_APPLIED, health_decision=_block_decision()
        )
        report = _evaluate(rollback_guard=payload)
        self.assertFalse(report["ready"])
        self.assertEqual(
            report["gates"][gate.GATE_ROLLBACK_GUARD]["reason"], gate.REASON_ROLLBACK_HEALTH_DENIED
        )

    def test_embedded_guard_report_is_used_when_guard_omitted(self):
        payload = _result_payload(
            rb.STATUS_APPLIED, guard_report=_guard_payload(QUANT_PULLIN_UNIT)
        )
        report = _evaluate(rollback_guard=payload, guard_report=None)
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_gates"], [base_gate.chrr.GATE_DROPIN_GUARD])
        self.assertTrue(report["gates"][base_gate.GATE_GUARD_INTEGRITY]["passed"])

    def test_explicit_guard_report_takes_precedence_over_embedded(self):
        payload = _result_payload(
            rb.STATUS_APPLIED, guard_report=_guard_payload(QUANT_PULLIN_UNIT)
        )
        report = _evaluate(rollback_guard=payload, guard_report=_guard_payload(CLEAN_UNIT))
        self.assertTrue(report["ready"])

    def test_malformed_rollback_shape_raises_typed_refusal(self):
        cases = [
            ("not-a-mapping", "INVALID_ROLLBACK_GUARD"),
            ([], "INVALID_ROLLBACK_GUARD"),
            ({"decision": 1, "allowed": True}, "INVALID_ROLLBACK_GUARD"),
            ({"decision": "ALLOW", "allowed": "yes"}, "INVALID_ROLLBACK_GUARD"),
            ({"status": 5, "ok": True, "exit_code": 0}, "INVALID_ROLLBACK_GUARD"),
            ({"status": "APPLIED", "ok": 1, "exit_code": 0}, "INVALID_ROLLBACK_GUARD"),
            ({"status": "APPLIED", "ok": True, "exit_code": True}, "INVALID_ROLLBACK_GUARD"),
            ({"status": "APPLIED", "ok": True, "exit_code": "0"}, "INVALID_ROLLBACK_GUARD"),
            ({"status": "APPLIED", "ok": True, "exit_code": 0, "rollback": "bad"},
             "INVALID_ROLLBACK_GUARD"),
            ({"status": "APPLIED", "ok": True, "exit_code": 0,
              "rollback": {"attempted": "yes"}}, "INVALID_ROLLBACK_GUARD"),
            ({"status": "APPLIED", "ok": True, "exit_code": 0,
              "rollback": {"restored": 1}}, "INVALID_ROLLBACK_GUARD"),
            ({"status": "APPLIED", "ok": True, "exit_code": 0, "health_decision": 3},
             "INVALID_ROLLBACK_GUARD"),
        ]
        for payload, reason in cases:
            with self.subTest(payload=payload):
                with self.assertRaises(gate.RollbackGateInputError) as ctx:
                    _evaluate(rollback_guard=payload)
                self.assertEqual(ctx.exception.reason, reason)
                self.assertTrue(str(ctx.exception).startswith(reason))

    def test_invalid_rollback_never_emits_ready_report(self):
        with self.assertRaises(gate.RollbackGateInputError):
            _evaluate(rollback_guard="bad")
        # Sanity: valid calls right after still pass (pure function).
        self.assertTrue(_evaluate()["ready"])


class HelperTests(unittest.TestCase):
    def test_is_release_ready_requires_exact_true(self):
        self.assertFalse(gate.is_release_ready({}))
        self.assertFalse(gate.is_release_ready({"ready": "true"}))
        self.assertFalse(gate.is_release_ready({"ready": 1}))
        self.assertTrue(gate.is_release_ready({"ready": True}))

    def test_gate_hash_changes_when_report_tampered(self):
        report = _evaluate()
        tampered = dict(report)
        tampered["ready"] = False
        self.assertNotEqual(report["gate_sha256"], gate.gate_hash(tampered))

    def test_export_json_is_sorted_canonical(self):
        report = _evaluate()
        exported = gate.export_json(report)
        self.assertEqual(exported, json.dumps(
            json.loads(exported), sort_keys=True, separators=(",", ":"), ensure_ascii=True
        ))
        self.assertIn('"ready":true', exported)


if __name__ == "__main__":
    unittest.main()
