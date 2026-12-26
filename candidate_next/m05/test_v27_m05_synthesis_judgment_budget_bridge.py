"""Tests for the M05 V27 synthesis/judgment/budget bridge (PRODUCT F09/F10).

Nominal acceptance: the executive synthesis view is projected only after the
judgment gate verdict and the context budget frontier limits have been
admitted, and the output carries deterministic provenance for both.

Negative acceptance: no rendering on an ``ABSTAIN`` or ``REJECT`` verdict,
and fail-closed refusal when the context budget frontier is unavailable.
Fixtures mirror the real reference interfaces: the gate ``decision``
vocabulary of ``candidate_next/m02/v28_w7_judgment_gate.py`` and the report
schema/ceilings/``frontier_sha256`` of
``candidate_next/m01/v27_context_budget_frontier.py``.
"""
from __future__ import annotations

import copy
import hashlib
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_executive_synthesis_view as view_module
import v27_m05_synthesis_judgment_budget_bridge as bridge

NOW = 1_766_700_000  # fixed reference instant, no wall-clock in tests
SHA_A = "0ce20a7d6bd8dbca76aa5f990f3fb2441409b0e7"
SHA_B = "e609de04535c4a24be0ac11f9213a273b924b24b"
GRAPH_SHA = "c30ca1d8af8dfdc5f4224bb3596426783ac5196956ae55e3304970487c0fc264"
OTHER_SHA = "b" * 64
FRONTIER_SCHEMA = "jarvis.m01.context_budget_frontier/1"
RAM_CEILING = 11925.25390625  # M01 default: 12211460 Kio / 1024
HEADROOM = 512.0
LATENCY = 800.0
CONFIG_ID = "ctx-8k"


def canonical(value):
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )


def digest_of(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def gate(verdict="APPROVE", decision="COMPLETE", graph_sha256=GRAPH_SHA, **extra):
    envelope = {"verdict": verdict, "decision": decision, "graph_sha256": graph_sha256}
    envelope.update(extra)
    return envelope


def ceilings(**overrides):
    values = {
        "ram_ceiling_mib": RAM_CEILING,
        "min_memory_headroom_mib": HEADROOM,
        "max_latency_ms": LATENCY,
    }
    values.update(overrides)
    return values


def ranked_point(**overrides):
    point = {
        "rank": 1,
        "config_id": CONFIG_ID,
        "context_tokens": 8192,
        "quality_score": 0.92,
        "peak_ram_mib": 6400.0,
        "latency_ms": 750.0,
        "memory_headroom_mib": RAM_CEILING - 6400.0,
    }
    point.update(overrides)
    return point


def frontier_report(**overrides):
    """Fixture shaped like M01 ``evaluate_frontier`` output, digest computed."""
    ceiling_values = ceilings()
    points = [
        ranked_point(),
        ranked_point(rank=2, config_id="ctx-4k", context_tokens=4096,
                     quality_score=0.71, peak_ram_mib=3200.0, latency_ms=400.0,
                     memory_headroom_mib=RAM_CEILING - 3200.0),
    ]
    payload = {"schema": FRONTIER_SCHEMA, "ceilings": ceiling_values, "frontier": points}
    report = {
        "schema": FRONTIER_SCHEMA,
        "status": "ADMISSIBLE",
        "ceilings": ceiling_values,
        "counts": {"evaluated": 3, "admissible": 2, "disqualified": 1, "frontier": 2},
        "evaluated": [],
        "frontier": points,
        "frontier_sha256": digest_of(payload),
    }
    report.update(overrides)
    return report


def item(criterion="R13", kind="verified", text="fait nominal",
         observed_at=NOW - 60, source_sha=SHA_A):
    entry = {"criterion": criterion, "kind": kind, "text": text,
             "observed_at": observed_at}
    if source_sha is not None:
        entry["source_sha"] = source_sha
    return entry


def snapshot(**overrides):
    base = {
        "snapshot_id": "bridge-2026-12-26",
        "source_sha": SHA_B,
        "freshness_seconds": 3600,
        "items": [
            item("R13", "verified", "accès authentifié privé qualifié", NOW - 120, SHA_A),
            item("R15", "candidate", "brouillon de synthèse mobile", NOW - 200, GRAPH_SHA),
            item("R16", "pending", "test iPhone réel en attente", NOW - 300),
        ],
    }
    base.update(overrides)
    return base


def reorder_keys(value):
    """Rebuild the structure with reversed key insertion order."""
    if isinstance(value, dict):
        return {key: reorder_keys(value[key]) for key in reversed(list(value))}
    if isinstance(value, list):
        return [reorder_keys(entry) for entry in value]
    return value


def refusal(call, *args, **kwargs):
    """Run one bridge call and return the BridgeRefusal it must have raised."""
    with RefusalTrap() as trap:
        call(*args, **kwargs)
    return trap.exception


class RefusalTrap:
    """Context manager asserting that exactly a BridgeRefusal escapes."""

    def __init__(self):
        self.exception = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, _tb):
        if exc_type is None:
            raise AssertionError("expected BridgeRefusal, none raised")
        if not issubclass(exc_type, bridge.BridgeRefusal):
            return False
        self.exception = exc_value
        return True


class TestNominalRendering(unittest.TestCase):
    def test_view_renders_all_four_sections_after_admission(self):
        result = bridge.render_synthesis(gate(), frontier_report(), snapshot(), NOW)
        self.assertIsInstance(result, bridge.Synthesis)
        self.assertEqual(result.verdict, "APPROVE")
        self.assertEqual(result.decision, "COMPLETE")
        self.assertEqual(result.snapshot_id, "bridge-2026-12-26")
        for expected in (
            "Faits vérifiés",
            "Candidats isolés (non qualifiés production)",
            "En attente",
            "UNKNOWN",
            "Compteurs (télémétrie déclarée)",
        ):
            self.assertIn(expected, result.render())
        self.assertIs(result.render(), result.text)

    def test_gate_and_frontier_are_consumed_before_the_view(self):
        result = bridge.render_synthesis(gate(), frontier_report(), snapshot(), NOW)
        lines = result.text.split("\n")
        self.assertTrue(lines[0].startswith("Synthèse dirigeant sous gate de jugement"))
        self.assertIn("Limite de budget contexte", lines[2])
        self.assertIn(result.view.text, result.text)
        self.assertGreater(result.text.index(result.view.text), 0)
        self.assertTrue(lines[-1].startswith("Empreinte bridge"))
        # The view itself never saw gate or frontier: projection stays pure.
        self.assertEqual(result.view.snapshot_id, "bridge-2026-12-26")

    def test_provenance_covers_gate_verdict_and_budget_frontier(self):
        report = frontier_report()
        envelope = gate()
        result = bridge.render_synthesis(envelope, report, snapshot(), NOW)
        provenance = result.provenance
        self.assertEqual(provenance["schema"], bridge.SCHEMA)
        self.assertEqual(provenance["view_schema"], view_module.SCHEMA)
        gate_block = provenance["gate"]
        self.assertEqual(gate_block["verdict"], "APPROVE")
        self.assertEqual(gate_block["decision"], "COMPLETE")
        self.assertEqual(gate_block["graph_sha256"], GRAPH_SHA)
        self.assertEqual(gate_block["verdict_sha256"], digest_of(envelope))
        frontier_block = provenance["frontier"]
        self.assertEqual(frontier_block["schema"], FRONTIER_SCHEMA)
        self.assertEqual(frontier_block["frontier_sha256"], report["frontier_sha256"])
        self.assertEqual(frontier_block["report_sha256"], digest_of(report))
        self.assertEqual(frontier_block["ceilings"], report["ceilings"])
        self.assertEqual(frontier_block["frontier_points"], 2)
        self.assertEqual(frontier_block["selected"]["config_id"], CONFIG_ID)
        self.assertEqual(frontier_block["selected"]["rank"], 1)
        self.assertRegex(provenance["bridge_sha256"], r"^[0-9a-f]{64}$")

    def test_frontier_limits_appear_in_the_rendered_output(self):
        result = bridge.render_synthesis(gate(), frontier_report(), snapshot(), NOW)
        self.assertIn(f"plafond RAM {RAM_CEILING} MiB", result.text)
        self.assertIn(f"marge minimale {HEADROOM} MiB", result.text)
        self.assertIn(f"latence max {LATENCY} ms", result.text)
        self.assertIn(f"point retenu {CONFIG_ID} (rang 1)", result.text)
        self.assertIn(f"frontier_sha256 {result.provenance['frontier']['frontier_sha256']}",
                      result.text)

    def test_bridge_digest_excludes_only_itself(self):
        result = bridge.render_synthesis(gate(), frontier_report(), snapshot(), NOW)
        body = {k: v for k, v in result.provenance.items() if k != "bridge_sha256"}
        self.assertEqual(result.provenance["bridge_sha256"], digest_of(body))

    def test_output_is_json_serializable_and_round_trips(self):
        result = bridge.render_synthesis(gate(), frontier_report(), snapshot(), NOW)
        payload = canonical(result.to_dict())
        restored = json.loads(payload)
        self.assertEqual(restored["provenance"]["bridge_sha256"],
                        result.provenance["bridge_sha256"])
        self.assertEqual(restored["view"]["schema"], view_module.SCHEMA)

    def test_alias_functions_are_the_same_entry_point(self):
        self.assertIs(bridge.synthesize, bridge.render_synthesis)
        self.assertIs(bridge.bridge, bridge.render_synthesis)


class TestDeterminism(unittest.TestCase):
    def test_key_insertion_order_does_not_change_the_output(self):
        baseline = bridge.render_synthesis(gate(), frontier_report(), snapshot(), NOW)
        shuffled = bridge.render_synthesis(
            reorder_keys(gate()),
            reorder_keys(frontier_report()),
            reorder_keys(snapshot()),
            NOW,
        )
        self.assertEqual(baseline.text, shuffled.text)
        self.assertEqual(baseline.provenance, shuffled.provenance)
        self.assertEqual(baseline.provenance["bridge_sha256"],
                         shuffled.provenance["bridge_sha256"])

    def test_repeated_calls_are_byte_identical(self):
        first = bridge.render_synthesis(gate(), frontier_report(), snapshot(), NOW)
        second = bridge.render_synthesis(gate(), frontier_report(), snapshot(), NOW)
        self.assertEqual(first.text, second.text)

    def test_changed_gate_changes_provenance(self):
        baseline = bridge.render_synthesis(gate(), frontier_report(), snapshot(), NOW)
        other = bridge.render_synthesis(
            gate(decision="PARTIAL"), frontier_report(), snapshot(), NOW
        )
        self.assertNotEqual(baseline.provenance["bridge_sha256"],
                            other.provenance["bridge_sha256"])
        self.assertEqual(other.decision, "PARTIAL")

    def test_inputs_are_never_mutated(self):
        envelope, report, snap = gate(), frontier_report(), snapshot()
        before = copy.deepcopy((envelope, report, snap))
        bridge.render_synthesis(envelope, report, snap, NOW)
        self.assertEqual((envelope, report, snap), before)


class TestGateNegativeAcceptance(unittest.TestCase):
    def test_abstain_verdict_never_renders(self):
        error = refusal(bridge.render_synthesis, gate(verdict="ABSTAIN"),
                        frontier_report(), snapshot(), NOW)
        self.assertEqual(error.reason, bridge.GATE_VERDICT_ABSTAIN)
        self.assertIn(bridge.GATE_VERDICT_ABSTAIN, bridge.REASONS)

    def test_reject_verdict_never_renders(self):
        error = refusal(bridge.render_synthesis, gate(verdict="REJECT"),
                        frontier_report(), snapshot(), NOW)
        self.assertEqual(error.reason, bridge.GATE_VERDICT_REJECT)

    def test_abstain_beats_a_valid_frontier_and_a_valid_snapshot(self):
        # Nothing else can compensate: admission stops at the gate.
        error = refusal(bridge.render_synthesis, gate(verdict="ABSTAIN"),
                        frontier_report(), snapshot(), NOW)
        self.assertNotIn("Faits vérifiés", str(error))

    def test_unrecognized_verdicts_fail_closed(self):
        for verdict in ("MAYBE", "", "approve", "APPROVED", "GRANT", "PASS", "RENDER"):
            with self.subTest(verdict=verdict):
                error = refusal(bridge.render_synthesis, gate(verdict=verdict),
                                frontier_report(), snapshot(), NOW)
                self.assertEqual(error.reason, bridge.GATE_VERDICT_NOT_ADMITTED)

    def test_non_string_verdict_is_invalid_input(self):
        for verdict in (None, 1, True, ["APPROVE"], {"verdict": "APPROVE"}):
            with self.subTest(verdict=verdict):
                error = refusal(bridge.render_synthesis, gate(verdict=verdict),
                                frontier_report(), snapshot(), NOW)
                self.assertEqual(error.reason, bridge.INPUT_INVALID)

    def test_unknown_decision_cannot_be_approved(self):
        error = refusal(bridge.render_synthesis, gate(decision="UNKNOWN"),
                        frontier_report(), snapshot(), NOW)
        self.assertEqual(error.reason, bridge.GATE_PROVENANCE_UNATTESTED)

    def test_malformed_envelopes_are_invalid(self):
        cases = [
            gate(graph_sha256=GRAPH_SHA[:-1]),
            gate(graph_sha256=GRAPH_SHA.upper()),
            gate(graph_sha256=OTHER_SHA[:-1] + "z"),
            gate(decision="ATTESTED"),
            gate(decision=None),
            {k: v for k, v in gate().items() if k != "decision"},
            dict(gate(), extra="field"),
            "APPROVE",
            None,
            ["APPROVE"],
            [],
        ]
        for envelope in cases:
            with self.subTest(envelope=envelope):
                error = refusal(bridge.render_synthesis, envelope,
                                frontier_report(), snapshot(), NOW)
                self.assertEqual(error.reason, bridge.INPUT_INVALID)

    def test_gate_admission_precedes_frontier_admission(self):
        error = refusal(bridge.render_synthesis, gate(verdict="REJECT"), None,
                        "not-a-snapshot", NOW)
        self.assertEqual(error.reason, bridge.GATE_VERDICT_REJECT)


class TestFrontierFailClosed(unittest.TestCase):
    def assert_unavailable(self, report, gate_value=None):
        error = refusal(bridge.render_synthesis,
                        gate_value if gate_value is not None else gate(),
                        report, snapshot(), NOW)
        self.assertEqual(error.reason, bridge.FRONTIER_UNAVAILABLE)

    def test_absent_and_unreadable_frontiers_fail_closed(self):
        bad_reports = {
            "none": None,
            "list": [1, 2],
            "string": FRONTIER_SCHEMA,
            "number": 0,
            "schema_missing": {k: v for k, v in frontier_report().items()
                               if k != "schema"},
            "schema_wrong": frontier_report(schema="jarvis.m01.context_budget_frontier/2"),
            "schema_none": frontier_report(schema=None),
            "status_no_point": frontier_report(status="NO_ADMISSIBLE_POINT"),
            "status_missing": {k: v for k, v in frontier_report().items()
                               if k != "status"},
            "frontier_empty": frontier_report(frontier=[]),
            "frontier_not_list": frontier_report(frontier={"rank": 1}),
            "frontier_head_not_mapping": frontier_report(frontier=[42]),
            "head_rank_not_one": frontier_report(
                frontier=[ranked_point(rank=2)]),
            "head_rank_bool": frontier_report(
                frontier=[ranked_point(rank=True)]),
            "head_rank_missing": frontier_report(
                frontier=[{k: v for k, v in ranked_point().items() if k != "rank"}]),
            "head_config_empty": frontier_report(
                frontier=[ranked_point(config_id="")]),
            "head_config_bad": frontier_report(
                frontier=[ranked_point(config_id="ctx 8k")]),
            "head_not_mapping_keys": frontier_report(
                frontier=[{k: v for k, v in ranked_point().items() if k != "config_id"}]),
            "sha_missing": {k: v for k, v in frontier_report().items()
                            if k != "frontier_sha256"},
            "sha_short": frontier_report(frontier_sha256=GRAPH_SHA[:-1]),
            "sha_upper": frontier_report(frontier_sha256=GRAPH_SHA.upper()),
            "sha_none": frontier_report(frontier_sha256=None),
            "ceilings_missing": {k: v for k, v in frontier_report().items()
                                 if k != "ceilings"},
            "ceilings_none": frontier_report(ceilings=None),
            "ceilings_missing_key": frontier_report(
                ceilings={"ram_ceiling_mib": RAM_CEILING,
                          "min_memory_headroom_mib": HEADROOM}),
            "ceilings_extra_key": frontier_report(
                ceilings=ceilings(soft_limit=True)),
            "ram_zero": frontier_report(ceilings=ceilings(ram_ceiling_mib=0)),
            "ram_negative": frontier_report(
                ceilings=ceilings(ram_ceiling_mib=-1.0)),
            "ram_string": frontier_report(
                ceilings=ceilings(ram_ceiling_mib=str(RAM_CEILING))),
            "ram_bool": frontier_report(
                ceilings=ceilings(ram_ceiling_mib=True)),
            "headroom_negative": frontier_report(
                ceilings=ceilings(min_memory_headroom_mib=-1.0)),
            "latency_nan": frontier_report(
                ceilings=ceilings(max_latency_ms=float("nan"))),
            "latency_negative": frontier_report(
                ceilings=ceilings(max_latency_ms=-1.0)),
            "latency_string": frontier_report(
                ceilings=ceilings(max_latency_ms="800")),
        }
        for label, report in bad_reports.items():
            with self.subTest(case=label):
                self.assert_unavailable(report)

    def test_non_canonicalizable_report_also_fails_closed(self):
        report = frontier_report()
        report["counts"]["admissible"] = float("nan")  # unrepresentable payload
        self.assert_unavailable(report)

    def test_unavailable_frontier_beats_a_valid_snapshot(self):
        error = refusal(bridge.render_synthesis, gate(), None, "not-a-snapshot", NOW)
        self.assertEqual(error.reason, bridge.FRONTIER_UNAVAILABLE)

    def test_admitted_boundary_values_render(self):
        no_latency = bridge.render_synthesis(
            gate(), frontier_report(ceilings=ceilings(max_latency_ms=None)),
            snapshot(), NOW
        )
        self.assertIn("latence max sans plafond", no_latency.text)
        zero_headroom = bridge.render_synthesis(
            gate(), frontier_report(ceilings=ceilings(min_memory_headroom_mib=0)),
            snapshot(), NOW
        )
        self.assertIn("marge minimale 0 MiB", zero_headroom.text)
        partial = bridge.render_synthesis(
            gate(decision="PARTIAL"), frontier_report(), snapshot(), NOW
        )
        self.assertIn("décision PARTIAL", partial.text)


class TestViewRefusalPropagation(unittest.TestCase):
    def test_invalid_snapshot_is_reported_as_synthesis_refused(self):
        bad = snapshot(items=[{"criterion": "R13"}])
        error = refusal(bridge.render_synthesis, gate(), frontier_report(), bad, NOW)
        self.assertEqual(error.reason, bridge.SYNTHESIS_REFUSED)
        self.assertEqual(error.detail, view_module.INPUT_INVALID)

    def test_fabrication_request_is_reported_with_the_view_reason(self):
        error = refusal(bridge.render_synthesis, gate(), frontier_report(),
                        snapshot(eta="5 minutes"), NOW)
        self.assertEqual(error.reason, bridge.SYNTHESIS_REFUSED)
        self.assertEqual(error.detail, view_module.FABRICATION_NOT_ADMITTED)

    def test_counter_mismatch_is_reported_with_the_view_reason(self):
        error = refusal(bridge.render_synthesis, gate(), frontier_report(),
                        snapshot(counts={"verified": 99}), NOW)
        self.assertEqual(error.reason, bridge.SYNTHESIS_REFUSED)
        self.assertEqual(error.detail, view_module.MISMATCH)

    def test_freshness_override_passes_through_to_the_view(self):
        result = bridge.render_synthesis(
            gate(), frontier_report(), snapshot(), NOW, freshness_seconds=60
        )
        self.assertEqual(result.view.freshness_seconds, 60)
        self.assertIn("ATTENTION", result.text)


class TestModuleContract(unittest.TestCase):
    def test_declared_reasons_and_schemas(self):
        self.assertEqual(
            bridge.SCHEMA, "V27-M05-SYNTHESIS-JUDGMENT-BUDGET-BRIDGE/1"
        )
        self.assertEqual(bridge.VIEW_SCHEMA, view_module.SCHEMA)
        for reason in bridge.REASONS:
            self.assertIn(reason, bridge.__all__)
        self.assertEqual(bridge.RENDERABLE_VERDICTS, frozenset({"APPROVE"}))
        self.assertEqual(bridge.GATE_DECISIONS,
                         ("COMPLETE", "PARTIAL", "UNKNOWN"))

    def test_bridge_refusal_exposes_machine_readable_fields(self):
        error = refusal(bridge.render_synthesis, None, None, None, NOW)
        self.assertEqual(error.reason, bridge.INPUT_INVALID)
        self.assertTrue(error.detail)
        self.assertIsInstance(error, Exception)

    def test_provenance_digest_matches_reference_canonical_form(self):
        # Same canonical JSON contract as M02 provenance_digest / M01 canonical.
        self.assertEqual(
            bridge.provenance_digest({"b": 1, "a": 2}), digest_of({"b": 1, "a": 2})
        )
        self.assertEqual(bridge.canonical_json({"b": 1, "a": 2}), '{"a":2,"b":1}')


if __name__ == "__main__":
    unittest.main()
