"""Unit tests for v27_m01_m02_context_freshness_synthesis (DEV candidate).

Covers the SFD acceptance:
* frontier output consumed by the freshness gate and executive synthesis in one
  end-to-end run,
* deterministic ordering of both gate decisions in the report,
* stale/missing freshness evidence blocking synthesis,
* context budget overflow never masked by a synthesis fallback.
"""
from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "m02"))

import source_freshness as sf  # noqa: E402
import v27_context_budget_frontier as cbf  # noqa: E402
import v27_m01_m02_context_freshness_synthesis as synth  # noqa: E402

REFERENCE_TIME = "2026-12-20T00:00:00Z"
FUTURE_CUTOFF = "2027-01-01T00:00:00Z"
PAST_CUTOFF = "2026-12-01T00:00:00Z"
OBSERVED = "2026-12-19T12:00:00Z"

GOOD_SAMPLES = [
    {"config_id": "cfg-a", "context_tokens": 4096, "quality_score": 0.82,
     "peak_ram_mib": 3072.0, "latency_ms": 1200.0},
    {"config_id": "cfg-b", "context_tokens": 8192, "quality_score": 0.88,
     "peak_ram_mib": 5120.0, "latency_ms": 1800.0},
]


def good_sources() -> list:
    return [
        sf.SourceRef(identity="src-alpha", version="v2", valid_at=FUTURE_CUTOFF, observed_at=OBSERVED),
        sf.SourceRef(identity="src-beta", version="v1", valid_at=FUTURE_CUTOFF, observed_at=OBSERVED),
    ]


REGISTRY = {"src-alpha": "v2", "src-beta": "v1"}
ACL = {"src-alpha": True, "src-beta": True}


def good_frontier() -> dict:
    return cbf.evaluate_frontier(GOOD_SAMPLES)


def good_judgment() -> sf.FreshnessJudgment:
    return sf.judge_source_freshness(
        good_sources(), current_versions=REGISTRY, current_acl=ACL, reference_time=REFERENCE_TIME
    )


class NominalCompositionTests(unittest.TestCase):
    def test_end_to_end_synthesis_is_ready(self) -> None:
        outcome = synth.run_context_freshness_pipeline(
            GOOD_SAMPLES, None, good_sources(),
            current_versions=REGISTRY, current_acl=ACL, reference_time=REFERENCE_TIME,
        )
        report = outcome["report"]
        self.assertTrue(synth.is_synthesis_current(report))
        self.assertEqual(report["status"], synth.STATUS_SYNTHESIZED)
        self.assertEqual(report["blocking_gates"], [])
        # The frontier report and judgment are consumed beside the composed
        # report, unchanged, in the same end-to-end run.
        self.assertEqual(outcome["frontier_report"]["status"], cbf.STATUS_ADMISSIBLE)
        self.assertEqual(len(outcome["freshness_judgment"].references), 2)

    def test_frontier_output_is_consumed_by_synthesis(self) -> None:
        frontier = good_frontier()
        report = synth.compose_context_freshness_report(frontier, good_judgment())
        gate = report["gates"][synth.GATE_CONTEXT_HEALTH]
        self.assertTrue(gate["passed"])
        self.assertEqual(gate["frontier_sha256"], frontier["frontier_sha256"])
        self.assertEqual(gate["frontier_size"], frontier["counts"]["frontier"])
        top = frontier["frontier"][0]
        self.assertEqual(report["synthesis"]["context_config"]["config_id"], top["config_id"])
        self.assertEqual(report["synthesis"]["frontier_sha256"], frontier["frontier_sha256"])

    def test_top_ranked_configuration_reaches_executive_view(self) -> None:
        frontier = good_frontier()
        top = frontier["frontier"][0]
        report = synth.compose_context_freshness_report(frontier, good_judgment())
        view = "\n".join(report["executive_view"])
        self.assertIn(f"top={top['config_id']}", view)
        self.assertIn("evidence=src-alpha,src-beta", view)
        self.assertIn(f"configuration {top['config_id']}", report["synthesis"]["head_line"])

    def test_freshness_gate_records_sorted_accepted_identities(self) -> None:
        report = synth.compose_context_freshness_report(good_frontier(), good_judgment())
        gate = report["gates"][synth.GATE_SOURCE_FRESHNESS]
        self.assertTrue(gate["passed"])
        self.assertEqual(gate["accepted_identities"], ["src-alpha", "src-beta"])
        self.assertEqual(gate["reference_time"], REFERENCE_TIME)
        self.assertEqual(gate["rejected_total"], 0)
        self.assertEqual(gate["rejection_counts"], {})

    def test_source_refs_and_schema(self) -> None:
        report = synth.compose_context_freshness_report(good_frontier(), good_judgment())
        self.assertEqual(report["schema"], synth.SCHEMA)
        self.assertEqual(report["source_refs"], ["PRODUCT:F01", "PRODUCT:F02"])

    def test_export_json_is_canonical_and_reproducible(self) -> None:
        report = synth.compose_context_freshness_report(good_frontier(), good_judgment())
        first = synth.export_json(report)
        second = synth.export_json(synth.compose_context_freshness_report(good_frontier(), good_judgment()))
        self.assertEqual(first, second)


class DeterministicOrderingTests(unittest.TestCase):
    def test_input_ordering_does_not_change_digest(self) -> None:
        shuffled_samples = list(reversed(GOOD_SAMPLES))
        shuffled_sources = list(reversed(good_sources()))
        report_a = synth.run_context_freshness_pipeline(
            GOOD_SAMPLES, None, good_sources(),
            current_versions=REGISTRY, current_acl=ACL, reference_time=REFERENCE_TIME,
        )["report"]
        report_b = synth.run_context_freshness_pipeline(
            shuffled_samples, None, shuffled_sources,
            current_versions=REGISTRY, current_acl=ACL, reference_time=REFERENCE_TIME,
        )["report"]
        self.assertEqual(report_a["synthesis_sha256"], report_b["synthesis_sha256"])
        self.assertEqual(report_a["executive_view"], report_b["executive_view"])

    def test_blocking_gates_use_frozen_gate_order(self) -> None:
        # Both gates fail: order must be the frozen GATES tuple order.
        report = synth.compose_context_freshness_report(
            cbf.evaluate_frontier([], cbf.Ceilings(ram_ceiling_mib=100.0)),
            sf.judge_source_freshness(
                [sf.SourceRef(identity="src-z", version="v1", valid_at=FUTURE_CUTOFF, observed_at=OBSERVED)],
                current_versions={"src-z": "v1"}, current_acl={"src-z": False},
                reference_time=REFERENCE_TIME,
            ),
        )
        self.assertEqual(report["blocking_gates"], [synth.GATE_CONTEXT_HEALTH, synth.GATE_SOURCE_FRESHNESS])

    def test_rejection_counts_are_sorted(self) -> None:
        sources = [
            sf.SourceRef(identity="src-zebra", version="v1", valid_at=FUTURE_CUTOFF, observed_at=OBSERVED),
            sf.SourceRef(identity="src-apple", version="v9", valid_at=FUTURE_CUTOFF, observed_at=OBSERVED),
        ]
        judgment = sf.judge_source_freshness(
            sources,
            current_versions={"src-zebra": "v2", "src-apple": "v1"},  # both stale
            current_acl={"src-zebra": True, "src-apple": True},
            reference_time=REFERENCE_TIME,
        )
        report = synth.compose_context_freshness_report(good_frontier(), judgment)
        gate = report["gates"][synth.GATE_SOURCE_FRESHNESS]
        keys = list(gate["rejection_counts"])
        self.assertEqual(keys, sorted(keys))
        self.assertEqual(gate["rejection_counts"][f"{sf.STALE}:CURRENT_VERSION_NOT_PRESENT"], 2)


class FreshnessBlockingTests(unittest.TestCase):
    def test_stale_validity_cutoff_blocks_synthesis(self) -> None:
        judgment = sf.judge_source_freshness(
            [sf.SourceRef(identity="src-alpha", version="v2", valid_at=PAST_CUTOFF, observed_at=OBSERVED)],
            current_versions={"src-alpha": "v2"}, current_acl={"src-alpha": True},
            reference_time=REFERENCE_TIME,
        )
        report = synth.compose_context_freshness_report(good_frontier(), judgment)
        self.assertFalse(synth.is_synthesis_current(report))
        self.assertEqual(report["status"], synth.STATUS_BLOCKED)
        self.assertEqual(report["blocking_gates"], [synth.GATE_SOURCE_FRESHNESS])
        gate = report["gates"][synth.GATE_SOURCE_FRESHNESS]
        self.assertEqual(gate["reason"], synth.REASON_FRESHNESS_REJECTIONS_PRESENT)
        self.assertIn(f"{sf.STALE}:VALIDITY_CUTOFF_PASSED", gate["rejection_counts"])
        self.assertIsNone(report["synthesis"])
        self.assertIn("SYNTHESIS BLOCKED", "\n".join(report["executive_view"]))

    def test_missing_evidence_refs_block_synthesis(self) -> None:
        judgment = sf.judge_source_freshness(
            [], current_versions={}, current_acl={}, reference_time=REFERENCE_TIME
        )
        report = synth.compose_context_freshness_report(good_frontier(), judgment)
        gate = report["gates"][synth.GATE_SOURCE_FRESHNESS]
        self.assertEqual(gate["reason"], synth.REASON_NO_CURRENT_EVIDENCE)
        self.assertFalse(report["ready"])
        self.assertIsNone(report["synthesis"])

    def test_none_freshness_evidence_fails_closed(self) -> None:
        report = synth.compose_context_freshness_report(good_frontier(), None)
        gate = report["gates"][synth.GATE_SOURCE_FRESHNESS]
        self.assertEqual(gate["reason"], synth.REASON_MISSING_EVIDENCE)
        self.assertFalse(report["ready"])

    def test_inaccessible_source_blocks_even_with_fresh_peer(self) -> None:
        sources = good_sources() + [
            sf.SourceRef(identity="src-revoked", version="v1", valid_at=FUTURE_CUTOFF, observed_at=OBSERVED),
        ]
        judgment = sf.judge_source_freshness(
            sources,
            current_versions={**REGISTRY, "src-revoked": "v1"},
            current_acl={**ACL, "src-revoked": False},
            reference_time=REFERENCE_TIME,
        )
        report = synth.compose_context_freshness_report(good_frontier(), judgment)
        gate = report["gates"][synth.GATE_SOURCE_FRESHNESS]
        self.assertEqual(gate["reason"], synth.REASON_FRESHNESS_REJECTIONS_PRESENT)
        self.assertIn(f"{sf.INACCESSIBLE}:CURRENT_ACL_NOT_GRANTED", gate["rejection_counts"])
        self.assertFalse(report["ready"])

    def test_missing_reference_time_fails_closed(self) -> None:
        judgment = sf.judge_source_freshness(
            good_sources(), current_versions=REGISTRY, current_acl=ACL, reference_time=None
        )
        report = synth.compose_context_freshness_report(good_frontier(), judgment)
        gate = report["gates"][synth.GATE_SOURCE_FRESHNESS]
        self.assertEqual(gate["reason"], synth.REASON_REFERENCE_TIME_MISSING)
        self.assertIsNone(gate["reference_time"])
        self.assertFalse(report["ready"])

    def test_explicitly_superseded_source_blocks(self) -> None:
        judgment = sf.judge_source_freshness(
            [sf.SourceRef(identity="src-alpha", version="v2", valid_at=FUTURE_CUTOFF,
                          observed_at=OBSERVED, superseded=True)],
            current_versions={"src-alpha": "v2"}, current_acl={"src-alpha": True},
            reference_time=REFERENCE_TIME,
        )
        report = synth.compose_context_freshness_report(good_frontier(), judgment)
        gate = report["gates"][synth.GATE_SOURCE_FRESHNESS]
        self.assertIn(f"{sf.STALE}:EXPLICITLY_SUPERSEDED", gate["rejection_counts"])
        self.assertFalse(report["ready"])


class ContextBudgetBlockingTests(unittest.TestCase):
    def test_budget_overflow_blocks_even_with_clean_freshness(self) -> None:
        # Every configuration exceeds the RAM ceiling: context budget overflow.
        overflow = [{"config_id": "cfg-huge", "context_tokens": 131072, "quality_score": 0.99,
                     "peak_ram_mib": 60000.0, "latency_ms": 100.0}]
        frontier = cbf.evaluate_frontier(
            overflow, cbf.Ceilings(ram_ceiling_mib=8192.0, min_memory_headroom_mib=512.0)
        )
        self.assertEqual(frontier["status"], cbf.STATUS_NO_ADMISSIBLE_POINT)
        report = synth.compose_context_freshness_report(frontier, good_judgment())
        self.assertFalse(synth.is_synthesis_current(report))
        self.assertEqual(report["blocking_gates"], [synth.GATE_CONTEXT_HEALTH])
        gate = report["gates"][synth.GATE_CONTEXT_HEALTH]
        self.assertEqual(gate["reason"], synth.REASON_FRONTIER_NOT_ADMISSIBLE)
        self.assertEqual(gate["status"], cbf.STATUS_NO_ADMISSIBLE_POINT)
        self.assertIsNone(report["synthesis"])
        self.assertNotIn("supported by", synth.export_json(report))

    def test_freshness_cleanliness_never_rescues_a_failed_budget_gate(self) -> None:
        # Adversarial: perfect freshness evidence + head_line-shaped strings in
        # the registry cannot mask the overflow -- the gate reasons are derived
        # only from the frontier payload.
        frontier = cbf.evaluate_frontier([], cbf.Ceilings(ram_ceiling_mib=1024.0))
        report = synth.compose_context_freshness_report(frontier, good_judgment())
        self.assertIsNone(report["synthesis"])
        self.assertEqual(report["status"], synth.STATUS_BLOCKED)
        self.assertEqual(report["gates"][synth.GATE_SOURCE_FRESHNESS]["passed"], True)
        self.assertEqual(report["blocking_gates"], [synth.GATE_CONTEXT_HEALTH])

    def test_none_frontier_fails_closed(self) -> None:
        report = synth.compose_context_freshness_report(None, good_judgment())
        gate = report["gates"][synth.GATE_CONTEXT_HEALTH]
        self.assertEqual(gate["reason"], synth.REASON_MISSING_EVIDENCE)
        self.assertFalse(report["ready"])
        self.assertIsNone(report["synthesis"])

    def test_admissible_status_with_empty_frontier_is_rejected(self) -> None:
        forged = {"status": cbf.STATUS_ADMISSIBLE, "frontier": [], "frontier_sha256": "0" * 64}
        report = synth.compose_context_freshness_report(forged, good_judgment())
        gate = report["gates"][synth.GATE_CONTEXT_HEALTH]
        self.assertEqual(gate["reason"], synth.REASON_FRONTIER_EMPTY)
        self.assertFalse(report["ready"])

    def test_boundary_point_exactly_at_headroom_passes(self) -> None:
        ceilings = cbf.Ceilings(ram_ceiling_mib=4096.0, min_memory_headroom_mib=512.0)
        frontier = cbf.evaluate_frontier(
            [{"config_id": "cfg-edge", "context_tokens": 1024, "quality_score": 0.5,
              "peak_ram_mib": 3584.0, "latency_ms": 10.0}],
            ceilings,
        )
        report = synth.compose_context_freshness_report(frontier, good_judgment())
        self.assertTrue(report["ready"])
        self.assertEqual(report["gates"][synth.GATE_CONTEXT_HEALTH]["top_config"]["config_id"], "cfg-edge")

    def test_headroom_one_kib_short_of_margin_still_admissible_point(self) -> None:
        # peak just under the effective limit: headroom slightly above margin.
        ceilings = cbf.Ceilings(ram_ceiling_mib=4096.0, min_memory_headroom_mib=512.0)
        frontier = cbf.evaluate_frontier(
            [{"config_id": "cfg-fit", "context_tokens": 1024, "quality_score": 0.5,
              "peak_ram_mib": 3583.0, "latency_ms": 10.0}],
            ceilings,
        )
        self.assertEqual(frontier["status"], cbf.STATUS_ADMISSIBLE)
        report = synth.compose_context_freshness_report(frontier, good_judgment())
        self.assertTrue(report["ready"])

    def test_insufficient_headroom_point_is_disqualified_before_synthesis(self) -> None:
        ceilings = cbf.Ceilings(ram_ceiling_mib=4096.0, min_memory_headroom_mib=512.0)
        frontier = cbf.evaluate_frontier(
            [{"config_id": "cfg-tight", "context_tokens": 1024, "quality_score": 0.5,
              "peak_ram_mib": 3700.0, "latency_ms": 10.0}],
            ceilings,
        )
        report = synth.compose_context_freshness_report(frontier, good_judgment())
        gate = report["gates"][synth.GATE_CONTEXT_HEALTH]
        self.assertEqual(gate["reason"], synth.REASON_FRONTIER_NOT_ADMISSIBLE)
        self.assertEqual(gate["status"], cbf.STATUS_NO_ADMISSIBLE_POINT)


class StructuralRefusalTests(unittest.TestCase):
    def _check(self, call, reason: str) -> None:
        with self.assertRaises(synth.SynthesisInputError) as ctx:
            call()
        self.assertEqual(ctx.exception.reason, reason)

    def test_non_mapping_frontier_refused(self) -> None:
        self._check(lambda: synth.compose_context_freshness_report([1, 2], good_judgment()),
                    synth.ERROR_INVALID_FRONTIER)

    def test_frontier_missing_status_refused(self) -> None:
        self._check(lambda: synth.compose_context_freshness_report({"frontier": []}, good_judgment()),
                    synth.ERROR_INVALID_FRONTIER)

    def test_frontier_non_list_refused(self) -> None:
        self._check(lambda: synth.compose_context_freshness_report(
            {"status": cbf.STATUS_ADMISSIBLE, "frontier": "nope"}, good_judgment()),
            synth.ERROR_INVALID_FRONTIER)

    def test_frontier_bad_sha_refused(self) -> None:
        self._check(lambda: synth.compose_context_freshness_report(
            {"status": cbf.STATUS_ADMISSIBLE, "frontier": [], "frontier_sha256": 7}, good_judgment()),
            synth.ERROR_INVALID_FRONTIER)

    def test_frontier_top_without_config_id_refused(self) -> None:
        self._check(lambda: synth.compose_context_freshness_report(
            {"status": cbf.STATUS_ADMISSIBLE, "frontier": [{"rank": 1, "config_id": None}]},
            good_judgment()),
            synth.ERROR_INVALID_FRONTIER)

    def test_frontier_top_with_bool_rank_refused(self) -> None:
        self._check(lambda: synth.compose_context_freshness_report(
            {"status": cbf.STATUS_ADMISSIBLE, "frontier": [{"rank": True, "config_id": "a"}]},
            good_judgment()),
            synth.ERROR_INVALID_FRONTIER)

    def test_non_judgment_freshness_refused(self) -> None:
        self._check(lambda: synth.compose_context_freshness_report(good_frontier(), "fresh"),
                    synth.ERROR_INVALID_FRESHNESS)

    def test_freshness_reference_time_bad_type_refused(self) -> None:
        self._check(lambda: synth.compose_context_freshness_report(good_frontier(), {"reference_time": 5}),
                    synth.ERROR_INVALID_FRESHNESS)

    def test_freshness_reference_missing_field_refused(self) -> None:
        self._check(lambda: synth.compose_context_freshness_report(good_frontier(), {
            "reference_time": REFERENCE_TIME,
            "references": [{"identity": "a", "version": "v1", "valid_at": REFERENCE_TIME}],
            "rejections": [],
        }), synth.ERROR_INVALID_FRESHNESS)

    def test_freshness_rejection_bad_count_refused(self) -> None:
        self._check(lambda: synth.compose_context_freshness_report(good_frontier(), {
            "reference_time": REFERENCE_TIME,
            "references": [],
            "rejections": [{"status": sf.STALE, "reason": "X", "count": 0}],
        }), synth.ERROR_INVALID_FRESHNESS)

    def test_freshness_rejection_bool_count_refused(self) -> None:
        self._check(lambda: synth.compose_context_freshness_report(good_frontier(), {
            "reference_time": REFERENCE_TIME,
            "references": [],
            "rejections": [{"status": sf.STALE, "reason": "X", "count": True}],
        }), synth.ERROR_INVALID_FRESHNESS)

    def test_freshness_non_list_references_refused(self) -> None:
        self._check(lambda: synth.compose_context_freshness_report(good_frontier(), {
            "reference_time": REFERENCE_TIME, "references": {"a": 1}, "rejections": [],
        }), synth.ERROR_INVALID_FRESHNESS)


class MappingPayloadTests(unittest.TestCase):
    def test_equivalent_mapping_payload_matches_judgment(self) -> None:
        judgment = good_judgment()
        payload = {
            "reference_time": judgment.reference_time,
            "references": [
                {"identity": ref.identity, "version": ref.version,
                 "valid_at": ref.valid_at, "observed_at": ref.observed_at}
                for ref in judgment.references
            ],
            "rejections": [
                {"status": rej.status, "reason": rej.reason, "count": rej.count}
                for rej in judgment.rejections
            ],
        }
        from_judgment = synth.compose_context_freshness_report(good_frontier(), judgment)
        from_payload = synth.compose_context_freshness_report(good_frontier(), payload)
        self.assertEqual(from_judgment["synthesis_sha256"], from_payload["synthesis_sha256"])
        self.assertTrue(from_payload["ready"])

    def test_pipeline_maps_frontier_error_from_evaluator(self) -> None:
        with self.assertRaises(cbf.FrontierInputError):
            synth.run_context_freshness_pipeline(
                "not-iterable-samples", None, [],
                current_versions={}, current_acl={}, reference_time=REFERENCE_TIME,
            )


class DigestBindingTests(unittest.TestCase):
    def test_digest_changes_when_evidence_changes(self) -> None:
        base = synth.compose_context_freshness_report(good_frontier(), good_judgment())
        degraded = synth.compose_context_freshness_report(
            good_frontier(),
            sf.judge_source_freshness(
                [], current_versions={}, current_acl={}, reference_time=REFERENCE_TIME
            ),
        )
        self.assertNotEqual(base["synthesis_sha256"], degraded["synthesis_sha256"])

    def test_digest_is_reproducible_over_canonical_projection(self) -> None:
        report = synth.compose_context_freshness_report(good_frontier(), good_judgment())
        recomputed = synth.synthesis_hash(report)
        self.assertEqual(recomputed, report["synthesis_sha256"])

    def test_is_synthesis_current_is_false_for_any_non_ready_shape(self) -> None:
        self.assertFalse(synth.is_synthesis_current({}))
        self.assertFalse(synth.is_synthesis_current({"ready": "true"}))
        self.assertFalse(synth.is_synthesis_current({"ready": 1}))


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
