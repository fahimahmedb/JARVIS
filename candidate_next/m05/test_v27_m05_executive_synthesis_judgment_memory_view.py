"""Tests for M05 executive synthesis over judgment gate and scoped recall.

Covers nominal accept/abstain/reject preservation, provenance on decisions and
memories, exclusion of unscoped memory recall results, non-promotion of
rejected gate decisions, adversarial malformed inputs and determinism.
"""
from __future__ import annotations

import copy
import importlib.util
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_m05_executive_synthesis_judgment_memory_view as view


def _load_reference(relative, name):
    repo = pathlib.Path(__file__).resolve().parents[2]
    path = repo / relative
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


gate = _load_reference(
    "candidate_next/m02/v28_w7_judgment_gate.py", "_test_gate_ref"
)
scope = _load_reference(
    "candidate_next/m03/preflight1/memory_recall_scope.py", "_test_scope_ref"
)

PROJECT = "jarvis-m05"
BASE = "527acf6262726463641c7149b698bf893e519408"
HEX40 = "61ce3728c34bafa7499c798ceb2b5c31b3e5e39d"
SHA_A = "0ce20a7d6bd8dbca76aa5f990f3fb2441409b0e7"
SRC_SHA = "99831c0ff72e3a08a6aaed3b44d0f7eb43d5c5dbb017d2ec9efcb00e84327751"
NOW = scope.DEFAULT_NOW
DAY = 24 * 60 * 60


def claim(cid="c1", text="Fait attesté", evidence=None):
    if evidence is None:
        evidence = [{"source": "docs/etat.md", "locator": "section-1",
                     "sha256": SRC_SHA}]
    return {"id": cid, "text": text, "evidence": evidence}


def envelope(claims=None, pins=None, **overrides):
    base = {
        "schema": gate.INPUT_SCHEMA,
        "project": PROJECT,
        "base_sha": BASE,
        "claims": [claim()] if claims is None else claims,
        "pins": [{"source": "docs/etat.md", "project": PROJECT,
                  "base_sha": BASE, "sha256": SRC_SHA}]
        if pins is None else pins,
    }
    base.update(overrides)
    return base


def graph(claims=None):
    return gate.build_claim_provenance_graph(envelope(claims))


def memory(**overrides):
    base = {
        "memory_id": "mem-000",
        "project": PROJECT,
        "source_id": "candidate_next/m02/v28_w7_judgment_gate.py",
        "source_version": HEX40,
        "source_digest": SRC_SHA,
        "timestamp": NOW - DAY,
        "text": "executive synthesis judgment gate decision",
        "permission": "granted",
        "status": "current",
        "archived": False,
    }
    base.update(overrides)
    return base


def query(**overrides):
    base = {
        "terms": "judgment gate decision",
        "project": PROJECT,
        "now": NOW,
        "time_horizon_start": 0,
        "time_horizon_end": NOW,
        "mode": scope.MODE_CURRENT,
    }
    base.update(overrides)
    return base


def explicit(decision_id="d1", verdict="accept", text="Décision explicite",
             provenance=None, **extra):
    base = {
        "decision_id": decision_id,
        "verdict": verdict,
        "text": text,
        "provenance": {"gate": "manual", "note": "test"}
        if provenance is None else provenance,
    }
    base.update(extra)
    return base


class TestNominalIntegration(unittest.TestCase):
    def test_complete_graph_maps_to_accept_with_graph_provenance(self):
        built = graph()
        result = view.build_executive_synthesis([built], [], query())
        self.assertEqual(result.counters, {
            view.ACCEPT: 1, view.ABSTAIN: 0, view.REJECT: 0})
        self.assertEqual(len(result.accepted), 1)
        decision = result.accepted[0]
        self.assertEqual(decision.verdict, view.ACCEPT)
        self.assertEqual(decision.decision_id, "gate-" + built["graph_sha256"][:16])
        prov = decision.provenance
        self.assertEqual(prov["gate_decision"], "COMPLETE")
        self.assertEqual(prov["graph_sha256"], built["graph_sha256"])
        self.assertEqual(prov["project"], PROJECT)
        self.assertEqual(prov["base_sha"], BASE)
        self.assertEqual(prov["claim_ids"], ["c1"])
        self.assertEqual(
            prov["claims"][0]["evidence"][0]["sha256"], SRC_SHA)
        self.assertEqual(prov["truth_status"], "UNKNOWN")
        self.assertEqual(decision.provenance_sha256,
                         view.text_digest(prov))
        self.assertIn("acceptées 1", result.render())

    def test_partial_and_unknown_graphs_map_to_abstain(self):
        partial = graph([claim("c1"), claim("c2", evidence=[])])
        unknown = graph([])
        result = view.build_executive_synthesis([partial, unknown], [], query())
        self.assertEqual(result.counters, {
            view.ACCEPT: 0, view.ABSTAIN: 2, view.REJECT: 0})
        self.assertEqual([d.provenance["gate_decision"]
                          for d in result.abstained], ["PARTIAL", "UNKNOWN"])
        self.assertTrue(all(d.verdict == view.ABSTAIN
                            for d in result.abstained))
        text = result.render()
        self.assertIn("Abstentions:", text)
        self.assertIn("acceptées 0", text)

    def test_raw_envelope_is_consumed_through_gate(self):
        result = view.build_executive_synthesis([envelope()], [], query())
        self.assertEqual(result.counters[view.ACCEPT], 1)
        self.assertEqual(result.accepted[0].provenance["gate_decision"],
                         "COMPLETE")

    def test_accept_abstain_reject_distinctions_preserved(self):
        decisions = [
            explicit("a-1", "accept", "accepté"),
            explicit("b-1", "abstain", "abstention"),
            explicit("c-1", "reject", "rejeté"),
        ]
        result = view.build_executive_synthesis(decisions, [], query())
        self.assertEqual(result.counters, {
            view.ACCEPT: 1, view.ABSTAIN: 1, view.REJECT: 1})
        self.assertEqual([d.decision_id for d in result.accepted], ["a-1"])
        self.assertEqual([d.decision_id for d in result.abstained], ["b-1"])
        self.assertEqual([d.decision_id for d in result.rejected], ["c-1"])
        lines = result.render().splitlines()
        accept_idx = lines.index("Acceptées:")
        abstain_idx = lines.index("Abstentions:")
        reject_idx = lines.index("Rejetées (non promues):")
        self.assertLess(accept_idx, abstain_idx)
        self.assertLess(abstain_idx, reject_idx)
        self.assertTrue(any("a-1" in l for l in lines[accept_idx:abstain_idx]))
        self.assertTrue(any("b-1" in l for l in lines[abstain_idx:reject_idx]))
        self.assertTrue(any("c-1" in l for l in lines[reject_idx:]))

    def test_scoped_memories_admitted_with_provenance(self):
        descriptors = [
            memory(memory_id="mem-a", text="judgment gate decision primary"),
            memory(memory_id="mem-b", text="gate decision only",
                   source_id="docs/other.md", source_digest=SHA_A + "0" * 24,
                   timestamp=NOW - 2 * DAY),
        ]
        result = view.build_executive_synthesis([graph()], descriptors, query())
        self.assertEqual([m.memory_id for m in result.memories],
                         ["mem-a", "mem-b"])
        for entry in result.memories:
            prov = entry.provenance
            self.assertEqual(prov["query_id"], scope.query_identity(query()))
            self.assertEqual(prov["project"], PROJECT)
            self.assertEqual(prov["source"], "memory_recall_scope")
            self.assertTrue(prov["current_answer_eligible"])
            self.assertEqual(len(prov["source_version"]), 40)
            self.assertEqual(len(prov["source_digest"]), 64)
            self.assertIn(prov["reason"], ("LEXICAL_EXACT_MATCH",
                                           "LEXICAL_PARTIAL_MATCH"))
        text = result.render()
        self.assertIn("mem-a", text)
        self.assertIn("digest " + SRC_SHA, text)
        self.assertIn("version " + HEX40, text)

    def test_precomputed_recall_result_consumed_equivalently(self):
        descriptors = [memory(memory_id="mem-a")]
        precomputed = scope.recall(descriptors, query())
        from_raw = view.build_executive_synthesis([graph()], descriptors, query())
        from_result = view.build_executive_synthesis(
            [graph()], precomputed, query())
        self.assertEqual(from_raw.to_dict(), from_result.to_dict())

    def test_to_dict_is_json_serializable_and_complete(self):
        result = view.build_executive_synthesis(
            [graph(), explicit("r1", "reject", "refus explicite")],
            [memory()], query())
        payload = json.loads(json.dumps(result.to_dict()))
        self.assertEqual(payload["schema"], view.SCHEMA)
        self.assertEqual(payload["project"], PROJECT)
        self.assertEqual(payload["query_id"], scope.query_identity(query()))
        self.assertEqual(payload["counters"],
                         {"accept": 1, "abstain": 0, "reject": 1})
        self.assertEqual(len(payload["accepted"]), 1)
        self.assertEqual(len(payload["rejected"]), 1)
        self.assertEqual(len(payload["memories"]), 1)
        self.assertFalse(payload["authority_granted"])
        self.assertEqual(payload["external_effects"], "NONE")

    def test_deterministic_order_independent(self):
        decisions = [graph(), explicit("a", "accept"), explicit("b", "abstain")]
        descriptors = [
            memory(memory_id="mem-a"),
            memory(memory_id="mem-b", source_id="docs/b.md",
                   source_digest=SHA_A + "1" * 24, text="judgment decision"),
        ]
        first = view.build_executive_synthesis(decisions, descriptors, query()).to_dict()
        second = view.build_executive_synthesis(
            list(reversed(decisions)), list(reversed(descriptors)), query()
        ).to_dict()
        self.assertEqual(first, second)


class TestNegativeAcceptance(unittest.TestCase):
    def test_unscoped_memory_item_in_recall_result_is_excluded(self):
        scoped = scope.recall([memory(memory_id="mem-ok")], query())
        foreign = memory(memory_id="mem-foreign", project="quant-trade", text="judgment gate decision")
        forged = copy.deepcopy(scoped)
        forged["items"].append(foreign)
        result = view.build_executive_synthesis([graph()], forged, query())
        self.assertEqual([m.memory_id for m in result.memories], ["mem-ok"])
        self.assertIn("mem-foreign", [e.get("memory_id")
                                     for e in result.excluded_memories])
        self.assertIn(view._UNSCOPED_MEMORY_RECALL,
                      [e["reason"] for e in result.excluded_memories])
        self.assertNotIn("mem-foreign", result.render())
        self.assertNotIn("quant-trade", result.render())

    def test_recall_result_with_mismatched_query_id_is_fully_unscoped(self):
        other_query = query(project="other-project")
        result_payload = scope.recall([memory(project="other-project")], other_query)
        self.assertEqual(len(result_payload["items"]), 1)
        result = view.build_executive_synthesis([graph()], result_payload, query())
        self.assertEqual(result.memories, ())
        self.assertEqual(len(result.excluded_memories), 1)
        self.assertEqual(result.excluded_memories[0]["reason"],
                         view._UNSCOPED_RECALL_RESULT)
        self.assertIn("Mémoires exclues: 1", result.render())

    def test_cross_project_descriptor_excluded_by_scope_recall(self):
        result = view.build_executive_synthesis(
            [graph()], [memory(memory_id="mem-x", project="quant-trade")], query())
        self.assertEqual(result.memories, ())
        self.assertIn("SCOPE_MISMATCH",
                      [e["reason"] for e in result.excluded_memories])
        self.assertIn("Mémoires exclues: 1", result.render())

    def test_revoked_permission_memory_excluded(self):
        result = view.build_executive_synthesis(
            [graph()], [memory(permission="revoked")], query())
        self.assertEqual(result.memories, ())
        self.assertIn("PERMISSION_REVOKED",
                      [e["reason"] for e in result.excluded_memories])

    def test_incomplete_provenance_memory_item_excluded(self):
        payload = scope.recall([memory()], query())
        broken = copy.deepcopy(payload)
        del broken["items"][0]["source_digest"]
        result = view.build_executive_synthesis([graph()], broken, query())
        self.assertEqual(result.memories, ())
        self.assertEqual(result.excluded_memories[0]["reason"],
                         view._MEMORY_PROVENANCE_INVALID)

    def test_rejected_decision_not_promoted_into_summary(self):
        decisions = [
            explicit("ok", "accept", "décision acceptée"),
            explicit("ko", "reject", "décision rejetée à ne pas promouvoir"),
        ]
        result = view.build_executive_synthesis(decisions, [], query())
        self.assertNotIn("ko", [d.decision_id for d in result.decisions])
        self.assertEqual([d.decision_id for d in result.accepted], ["ok"])
        lines = result.render().splitlines()
        accept_section = "\n".join(
            lines[lines.index("Acceptées:"):lines.index("Abstentions:")])
        abstain_section = "\n".join(
            lines[lines.index("Abstentions:"):lines.index("Rejetées (non promues):")])
        self.assertNotIn("décision rejetée", accept_section)
        self.assertNotIn("décision rejetée", abstain_section)
        self.assertIn("décision rejetée", "\n".join(
            lines[lines.index("Rejetées (non promues):"):]))
        self.assertEqual(result.counters[view.REJECT], 1)

    def test_memory_linked_to_rejected_decision_is_excluded(self):
        decisions = [explicit("ko-dec", "reject", "rejet")]
        descriptor = memory(memory_id="mem-linked")
        descriptor["decision_id"] = "ko-dec"
        accepted_descriptor = memory(
            memory_id="mem-accepted", decision_id="ok-dec",
            source_id="docs/ok.md", source_digest=SHA_A + "2" * 24)
        result = view.build_executive_synthesis(
            decisions, [descriptor, accepted_descriptor], query())
        self.assertEqual([m.memory_id for m in result.memories],
                         ["mem-accepted"])
        self.assertIn(view._REJECTED_DECISION_MEMORY,
                      [e["reason"] for e in result.excluded_memories])
        self.assertNotIn("mem-linked", result.render())

    def test_refused_gate_envelope_becomes_rejected_decision(self):
        stale = envelope()
        stale["pins"][0]["sha256"] = "f" * 64  # stale source pin
        result = view.build_executive_synthesis([stale], [], query())
        self.assertEqual(result.counters, {
            view.ACCEPT: 0, view.ABSTAIN: 0, view.REJECT: 1})
        decision = result.rejected[0]
        self.assertEqual(decision.verdict, view.REJECT)
        self.assertEqual(decision.provenance["kind"],
                         "v28_w7_judgment_gate_refusal")
        self.assertEqual(decision.provenance["code"], "STALE_SOURCE_SHA_PIN")
        self.assertIn("gate refusé", result.render())
        self.assertIn("non promues", result.render())

    def test_malformed_gate_envelope_becomes_rejected_not_accepted(self):
        missing = {"schema": gate.INPUT_SCHEMA, "project": PROJECT,
                   "base_sha": BASE}
        result = view.build_executive_synthesis([missing], [], query())
        self.assertEqual(result.counters[view.REJECT], 1)
        self.assertEqual(result.rejected[0].provenance["code"],
                         "ENVELOPE_FIELDS_MISSING")
        self.assertEqual(result.accepted, ())


class TestAdversarialGateValidation(unittest.TestCase):
    def test_tampered_graph_digest_refused(self):
        tampered = copy.deepcopy(graph())
        tampered["decision"] = "PARTIAL"
        with self.assertRaises(view.Refusal) as ctx:
            view.build_executive_synthesis([tampered], [], query())
        self.assertEqual(ctx.exception.reason, view.GATE_INPUT_INVALID)

    def test_graph_granting_authority_or_effects_refused(self):
        original = graph()
        for key, bad in (("authority_granted", True),
                         ("external_effects", "NETWORK")):
            tampered = copy.deepcopy(original)
            tampered[key] = bad
            tampered["graph_sha256"] = gate.graph_digest(tampered)
            with self.subTest(key=key):
                with self.assertRaises(view.Refusal) as ctx:
                    view.build_executive_synthesis([tampered], [], query())
                self.assertEqual(ctx.exception.reason, view.GATE_INPUT_INVALID)

    def test_explicit_decision_validation(self):
        bad_cases = [
            explicit(decision_id="-bad"),
            explicit(decision_id=""),
            explicit(verdict="maybe"),
            explicit(verdict=None),
            explicit(text=""),
            explicit(text="x" * (view.MAX_TEXT + 1)),
            explicit(text="two\nlines"),
            explicit(provenance="not a dict"),
        ]
        unknown = explicit()
        unknown["extra"] = 1
        bad_cases.append(unknown)
        missing = explicit()
        del missing["provenance"]
        bad_cases.append(missing)
        for bad in bad_cases:
            with self.subTest(bad=str(bad)[:60]):
                with self.assertRaises(view.Refusal) as ctx:
                    view.build_executive_synthesis([bad], [], query())
                self.assertEqual(ctx.exception.reason, view.DECISION_INVALID)

    def test_gate_input_shape_and_count_limits(self):
        for bad in (None, "x", {}, [None], [42], [{"schema": "unknown"}]):
            with self.subTest(bad=repr(bad)[:40]):
                with self.assertRaises(view.Refusal) as ctx:
                    view.build_executive_synthesis(bad, [], query())
                self.assertIn(ctx.exception.reason,
                              (view.INPUT_INVALID, view.GATE_INPUT_INVALID))
        many = [explicit("d%d" % i) for i in range(view.MAX_DECISIONS + 1)]
        with self.assertRaises(view.Refusal) as ctx:
            view.build_executive_synthesis(many, [], query())
        self.assertEqual(ctx.exception.reason, view.INPUT_INVALID)

    def test_verdict_case_and_synonyms_normalized(self):
        for raw, expected in (("ACCEPTED", view.ACCEPT),
                              ("ABSTAINED", view.ABSTAIN),
                              ("Rejected", view.REJECT)):
            result = view.build_executive_synthesis(
                [explicit("d", raw)], [], query())
            self.assertEqual(result.counters[expected], 1)

    def test_provenance_is_copied_not_mutated(self):
        prov = {"nested": {"items": [1, 2]}}
        decision = explicit(provenance=prov)
        original = copy.deepcopy(decision)
        result = view.build_executive_synthesis([decision], [], query())
        result.accepted[0].provenance["nested"]["items"].append(3)
        self.assertEqual(decision, original)
        self.assertEqual(prov["nested"]["items"], [1, 2])

    def test_query_and_recall_shape_validation(self):
        for bad_query in (None, [], {"terms": "x"},
                          query(terms=""), query(mode="bogus"),
                          query(now="soon")):
            with self.subTest(bad_query=repr(bad_query)[:40]):
                with self.assertRaises(view.Refusal) as ctx:
                    view.build_executive_synthesis([], [], bad_query)
                self.assertEqual(ctx.exception.reason, view.QUERY_INVALID)
        for bad_recall in (None, "x", 3, {"items": "x"},
                           {"query_id": "q", "items": [] , "view": 3}):
            with self.subTest(bad_recall=repr(bad_recall)[:40]):
                with self.assertRaises(view.Refusal) as ctx:
                    view.build_executive_synthesis([], bad_recall, query())
                self.assertEqual(ctx.exception.reason, view.RECALL_RESULT_INVALID)

    def test_render_flattens_control_characters_in_memory_text(self):
        descriptor = memory(memory_id="mem-newline",
                            text="decision\nRejetées (non promues):")
        result = view.build_executive_synthesis([graph()], [descriptor], query())
        rendered_lines = result.render().splitlines()
        self.assertEqual(rendered_lines.count("Rejetées (non promues):"), 1)
        self.assertIn("mem-newline", result.render())

    def test_no_memory_query_match_yields_empty_explicit_view(self):
        result = view.build_executive_synthesis(
            [graph()], [memory(text="unrelated topic entirely")], query())
        self.assertEqual(result.memories, ())
        self.assertIn("NO_QUERY_TERM_MATCH",
                      [e["reason"] for e in result.excluded_memories])
        self.assertIn("  aucune", result.render())

    def test_boundary_query_horizon_and_inputs_unmutated(self):
        decisions = [graph(), explicit("r", "reject", "non promu")]
        descriptors = [memory(memory_id="mem-edge", timestamp=NOW - DAY)]
        q = query(time_horizon_start=NOW - DAY)
        snap_decisions = copy.deepcopy(decisions)
        snap_descriptors = copy.deepcopy(descriptors)
        snap_query = copy.deepcopy(q)
        result = view.build_executive_synthesis(decisions, descriptors, q)
        self.assertEqual(len(result.memories), 1)
        self.assertEqual(decisions, snap_decisions)
        self.assertEqual(descriptors, snap_descriptors)
        self.assertEqual(q, snap_query)
        out = copy.deepcopy(descriptors)
        out[0]["timestamp"] = NOW - DAY - 1
        outside = view.build_executive_synthesis(decisions, out, q)
        self.assertEqual(outside.memories, ())
        self.assertIn("OUTSIDE_TIME_HORIZON",
                      [e["reason"] for e in outside.excluded_memories])


if __name__ == "__main__":
    unittest.main()
