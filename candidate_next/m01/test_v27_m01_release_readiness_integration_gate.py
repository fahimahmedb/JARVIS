"""Tests for the V27-M01 release-readiness integration gate.

Dimensions (nominal, boundary, adversarial; ZERO skipped tests):

* N  nominal    -- valid frontier + fresh/integrity-bound host health receipt +
                   fresh/valid/clean drop-in guard evidence => READY, all gates
                   pass, inventory annotated and hashed reproducibly.
* N  nominal    -- combined report fails closed when ANY integrated module
                   reports degraded state (frontier, host health, guard drift).
* N  determinism-- repeated runs over identical inputs produce byte-identical
                   canonical JSON and the same readiness_sha256.
* X  negative   -- "Missing host health telemetry receipt blocks release
                   readiness instead of being ignored": None / bare snapshot /
                   wrong schema / tampered sha all fail closed with stable
                   reasons and never enter the composer as accepted evidence.
* X  negative   -- "Stale or invalid systemd dropin guard evidence cannot be
                   waived by the integration gate": stale, future-dated,
                   tampered digest, forged PASS over findings/rejections,
                   inconsistent counts, systemctl_executed True, missing.
* M  boundary   -- exact max-age edges pass, one unit past is stale; empty
                   manifest; single admissible frontier point; clock/max-age
                   structural refusals (IntegrationGateError).
* C  determinism-- key-order/insertion independence, degraded input changes
                   readiness_sha256, readiness_hash recomputable.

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
import v27_m01_context_health_release_readiness as composer  # noqa: E402
import v27_m01_release_readiness_integration_gate as gate  # noqa: E402

SNAP_NOW = 1760000000.0
EVAL_NOW = SNAP_NOW + 60.0
RECEIPT_AT = SNAP_NOW
GUARD_AT = EVAL_NOW - 30.0

CLEAN_UNIT = "[Unit]\nDescription=clean\n\n[Service]\nExecStart=/usr/bin/true\n"
BLOCK_UNIT = "[Unit]\nDescription=drift\n\n[Service]\nWants=quant-worker.service\n"
WARN_UNIT = "[Unit]\nDescription=warn\n\n[Service]\nWants=ok.service rogue.service\n"
BROKEN_UNIT = "this line has no equals sign\n"

_ART_A = b"artifact-a\n"
_ART_B = b"artifact-b\n"


# ---------------------------------------------------------------------------
# Fixture builders (real reference-module outputs, never hand-faked verdicts)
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
    return hh.build_snapshot(_readings(**overrides), now=SNAP_NOW, source="unit-test")


def _health_unknown():
    readings = _readings()
    del readings[hh.RESTARTS]
    return hh.build_snapshot(readings, now=SNAP_NOW, source="unit-test")


def _guard_payload(text=CLEAN_UNIT, allowed_units=None):
    report = dg.analyze_unit_content(
        [("fixture.service", text)],
        name="fixture.service",
        allowed_units=allowed_units,
    )
    return report.to_payload()


def _guard_report_object(text=CLEAN_UNIT, allowed_units=None):
    return dg.analyze_unit_content(
        [("fixture.service", text)],
        name="fixture.service",
        allowed_units=allowed_units,
    )


def _receipt(snapshot=None, received_at=RECEIPT_AT):
    snap = _health() if snapshot is None else snapshot
    return gate.build_host_health_receipt(snap, received_at=received_at)


def _evidence(payload=None, observed_at=GUARD_AT):
    body = _guard_payload() if payload is None else payload
    return gate.build_dropin_guard_evidence(body, observed_at=observed_at)


def _frontier():
    return cbf.evaluate_frontier([
        {"config_id": "cfg-8k", "context_tokens": 8192, "quality_score": 0.80,
         "peak_ram_mib": 2048.0, "latency_ms": 400.0},
        {"config_id": "cfg-32k", "context_tokens": 32768, "quality_score": 0.90,
         "peak_ram_mib": 4096.0, "latency_ms": 900.0},
    ])


def _frontier_single():
    return cbf.evaluate_frontier([
        {"config_id": "only", "context_tokens": 16384, "quality_score": 0.7,
         "peak_ram_mib": 1024.0, "latency_ms": 250.0},
    ])


def _frontier_none():
    return cbf.evaluate_frontier([
        {"config_id": "bad", "context_tokens": 0, "quality_score": 0.5,
         "peak_ram_mib": 100.0, "latency_ms": 50.0},
    ])


def _manifest(files=None):
    entries = files if files is not None else [
        {"path": "bin/a.py", "sha256": ri.digest(_ART_A), "size": len(_ART_A),
         "containment": "package-contained"},
        {"path": "ext/b.tgz", "sha256": ri.digest(_ART_B), "size": len(_ART_B),
         "containment": "external-ref"},
    ]
    return {"source_version": "2026.12.26", "files": entries}


def _assess(**kwargs):
    arguments = {
        "now": EVAL_NOW,
        "frontier_report": _frontier(),
        "host_health_receipt": _receipt(),
        "dropin_guard_evidence": _evidence(),
    }
    arguments.update(kwargs)
    return gate.assess_release_readiness(_manifest(), **arguments)


# ---------------------------------------------------------------------------
# N -- nominal acceptance
# ---------------------------------------------------------------------------
class NominalTests(unittest.TestCase):
    def test_N1_all_valid_inputs_produce_ready(self):
        report = _assess()
        self.assertTrue(report["ready"])
        self.assertTrue(gate.is_release_ready(report))
        self.assertEqual(report["status"], gate.STATUS_READY)
        self.assertEqual(report["schema"], gate.SCHEMA)
        self.assertEqual(report["blocking_gates"], [])
        self.assertEqual(report["source_refs"], list(gate.SOURCE_REFS))
        self.assertEqual(report["integration"]["evaluated_at"], EVAL_NOW)
        for name in gate.GATES:
            rec = report["gates"][name]
            self.assertTrue(rec["passed"], name)
            self.assertIsNone(rec["reason"], name)

    def test_N2_inventory_annotated_and_recomputable(self):
        report = _assess()
        inventory = report["inventory"]
        self.assertEqual([f["path"] for f in inventory["files"]], ["bin/a.py", "ext/b.tgz"])
        self.assertEqual(inventory["counts"],
                         {"total": 2, "package_contained": 1, "external_refs": 1})
        self.assertEqual(inventory["base_inventory_sha256"],
                         ri.build_inventory(_manifest())["inventory_sha256"])
        self.assertEqual(inventory["inventory_sha256"], ri.inventory_hash(inventory))
        health = _health()
        for record in inventory["files"]:
            evidence = record["evidence"]
            self.assertEqual(evidence[composer.GATE_HOST_HEALTH]["snapshot_sha256"],
                             health["snapshot_sha256"])
            self.assertEqual(evidence[composer.GATE_HOST_HEALTH]["status"], hh.STATUS_OK)
            self.assertEqual(evidence[composer.GATE_DROPIN_GUARD]["verdict"], dg.VERDICT_PASS)
            self.assertFalse(evidence[composer.GATE_DROPIN_GUARD]["systemctl_executed"])

    def test_N3_report_hash_recomputable_and_functional_helpers(self):
        report = _assess()
        self.assertEqual(report["readiness_sha256"], gate.readiness_hash(report))
        self.assertEqual(gate.unmet_requirements(report), [])
        exported = gate.export_json(report)
        self.assertEqual(exported, json.dumps(report, sort_keys=True, separators=(",", ":")))
        self.assertEqual(gate.readiness_hash(json.loads(exported)), report["readiness_sha256"])
        self.assertIn("PRODUCT:F01", report["source_refs"])
        self.assertIn("PRODUCT:F02", report["source_refs"])

    def test_N4_gate_metadata_records_receipt_and_evidence(self):
        report = _assess()
        health_gate = report["gates"][gate.GATE_HOST_HEALTH]
        self.assertEqual(health_gate["receipt"]["schema"], gate.HOST_HEALTH_RECEIPT_SCHEMA)
        self.assertEqual(health_gate["receipt"]["received_at"], RECEIPT_AT)
        self.assertAlmostEqual(health_gate["receipt"]["received_age_s"], EVAL_NOW - RECEIPT_AT)
        self.assertEqual(health_gate["receipt"]["observed_at"], SNAP_NOW)
        self.assertEqual(health_gate["receipt"]["snapshot_sha256"], _health()["snapshot_sha256"])
        guard_gate = report["gates"][gate.GATE_DROPIN_GUARD]
        self.assertEqual(guard_gate["evidence"]["schema"], gate.DROPIN_GUARD_EVIDENCE_SCHEMA)
        self.assertEqual(guard_gate["evidence"]["observed_at"], GUARD_AT)
        self.assertAlmostEqual(guard_gate["evidence"]["age_s"], EVAL_NOW - GUARD_AT)
        self.assertEqual(guard_gate["evidence"]["verdict"], dg.VERDICT_PASS)
        self.assertTrue(report["integration"]["host_health_receipt_present"])
        self.assertTrue(report["integration"]["dropin_guard_evidence_present"])

    def test_N5_evidence_builders_accept_real_report_object(self):
        report_obj = _guard_report_object()
        evidence = gate.build_dropin_guard_evidence(report_obj, observed_at=GUARD_AT)
        self.assertEqual(evidence["report"], report_obj.to_payload())
        integrated = _assess(dropin_guard_evidence=evidence)
        self.assertTrue(integrated["ready"])

    def test_N6_single_point_frontier_and_empty_manifest_ready(self):
        report = _assess(frontier_report=_frontier_single())
        self.assertTrue(report["ready"])
        empty = gate.assess_release_readiness(
            _manifest(files=[]),
            now=EVAL_NOW,
            frontier_report=_frontier(),
            host_health_receipt=_receipt(),
            dropin_guard_evidence=_evidence(),
        )
        self.assertTrue(empty["ready"])
        self.assertEqual(empty["inventory"]["files"], [])


# ---------------------------------------------------------------------------
# N -- combined fail-closed on any degraded integrated module
# ---------------------------------------------------------------------------
class FailClosedTests(unittest.TestCase):
    def test_N7_inadmissible_frontier_blocks(self):
        report = _assess(frontier_report=_frontier_none())
        self.assertFalse(report["ready"])
        self.assertFalse(gate.is_release_ready(report))
        self.assertEqual(report["status"], gate.STATUS_BLOCKED)
        self.assertEqual(report["blocking_gates"], [composer.GATE_CONTEXT_BUDGET])
        self.assertEqual(report["gates"][composer.GATE_CONTEXT_BUDGET]["reason"],
                         composer.REASON_FRONTIER_NOT_ADMISSIBLE)

    def test_N8_degraded_host_health_blocks(self):
        degraded_snapshot = _health(disk_free_bytes=50_000_000)  # ~95% used -> breach
        receipt = gate.build_host_health_receipt(degraded_snapshot, received_at=RECEIPT_AT)
        report = _assess(host_health_receipt=receipt)
        self.assertFalse(report["ready"])
        self.assertIn(composer.GATE_HOST_HEALTH, report["blocking_gates"])
        self.assertEqual(report["gates"][composer.GATE_HOST_HEALTH]["reason"],
                         composer.REASON_HEALTH_THRESHOLD_BREACH)

    def test_N9_unknown_host_health_blocks(self):
        receipt = gate.build_host_health_receipt(_health_unknown(), received_at=RECEIPT_AT)
        report = _assess(host_health_receipt=receipt)
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"][composer.GATE_HOST_HEALTH]["reason"],
                         composer.REASON_HEALTH_UNKNOWN)

    def test_N10_guard_drift_blocks_even_with_valid_evidence(self):
        for payload, verdict in (
            (_guard_payload(BLOCK_UNIT), dg.VERDICT_BLOCK),
            (_guard_payload(WARN_UNIT, allowed_units={"ok.service"}), dg.VERDICT_WARN),
            (_guard_payload(BROKEN_UNIT), dg.VERDICT_REJECT),
        ):
            report = _assess(dropin_guard_evidence=_evidence(payload))
            self.assertFalse(report["ready"], verdict)
            self.assertEqual(report["blocking_gates"], [composer.GATE_DROPIN_GUARD])
            self.assertEqual(report["gates"][composer.GATE_DROPIN_GUARD]["reason"],
                             composer.REASON_GUARD_DRIFT)
            self.assertEqual(report["gates"][composer.GATE_DROPIN_GUARD]["verdict"], verdict)

    def test_N11_multiple_degraded_modules_all_listed(self):
        report = _assess(
            frontier_report=_frontier_none(),
            host_health_receipt=None,
            dropin_guard_evidence=_evidence(_guard_payload(BLOCK_UNIT)),
        )
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_gates"], list(gate.GATES))
        reasons = gate.unmet_requirements(report)
        self.assertIn(f"{gate.GATE_HOST_HEALTH}:{gate.REASON_MISSING_HEALTH_RECEIPT}", reasons)
        self.assertIn(f"{gate.GATE_DROPIN_GUARD}:{composer.REASON_GUARD_DRIFT}", reasons)


# ---------------------------------------------------------------------------
# C -- determinism
# ---------------------------------------------------------------------------
class DeterminismTests(unittest.TestCase):
    def test_C1_repeated_runs_identical(self):
        first = _assess()
        second = _assess()
        self.assertEqual(gate.export_json(first), gate.export_json(second))
        self.assertEqual(first["readiness_sha256"], second["readiness_sha256"])
        self.assertEqual(first, second)

    def test_C2_manifest_order_independent(self):
        files = [
            {"path": "ext/b.tgz", "sha256": ri.digest(_ART_B), "size": len(_ART_B),
             "containment": "external-ref"},
            {"path": "bin/a.py", "sha256": ri.digest(_ART_A), "size": len(_ART_A),
             "containment": "package-contained"},
        ]
        reversed_report = gate.assess_release_readiness(
            _manifest(files=files),
            now=EVAL_NOW,
            frontier_report=_frontier(),
            host_health_receipt=_receipt(),
            dropin_guard_evidence=_evidence(),
        )
        self.assertEqual(gate.export_json(reversed_report), gate.export_json(_assess()))

    def test_C3_degraded_input_changes_hash(self):
        ready = _assess()
        blocked = _assess(host_health_receipt=None)
        self.assertNotEqual(ready["readiness_sha256"], blocked["readiness_sha256"])

    def test_C4_naive_utc_clock_advances_staleness_only(self):
        later = _assess(now=EVAL_NOW + 10.0)
        self.assertTrue(later["ready"])
        self.assertNotEqual(later["readiness_sha256"], _assess()["readiness_sha256"])


# ---------------------------------------------------------------------------
# X -- negative acceptance: missing host health telemetry receipt
# ---------------------------------------------------------------------------
class MissingHealthReceiptTests(unittest.TestCase):
    def test_X1_no_receipt_blocks_fail_closed(self):
        report = _assess(host_health_receipt=None)
        self.assertFalse(report["ready"])
        gate_rec = report["gates"][gate.GATE_HOST_HEALTH]
        self.assertFalse(gate_rec["passed"])
        self.assertEqual(gate_rec["reason"], gate.REASON_MISSING_HEALTH_RECEIPT)
        self.assertEqual(gate_rec["receipt"]["schema"], None)
        self.assertFalse(report["integration"]["host_health_receipt_present"])
        self.assertEqual(report["blocking_gates"], [gate.GATE_HOST_HEALTH])

    def test_X2_bare_snapshot_is_not_a_receipt(self):
        report = _assess(host_health_receipt=_health())
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"][gate.GATE_HOST_HEALTH]["reason"],
                         gate.REASON_INVALID_HEALTH_RECEIPT)

    def test_X3_non_mapping_receipt_is_invalid(self):
        for bad in ("receipt", 42, [], True):
            report = _assess(host_health_receipt=bad)
            self.assertFalse(report["ready"])
            self.assertEqual(report["gates"][gate.GATE_HOST_HEALTH]["reason"],
                             gate.REASON_INVALID_HEALTH_RECEIPT)

    def test_X4_snapshot_cannot_leak_to_composer_on_invalid_receipt(self):
        receipt = _receipt()
        receipt["received_at"] = RECEIPT_AT + 1.0  # breaks receipt digest
        report = _assess(host_health_receipt=receipt)
        self.assertFalse(report["ready"])
        gate_rec = report["gates"][gate.GATE_HOST_HEALTH]
        self.assertEqual(gate_rec["reason"], gate.REASON_INVALID_HEALTH_RECEIPT)
        # composer underlying evidence was withheld (missing), never the forged snapshot
        self.assertEqual(gate_rec.get("evidence_reason"), composer.REASON_MISSING_EVIDENCE)
        self.assertIsNone(gate_rec.get("snapshot_sha256"))


class InvalidHealthReceiptTests(unittest.TestCase):
    def _mutated(self, mutate):
        receipt = json.loads(json.dumps(_receipt()))
        mutate(receipt)
        return receipt

    def test_X5_wrong_schema(self):
        receipt = self._mutated(lambda r: r.__setitem__("schema", "other/1"))
        report = _assess(host_health_receipt=receipt)
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"][gate.GATE_HOST_HEALTH]["reason"],
                         gate.REASON_INVALID_HEALTH_RECEIPT)

    def test_X6_non_finite_received_at(self):
        for bad in ("123", float("nan"), float("inf"), True, None):
            receipt = self._mutated(lambda r: r.__setitem__("received_at", bad))
            report = _assess(host_health_receipt=receipt)
            self.assertFalse(report["ready"])
            self.assertEqual(report["gates"][gate.GATE_HOST_HEALTH]["reason"],
                             gate.REASON_INVALID_HEALTH_RECEIPT)

    def test_X7_snapshot_not_mapping(self):
        receipt = self._mutated(lambda r: r.__setitem__("snapshot", "nope"))
        report = _assess(host_health_receipt=receipt)
        self.assertEqual(report["gates"][gate.GATE_HOST_HEALTH]["reason"],
                         gate.REASON_INVALID_HEALTH_RECEIPT)

    def test_X8_tampered_snapshot_sha(self):
        receipt = self._mutated(lambda r: r["snapshot"].__setitem__("snapshot_sha256", "0" * 64))
        report = _assess(host_health_receipt=receipt)
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"][gate.GATE_HOST_HEALTH]["reason"],
                         gate.REASON_INVALID_HEALTH_RECEIPT)

    def test_X9_tampered_receipt_sha_after_snapshot_edit(self):
        receipt = self._mutated(lambda r: r["snapshot"].__setitem__("status", hh.STATUS_UNKNOWN))
        report = _assess(host_health_receipt=receipt)
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"][gate.GATE_HOST_HEALTH]["reason"],
                         gate.REASON_INVALID_HEALTH_RECEIPT)

    def test_X10_observed_at_after_received_at_refused(self):
        receipt = _receipt()
        # Rebuild a snapshot whose observed_at is in the future of receipt
        future_snap = hh.build_snapshot(_readings(), now=SNAP_NOW + 100.0, source="unit-test")
        forged = gate.build_host_health_receipt(future_snap, received_at=RECEIPT_AT)
        report = _assess(host_health_receipt=forged, now=SNAP_NOW + 200.0)
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"][gate.GATE_HOST_HEALTH]["reason"],
                         gate.REASON_INVALID_HEALTH_RECEIPT)
        self.assertTrue(receipt["schema"])  # original still valid shape

    def test_X11_missing_snapshot_sha_refused(self):
        receipt = self._mutated(lambda r: r["snapshot"].pop("snapshot_sha256"))
        report = _assess(host_health_receipt=receipt)
        self.assertEqual(report["gates"][gate.GATE_HOST_HEALTH]["reason"],
                         gate.REASON_INVALID_HEALTH_RECEIPT)


class StaleHealthReceiptTests(unittest.TestCase):
    def test_X12_stale_receipt_blocks(self):
        report = _assess(now=EVAL_NOW + 901.0)
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"][gate.GATE_HOST_HEALTH]["reason"],
                         gate.REASON_STALE_HEALTH_RECEIPT)

    def test_X13_future_receipt_blocks(self):
        report = _assess(now=SNAP_NOW - 1.0)
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"][gate.GATE_HOST_HEALTH]["reason"],
                         gate.REASON_FUTURE_HEALTH_RECEIPT)

    def test_M1_exact_max_age_boundary_passes(self):
        boundary_now = RECEIPT_AT + gate.DEFAULT_MAX_HEALTH_RECEIPT_AGE_S
        report = gate.assess_release_readiness(
            _manifest(), now=boundary_now,
            frontier_report=_frontier(), host_health_receipt=_receipt(),
            dropin_guard_evidence=_evidence(observed_at=boundary_now),
        )
        self.assertTrue(report["ready"])
        self.assertAlmostEqual(
            report["gates"][gate.GATE_HOST_HEALTH]["receipt"]["received_age_s"],
            gate.DEFAULT_MAX_HEALTH_RECEIPT_AGE_S,
        )

    def test_M2_custom_max_age_respected(self):
        # age is 60s; max_age 59 -> stale; max_age 60 -> fresh
        stale = _assess(max_health_receipt_age_s=59.0)
        self.assertFalse(stale["ready"])
        self.assertEqual(stale["gates"][gate.GATE_HOST_HEALTH]["reason"],
                         gate.REASON_STALE_HEALTH_RECEIPT)
        fresh = _assess(max_health_receipt_age_s=60.0)
        self.assertTrue(fresh["ready"])

    def test_M3_zero_max_age_requires_identical_clock(self):
        receipt = _receipt(received_at=SNAP_NOW)
        fresh_guard = _evidence(observed_at=SNAP_NOW)
        same = _assess(now=SNAP_NOW, max_health_receipt_age_s=0.0,
                       host_health_receipt=receipt, dropin_guard_evidence=fresh_guard)
        self.assertTrue(same["ready"])
        one_second = _assess(now=SNAP_NOW + 1.0, max_health_receipt_age_s=0.0,
                             host_health_receipt=receipt, dropin_guard_evidence=fresh_guard)
        self.assertFalse(one_second["ready"])
        self.assertEqual(one_second["gates"][gate.GATE_HOST_HEALTH]["reason"],
                         gate.REASON_STALE_HEALTH_RECEIPT)


# ---------------------------------------------------------------------------
# X -- negative acceptance: stale or invalid systemd dropin guard evidence
# ---------------------------------------------------------------------------
class GuardEvidenceValidationTests(unittest.TestCase):
    def _mutated(self, mutate):
        evidence = json.loads(json.dumps(_evidence()))
        mutate(evidence)
        return evidence

    def test_X14_missing_guard_evidence_blocks(self):
        report = _assess(dropin_guard_evidence=None)
        self.assertFalse(report["ready"])
        gate_rec = report["gates"][gate.GATE_DROPIN_GUARD]
        self.assertEqual(gate_rec["reason"], gate.REASON_MISSING_DROPIN_GUARD_EVIDENCE)
        self.assertEqual(gate_rec["evidence"]["schema"], None)
        self.assertFalse(report["integration"]["dropin_guard_evidence_present"])

    def test_X15_bare_guard_payload_is_not_evidence(self):
        report = _assess(dropin_guard_evidence=_guard_payload())
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"][gate.GATE_DROPIN_GUARD]["reason"],
                         gate.REASON_INVALID_DROPIN_GUARD_EVIDENCE)

    def test_X16_stale_guard_evidence_blocks(self):
        report = _assess(now=EVAL_NOW + 400.0)  # age > 300
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"][gate.GATE_DROPIN_GUARD]["reason"],
                         gate.REASON_STALE_DROPIN_GUARD_EVIDENCE)

    def test_X17_future_guard_evidence_blocks(self):
        future = _evidence(observed_at=EVAL_NOW + 5.0)
        report = _assess(dropin_guard_evidence=future)
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"][gate.GATE_DROPIN_GUARD]["reason"],
                         gate.REASON_FUTURE_DROPIN_GUARD_EVIDENCE)

    def test_M4_exact_guard_max_age_boundary_passes(self):
        boundary_now = GUARD_AT + gate.DEFAULT_MAX_DROPIN_GUARD_AGE_S
        report = gate.assess_release_readiness(
            _manifest(), now=boundary_now,
            frontier_report=_frontier(),
            host_health_receipt=_receipt(received_at=boundary_now),
            dropin_guard_evidence=_evidence(),
        )
        self.assertTrue(report["ready"])
        self.assertAlmostEqual(report["gates"][gate.GATE_DROPIN_GUARD]["evidence"]["age_s"],
                               gate.DEFAULT_MAX_DROPIN_GUARD_AGE_S)
        one_past = gate.assess_release_readiness(
            _manifest(), now=boundary_now + 1e-6,
            frontier_report=_frontier(),
            host_health_receipt=_receipt(received_at=boundary_now + 1e-6),
            dropin_guard_evidence=_evidence(),
        )
        self.assertFalse(one_past["ready"])
        self.assertEqual(one_past["gates"][gate.GATE_DROPIN_GUARD]["reason"],
                         gate.REASON_STALE_DROPIN_GUARD_EVIDENCE)

    def test_X18_wrong_evidence_schema(self):
        evidence = self._mutated(lambda e: e.__setitem__("schema", "other/1"))
        report = _assess(dropin_guard_evidence=evidence)
        self.assertEqual(report["gates"][gate.GATE_DROPIN_GUARD]["reason"],
                         gate.REASON_INVALID_DROPIN_GUARD_EVIDENCE)

    def test_X19_non_mapping_guard_evidence(self):
        for bad in ("evidence", 7, [], True):
            report = _assess(dropin_guard_evidence=bad)
            self.assertFalse(report["ready"])
            self.assertEqual(report["gates"][gate.GATE_DROPIN_GUARD]["reason"],
                             gate.REASON_INVALID_DROPIN_GUARD_EVIDENCE)

    def test_X20_tampered_evidence_digest(self):
        evidence = self._mutated(lambda e: e.__setitem__("evidence_sha256", "0" * 64))
        report = _assess(dropin_guard_evidence=evidence)
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"][gate.GATE_DROPIN_GUARD]["reason"],
                         gate.REASON_INVALID_DROPIN_GUARD_EVIDENCE)

    def test_X21_forged_pass_over_block_finding_refused(self):
        # Build a real drift report, then claim PASS while carrying findings.
        real = _evidence(_guard_payload(BLOCK_UNIT))
        tampered = dict(real)
        tampered_report = json.loads(json.dumps(real["report"]))
        tampered_report["verdict"] = dg.VERDICT_PASS
        payload = {
            "schema": tampered["schema"],
            "observed_at": tampered["observed_at"],
            "report": tampered_report,
        }
        tampered["report"] = tampered_report
        tampered["evidence_sha256"] = gate.digest(gate.canonical(payload).encode("utf-8"))
        report = _assess(dropin_guard_evidence=tampered)
        self.assertFalse(report["ready"])
        gate_rec = report["gates"][gate.GATE_DROPIN_GUARD]
        self.assertEqual(gate_rec["reason"], gate.REASON_INVALID_DROPIN_GUARD_EVIDENCE)
        self.assertIn("contradicts content", gate_rec["detail"])

    def test_X22_forged_pass_over_rejection_refused(self):
        real = _evidence(_guard_payload(BROKEN_UNIT))
        forged_report = json.loads(json.dumps(real["report"]))
        forged_report["verdict"] = dg.VERDICT_PASS
        payload = {"schema": real["schema"], "observed_at": real["observed_at"],
                   "report": forged_report}
        forged = {
            "schema": real["schema"],
            "observed_at": real["observed_at"],
            "report": forged_report,
            "evidence_sha256": gate.digest(gate.canonical(payload).encode("utf-8")),
        }
        report = _assess(dropin_guard_evidence=forged)
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"][gate.GATE_DROPIN_GUARD]["reason"],
                         gate.REASON_INVALID_DROPIN_GUARD_EVIDENCE)

    def test_X23_inconsistent_counts_refused_even_with_valid_digest(self):
        evidence = _evidence()
        forged_report = json.loads(json.dumps(evidence["report"]))
        forged_report["counts"]["units"] = 99
        payload = {"schema": evidence["schema"], "observed_at": evidence["observed_at"],
                   "report": forged_report}
        forged = {
            "schema": evidence["schema"],
            "observed_at": evidence["observed_at"],
            "report": forged_report,
            "evidence_sha256": gate.digest(gate.canonical(payload).encode("utf-8")),
        }
        report = _assess(dropin_guard_evidence=forged)
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"][gate.GATE_DROPIN_GUARD]["reason"],
                         gate.REASON_INVALID_DROPIN_GUARD_EVIDENCE)
        self.assertIn("counts", report["gates"][gate.GATE_DROPIN_GUARD]["detail"])

    def test_X24_systemctl_executed_true_refused(self):
        evidence = _evidence()
        forged_report = json.loads(json.dumps(evidence["report"]))
        forged_report["systemctl_executed"] = True
        payload = {"schema": evidence["schema"], "observed_at": evidence["observed_at"],
                   "report": forged_report}
        forged = {
            "schema": evidence["schema"],
            "observed_at": evidence["observed_at"],
            "report": forged_report,
            "evidence_sha256": gate.digest(gate.canonical(payload).encode("utf-8")),
        }
        report = _assess(dropin_guard_evidence=forged)
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"][gate.GATE_DROPIN_GUARD]["reason"],
                         gate.REASON_INVALID_DROPIN_GUARD_EVIDENCE)
        self.assertIn("systemctl_executed", report["gates"][gate.GATE_DROPIN_GUARD]["detail"])

    def test_X25_wrong_guard_schema_refused(self):
        evidence = _evidence()
        forged_report = json.loads(json.dumps(evidence["report"]))
        forged_report["schema"] = "jarvis.fake/1"
        payload = {"schema": evidence["schema"], "observed_at": evidence["observed_at"],
                   "report": forged_report}
        forged = {
            "schema": evidence["schema"],
            "observed_at": evidence["observed_at"],
            "report": forged_report,
            "evidence_sha256": gate.digest(gate.canonical(payload).encode("utf-8")),
        }
        report = _assess(dropin_guard_evidence=forged)
        self.assertFalse(report["ready"])
        self.assertEqual(report["gates"][gate.GATE_DROPIN_GUARD]["reason"],
                         gate.REASON_INVALID_DROPIN_GUARD_EVIDENCE)

    def test_X26_unknown_verdict_refused(self):
        evidence = _evidence()
        forged_report = json.loads(json.dumps(evidence["report"]))
        forged_report["verdict"] = "MAYBE"
        payload = {"schema": evidence["schema"], "observed_at": evidence["observed_at"],
                   "report": forged_report}
        forged = {
            "schema": evidence["schema"],
            "observed_at": evidence["observed_at"],
            "report": forged_report,
            "evidence_sha256": gate.digest(gate.canonical(payload).encode("utf-8")),
        }
        report = _assess(dropin_guard_evidence=forged)
        self.assertEqual(report["gates"][gate.GATE_DROPIN_GUARD]["reason"],
                         gate.REASON_INVALID_DROPIN_GUARD_EVIDENCE)

    def test_X27_tampered_guard_report_never_reaches_composer(self):
        evidence = self._mutated(lambda e: e["report"].__setitem__("verdict", dg.VERDICT_BLOCK))
        report = _assess(dropin_guard_evidence=evidence)
        gate_rec = report["gates"][gate.GATE_DROPIN_GUARD]
        self.assertEqual(gate_rec["reason"], gate.REASON_INVALID_DROPIN_GUARD_EVIDENCE)
        self.assertEqual(gate_rec.get("evidence_reason"), composer.REASON_MISSING_EVIDENCE)


# ---------------------------------------------------------------------------
# M / X -- structural refusals and errors
# ---------------------------------------------------------------------------
class StructuralTests(unittest.TestCase):
    def test_M5_invalid_clock_refused(self):
        for bad in (None, "now", True, float("nan"), float("inf")):
            with self.assertRaises(gate.IntegrationGateError) as ctx:
                _assess(now=bad)
            self.assertEqual(ctx.exception.reason, gate.ERROR_INVALID_CLOCK)

    def test_M6_invalid_max_age_refused(self):
        for key in ("max_health_receipt_age_s", "max_dropin_guard_age_s"):
            for bad in (-1.0, "60", True, float("nan"), None):
                with self.assertRaises(gate.IntegrationGateError) as ctx:
                    _assess(**{key: bad})
                self.assertEqual(ctx.exception.reason, gate.ERROR_INVALID_MAX_AGE)

    def test_X28_invalid_manifest_propagates_inventory_error(self):
        with self.assertRaises(composer.ReadinessInputError) as ctx:
            gate.assess_release_readiness(
                "not-a-manifest", now=EVAL_NOW,
                frontier_report=_frontier(), host_health_receipt=_receipt(),
                dropin_guard_evidence=_evidence(),
            )
        self.assertEqual(ctx.exception.reason, composer.ERROR_INVALID_MANIFEST)
        with self.assertRaises(ri.InventoryError):
            gate.assess_release_readiness(
                {"source_version": "v", "files": [{"path": "/abs", "sha256": "a" * 64, "size": 1}]},
                now=EVAL_NOW, frontier_report=_frontier(),
                host_health_receipt=_receipt(), dropin_guard_evidence=_evidence(),
            )

    def test_X29_builder_refusals(self):
        with self.assertRaises(gate.IntegrationGateError) as ctx:
            gate.build_host_health_receipt("not-a-snapshot", received_at=RECEIPT_AT)
        self.assertEqual(ctx.exception.reason, gate.REASON_INVALID_HEALTH_RECEIPT)
        with self.assertRaises(gate.IntegrationGateError):
            gate.build_host_health_receipt(_health(), received_at=float("nan"))
        with self.assertRaises(gate.IntegrationGateError) as ctx:
            gate.build_dropin_guard_evidence("not-a-report", observed_at=GUARD_AT)
        self.assertEqual(ctx.exception.reason, gate.REASON_INVALID_DROPIN_GUARD_EVIDENCE)
        with self.assertRaises(gate.IntegrationGateError):
            gate.build_dropin_guard_evidence(_guard_payload(), observed_at=float("inf"))

    def test_X30_is_release_ready_requires_clean_report(self):
        self.assertFalse(gate.is_release_ready({}))
        self.assertFalse(gate.is_release_ready({"ready": True, "status": gate.STATUS_BLOCKED,
                                                "blocking_gates": []}))
        self.assertFalse(gate.is_release_ready({"ready": True, "status": gate.STATUS_READY,
                                                "blocking_gates": [gate.GATE_HOST_HEALTH]}))
        self.assertEqual(gate.unmet_requirements({}), ["NO_GATES"])
        self.assertEqual(gate.unmet_requirements({"gates": {composer.GATE_HOST_HEALTH: {"passed": False}}}),
                         [f"{composer.GATE_HOST_HEALTH}:FAILED"])


if __name__ == "__main__":
    unittest.main()
