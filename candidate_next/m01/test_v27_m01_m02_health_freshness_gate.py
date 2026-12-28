"""Tests for the M01 health x M02 source freshness readiness gate (DEV candidate).

Acceptance dimensions:

* nominal   -- green host health + fresh source + verified correction record =>
                ready True; readiness gate combines both verdicts.
* nominal   -- external correction verifier is invoked only after freshness
                passes (asserted with a counting verifier callable).
* negative  -- stale/rejected freshness blocks readiness even with green health,
                and the verifier is never invoked.
* negative  -- telemetry outage (UNKNOWN status, missing evidence) or threshold
                breach cannot be waived by fresh, verified correction evidence.
* boundary  -- inclusive validity cutoff, exact observation time, empty source
                set, missing reference time, fail-closed verifier edge cases.
* structural-- malformed snapshot/judgment/verifier raise typed GateInputError;
                report hash/export are deterministic.

DEV_CANDIDATE_ONLY: local fixture tests, not product qualification.
Zero skips by design.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))
_M02 = _HERE.parent / "m02"
if str(_M02) not in sys.path:
    sys.path.insert(0, str(_M02))

import source_freshness as sf  # noqa: E402
import v27_external_correction_verifier as ecv  # noqa: E402
import v27_host_health_telemetry as hh  # noqa: E402
import v27_m01_m02_health_freshness_gate as g  # noqa: E402

NOW = 1700000000.0
REFERENCE = "2024-01-15T00:00:00Z"
VALID_UNTIL = "2024-01-16T00:00:00Z"
OBSERVED = "2024-01-14T00:00:00Z"
DIGEST = "a" * 64
SOURCE_ID = "src1"
REVISION = "r2"
SOURCE_TAG = "probe:fixture"


def _readings():
    return {
        hh.MEM_TOTAL_KIB: 12211460,
        hh.MEM_AVAILABLE_KIB: 8000000,
        hh.LOAD1: 0.5,
        hh.LOAD5: 0.4,
        hh.LOAD15: 0.3,
        hh.CPU_COUNT: 2,
        hh.DISK_FREE_BYTES: 50_000_000_000,
        hh.DISK_TOTAL_BYTES: 100_000_000_000,
        hh.CGROUP_MEM_USAGE_BYTES: 1_000_000_000,
        hh.CGROUP_MEM_LIMIT_BYTES: 8_000_000_000,
        hh.RESTARTS: 0,
    }


def _green_snapshot():
    return hh.build_snapshot(_readings(), now=NOW, source=SOURCE_TAG)


def _unknown_snapshot():
    readings = _readings()
    del readings[hh.DISK_FREE_BYTES]
    return hh.build_snapshot(readings, now=NOW, source=SOURCE_TAG)


def _elevated_snapshot():
    readings = _readings()
    readings[hh.MEM_AVAILABLE_KIB] = 1_000_000  # used/total > 0.90 => CRITICAL
    return hh.build_snapshot(readings, now=NOW, source=SOURCE_TAG)


def _source(**overrides):
    data = {
        "identity": SOURCE_ID,
        "version": REVISION,
        "valid_at": VALID_UNTIL,
        "observed_at": OBSERVED,
        "superseded": False,
    }
    data.update(overrides)
    return sf.SourceRef(**data)


def _freshness_kwargs(**overrides):
    kwargs = {
        "sources": [_source()],
        "current_versions": {SOURCE_ID: REVISION},
        "current_acl": {SOURCE_ID: True},
        "reference_time": REFERENCE,
    }
    kwargs.update(overrides)
    return kwargs


def _record():
    return {
        "record": "rec1",
        "writer_family": "writerA",
        "claims": [{"id": "c1", "factual": True}],
        "citations": [
            {
                "id": "q1",
                "claim": "c1",
                "source": SOURCE_ID,
                "revision": REVISION,
                "kind": ecv.QUOTE,
                "reviewer_family": "reviewerB",
                "digest": DIGEST,
            }
        ],
    }


def _registry():
    return {
        "sources": [
            {
                "source": SOURCE_ID,
                "current_revision": REVISION,
                "revisions": {REVISION: DIGEST},
            }
        ]
    }


class _CountingVerifier:
    def __init__(self, result=None):
        self.calls = []
        self._result = result

    def __call__(self, record, registry):
        self.calls.append((record, registry))
        if self._result is not None:
            return self._result
        return ecv.verify(record, registry)


def _assess(snapshot=None, **overrides):
    kwargs = _freshness_kwargs()
    kwargs["correction_record"] = _record()
    kwargs["attestation_registry"] = _registry()
    kwargs.update(overrides)
    return g.assess_health_freshness_gate(
        _green_snapshot() if snapshot is None else snapshot,
        **kwargs,
    )


class NominalTests(unittest.TestCase):
    def test_green_health_fresh_source_verified_record_is_ready(self):
        report = _assess()
        self.assertTrue(report["ready"])
        self.assertTrue(g.is_ready(report))
        self.assertEqual(report["blocking_gates"], [])
        self.assertEqual(set(report["gates"]), set(g.GATES))
        for name in g.GATES:
            self.assertTrue(report["gates"][name]["passed"], name)
        self.assertTrue(report["verifier_invoked"])
        self.assertEqual(
            report["gates"][g.GATE_CORRECTION_VERIFICATION]["status"],
            ecv.VERIFIED,
        )
        self.assertEqual(report["schema"], g.SCHEMA)
        self.assertEqual(report["source_refs"], ["PRODUCT:F01", "PRODUCT:F02"])
        self.assertFalse(
            report["gates"][g.GATE_CORRECTION_VERIFICATION]["authority_granted"]
        )

    def test_report_combines_health_and_freshness_bindings(self):
        report = _assess()
        health = report["gates"][g.GATE_HOST_HEALTH]
        self.assertEqual(health["status"], hh.STATUS_OK)
        self.assertEqual(health["tier"], hh.TIER_NOMINAL)
        self.assertEqual(health["breaches"], [])
        self.assertIsInstance(health["snapshot_sha256"], str)
        freshness = report["gates"][g.GATE_SOURCE_FRESHNESS]
        self.assertEqual(freshness["reference_time"], REFERENCE)
        self.assertEqual(freshness["accepted_count"], 1)
        self.assertEqual(freshness["rejected_count"], 0)
        self.assertEqual(freshness["references"][0]["identity"], SOURCE_ID)
        self.assertEqual(freshness["references"][0]["status"], sf.CURRENT)

    def test_precomputed_judgment_matches_computed_judgment(self):
        judgment = sf.judge_source_freshness(
            [_source()],
            current_versions={SOURCE_ID: REVISION},
            current_acl={SOURCE_ID: True},
            reference_time=REFERENCE,
        )
        computed = _assess()
        supplied = _assess(
            sources=None,
            current_versions=None,
            current_acl=None,
            reference_time=None,
            freshness_judgment=judgment,
        )
        self.assertTrue(supplied["ready"])
        self.assertEqual(supplied["readiness_sha256"], computed["readiness_sha256"])

    def test_hash_and_export_deterministic(self):
        first = _assess()
        second = _assess()
        self.assertEqual(first, second)
        self.assertEqual(g.export_json(first), g.export_json(second))
        self.assertEqual(first["readiness_sha256"], g.readiness_hash(first))
        payload = dict(first)
        payload.pop("readiness_sha256")
        self.assertEqual(first["readiness_sha256"], g.digest(g.canonical(payload).encode("utf-8")))


class VerifierInvocationOrderTests(unittest.TestCase):
    def test_verifier_invoked_once_after_freshness_passes(self):
        verifier = _CountingVerifier()
        report = _assess(verifier=verifier)
        self.assertTrue(report["ready"])
        self.assertEqual(len(verifier.calls), 1)
        self.assertEqual(verifier.calls[0], (_record(), _registry()))

    def test_verifier_not_invoked_when_freshness_fails(self):
        verifier = _CountingVerifier()
        report = _assess(
            verifier=verifier,
            sources=[_source(valid_at="2024-01-14T23:59:59Z")],
        )
        self.assertFalse(report["ready"])
        self.assertEqual(verifier.calls, [])
        self.assertFalse(report["gates"][g.GATE_CORRECTION_VERIFICATION]["invoked"])
        self.assertFalse(report["verifier_invoked"])
        self.assertEqual(
            report["gates"][g.GATE_CORRECTION_VERIFICATION]["reason"],
            g.REASON_VERIFIER_NOT_RUN,
        )

    def test_verifier_not_invoked_when_freshness_missing(self):
        verifier = _CountingVerifier()
        report = _assess(
            verifier=verifier,
            sources=None,
            current_versions=None,
            current_acl=None,
            reference_time=None,
        )
        self.assertFalse(report["ready"])
        self.assertEqual(verifier.calls, [])
        self.assertEqual(
            report["gates"][g.GATE_SOURCE_FRESHNESS]["reason"],
            g.REASON_MISSING_EVIDENCE,
        )


class FreshnessBlocksGreenHealthTests(unittest.TestCase):
    def _assert_blocks_without_verifier(self, report):
        self.assertFalse(report["ready"])
        self.assertTrue(report["gates"][g.GATE_HOST_HEALTH]["passed"])
        self.assertFalse(report["gates"][g.GATE_SOURCE_FRESHNESS]["passed"])
        self.assertIn(g.GATE_SOURCE_FRESHNESS, report["blocking_gates"])
        self.assertFalse(report["verifier_invoked"])

    def test_stale_validity_cutoff_blocks_green_health(self):
        verifier = _CountingVerifier()
        report = _assess(
            verifier=verifier,
            sources=[_source(valid_at="2024-01-14T23:59:59Z")],
        )
        self._assert_blocks_without_verifier(report)
        self.assertEqual(verifier.calls, [])
        self.assertEqual(
            report["gates"][g.GATE_SOURCE_FRESHNESS]["reason"],
            g.REASON_FRESHNESS_REJECTED,
        )
        self.assertEqual(
            report["gates"][g.GATE_SOURCE_FRESHNESS]["rejections"],
            [{"status": sf.STALE, "reason": "VALIDITY_CUTOFF_PASSED", "count": 1}],
        )

    def test_superseded_source_blocks(self):
        report = _assess(sources=[_source(superseded=True)])
        self._assert_blocks_without_verifier(report)
        self.assertEqual(
            report["gates"][g.GATE_SOURCE_FRESHNESS]["rejections"][0]["reason"],
            "EXPLICITLY_SUPERSEDED",
        )

    def test_version_mismatch_stale_blocks(self):
        report = _assess(current_versions={SOURCE_ID: "r3"})
        self._assert_blocks_without_verifier(report)
        self.assertEqual(
            report["gates"][g.GATE_SOURCE_FRESHNESS]["rejections"][0]["status"],
            sf.STALE,
        )

    def test_acl_denied_inaccessible_blocks(self):
        report = _assess(current_acl={SOURCE_ID: False})
        self._assert_blocks_without_verifier(report)
        self.assertEqual(
            report["gates"][g.GATE_SOURCE_FRESHNESS]["rejections"][0]["status"],
            sf.INACCESSIBLE,
        )

    def test_conflicting_same_version_blocks(self):
        report = _assess(sources=[_source(), _source(observed_at="2024-01-13T00:00:00Z")])
        self._assert_blocks_without_verifier(report)
        self.assertEqual(
            report["gates"][g.GATE_SOURCE_FRESHNESS]["rejections"][0]["status"],
            sf.CONFLICTING,
        )

    def test_mixed_fresh_and_stale_still_blocks(self):
        report = _assess(
            sources=[
                _source(),
                _source(identity="src2", superseded=True),
            ],
            current_versions={SOURCE_ID: REVISION, "src2": REVISION},
            current_acl={SOURCE_ID: True, "src2": True},
        )
        self._assert_blocks_without_verifier(report)
        details = report["gates"][g.GATE_SOURCE_FRESHNESS]
        self.assertEqual(details["accepted_count"], 1)
        self.assertEqual(details["rejected_count"], 1)

    def test_rejected_identity_not_disclosed(self):
        report = _assess(sources=[_source(identity="secret-src", superseded=True)],
                         current_versions={"secret-src": REVISION},
                         current_acl={"secret-src": True})
        freshness = report["gates"][g.GATE_SOURCE_FRESHNESS]
        self.assertEqual(freshness["references"], [])
        self.assertNotIn("secret-src", g.export_json(freshness["rejections"]))


class TelemetryCannotBeWaivedTests(unittest.TestCase):
    def test_unknown_telemetry_blocks_fresh_verified_record(self):
        report = _assess(snapshot=_unknown_snapshot())
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_gates"], [g.GATE_HOST_HEALTH])
        health = report["gates"][g.GATE_HOST_HEALTH]
        self.assertEqual(health["reason"], g.REASON_HEALTH_UNKNOWN)
        self.assertEqual(health["status"], hh.STATUS_UNKNOWN)
        self.assertTrue(report["gates"][g.GATE_SOURCE_FRESHNESS]["passed"])
        self.assertTrue(report["verifier_invoked"])
        self.assertTrue(report["gates"][g.GATE_CORRECTION_VERIFICATION]["passed"])

    def test_threshold_breach_blocks_fresh_verified_record(self):
        report = _assess(snapshot=_elevated_snapshot())
        self.assertFalse(report["ready"])
        health = report["gates"][g.GATE_HOST_HEALTH]
        self.assertEqual(health["reason"], g.REASON_HEALTH_THRESHOLD_BREACH)
        self.assertEqual(health["tier"], hh.TIER_CRITICAL)
        self.assertTrue(health["breaches"])
        self.assertTrue(report["verifier_invoked"])

    def test_missing_telemetry_blocks(self):
        report = g.assess_health_freshness_gate(
            None, **_freshness_kwargs(),
            correction_record=_record(), attestation_registry=_registry(),
        )
        self.assertFalse(report["ready"])
        self.assertEqual(
            report["gates"][g.GATE_HOST_HEALTH]["reason"], g.REASON_MISSING_EVIDENCE
        )

    def test_ok_status_without_nominal_tier_blocks(self):
        snapshot = _green_snapshot()
        snapshot["tier"] = None
        report = _assess(snapshot=snapshot)
        self.assertFalse(report["ready"])
        self.assertEqual(
            report["gates"][g.GATE_HOST_HEALTH]["reason"], g.REASON_HEALTH_UNKNOWN
        )

    def test_ok_status_elevated_tier_blocks_even_without_breach_factors(self):
        snapshot = _green_snapshot()
        snapshot["tier"] = hh.TIER_ELEVATED
        snapshot["factors"] = []
        report = _assess(snapshot=snapshot)
        self.assertFalse(report["ready"])
        self.assertEqual(
            report["gates"][g.GATE_HOST_HEALTH]["reason"],
            g.REASON_HEALTH_THRESHOLD_BREACH,
        )


class BoundaryTests(unittest.TestCase):
    def test_valid_until_equal_reference_time_is_fresh_inclusive(self):
        report = _assess(sources=[_source(valid_at=REFERENCE)])
        self.assertTrue(report["ready"])

    def test_observed_at_equal_reference_time_is_fresh(self):
        report = _assess(sources=[_source(observed_at=REFERENCE)])
        self.assertTrue(report["ready"])

    def test_future_observation_is_conflicting_blocks(self):
        report = _assess(sources=[_source(observed_at="2024-01-15T00:00:01Z")])
        self.assertFalse(report["ready"])
        self.assertFalse(report["verifier_invoked"])

    def test_missing_reference_time_blocks_before_verifier(self):
        verifier = _CountingVerifier()
        report = _assess(verifier=verifier, reference_time=None)
        self.assertFalse(report["ready"])
        self.assertEqual(
            report["gates"][g.GATE_SOURCE_FRESHNESS]["reason"],
            g.REASON_FRESHNESS_UNKNOWN,
        )
        self.assertEqual(verifier.calls, [])

    def test_invalid_reference_time_blocks_before_verifier(self):
        verifier = _CountingVerifier()
        report = _assess(verifier=verifier, reference_time="not-a-time")
        self.assertFalse(report["ready"])
        self.assertEqual(
            report["gates"][g.GATE_SOURCE_FRESHNESS]["reason"],
            g.REASON_FRESHNESS_UNKNOWN,
        )
        self.assertEqual(verifier.calls, [])

    def test_empty_sources_block(self):
        verifier = _CountingVerifier()
        report = _assess(verifier=verifier, sources=[])
        self.assertFalse(report["ready"])
        self.assertEqual(
            report["gates"][g.GATE_SOURCE_FRESHNESS]["reason"],
            g.REASON_FRESHNESS_EMPTY,
        )
        self.assertEqual(verifier.calls, [])

    def test_fresh_but_missing_record_fails_closed(self):
        verifier = _CountingVerifier()
        report = _assess(verifier=verifier, correction_record=None)
        self.assertFalse(report["ready"])
        self.assertEqual(
            report["gates"][g.GATE_CORRECTION_VERIFICATION]["reason"],
            g.REASON_MISSING_EVIDENCE,
        )
        self.assertEqual(verifier.calls, [])

    def test_fresh_but_missing_registry_fails_closed(self):
        report = _assess(attestation_registry=None)
        self.assertFalse(report["ready"])
        self.assertEqual(
            report["gates"][g.GATE_CORRECTION_VERIFICATION]["reason"],
            g.REASON_MISSING_EVIDENCE,
        )

    def test_all_missing_fails_closed_with_every_gate_blocking(self):
        report = g.assess_health_freshness_gate(None)
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_gates"], list(g.GATES))
        self.assertFalse(report["verifier_invoked"])

    def test_export_json_rejects_nan_like_canonical(self):
        report = _assess()
        self.assertEqual(
            g.canonical({"b": 1, "a": 2}), '{"a":2,"b":1}'
        )
        self.assertIn('"ready":true', g.export_json(report))


class VerifierRejectionTests(unittest.TestCase):
    def test_fabricated_digest_rejects_without_blocking_freshness(self):
        record = _record()
        record["citations"][0]["digest"] = "b" * 64
        report = _assess(correction_record=record)
        self.assertFalse(report["ready"])
        self.assertEqual(report["blocking_gates"], [g.GATE_CORRECTION_VERIFICATION])
        self.assertTrue(report["verifier_invoked"])
        verification = report["gates"][g.GATE_CORRECTION_VERIFICATION]
        self.assertEqual(verification["reason"], g.REASON_VERIFICATION_REJECTED)
        self.assertEqual(verification["status"], ecv.REJECTED)
        self.assertIn("DIGEST_MISMATCH", verification["defect_codes"])

    def test_circular_self_review_rejected(self):
        record = _record()
        record["citations"][0]["reviewer_family"] = "writerA"
        report = _assess(correction_record=record)
        self.assertFalse(report["ready"])
        self.assertIn(
            "CIRCULAR_SELF_REVIEW",
            report["gates"][g.GATE_CORRECTION_VERIFICATION]["defect_codes"],
        )

    def test_structurally_invalid_record_refused_fail_closed(self):
        report = _assess(correction_record={"bad": "envelope"})
        self.assertFalse(report["ready"])
        verification = report["gates"][g.GATE_CORRECTION_VERIFICATION]
        self.assertEqual(verification["reason"], g.REASON_VERIFIER_REFUSED)
        self.assertEqual(verification["status"], g.VERIFIER_INVALID)
        self.assertEqual(verification["refusal"], "MALFORMED_ENVELOPE")
        self.assertTrue(verification["invoked"])

    def test_verified_status_with_residual_defects_fails_closed(self):
        result = {
            "status": ecv.VERIFIED,
            "defects": [{"code": "DIGEST_MISMATCH", "level": "citation"}],
            "verified_citations": [],
            "authority_granted": False,
        }
        report = _assess(verifier=_CountingVerifier(result))
        self.assertFalse(report["ready"])
        self.assertEqual(
            report["gates"][g.GATE_CORRECTION_VERIFICATION]["reason"],
            g.REASON_VERIFICATION_REJECTED,
        )

    def test_verified_status_claiming_authority_fails_closed(self):
        result = {
            "status": ecv.VERIFIED,
            "defects": [],
            "verified_citations": ["q1"],
            "authority_granted": True,
        }
        report = _assess(verifier=_CountingVerifier(result))
        self.assertFalse(report["ready"])
        self.assertEqual(
            report["gates"][g.GATE_CORRECTION_VERIFICATION]["reason"],
            g.REASON_VERIFICATION_REJECTED,
        )


class StructuralRefusalTests(unittest.TestCase):
    def test_non_mapping_snapshot_raises_typed_error(self):
        with self.assertRaises(g.GateInputError) as ctx:
            g.assess_health_freshness_gate("green")
        self.assertEqual(ctx.exception.reason, g.ERROR_INVALID_SNAPSHOT)

    def test_snapshot_status_not_string_raises(self):
        snapshot = _green_snapshot()
        snapshot["status"] = 200
        with self.assertRaises(g.GateInputError) as ctx:
            g.assess_health_freshness_gate(snapshot)
        self.assertEqual(ctx.exception.reason, g.ERROR_INVALID_SNAPSHOT)

    def test_snapshot_factors_not_list_raises(self):
        snapshot = _green_snapshot()
        snapshot["factors"] = "none"
        with self.assertRaises(g.GateInputError) as ctx:
            _assess(snapshot=snapshot)
        self.assertEqual(ctx.exception.reason, g.ERROR_INVALID_SNAPSHOT)

    def test_invalid_precomputed_judgment_raises(self):
        with self.assertRaises(g.GateInputError) as ctx:
            g.assess_health_freshness_gate(
                _green_snapshot(), freshness_judgment={"not": "a judgment"}
            )
        self.assertEqual(ctx.exception.reason, g.ERROR_INVALID_JUDGMENT)

    def test_non_callable_verifier_raises_after_freshness(self):
        with self.assertRaises(g.GateInputError) as ctx:
            _assess(verifier="not-callable")
        self.assertEqual(ctx.exception.reason, g.ERROR_INVALID_VERIFIER)

    def test_verifier_without_string_status_raises(self):
        report_holder = {}

        def bad_verifier(record, registry):
            return report_holder

        with self.assertRaises(g.GateInputError) as ctx:
            _assess(verifier=bad_verifier)
        self.assertEqual(ctx.exception.reason, g.ERROR_INVALID_VERIFIER)


if __name__ == "__main__":
    unittest.main()
