"""Deterministic V27 tests: schema boundary rejection matrix.

Run from the repository root exactly as the Controller does:

    python3 -m unittest discover -s candidate_next/m02 \
        -p test_v27_schema_boundary_rejection_matrix.py

Local DEV candidate tests only: synthetic fixtures, no I/O, no network, no
model, no execution.  The file asserts the six acceptance criteria:

* the boundary matrix rejects malformed, oversized, missing and type-confused
  intent payloads with stable error codes published in ``REJECTION_MATRIX``;
* freshness and lineage checks preserve valid payloads while recording exact
  rejection reasons;
* idempotent replay of identical schema-boundary inputs yields identical
  decisions and no side effects;
* unknown fields or nested depth overflow are rejected before any downstream
  state change;
* stale or contradictory source lineage cannot be normalized into an accepted
  intent;
* replay of a previously rejected payload remains rejected after restart.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import FrozenInstanceError
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_schema_boundary_rejection_matrix as matrix  # noqa: E402

SCHEMA_VERSION = "jarvis.structured-intent.v1"
REFERENCE = "2026-12-25T12:00:00Z"
CURRENT_VALID_AT = "2026-12-26T00:00:00Z"
OBSERVED_AT = "2026-12-25T11:00:00Z"

DIGEST_A = "a" * 64
DIGEST_B = "b" * 64


def make_envelope():
    return {
        "schema_version": SCHEMA_VERSION,
        "allowed_intents": [
            {
                "intent_id": "i1",
                "intent": "summarize",
                "source": "doc",
                "revision": "v1",
                "right": "r1",
            }
        ],
        "minimal_evidence_needs": {"i1": ["ev-1"]},
        "sources": {"doc": ["v1"]},
        "current_rights": {
            "r1": {
                "intent": "summarize",
                "source": "doc",
                "revision": "v1",
                "status": "active",
            }
        },
    }


def make_proposal(intent_id="i1", receipt=None):
    return {
        "schema_version": SCHEMA_VERSION,
        "intents": [
            {
                "intent_id": intent_id,
                "intent": "summarize",
                "source": "doc",
                "revision": "v1",
                "right": "r1",
                "evidence_needs": ["ev-1"],
                "actual_effect": "none",
            }
        ],
        "receipt": {"note": "synthetic"} if receipt is None else receipt,
    }


def raw(proposal=None):
    return json.dumps(make_proposal() if proposal is None else proposal)


def fresh_refs(valid_at=CURRENT_VALID_AT, *, identity="doc", version="v1", observed_at=OBSERVED_AT):
    return {identity: matrix.SourceRef(identity, version, valid_at, observed_at)}


def evaluate(payload, *, envelope=None, refs=None, versions=None, acl=None,
             lineage=None, evidence=None):
    return matrix.evaluate_intent_matrix(
        payload,
        make_envelope() if envelope is None else envelope,
        source_refs=fresh_refs() if refs is None else refs,
        current_versions={"doc": "v1"} if versions is None else versions,
        current_acl={"doc": True} if acl is None else acl,
        reference_time=REFERENCE,
        lineage=lineage,
        evidence=evidence,
    )


def make_matrix():
    return matrix.SchemaBoundaryMatrix()


def submit(gate, replay_id, payload=None, **kwargs):
    """Submit with the default synthetic context unless overridden."""

    kwargs.setdefault("envelope", make_envelope())
    kwargs.setdefault("source_refs", fresh_refs())
    kwargs.setdefault("current_versions", {"doc": "v1"})
    kwargs.setdefault("current_acl", {"doc": True})
    kwargs.setdefault("reference_time", REFERENCE)
    return gate.submit(
        replay_id,
        raw() if payload is None else payload,
        kwargs.pop("envelope"),
        **kwargs,
    )


# --- argument lineage fixtures (synthetic, mirrors preflight1 contract) ----


def premise(nid, claim, source, revision, digest, value=None):
    node = {
        "id": nid,
        "kind": "PREMISE",
        "fact": "OBSERVED",
        "claim": claim,
        "source": source,
        "revision": revision,
        "digest": digest,
    }
    if value is not None:
        node["value"] = value
    return node


def conclusion(nid, supports, complete=False):
    return {
        "id": nid,
        "kind": "CONCLUSION",
        "fact": "INFERRED",
        "supports": list(supports),
        "asserts_complete": complete,
    }


def lineage_result(nodes, authorization="auth:synthetic-1"):
    return {"authorization": authorization, "nodes": nodes}


def evidence(*records):
    return {"sources": list(records)}


def attested(source, rights="ACTIVE", current=None, revisions=None):
    record = {"source": source, "rights": rights}
    if current is not None:
        record["current_revision"] = current
    if revisions is not None:
        record["revisions"] = revisions
    return record


def supported_context():
    """Fully supported lineage plus its evidence registry."""

    record = attested("sa", current="r1", revisions={"r0": DIGEST_A, "r1": DIGEST_A})
    return (
        lineage_result([premise("p1", "claim_a", "sa", "r1", DIGEST_A)]),
        evidence(record),
    )


ALL_CHECKS = ("transport", "boundary", "schema", "freshness", "lineage")
NO_LINEAGE_CHECKS = ("transport", "boundary", "schema", "freshness")


class MatrixTestCase(unittest.TestCase):
    """Shared assertions: every emitted code must sit in the published matrix."""

    def assertMatrixClosed(self, result):
        for rejection in result.rejections:
            self.assertIn(rejection.code, matrix.REJECTION_MATRIX)
            self.assertEqual(
                rejection.category, matrix.REJECTION_MATRIX[rejection.code]
            )
            self.assertNotEqual(
                rejection.category, matrix.RejectionCategory.UNCLASSIFIED.value
            )
        for diagnostic in result.freshness_rejections:
            self.assertIsInstance(diagnostic.count, int)

    def assertRejected(self, result, code=None):
        self.assertFalse(result.accepted)
        self.assertIsNone(result.intent_state)
        self.assertEqual(result.execution_status, "NOT_EXECUTED")
        self.assertIs(result.execution_admitted, False)
        self.assertTrue(result.rejections)
        self.assertMatrixClosed(result)
        if code is not None:
            self.assertIn(code, result.error_codes)


# --- criterion 1: stable rejection codes for adversarial payloads ---------


class TransportRejectionTests(MatrixTestCase):
    def test_nominal_payload_is_accepted(self):
        result = evaluate(raw())
        self.assertTrue(result.accepted)
        self.assertEqual(result.rejections, ())
        self.assertEqual(result.checks_passed, NO_LINEAGE_CHECKS)
        self.assertEqual(result.intent_state["intents"][0]["intent_id"], "i1")
        self.assertEqual(result.execution_status, "NOT_EXECUTED")
        self.assertIs(result.execution_admitted, False)

    def test_evaluation_is_deterministic(self):
        first = evaluate(raw()).as_dict()
        second = evaluate(raw()).as_dict()
        self.assertEqual(first, second)

    def test_truncated_json_is_rejected(self):
        result = evaluate(raw()[:-3])
        self.assertRejected(result, "MALFORMED_JSON")
        self.assertEqual(result.error_codes, ("MALFORMED_JSON",))
        self.assertEqual(result.categories, ("MALFORMED",))
        self.assertEqual(result.checks_passed, ())

    def test_empty_string_is_rejected(self):
        self.assertRejected(evaluate(""), "MALFORMED_JSON")

    def test_single_quoted_json_is_rejected(self):
        self.assertRejected(evaluate("{'schema_version': 'x'}"), "MALFORMED_JSON")

    def test_non_finite_json_literals_are_rejected(self):
        for literal in ("NaN", "Infinity", "-Infinity"):
            with self.subTest(literal=literal):
                payload = raw().replace('"note": "synthetic"', f'"note": {literal}')
                self.assertRejected(evaluate(payload), "MALFORMED_JSON")

    def test_duplicate_object_keys_are_rejected(self):
        payload = raw().replace(
            '"receipt": {"note": "synthetic"}',
            '"receipt": {"note": "one", "note": "two"}',
        )
        self.assertIn('"note": "one"', payload)
        self.assertRejected(evaluate(payload), "MALFORMED_JSON")

    def test_invalid_utf8_bytes_are_rejected(self):
        self.assertRejected(evaluate(b"\xff\xfe not json"), "MALFORMED_JSON")

    def test_valid_utf8_bytes_are_accepted(self):
        result = evaluate(raw().encode("utf-8"))
        self.assertTrue(result.accepted)

    def test_non_object_roots_are_rejected(self):
        for text in ("[1, 2, 3]", '"just a string"', "42", "null", "true"):
            with self.subTest(text=text):
                result = evaluate(text)
                self.assertRejected(result, "MALFORMED_PAYLOAD")
                self.assertEqual(result.categories, ("MALFORMED",))

    def test_non_text_inputs_are_type_confused_as_payloads(self):
        for value in (None, 42, 3.5, ["x"], {"x": 1}, True):
            with self.subTest(value=value):
                self.assertRejected(evaluate(value), "MALFORMED_PAYLOAD")

    def test_oversized_payload_is_rejected_before_parsing(self):
        result = evaluate("x" * (matrix.MAX_PAYLOAD_BYTES + 1))
        self.assertRejected(result, "PAYLOAD_TOO_LARGE")
        self.assertEqual(result.categories, ("OVERSIZED",))

    def test_payload_at_size_limit_is_still_accepted(self):
        filler = {f"k{index:02d}": "x" * 2000 for index in range(32)}
        base = len(json.dumps(make_proposal(receipt=dict(filler, pad=""))))
        length = matrix.MAX_PAYLOAD_BYTES - base
        self.assertGreaterEqual(length, 0)
        self.assertLessEqual(length, matrix.MAX_VALUE_LENGTH)
        text = json.dumps(make_proposal(receipt=dict(filler, pad="y" * length)))
        self.assertEqual(len(text), matrix.MAX_PAYLOAD_BYTES)
        result = evaluate(text)
        self.assertTrue(result.accepted)

    def test_one_character_over_the_limit_is_rejected(self):
        filler = {f"k{index:02d}": "x" * 2000 for index in range(32)}
        base = len(json.dumps(make_proposal(receipt=dict(filler, pad=""))))
        length = matrix.MAX_PAYLOAD_BYTES - base
        text = json.dumps(make_proposal(receipt=dict(filler, pad="y" * length))) + " "
        self.assertEqual(len(text), matrix.MAX_PAYLOAD_BYTES + 1)
        self.assertRejected(evaluate(text), "PAYLOAD_TOO_LARGE")


class BoundaryAndSchemaMatrixTests(MatrixTestCase):
    def test_unknown_top_level_field_is_rejected(self):
        proposal = make_proposal()
        proposal["surprise"] = "x"
        result = evaluate(raw(proposal))
        self.assertRejected(result, "UNSUPPORTED_FIELD")
        self.assertEqual(result.categories, ("UNKNOWN_FIELD",))
        self.assertEqual(result.checks_passed, ("transport", "boundary"))

    def test_unknown_intent_field_is_rejected(self):
        proposal = make_proposal()
        proposal["intents"][0]["extra"] = True
        result = evaluate(raw(proposal))
        self.assertRejected(result, "UNSUPPORTED_FIELD")
        self.assertEqual(result.categories, ("UNKNOWN_FIELD",))

    def test_oversized_string_value_is_rejected(self):
        result = evaluate(raw(make_proposal(receipt={"blob": "x" * (matrix.MAX_VALUE_LENGTH + 1)})))
        self.assertRejected(result, "OVERSIZED_VALUE")
        self.assertEqual(result.categories, ("OVERSIZED",))
        self.assertEqual(result.rejections[0].path, "$.receipt.blob")

    def test_oversized_intent_identifier_is_rejected(self):
        result = evaluate(raw(make_proposal(intent_id="i" * (matrix.MAX_VALUE_LENGTH + 1))))
        self.assertRejected(result, "OVERSIZED_VALUE")
        self.assertEqual(result.rejections[0].path, "$.intents[0].intent_id")

    def test_huge_integer_value_is_rejected(self):
        result = evaluate(raw(make_proposal(receipt={"n": 10 ** matrix.MAX_NUMBER_DIGITS})))
        self.assertRejected(result, "OVERSIZED_VALUE")
        self.assertEqual(result.rejections[0].path, "$.receipt.n")

    def test_non_finite_number_from_caller_envelope_is_rejected(self):
        envelope = make_envelope()
        envelope["sources"]["doc"].append(float("inf"))
        result = evaluate(raw(), envelope=envelope)
        self.assertRejected(result, "NON_FINITE_NUMBER")
        self.assertEqual(result.rejections[0].path, "envelope.sources.doc[1]")

    def test_non_json_value_in_envelope_is_type_confused(self):
        envelope = make_envelope()
        envelope["sources"]["doc2"] = {"v1"}
        result = evaluate(raw(), envelope=envelope)
        self.assertRejected(result, "NON_JSON_VALUE")
        self.assertEqual(result.categories, ("TYPE_CONFUSION",))
        self.assertEqual(result.rejections[0].path, "envelope.sources.doc2")

    def test_nested_depth_overflow_is_rejected(self):
        receipt: dict = {}
        node = receipt
        for _ in range(matrix.MAX_DEPTH + 4):
            child = {}
            node["n"] = child
            node = child
        result = evaluate(raw(make_proposal(receipt=receipt)))
        self.assertRejected(result, "DEPTH_OVERFLOW")
        self.assertEqual(result.categories, ("DEPTH_OVERFLOW",))
        self.assertTrue(result.rejections[0].path.startswith("$.receipt"))

    def test_moderate_nesting_is_accepted(self):
        receipt: dict = {}
        node = receipt
        for _ in range(3):
            child = {}
            node["n"] = child
            node = child
        self.assertTrue(evaluate(raw(make_proposal(receipt=receipt))).accepted)

    def test_oversized_array_is_rejected(self):
        proposal = make_proposal()
        proposal["intents"][0]["evidence_needs"] = [
            f"need-{index}" for index in range(matrix.MAX_CONTAINER_ITEMS + 1)
        ]
        result = evaluate(raw(proposal))
        self.assertRejected(result, "CONTAINER_TOO_LARGE")
        self.assertEqual(result.categories, ("OVERSIZED",))
        self.assertEqual(result.rejections[0].path, "$.intents[0].evidence_needs")

    def test_oversized_object_is_rejected(self):
        receipt = {f"key-{i}": i for i in range(matrix.MAX_CONTAINER_ITEMS + 1)}
        result = evaluate(raw(make_proposal(receipt=receipt)))
        self.assertRejected(result, "CONTAINER_TOO_LARGE")
        self.assertEqual(result.rejections[0].path, "$.receipt")

    def test_non_object_envelope_is_rejected(self):
        result = evaluate(raw(), envelope=[])
        self.assertRejected(result, "MALFORMED_ENVELOPE")
        self.assertEqual(result.rejections[0].path, "envelope")

    def test_missing_required_intent_field_is_rejected(self):
        proposal = make_proposal()
        del proposal["intents"][0]["revision"]
        result = evaluate(raw(proposal))
        self.assertRejected(result, "MISSING_FIELD")
        self.assertEqual(result.categories, ("MISSING",))
        self.assertEqual(result.rejections[0].path, "$.intents[0].revision")

    def test_missing_receipt_field_is_rejected(self):
        proposal = make_proposal()
        del proposal["receipt"]
        result = evaluate(raw(proposal))
        self.assertRejected(result, "MISSING_FIELD")
        self.assertIn("$.receipt", [item.path for item in result.rejections])

    def test_type_confused_intent_container_is_rejected(self):
        proposal = make_proposal()
        proposal["intents"] = {"0": proposal["intents"][0]}
        result = evaluate(raw(proposal))
        self.assertRejected(result, "INVALID_FIELD_VALUE")
        self.assertEqual(result.categories, ("TYPE_CONFUSION",))

    def test_type_confused_scalar_field_is_rejected_not_coerced(self):
        proposal = make_proposal()
        proposal["intents"][0]["intent_id"] = 1
        result = evaluate(raw(proposal))
        self.assertRejected(result, "INVALID_FIELD_VALUE")
        self.assertEqual(result.categories, ("TYPE_CONFUSION",))

    def test_type_confused_receipt_is_rejected(self):
        result = evaluate(raw(make_proposal(receipt=["not", "a", "dict"])))
        self.assertRejected(result, "INVALID_FIELD_VALUE")
        self.assertEqual(result.categories, ("TYPE_CONFUSION",))

    def test_surrounding_whitespace_is_rejected_not_trimmed(self):
        proposal = make_proposal()
        proposal["intents"][0]["intent"] = " summarize"
        result = evaluate(raw(proposal))
        self.assertRejected(result, "INVALID_FIELD_VALUE")
        self.assertEqual(result.rejections[0].path, "$.intents[0].intent")

    def test_empty_string_field_is_rejected(self):
        proposal = make_proposal()
        proposal["intents"][0]["right"] = ""
        self.assertRejected(evaluate(raw(proposal)), "INVALID_FIELD_VALUE")

    def test_wrong_schema_version_is_rejected(self):
        proposal = make_proposal()
        proposal["schema_version"] = "jarvis.structured-intent.v0"
        self.assertRejected(evaluate(raw(proposal)), "UNSUPPORTED_SCHEMA_VERSION")

    def test_empty_intent_list_is_rejected(self):
        payload = json.dumps(
            {
                "schema_version": SCHEMA_VERSION,
                "intents": [],
                "receipt": {"note": "synthetic"},
            }
        )
        self.assertRejected(evaluate(payload), "EMPTY_INTENT_LIST")

    def test_duplicate_intent_identity_is_rejected(self):
        proposal = make_proposal()
        proposal["intents"].append(deepcopy(proposal["intents"][0]))
        self.assertRejected(evaluate(raw(proposal)), "DUPLICATE_INTENT")

    def test_revoked_right_is_rejected_as_unauthorized(self):
        envelope = make_envelope()
        envelope["current_rights"]["r1"]["status"] = "revoked"
        result = evaluate(raw(), envelope=envelope)
        self.assertRejected(result, "RIGHT_REVOKED")
        self.assertEqual(result.categories, ("UNAUTHORIZED",))

    def test_intention_outside_the_grant_is_rejected(self):
        proposal = make_proposal()
        proposal["intents"][0]["intent"] = "delete"
        result = evaluate(raw(proposal))
        self.assertRejected(result, "INTENT_OUTSIDE_GRANT")

    def test_undeclared_actual_effect_is_rejected(self):
        proposal = make_proposal()
        proposal["intents"][0]["actual_effect"] = "deleted the file"
        self.assertRejected(evaluate(raw(proposal)), "UNSUPPORTED_ACTUAL_EFFECT")

    def test_boundary_and_payload_inputs_are_not_mutated(self):
        payload = raw()
        envelope = make_envelope()
        before = deepcopy(envelope)
        matrix.evaluate_intent_matrix(
            payload,
            envelope,
            source_refs=fresh_refs(),
            current_versions={"doc": "v1"},
            current_acl={"doc": True},
            reference_time=REFERENCE,
        )
        self.assertEqual(envelope, before)

    def test_rejection_records_are_immutable(self):
        result = evaluate("not json")
        with self.assertRaises(FrozenInstanceError):
            result.rejections[0].code = "OTHER"

    def test_publication_matrix_is_read_only(self):
        with self.assertRaises(TypeError):
            matrix.REJECTION_MATRIX["NEW_CODE"] = "MALFORMED"

    def test_publication_matrix_covers_the_published_categories(self):
        categories = {category.value for category in matrix.RejectionCategory}
        self.assertTrue(set(matrix.REJECTION_MATRIX.values()) <= categories)
        self.assertIn(
            matrix.RejectionCategory.UNCLASSIFIED.value,
            categories,
        )
        for code, category in matrix.REJECTION_MATRIX.items():
            self.assertEqual(matrix.category_of(code), category)

    def test_unpublished_code_falls_back_to_unclassified(self):
        self.assertEqual(
            matrix.category_of("SOME_FUTURE_CODE"),
            matrix.RejectionCategory.UNCLASSIFIED.value,
        )
        self.assertEqual(
            matrix.category_of(None),
            matrix.RejectionCategory.UNCLASSIFIED.value,
        )


# --- criterion 2: freshness and lineage preserve valid payloads ----------


class FreshnessRejectionTests(MatrixTestCase):
    def test_current_evidence_is_accepted(self):
        result = evaluate(raw())
        self.assertTrue(result.accepted)
        self.assertEqual(result.rejections, ())
        self.assertEqual(result.freshness_rejections, ())
        self.assertEqual(result.intent_state["intents"][0]["source"], "doc")

    def test_stale_validity_cutoff_is_rejected_with_exact_reason(self):
        result = evaluate(raw(), refs=fresh_refs(valid_at="2026-12-25T00:00:00Z"))
        self.assertRejected(result, "STALE_SOURCE_EVIDENCE")
        self.assertEqual(result.categories, ("STALE",))
        self.assertEqual(result.rejections[0].path, "$.intents[0].revision")
        self.assertEqual(
            [(d.status, d.reason, d.count) for d in result.freshness_rejections],
            [("stale", "VALIDITY_CUTOFF_PASSED", 1)],
        )

    def test_missing_provenance_reference_is_rejected(self):
        result = evaluate(raw(), refs={})
        self.assertRejected(result, "EVIDENCE_ABSENT")
        self.assertEqual(result.categories, ("MISSING",))
        self.assertEqual(result.rejections[0].path, "$.intents[0].source")

    def test_unauthorized_acl_is_rejected(self):
        result = evaluate(raw(), acl={"doc": False})
        self.assertRejected(result, "STALE_SOURCE_EVIDENCE")
        self.assertEqual(
            [(d.status, d.reason) for d in result.freshness_rejections],
            [("inaccessible", "CURRENT_ACL_NOT_GRANTED")],
        )

    def test_unknown_current_revision_is_rejected(self):
        result = evaluate(
            raw(),
            refs=fresh_refs(version="v2"),
            versions={"doc": "v2"},
        )
        self.assertRejected(result, "STALE_SOURCE_EVIDENCE")

    def test_malformed_validity_cutoff_is_rejected(self):
        result = evaluate(raw(), refs=fresh_refs(valid_at="not-a-timestamp"))
        self.assertRejected(result, "STALE_SOURCE_EVIDENCE")

    def test_missing_reference_time_is_rejected(self):
        result = matrix.evaluate_intent_matrix(
            raw(),
            make_envelope(),
            source_refs=fresh_refs(),
            current_versions={"doc": "v1"},
            current_acl={"doc": True},
            reference_time=None,
        )
        self.assertRejected(result, "STALE_SOURCE_EVIDENCE")
        self.assertEqual(
            [(d.status, d.reason) for d in result.freshness_rejections],
            [("conflicting", "MISSING_REFERENCE_TIME")],
        )

    def test_invalid_reference_time_is_rejected(self):
        result = matrix.evaluate_intent_matrix(
            raw(),
            make_envelope(),
            source_refs=fresh_refs(),
            current_versions={"doc": "v1"},
            current_acl={"doc": True},
            reference_time="not-a-timestamp",
        )
        self.assertRejected(result, "STALE_SOURCE_EVIDENCE")

    def test_future_observation_is_rejected(self):
        result = evaluate(raw(), refs=fresh_refs(observed_at="2026-12-27T00:00:00Z"))
        self.assertRejected(result, "STALE_SOURCE_EVIDENCE")
        self.assertEqual(
            [(d.status, d.reason) for d in result.freshness_rejections],
            [("conflicting", "FUTURE_OBSERVATION")],
        )

    def test_contradictory_same_identity_records_reason_and_stays_rejected(self):
        refs = fresh_refs()
        refs["doc_copy"] = matrix.SourceRef(
            "doc", "v1", CURRENT_VALID_AT, "2026-12-25T10:00:00Z"
        )
        result = evaluate(raw(), refs=refs)
        self.assertRejected(result, "STALE_SOURCE_EVIDENCE")
        self.assertEqual(
            [(d.status, d.reason, d.count) for d in result.freshness_rejections],
            [("conflicting", "CONTRADICTORY_SAME_ID_VERSION", 1)],
        )

    def test_superseded_evidence_is_rejected(self):
        refs = {
            "doc": matrix.SourceRef("doc", "v1", CURRENT_VALID_AT, OBSERVED_AT, superseded=True)
        }
        result = evaluate(raw(), refs=refs)
        self.assertRejected(result, "STALE_SOURCE_EVIDENCE")
        self.assertEqual(
            [(d.status, d.reason) for d in result.freshness_rejections],
            [("stale", "EXPLICITLY_SUPERSEDED")],
        )

    def test_stale_evidence_never_produces_intent_state(self):
        result = evaluate(raw(), refs=fresh_refs(valid_at="2020-01-01T00:00:00Z"))
        self.assertRejected(result, "STALE_SOURCE_EVIDENCE")
        self.assertEqual(result.checks_passed, ("transport", "boundary", "schema"))

    def test_unrelated_unauthorized_identity_is_recorded_but_payload_preserved(self):
        refs = fresh_refs()
        refs["ghost"] = matrix.SourceRef("ghost", "v1", CURRENT_VALID_AT, OBSERVED_AT)
        result = evaluate(raw(), refs=refs, acl={"doc": True, "ghost": False})
        self.assertTrue(result.accepted)
        self.assertEqual(result.error_codes, ())
        self.assertEqual(
            [(d.status, d.reason, d.count) for d in result.freshness_rejections],
            [("inaccessible", "CURRENT_ACL_NOT_GRANTED", 1)],
        )

    def test_non_mapping_source_refs_fail_closed(self):
        with self.assertRaises(TypeError):
            evaluate(raw(), refs=["not-a-mapping"])

    def test_non_source_ref_entries_fail_closed(self):
        with self.assertRaises(TypeError):
            evaluate(raw(), refs={"doc": "not-a-ref"})

    def test_freshness_result_is_json_serializable(self):
        result = evaluate(raw(), refs=fresh_refs(valid_at="2020-01-01T00:00:00Z"))
        encoded = json.dumps(result.as_dict())
        self.assertIn("VALIDITY_CUTOFF_PASSED", encoded)


class LineageRejectionTests(MatrixTestCase):
    def test_supported_lineage_preserves_the_payload(self):
        lineage, evidence_registry = supported_context()
        result = evaluate(raw(), lineage=lineage, evidence=evidence_registry)
        self.assertTrue(result.accepted)
        self.assertEqual(result.checks_passed, ALL_CHECKS)
        self.assertEqual(result.error_codes, ())
        self.assertEqual(result.intent_state["intents"][0]["intent_id"], "i1")

    def test_lineage_stage_is_skipped_without_context(self):
        result = evaluate(raw())
        self.assertTrue(result.accepted)
        self.assertNotIn("lineage", result.checks_passed)

    def test_half_supplied_lineage_context_is_rejected(self):
        lineage, evidence_registry = supported_context()
        result = evaluate(raw(), lineage=lineage)
        self.assertRejected(result, "MISSING_LINEAGE_CONTEXT")
        self.assertEqual(result.categories, ("MISSING",))
        result = evaluate(raw(), evidence=evidence_registry)
        self.assertRejected(result, "MISSING_LINEAGE_CONTEXT")

    def test_stale_lineage_cannot_be_accepted(self):
        record = attested("sa", current="r1", revisions={"r0": DIGEST_A, "r1": DIGEST_A})
        result = evaluate(
            raw(),
            lineage=lineage_result([premise("p1", "claim_a", "sa", "r0", DIGEST_A)]),
            evidence=evidence(record),
        )
        self.assertRejected(result, "STALE_LINEAGE")
        self.assertEqual(result.categories, ("STALE",))
        self.assertEqual(result.rejections[0].path, "lineage.nodes.p1")

    def test_stale_lineage_propagates_to_dependent_conclusion(self):
        record = attested("sa", current="r1", revisions={"r0": DIGEST_A, "r1": DIGEST_A})
        result = evaluate(
            raw(),
            lineage=lineage_result(
                [
                    premise("p1", "claim_a", "sa", "r0", DIGEST_A),
                    conclusion("c1", ["p1"]),
                ]
            ),
            evidence=evidence(record),
        )
        self.assertRejected(result, "STALE_LINEAGE")
        self.assertEqual(
            sorted(item.path for item in result.rejections),
            ["lineage.nodes.c1", "lineage.nodes.p1"],
        )

    def test_contradictory_lineage_cannot_be_accepted(self):
        records = evidence(
            attested("sa", current="r1", revisions={"r1": DIGEST_A}),
            attested("sb", current="r1", revisions={"r1": DIGEST_B}),
        )
        result = evaluate(
            raw(),
            lineage=lineage_result(
                [
                    premise("p1", "shared_claim", "sa", "r1", DIGEST_A, 1),
                    premise("p2", "shared_claim", "sb", "r1", DIGEST_B, 2),
                ]
            ),
            evidence=records,
        )
        self.assertRejected(result, "CONTRADICTORY_LINEAGE")
        self.assertEqual(result.categories, ("CONTRADICTORY", "CONTRADICTORY"))
        self.assertEqual(
            sorted(item.path for item in result.rejections),
            ["lineage.nodes.p1", "lineage.nodes.p2"],
        )

    def test_missing_lineage_source_is_rejected(self):
        result = evaluate(
            raw(),
            lineage=lineage_result([premise("p1", "claim_a", "absent", "r1", DIGEST_A)]),
            evidence=evidence(attested("other", current="r1", revisions={"r1": DIGEST_A})),
        )
        self.assertRejected(result, "MISSING_LINEAGE")
        self.assertEqual(result.categories, ("MISSING",))

    def test_revoked_lineage_is_rejected_without_disclosing_the_identity(self):
        record = attested("src:revoked-identity", rights="REVOKED", current="r1",
                          revisions={"r1": DIGEST_A})
        result = evaluate(
            raw(),
            lineage=lineage_result(
                [premise("p1", "claim_a", "src:revoked-identity", "r1", DIGEST_A)]
            ),
            evidence=evidence(record),
        )
        self.assertRejected(result, "REVOKED_LINEAGE")
        self.assertEqual(result.categories, ("UNAUTHORIZED",))
        self.assertNotIn("src:revoked-identity", json.dumps(result.as_dict()))

    def test_unknown_digest_lineage_is_rejected(self):
        record = attested("sa", current="r1", revisions={"r1": None})
        result = evaluate(
            raw(),
            lineage=lineage_result([premise("p1", "claim_a", "sa", "r1", DIGEST_A)]),
            evidence=evidence(record),
        )
        self.assertRejected(result, "UNKNOWN_LINEAGE")
        self.assertEqual(result.categories, ("UNSUPPORTED",))

    def test_digest_mismatch_is_refused_as_lineage_contradiction(self):
        result = evaluate(
            raw(),
            lineage=lineage_result([premise("p1", "claim_a", "sa", "r1", DIGEST_B)]),
            evidence=evidence(attested("sa", current="r1", revisions={"r1": DIGEST_A})),
        )
        self.assertRejected(result, "LINEAGE_DIGEST_MISMATCH")
        self.assertEqual(result.categories, ("CONTRADICTORY",))

    def test_cyclic_support_is_refused(self):
        result = evaluate(
            raw(),
            lineage=lineage_result(
                [
                    conclusion("d1", ["d2"]),
                    {
                        "id": "d2",
                        "kind": "SUBCLAIM",
                        "fact": "INFERRED",
                        "supports": ["d1"],
                        "asserts_complete": False,
                    },
                ]
            ),
            evidence=evidence(),
        )
        self.assertRejected(result, "LINEAGE_CYCLE")

    def test_dangling_support_is_refused(self):
        result = evaluate(
            raw(),
            lineage=lineage_result([conclusion("c1", ["missing-node"])]),
            evidence=evidence(),
        )
        self.assertRejected(result, "LINEAGE_DISCONNECTED_SUPPORT")

    def test_malformed_lineage_envelope_is_refused(self):
        result = evaluate(raw(), lineage={"nodes": []}, evidence=evidence())
        self.assertRejected(result, "LINEAGE_MALFORMED_ENVELOPE")

    def test_premise_declaring_support_is_refused(self):
        node = premise("p1", "claim_a", "sa", "r1", DIGEST_A)
        node["supports"] = []
        result = evaluate(
            raw(),
            lineage=lineage_result([node]),
            evidence=evidence(attested("sa", current="r1", revisions={"r1": DIGEST_A})),
        )
        self.assertRejected(result, "LINEAGE_PREMISE_CANNOT_INFER")
        self.assertEqual(result.categories, ("TYPE_CONFUSION",))

    def test_false_complete_conclusion_is_refused(self):
        record = attested("sa", current="r1", revisions={"r0": DIGEST_A, "r1": DIGEST_A})
        result = evaluate(
            raw(),
            lineage=lineage_result(
                [
                    premise("p1", "claim_a", "sa", "r0", DIGEST_A),
                    conclusion("c1", ["p1"], complete=True),
                ]
            ),
            evidence=evidence(record),
        )
        self.assertRejected(result, "LINEAGE_FALSE_COMPLETE_CONCLUSION")
        self.assertEqual(result.categories, ("UNSUPPORTED",))

    def test_lineage_inputs_are_not_mutated(self):
        lineage, evidence_registry = supported_context()
        lineage_before = deepcopy(lineage)
        evidence_before = deepcopy(evidence_registry)
        evaluate(raw(), lineage=lineage, evidence=evidence_registry)
        self.assertEqual(lineage, lineage_before)
        self.assertEqual(evidence_registry, evidence_before)

    def test_stale_lineage_failure_still_records_freshness_diagnostics(self):
        record = attested("sa", current="r1", revisions={"r0": DIGEST_A, "r1": DIGEST_A})
        result = evaluate(
            raw(),
            refs=fresh_refs(valid_at="2020-01-01T00:00:00Z"),
            lineage=lineage_result([premise("p1", "claim_a", "sa", "r0", DIGEST_A)]),
            evidence=evidence(record),
        )
        self.assertRejected(result, "STALE_SOURCE_EVIDENCE")
        self.assertEqual(result.checks_passed, ("transport", "boundary", "schema"))


# --- criterion 4: rejected before any downstream state change -------------


class StageOrderingTests(MatrixTestCase):
    def test_unknown_field_is_rejected_before_freshness(self):
        proposal = make_proposal()
        proposal["surprise"] = "x"
        result = evaluate(raw(proposal), refs=fresh_refs(valid_at="2020-01-01T00:00:00Z"))
        self.assertEqual(result.error_codes, ("UNSUPPORTED_FIELD",))
        self.assertEqual(result.checks_passed, ("transport", "boundary"))
        self.assertIsNone(result.intent_state)
        self.assertEqual(result.freshness_rejections, ())

    def test_depth_overflow_wins_over_unknown_field(self):
        proposal = make_proposal()
        proposal["surprise"] = "x"
        receipt: dict = {}
        node = receipt
        for _ in range(matrix.MAX_DEPTH + 4):
            child = {}
            node["n"] = child
            node = child
        proposal["receipt"] = receipt
        result = evaluate(raw(proposal))
        self.assertEqual(result.error_codes, ("DEPTH_OVERFLOW",))
        self.assertEqual(result.checks_passed, ("transport",))

    def test_transport_failure_precedes_every_other_stage(self):
        result = evaluate("{bad json", refs=fresh_refs(valid_at="2020-01-01T00:00:00Z"))
        self.assertEqual(result.error_codes, ("MALFORMED_JSON",))
        self.assertEqual(result.checks_passed, ())

    def test_boundary_failure_precedes_schema_and_freshness(self):
        result = evaluate(raw(), envelope=[])
        self.assertEqual(result.error_codes, ("MALFORMED_ENVELOPE",))
        self.assertEqual(result.checks_passed, ("transport",))

    def test_freshness_failure_occurs_after_schema_validation(self):
        result = evaluate(raw(), refs=fresh_refs(valid_at="2020-01-01T00:00:00Z"))
        self.assertEqual(result.error_codes, ("STALE_SOURCE_EVIDENCE",))
        self.assertEqual(result.checks_passed, ("transport", "boundary", "schema"))

    def test_lineage_failure_is_the_final_stage(self):
        result = evaluate(
            raw(),
            lineage=lineage_result([premise("p1", "claim_a", "sa", "r1", DIGEST_A)]),
            evidence=evidence(attested("sa", current="r1", revisions={"r1": None})),
        )
        self.assertRejected(result, "UNKNOWN_LINEAGE")
        self.assertEqual(result.checks_passed, NO_LINEAGE_CHECKS)


# --- criterion 3: idempotent replay, identical decisions, no side effects -


class ReplayIdempotencyTests(MatrixTestCase):
    def test_first_submission_records_one_decision(self):
        gate = make_matrix()
        result = submit(gate, "r1")
        self.assertTrue(result.accepted)
        self.assertFalse(result.replay)
        self.assertEqual(result.replay_id, "r1")
        self.assertEqual(gate.evaluation_count, 1)
        self.assertEqual(gate.replay_count, 0)
        self.assertEqual(gate.accepted_count, 1)
        self.assertEqual(gate.rejected_count, 0)
        self.assertEqual(gate.replay_ids, ("r1",))

    def test_replaying_identical_input_yields_identical_decision(self):
        gate = make_matrix()
        first = submit(gate, "r1")
        again = submit(gate, "r1")
        self.assertEqual(first.decision, again.decision)
        self.assertEqual(first.error_codes, again.error_codes)
        self.assertTrue(again.replay)
        self.assertTrue(again.accepted)
        self.assertEqual(gate.evaluation_count, 1)
        self.assertEqual(gate.replay_count, 1)

    def test_replay_does_not_mutate_recorded_state(self):
        gate = make_matrix()
        submit(gate, "r1")
        before = gate.export_journal()
        submit(gate, "r1")
        self.assertEqual(gate.export_journal(), before)
        self.assertEqual(gate.evaluation_count, 1)
        self.assertEqual(gate.accepted_count, 1)

    def test_rejected_decision_is_replayed_as_rejected(self):
        gate = make_matrix()
        first = submit(gate, "r1", payload="{bad json")
        second = submit(gate, "r1", payload="{bad json")
        self.assertFalse(first.accepted)
        self.assertFalse(second.accepted)
        self.assertTrue(second.replay)
        self.assertEqual(second.decision, first.decision)
        self.assertEqual(gate.evaluation_count, 1)
        self.assertEqual(gate.accepted_count, 0)
        self.assertEqual(gate.rejected_count, 1)

    def test_replayed_intent_state_is_a_detached_copy(self):
        gate = make_matrix()
        submit(gate, "r1")
        again = submit(gate, "r1")
        again.intent_state["intents"].clear()
        self.assertTrue(gate.export_journal()[0]["result"]["intent_state"]["intents"])

    def test_recorded_verdict_owns_the_replay_identifier(self):
        gate = make_matrix()
        submit(gate, "r1")
        swapped = submit(gate, "r1", payload="{different payload")
        self.assertTrue(swapped.accepted)
        self.assertTrue(swapped.replay)
        self.assertEqual(gate.evaluation_count, 1)

    def test_distinct_identifiers_accumulate_independently(self):
        gate = make_matrix()
        submit(gate, "r1")
        submit(gate, "r2", payload="{bad json")
        self.assertEqual(gate.replay_ids, ("r1", "r2"))
        self.assertEqual(gate.accepted_count, 1)
        self.assertEqual(gate.rejected_count, 1)
        self.assertEqual(gate.decision_for("r2")[0], False)
        self.assertIsNone(gate.decision_for("r3"))

    def test_invalid_replay_ids_fail_closed_without_ledger_entry(self):
        gate = make_matrix()
        invalid = ("", " padded", None, 7, "x" * (matrix.MAX_REPLAY_ID_LENGTH + 1))
        for replay_id in invalid:
            with self.subTest(replay_id=replay_id):
                result = submit(gate, replay_id)
                self.assertFalse(result.accepted)
                self.assertEqual(result.error_codes, ("INVALID_REPLAY_ID",))
                self.assertEqual(
                    result.categories, (matrix.RejectionCategory.MALFORMED.value,)
                )
                self.assertIsNone(result.intent_state)
        self.assertEqual(gate.replay_ids, ())
        self.assertEqual(gate.evaluation_count, 0)

    def test_repeated_invalid_replay_id_is_not_treated_as_replay(self):
        gate = make_matrix()
        submit(gate, "")
        again = submit(gate, "")
        self.assertFalse(again.replay)
        self.assertEqual(again.error_codes, ("INVALID_REPLAY_ID",))
        self.assertEqual(gate.replay_count, 0)
        self.assertEqual(gate.evaluation_count, 0)

    def test_parallel_evaluation_of_identical_inputs_is_pure(self):
        first = evaluate(raw())
        second = evaluate(raw())
        self.assertEqual(first.as_dict(), second.as_dict())
        self.assertEqual(first.decision, second.decision)


# --- criterion 5 / 6: restart persistence of rejected decisions ------------


class RestartPersistenceTests(MatrixTestCase):
    def test_previously_rejected_payload_remains_rejected_after_restart(self):
        gate = make_matrix()
        payload = json.dumps({"schema_version": SCHEMA_VERSION})
        first = submit(gate, "r1", payload=payload)
        self.assertFalse(first.accepted)

        journal = json.loads(json.dumps(gate.export_journal()))
        restored = matrix.SchemaBoundaryMatrix.from_journal(journal)

        again = restored.submit(
            "r1",
            payload,
            make_envelope(),
            source_refs=fresh_refs(),
            current_versions={"doc": "v1"},
            current_acl={"doc": True},
            reference_time=REFERENCE,
        )
        self.assertFalse(again.accepted)
        self.assertTrue(again.replay)
        self.assertEqual(again.error_codes, first.error_codes)
        self.assertEqual(again.decision, first.decision)
        self.assertEqual(restored.evaluation_count, 0)
        self.assertEqual(restored.replay_count, 1)
        self.assertEqual(restored.rejected_count, 1)

    def test_rejected_transport_decision_survives_restart(self):
        gate = make_matrix()
        first = submit(gate, "r1", payload="{not json")
        journal = json.loads(json.dumps(gate.export_journal()))
        restored = matrix.SchemaBoundaryMatrix.from_journal(journal)
        again = restored.submit(
            "r1",
            "{not json",
            make_envelope(),
            source_refs=fresh_refs(),
            current_versions={"doc": "v1"},
            current_acl={"doc": True},
            reference_time=REFERENCE,
        )
        self.assertEqual(first.error_codes, ("MALFORMED_JSON",))
        self.assertEqual(again.error_codes, ("MALFORMED_JSON",))
        self.assertTrue(again.replay)
        self.assertEqual(restored.evaluation_count, 0)

    def test_accepted_decision_survives_restart_with_state(self):
        gate = make_matrix()
        first = submit(gate, "r1")
        journal = json.loads(json.dumps(gate.export_journal()))
        restored = matrix.SchemaBoundaryMatrix.from_journal(journal)
        again = restored.submit(
            "r1",
            raw(),
            make_envelope(),
            source_refs=fresh_refs(),
            current_versions={"doc": "v1"},
            current_acl={"doc": True},
            reference_time=REFERENCE,
        )
        self.assertTrue(again.accepted)
        self.assertTrue(again.replay)
        self.assertEqual(again.intent_state, first.intent_state)
        self.assertEqual(restored.accepted_count, 1)
        self.assertEqual(restored.evaluation_count, 0)

    def test_journal_export_is_deterministic(self):
        gate = make_matrix()
        submit(gate, "r1")
        submit(gate, "r0", payload="{bad")
        self.assertEqual(gate.export_journal(), gate.export_journal())
        entries = gate.export_journal()
        self.assertEqual([entry["replay_id"] for entry in entries], ["r0", "r1"])
        for entry in entries:
            self.assertEqual(entry["matrix_schema"], matrix.MATRIX_SCHEMA_VERSION)
            self.assertEqual(len(entry["payload_digest"]), 64)

    def test_journal_round_trip_is_lossless(self):
        gate = make_matrix()
        submit(gate, "r1")
        submit(gate, "r2", payload="{bad")
        journal = json.loads(json.dumps(gate.export_journal()))
        restored = matrix.SchemaBoundaryMatrix.from_journal(journal)
        self.assertEqual(restored.export_journal(), gate.export_journal())
        self.assertEqual(restored.accepted_count, gate.accepted_count)
        self.assertEqual(restored.rejected_count, gate.rejected_count)

    def test_malformed_journals_fail_closed(self):
        valid = {
            "replay_id": "r1",
            "payload_digest": "0" * 64,
            "result": {"accepted": False, "rejections": []},
        }
        broken_entries = [
            None,
            "not-a-mapping",
            dict(valid, replay_id=""),
            dict(valid, replay_id=None),
            dict(valid, payload_digest=None),
            dict(valid, result="not-an-object"),
            dict(valid, result={"rejections": []}),
            dict(valid, result={"accepted": False, "rejections": [{"path": "$"}]}),
            [valid, valid],
        ]
        for entry in broken_entries:
            with self.subTest(entry=entry):
                with self.assertRaises(ValueError):
                    matrix.SchemaBoundaryMatrix.from_journal([entry])

    def test_restored_unknown_code_is_classified_but_still_rejected(self):
        entry = {
            "replay_id": "r1",
            "payload_digest": "0" * 64,
            "result": {
                "accepted": False,
                "rejections": [{"code": "FUTURE_CODE", "path": "$", "message": "x"}],
            },
        }
        restored = matrix.SchemaBoundaryMatrix.from_journal([entry])
        result = restored.submit(
            "r1",
            raw(),
            make_envelope(),
            source_refs=fresh_refs(),
            current_versions={"doc": "v1"},
            current_acl={"doc": True},
            reference_time=REFERENCE,
        )
        self.assertFalse(result.accepted)
        self.assertTrue(result.replay)
        self.assertEqual(result.error_codes, ("FUTURE_CODE",))
        self.assertEqual(
            result.categories, (matrix.RejectionCategory.UNCLASSIFIED.value,)
        )


# --- whole-matrix closure over an adversarial battery ---------------------


class MatrixClosureTests(MatrixTestCase):
    def _battery(self):
        envelope = make_envelope()
        stale_refs = fresh_refs(valid_at="2020-01-01T00:00:00Z")
        deep_receipt: dict = {}
        node = deep_receipt
        for _ in range(matrix.MAX_DEPTH + 4):
            child = {}
            node["n"] = child
            node = child
        deep = make_proposal(receipt=deep_receipt)
        unknown = make_proposal()
        unknown["surprise"] = 1
        wrong_type = make_proposal()
        wrong_type["intents"][0]["intent_id"] = 7
        missing = make_proposal()
        del missing["intents"][0]["right"]
        oversized = make_proposal(receipt={"blob": "x" * (matrix.MAX_VALUE_LENGTH + 1)})
        contradiction_records = evidence(
            attested("sa", current="r1", revisions={"r1": DIGEST_A}),
            attested("sb", current="r1", revisions={"r1": DIGEST_B}),
        )
        contradiction_lineage = lineage_result(
            [
                premise("p1", "shared", "sa", "r1", DIGEST_A, 1),
                premise("p2", "shared", "sb", "r1", DIGEST_B, 2),
            ]
        )
        cases = [
            (raw(), None),
            ("{bad", None),
            ("[]", None),
            ("x" * (matrix.MAX_PAYLOAD_BYTES + 1), None),
            (raw(deep), None),
            (raw(unknown), None),
            (raw(wrong_type), None),
            (raw(missing), None),
            (raw(oversized), None),
            (json.dumps({"schema_version": SCHEMA_VERSION}), None),
        ]
        results = [evaluate(payload, envelope=envelope) for payload, envelope in cases]
        results.append(evaluate(raw(), refs=stale_refs))
        results.append(evaluate(raw(), refs={}))
        results.append(
            evaluate(raw(), lineage=contradiction_lineage, evidence=contradiction_records)
        )
        results.append(evaluate(raw(), lineage=lineage_result([])))
        gate = make_matrix()
        results.append(submit(gate, "r1", payload="{bad"))
        results.append(submit(gate, "r1", payload="{bad"))
        return results

    def test_every_emitted_code_is_published_and_classified(self):
        emitted = set()
        for result in self._battery():
            self.assertMatrixClosed(result)
            emitted.update(result.error_codes)
        self.assertTrue(emitted)
        self.assertTrue(emitted <= set(matrix.REJECTION_MATRIX))
        for code in emitted:
            self.assertNotEqual(
                matrix.REJECTION_MATRIX[code],
                matrix.RejectionCategory.UNCLASSIFIED.value,
            )

    def test_battery_is_fully_deterministic(self):
        first = [result.as_dict() for result in self._battery()]
        second = [result.as_dict() for result in self._battery()]
        self.assertEqual(first, second)

    def test_battery_covers_the_core_matrix_rows(self):
        categories = set()
        for result in self._battery():
            categories.update(result.categories)
        for expected in (
            matrix.RejectionCategory.MALFORMED.value,
            matrix.RejectionCategory.OVERSIZED.value,
            matrix.RejectionCategory.MISSING.value,
            matrix.RejectionCategory.TYPE_CONFUSION.value,
            matrix.RejectionCategory.UNKNOWN_FIELD.value,
            matrix.RejectionCategory.DEPTH_OVERFLOW.value,
            matrix.RejectionCategory.STALE.value,
            matrix.RejectionCategory.CONTRADICTORY.value,
        ):
            self.assertIn(expected, categories)

    def test_execution_boundary_is_never_overstated(self):
        for result in self._battery():
            self.assertEqual(result.execution_status, "NOT_EXECUTED")
            self.assertIs(result.execution_admitted, False)
            as_dict = result.as_dict()
            self.assertEqual(as_dict["matrix_schema"], matrix.MATRIX_SCHEMA_VERSION)
            json.dumps(as_dict)
            if not result.accepted:
                self.assertIsNone(result.intent_state)
                self.assertTrue(result.rejections)


if __name__ == "__main__":
    unittest.main()
