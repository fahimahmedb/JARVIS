"""Acceptance tests for the pure V28-W7 claim provenance graph builder.

All fixtures are synthetic in-memory values.  No source text, network, model,
production registry or external authority is used.  Run from the repository
root with the Controller's exact unittest discovery command.
"""

from __future__ import annotations

import copy
import hashlib
import json
import pathlib
import re
import socket
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v28_w7_judgment_gate import (
    ATTESTED,
    COMPLETE,
    GRAPH_SCHEMA,
    INPUT_SCHEMA,
    MAX_CLAIMS,
    MAX_EVIDENCE_PER_CLAIM,
    MAX_SOURCE_PINS,
    PARTIAL,
    UNKNOWN,
    WITNESSED_BY,
    ProvenanceRefusal,
    build_claim_provenance_graph,
    build_graph,
    build_provenance_graph,
    canonical_json,
    encode_graph,
    graph_digest,
    provenance_digest,
)

PROJECT = "JARVIS"
BASE = "523400ffe4099802460a4118a1c3bcd0b4008d3a"
OTHER_BASE = "0" * 40
DA = "a" * 64
DB = "b" * 64
DC = "c" * 64
SOURCE_A = "docs/a.md"
SOURCE_B = "docs/b.md"


def pin(source=SOURCE_A, *, project=PROJECT, base_sha=BASE, sha256=DA):
    return {
        "source": source,
        "project": project,
        "base_sha": base_sha,
        "sha256": sha256,
    }


def evidence(source=SOURCE_A, *, locator="L1-L2", sha256=DA):
    return {"source": source, "locator": locator, "sha256": sha256}


def claim(claim_id="claim:1", text="A synthetic claim.", items=None):
    if items is None:
        items = [evidence()]
    return {"id": claim_id, "text": text, "evidence": items}


def envelope(claims=None, pins=None, *, project=PROJECT, base_sha=BASE):
    if claims is None:
        claims = [claim()]
    if pins is None:
        pins = [pin()]
    return {
        "schema": INPUT_SCHEMA,
        "project": project,
        "base_sha": base_sha,
        "claims": claims,
        "pins": pins,
    }


class GraphTestCase(unittest.TestCase):
    def assert_refusal(self, value, code, path=None):
        with self.assertRaises(ProvenanceRefusal) as context:
            build_claim_provenance_graph(value)
        self.assertEqual(context.exception.code, code)
        if path is not None:
            self.assertEqual(context.exception.path, path)
        self.assertIn(code, str(context.exception))
        return context.exception

    def assert_valid_graph(self, graph):
        self.assertEqual(graph["schema"], GRAPH_SCHEMA)
        self.assertEqual(graph["truth_status"], UNKNOWN)
        self.assertFalse(graph["authority_granted"])
        self.assertEqual(graph["external_effects"], "NONE")
        self.assertEqual(graph_digest(graph), graph["graph_sha256"])
        self.assertEqual(json.loads(encode_graph(graph)), graph)
        for digest in (
            graph["graph_sha256"],
            graph["digests"]["claim_set_sha256"],
            graph["digests"]["pin_registry_sha256"],
            graph["digests"]["edge_set_sha256"],
        ):
            self.assertRegex(digest, re.compile(r"[0-9a-f]{64}"))


class NominalGraphTests(GraphTestCase):
    def test_single_claim_builds_complete_pinned_graph(self):
        graph = build_claim_provenance_graph(envelope())

        self.assert_valid_graph(graph)
        self.assertEqual(graph["decision"], COMPLETE)
        self.assertEqual(graph["project"], PROJECT)
        self.assertEqual(graph["base_sha"], BASE)
        self.assertEqual(graph["unknowns"], [])
        self.assertEqual(len(graph["claims"]), 1)
        self.assertEqual(len(graph["sources"]), 1)
        self.assertEqual(len(graph["edges"]), 1)

        node = graph["claims"][0]
        self.assertEqual(node["id"], "claim:1")
        self.assertEqual(node["provenance_status"], ATTESTED)
        self.assertEqual(
            node["text_sha256"],
            hashlib.sha256(b"A synthetic claim.").hexdigest(),
        )
        self.assertEqual(node["evidence"][0]["source"], SOURCE_A)
        self.assertEqual(node["evidence"][0]["sha256"], DA)
        edge = graph["edges"][0]
        self.assertEqual(edge["relation"], WITNESSED_BY)
        self.assertEqual(edge["claim"], node["id"])
        self.assertEqual(edge["source"], SOURCE_A)
        self.assertEqual(edge["evidence_sha256"], node["evidence"][0]["evidence_sha256"])

    def test_shared_source_is_one_node_with_distinct_witness_edges(self):
        claims = [
            claim("claim:2", "Second", [evidence(locator="L8")]),
            claim(
                "claim:1",
                "First",
                [evidence(locator="L2"), evidence(locator="L1")],
            ),
        ]
        graph = build_claim_provenance_graph(envelope(claims))

        self.assertEqual(graph["decision"], COMPLETE)
        self.assertEqual([item["source"] for item in graph["sources"]], [SOURCE_A])
        self.assertEqual(len(graph["edges"]), 3)
        self.assertEqual([item["id"] for item in graph["claims"]], ["claim:1", "claim:2"])
        self.assertEqual(
            [(item["claim"], item["locator"]) for item in graph["edges"]],
            [("claim:1", "L1"), ("claim:1", "L2"), ("claim:2", "L8")],
        )
        self.assertEqual(len({item["edge_sha256"] for item in graph["edges"]}), 3)

    def test_two_sources_are_sorted_and_bound_to_their_own_pins(self):
        request = envelope(
            [claim(items=[evidence(SOURCE_B, sha256=DB), evidence()])],
            [pin(SOURCE_B, sha256=DB), pin()],
        )
        graph = build_claim_provenance_graph(request)

        self.assertEqual(
            [item["source"] for item in graph["sources"]], [SOURCE_A, SOURCE_B]
        )
        self.assertEqual(
            [item["sha256"] for item in graph["sources"]], [DA, DB]
        )
        self.assertEqual(len(graph["edges"]), 2)

    def test_input_order_does_not_change_graph_or_any_digest(self):
        first = envelope(
            [
                claim("c:2", "Deux", [evidence(SOURCE_B, sha256=DB)]),
                claim(
                    "c:1",
                    "Un",
                    [evidence(locator="L2"), evidence(locator="L1")],
                ),
            ],
            [pin(), pin(SOURCE_B, sha256=DB)],
        )
        reordered = copy.deepcopy(first)
        reordered["claims"].reverse()
        reordered["pins"].reverse()
        for item in reordered["claims"]:
            item["evidence"].reverse()

        left = build_claim_provenance_graph(first)
        right = build_claim_provenance_graph(reordered)
        self.assertEqual(left, right)
        self.assertEqual(encode_graph(left), encode_graph(right))

    def test_builder_aliases_have_identical_behavior(self):
        request = envelope()
        expected = build_claim_provenance_graph(request)
        self.assertEqual(build_provenance_graph(request), expected)
        self.assertEqual(build_graph(request), expected)

    def test_canonical_json_and_graph_digest_are_independently_reproducible(self):
        graph = build_claim_provenance_graph(envelope())
        body = {key: value for key, value in graph.items() if key != "graph_sha256"}
        encoded = json.dumps(
            body,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        self.assertEqual(canonical_json(body), encoded)
        self.assertEqual(graph["graph_sha256"], hashlib.sha256(encoded.encode()).hexdigest())
        self.assertEqual(provenance_digest(body), graph["graph_sha256"])

    def test_unicode_is_preserved_without_ascii_escaping(self):
        request = envelope([claim(text="Le reçu est vérifiable · café")])
        graph = build_claim_provenance_graph(request)
        self.assertIn("café", encode_graph(graph))
        self.assertNotIn("\\u00e9", encode_graph(graph))
        self.assertEqual(json.loads(encode_graph(graph))["claims"][0]["text"], "Le reçu est vérifiable · café")

    def test_inputs_are_not_mutated(self):
        request = envelope(
            [claim(items=[evidence(locator="L2"), evidence(locator="L1")])]
        )
        before = copy.deepcopy(request)
        build_claim_provenance_graph(request)
        self.assertEqual(request, before)

    def test_outputs_do_not_alias_mutable_input_containers(self):
        request = envelope()
        graph = build_claim_provenance_graph(request)
        request["claims"][0]["text"] = "Changed later"
        request["claims"][0]["evidence"][0]["locator"] = "L999"
        request["pins"][0]["sha256"] = DC
        self.assertEqual(graph["claims"][0]["text"], "A synthetic claim.")
        self.assertEqual(graph["claims"][0]["evidence"][0]["locator"], "L1-L2")
        self.assertEqual(graph["sources"][0]["sha256"], DA)

    def test_changing_claim_text_changes_claim_and_graph_digests(self):
        original = build_claim_provenance_graph(envelope())
        changed = build_claim_provenance_graph(envelope([claim(text="A different claim.")]))
        self.assertNotEqual(
            original["claims"][0]["claim_sha256"], changed["claims"][0]["claim_sha256"]
        )
        self.assertNotEqual(original["graph_sha256"], changed["graph_sha256"])

    def test_tampering_invalidates_recomputed_graph_digest(self):
        graph = build_claim_provenance_graph(envelope())
        expected = graph["graph_sha256"]
        graph["claims"][0]["text"] = "Tampered"
        self.assertNotEqual(graph_digest(graph), expected)


class EmptyAndPartialGraphTests(GraphTestCase):
    def test_empty_claim_list_is_explicit_unknown_not_a_refusal(self):
        graph = build_claim_provenance_graph(envelope(claims=[], pins=[]))

        self.assert_valid_graph(graph)
        self.assertEqual(graph["decision"], UNKNOWN)
        self.assertEqual(graph["claims"], [])
        self.assertEqual(graph["sources"], [])
        self.assertEqual(graph["edges"], [])
        self.assertEqual(
            graph["unknowns"],
            [{"claim": UNKNOWN, "reason": "CLAIMS_EMPTY", "status": UNKNOWN}],
        )

    def test_empty_evidence_list_is_explicit_unknown(self):
        graph = build_claim_provenance_graph(envelope([claim(items=[])], []))

        self.assert_valid_graph(graph)
        self.assertEqual(graph["decision"], UNKNOWN)
        self.assertEqual(graph["claims"][0]["provenance_status"], UNKNOWN)
        self.assertEqual(graph["claims"][0]["evidence"], [])
        self.assertEqual(graph["edges"], [])
        self.assertEqual(
            graph["unknowns"],
            [{"claim": "claim:1", "reason": "EVIDENCE_ABSENT", "status": UNKNOWN}],
        )

    def test_mixed_attested_and_absent_evidence_is_partial(self):
        request = envelope([claim(), claim("claim:2", "No evidence", [])])
        graph = build_claim_provenance_graph(request)

        self.assertEqual(graph["decision"], PARTIAL)
        self.assertEqual(
            [item["provenance_status"] for item in graph["claims"]],
            [ATTESTED, UNKNOWN],
        )
        self.assertEqual(len(graph["edges"]), 1)
        self.assertEqual(graph["unknowns"][0]["claim"], "claim:2")
        self.assertEqual(graph["truth_status"], UNKNOWN)

    def test_all_absent_evidence_is_unknown_even_with_many_claims(self):
        request = envelope(
            [claim("c:2", "Two", []), claim("c:1", "One", [])], []
        )
        graph = build_claim_provenance_graph(request)
        self.assertEqual(graph["decision"], UNKNOWN)
        self.assertEqual(
            [item["claim"] for item in graph["unknowns"]], ["c:1", "c:2"]
        )

    def test_missing_evidence_field_is_refused_rather_than_treated_as_empty(self):
        incomplete = claim()
        del incomplete["evidence"]
        self.assert_refusal(envelope([incomplete]), "CLAIM_FIELDS_MISSING")


class StalePinAndScopeTests(GraphTestCase):
    def test_stale_git_base_pin_refuses_whole_graph(self):
        request = envelope(pins=[pin(base_sha=OTHER_BASE)])
        self.assert_refusal(request, "STALE_BASE_SHA_PIN", "pins[0].base_sha")

    def test_stale_source_sha_pin_refuses_whole_graph(self):
        request = envelope(pins=[pin(sha256=DB)])
        self.assert_refusal(request, "STALE_SOURCE_SHA_PIN", "claims[0].evidence[0].sha256")

    def test_well_formed_but_unknown_evidence_digest_is_not_accepted(self):
        request = envelope([claim(items=[evidence(sha256=DC)])])
        self.assert_refusal(request, "STALE_SOURCE_SHA_PIN")

    def test_project_scope_mismatch_refuses_even_with_matching_hashes(self):
        request = envelope(pins=[pin(project="JARVIS-recette")])
        self.assert_refusal(request, "PROJECT_SCOPE_MISMATCH", "pins[0].project")

    def test_scope_mismatch_in_unused_pin_also_fails_closed(self):
        request = envelope(pins=[pin(), pin(SOURCE_B, project="other", sha256=DB)])
        self.assert_refusal(request, "PROJECT_SCOPE_MISMATCH", "pins[1].project")

    def test_stale_unused_base_pin_also_fails_closed(self):
        request = envelope(pins=[pin(), pin(SOURCE_B, base_sha=OTHER_BASE, sha256=DB)])
        self.assert_refusal(request, "STALE_BASE_SHA_PIN", "pins[1].base_sha")

    def test_evidence_without_a_declared_current_pin_is_refused(self):
        request = envelope(pins=[])
        self.assert_refusal(request, "SOURCE_PIN_MISSING", "claims[0].evidence[0].source")


class StructuralRefusalTests(GraphTestCase):
    def test_envelope_must_be_an_exact_object(self):
        for bad in (None, [], "claims", 1, True):
            with self.subTest(value=repr(bad)):
                self.assert_refusal(bad, "ENVELOPE_SHAPE_INVALID")

    def test_every_envelope_field_is_required_and_extras_are_refused(self):
        for key in envelope():
            with self.subTest(missing=key):
                bad = envelope()
                del bad[key]
                self.assert_refusal(bad, "ENVELOPE_FIELDS_MISSING")
        bad = envelope()
        bad["authority"] = "granted"
        self.assert_refusal(bad, "ENVELOPE_FIELDS_UNEXPECTED")

    def test_schema_project_and_base_sha_are_strict(self):
        self.assert_refusal(envelope() | {"schema": "other"}, "SCHEMA_MISMATCH")
        for bad_project in ("", " bad", "bad project", "a/b", True, None, "a" * 65):
            with self.subTest(project=repr(bad_project)):
                self.assert_refusal(envelope(project=bad_project), "PROJECT_INVALID")
        for bad_base in ("", BASE.upper(), BASE[:-1], "g" * 40, 40, None):
            with self.subTest(base=repr(bad_base)):
                self.assert_refusal(envelope(base_sha=bad_base), "BASE_SHA_INVALID")

    def test_claim_and_pin_containers_must_be_bounded_lists(self):
        self.assert_refusal(envelope(claims={}), "CLAIMS_SHAPE_INVALID")
        self.assert_refusal(envelope(pins={}), "PINS_SHAPE_INVALID")
        self.assert_refusal(envelope(pins=[pin()] * (MAX_SOURCE_PINS + 1)), "TOO_MANY_SOURCE_PINS")
        too_many = [claim(f"c:{index}", "x", []) for index in range(MAX_CLAIMS + 1)]
        self.assert_refusal(envelope(too_many, []), "TOO_MANY_CLAIMS")

    def test_maximum_empty_claim_batch_is_valid_and_deterministic(self):
        claims = [claim(f"c:{index:03d}", "x", []) for index in range(MAX_CLAIMS)]
        graph = build_claim_provenance_graph(envelope(claims, []))
        self.assertEqual(len(graph["claims"]), MAX_CLAIMS)
        self.assertEqual(graph["decision"], UNKNOWN)
        self.assertEqual(len(graph["unknowns"]), MAX_CLAIMS)

    def test_claim_fields_types_and_identifier_are_strict(self):
        for key in ("id", "text", "evidence"):
            with self.subTest(missing=key):
                bad = claim()
                del bad[key]
                self.assert_refusal(envelope([bad]), "CLAIM_FIELDS_MISSING")
        self.assert_refusal(envelope([claim() | {"extra": 1}]), "CLAIM_FIELDS_UNEXPECTED")
        for bad_id in ("", " bad", "bad id", "/bad", True, None, "a" * 97):
            with self.subTest(claim_id=repr(bad_id)):
                self.assert_refusal(envelope([claim(bad_id)]), "CLAIM_ID_INVALID")
        for bad_text in ("", " untrimmed", "line\nbreak", "\x00", True, None):
            with self.subTest(text=repr(bad_text)):
                self.assert_refusal(envelope([claim(text=bad_text)]), "CLAIM_TEXT_INVALID")
        self.assert_refusal(envelope([claim(items={})]), "EVIDENCE_SHAPE_INVALID")

    def test_duplicate_claim_ids_are_refused(self):
        self.assert_refusal(envelope([claim(), claim()]), "DUPLICATE_CLAIM_ID")

    def test_evidence_fields_are_required_and_exact(self):
        for key in ("source", "locator", "sha256"):
            with self.subTest(missing=key):
                bad = evidence()
                del bad[key]
                self.assert_refusal(envelope([claim(items=[bad])]), "EVIDENCE_FIELDS_MISSING")
        self.assert_refusal(
            envelope([claim(items=[evidence() | {"text": "source text"}])]),
            "EVIDENCE_FIELDS_UNEXPECTED",
        )

    def test_evidence_values_and_digest_format_are_strict(self):
        for key, values, code in (
            ("source", ("", " bad", "bad\nsource", None, 1), "EVIDENCE_SOURCE_INVALID"),
            ("locator", ("", " bad", "bad\nlocator", None, False), "EVIDENCE_LOCATOR_INVALID"),
            ("sha256", ("", DA.upper(), DA[:-1], "g" * 64, None, 64), "EVIDENCE_SHA256_INVALID"),
        ):
            for value in values:
                with self.subTest(field=key, value=repr(value)):
                    self.assert_refusal(
                        envelope([claim(items=[evidence(**{key: value})])]), code
                    )

    def test_duplicate_source_locator_pair_is_refused_but_two_locators_are_valid(self):
        duplicate = [evidence(locator="L1"), evidence(locator="L1")]
        self.assert_refusal(
            envelope([claim(items=duplicate)]), "DUPLICATE_EVIDENCE_LOCATOR"
        )
        graph = build_claim_provenance_graph(
            envelope([claim(items=[evidence(locator="L1"), evidence(locator="L2")])])
        )
        self.assertEqual(len(graph["edges"]), 2)

    def test_per_claim_evidence_bound_is_enforced(self):
        items = [evidence(locator=f"L{index}") for index in range(MAX_EVIDENCE_PER_CLAIM + 1)]
        self.assert_refusal(envelope([claim(items=items)]), "TOO_MUCH_CLAIM_EVIDENCE")

    def test_pin_fields_are_required_and_exact(self):
        for key in ("source", "project", "base_sha", "sha256"):
            with self.subTest(missing=key):
                bad = pin()
                del bad[key]
                self.assert_refusal(envelope(pins=[bad]), "PIN_FIELDS_MISSING")
        self.assert_refusal(
            envelope(pins=[pin() | {"verified": True}]), "PIN_FIELDS_UNEXPECTED"
        )

    def test_pin_values_and_duplicate_sources_are_strict(self):
        self.assert_refusal(envelope(pins=[pin(""), pin()]), "PIN_SOURCE_INVALID")
        self.assert_refusal(envelope(pins=[pin(sha256=DA.upper())]), "PIN_SHA256_INVALID")
        self.assert_refusal(envelope(pins=[pin(), pin()]), "DUPLICATE_SOURCE_PIN")


class PurityTests(GraphTestCase):
    def test_build_succeeds_with_file_and_network_boundaries_armed(self):
        request = envelope()
        with mock.patch("builtins.open", side_effect=AssertionError("unexpected file I/O")), \
                mock.patch("socket.create_connection", side_effect=AssertionError("unexpected network")), \
                mock.patch("socket.socket", side_effect=AssertionError("unexpected socket")):
            graph = build_claim_provenance_graph(request)
        self.assertEqual(graph["decision"], COMPLETE)
        self.assertEqual(graph["external_effects"], "NONE")

    def test_canonical_json_rejects_non_json_and_non_finite_values(self):
        for bad in ({"x": object()}, {"x": float("nan")}, {"x": float("inf")}):
            with self.subTest(value=repr(bad)):
                with self.assertRaises((TypeError, ValueError)):
                    canonical_json(bad)

    def test_refusal_exposes_stable_code_path_and_value_error_contract(self):
        error = self.assert_refusal({}, "ENVELOPE_FIELDS_MISSING", "envelope")
        self.assertIsInstance(error, ValueError)
        self.assertEqual(str(error), "ENVELOPE_FIELDS_MISSING at envelope")


if __name__ == "__main__":
    unittest.main()
