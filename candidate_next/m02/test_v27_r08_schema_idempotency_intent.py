"""Deterministic synthetic tests for the V27 R08 schema/idempotency guard.

Run from the repository root exactly as the Controller does:

    python3 -m unittest discover -s candidate_next/m02 \\
        -p test_v27_r08_schema_idempotency_intent.py

Local DEV candidate tests only: fixtures are synthetic, no I/O, no network,
no model, no secrets, zero skipped tests.  The four acceptance criteria are
covered directly:

* unknown fields, malformed lineage and stale source inputs are rejected at
  the schema boundaries with stable error codes;
* duplicate intent submissions with the same idempotency key produce one
  accepted result and no side effects;
* a stale or unverifiable source is never promoted to accepted intent;
* a replayed request with an altered payload under the same key is rejected
  rather than overwriting the prior result.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import FrozenInstanceError
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import structured_intent_schema as schema_mod  # noqa: E402
import v27_r08_schema_idempotency_intent as guard  # noqa: E402

SCHEMA_VERSION = schema_mod.SCHEMA_VERSION
SUBMISSION_SCHEMA_VERSION = guard.SUBMISSION_SCHEMA_VERSION
REFERENCE = "2026-12-25T12:00:00Z"
CURRENT_VALID_AT = "2026-12-26T00:00:00Z"
OBSERVED_AT = "2026-12-25T11:00:00Z"
DIGEST = "a" * 64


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


def premise(nid="p1", claim="claim-config", source="src:config", revision="r1",
            digest=DIGEST, value=True):
    return {"id": nid, "kind": "PREMISE", "fact": "OBSERVED", "claim": claim,
            "source": source, "revision": revision, "digest": digest,
            "value": value}


def conclusion(nid="c1", supports=("p1",), asserts_complete=True):
    node = {"id": nid, "kind": "CONCLUSION", "fact": "INFERRED",
            "supports": list(supports)}
    if asserts_complete is not None:
        node["asserts_complete"] = asserts_complete
    return node


def make_lineage(nodes=None):
    return {
        "authorization": "auth:receipt-1",
        "nodes": [premise(), conclusion()] if nodes is None else nodes,
    }


def make_evidence(rights="ACTIVE", current_revision="r1", revisions=None):
    record = {"source": "src:config", "rights": rights,
              "current_revision": current_revision,
              "revisions": {"r1": DIGEST} if revisions is None else revisions}
    return {"sources": [record]}


def make_submission(intent=None, lineage=None, evidence=None):
    return {
        "schema_version": SUBMISSION_SCHEMA_VERSION,
        "intent": make_proposal() if intent is None else intent,
        "lineage": make_lineage() if lineage is None else lineage,
        "evidence": make_evidence() if evidence is None else evidence,
    }


def raw(intent=None, lineage=None, evidence=None):
    return json.dumps(make_submission(intent=intent, lineage=lineage,
                                      evidence=evidence))


def fresh_refs(valid_at=CURRENT_VALID_AT, *, identity="doc", version="v1",
               superseded=False):
    return {identity: guard.SourceRef(identity, version, valid_at, OBSERVED_AT,
                                      superseded)}


_DEFAULT_PAYLOAD = object()


def evaluate(payload=_DEFAULT_PAYLOAD, *, envelope=None, refs=None, versions=None,
             acl=None, reference_time=REFERENCE):
    return guard.evaluate_intent_submission(
        raw() if payload is _DEFAULT_PAYLOAD else payload,
        make_envelope() if envelope is None else envelope,
        source_refs=fresh_refs() if refs is None else refs,
        current_versions={"doc": "v1"} if versions is None else versions,
        current_acl={"doc": True} if acl is None else acl,
        reference_time=reference_time,
    )


def make_ledger(refs=None, versions=None, acl=None, reference_time=REFERENCE):
    return guard.IntentIdempotencyLedger(
        make_envelope(),
        source_refs=fresh_refs() if refs is None else refs,
        current_versions={"doc": "v1"} if versions is None else versions,
        current_acl={"doc": True} if acl is None else acl,
        reference_time=reference_time,
    )


class SubmissionEnvelopeTests(unittest.TestCase):
    """Layer 1-2: transport decoding and the strict submission envelope."""

    def test_nominal_submission_is_accepted(self):
        result = evaluate()
        self.assertTrue(result.accepted)
        self.assertEqual(result.violations, ())
        self.assertIsNone(result.idempotency_key)
        self.assertFalse(result.duplicate)
        self.assertEqual(result.intent_state["submission_schema"],
                         SUBMISSION_SCHEMA_VERSION)
        self.assertEqual(result.intent_state["lineage_status"], "LINEAGE_ADMITTED")
        self.assertEqual(result.intent_state["intent"]["intents"][0]["intent_id"], "i1")
        self.assertEqual(result.execution_status, "NOT_EXECUTED")
        self.assertIs(result.execution_admitted, False)

    def test_evaluation_is_deterministic(self):
        self.assertEqual(evaluate().as_dict(), evaluate().as_dict())

    def test_valid_utf8_bytes_are_accepted(self):
        self.assertTrue(evaluate(raw().encode("utf-8")).accepted)

    def test_truncated_json_is_rejected(self):
        result = evaluate(raw()[:-3])
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("MALFORMED_JSON",))
        self.assertIsNone(result.intent_state)

    def test_empty_string_is_rejected(self):
        self.assertEqual(evaluate("").error_codes, ("MALFORMED_JSON",))

    def test_single_quoted_json_is_rejected(self):
        self.assertEqual(evaluate("{'schema_version': 'x'}").error_codes,
                         ("MALFORMED_JSON",))

    def test_nan_and_infinity_literals_are_rejected(self):
        for literal in ("NaN", "Infinity", "-Infinity"):
            with self.subTest(literal=literal):
                payload = raw().replace('"note": "synthetic"',
                                        f'"note": {literal}')
                result = evaluate(payload)
                self.assertFalse(result.accepted)
                self.assertEqual(result.error_codes, ("MALFORMED_JSON",))

    def test_duplicate_object_keys_are_rejected(self):
        payload = raw().replace('"receipt": {"note": "synthetic"}',
                                '"receipt": {"note": "one", "note": "two"}')
        self.assertIn('"note": "one"', payload)
        result = evaluate(payload)
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("MALFORMED_JSON",))

    def test_invalid_utf8_bytes_are_rejected(self):
        self.assertEqual(evaluate(b"\xff\xfe not json").error_codes,
                         ("MALFORMED_JSON",))

    def test_non_object_roots_are_rejected(self):
        for text in ("[1, 2, 3]", '"just a string"', "42", "null", "true"):
            with self.subTest(text=text):
                result = evaluate(text)
                self.assertFalse(result.accepted)
                self.assertEqual(result.error_codes, ("MALFORMED_PAYLOAD",))
                self.assertIsNone(result.intent_state)

    def test_non_text_inputs_are_rejected(self):
        for value in (None, 42, 3.5, ["x"], {"x": 1}, True):
            with self.subTest(value=value):
                result = evaluate(value)
                self.assertFalse(result.accepted)
                self.assertEqual(result.error_codes, ("MALFORMED_PAYLOAD",))

    def test_oversized_payload_is_rejected_before_parsing(self):
        result = evaluate("x" * (guard.MAX_PAYLOAD_BYTES + 1))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("PAYLOAD_TOO_LARGE",))

    def test_unknown_top_level_field_is_rejected(self):
        payload = make_submission()
        payload["surprise"] = "x"
        result = evaluate(json.dumps(payload))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("UNSUPPORTED_FIELD",))
        self.assertEqual(result.violations[0].path, "$.surprise")
        self.assertIsNone(result.intent_state)

    def test_missing_lineage_field_is_rejected(self):
        payload = make_submission()
        del payload["lineage"]
        result = evaluate(json.dumps(payload))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("MISSING_FIELD",))
        self.assertEqual(result.violations[0].path, "$.lineage")

    def test_missing_intent_field_is_rejected(self):
        payload = make_submission()
        del payload["intent"]
        result = evaluate(json.dumps(payload))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("MISSING_FIELD",))
        self.assertEqual(result.violations[0].path, "$.intent")

    def test_missing_evidence_field_is_rejected(self):
        payload = make_submission()
        del payload["evidence"]
        result = evaluate(json.dumps(payload))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("MISSING_FIELD",))
        self.assertEqual(result.violations[0].path, "$.evidence")

    def test_wrong_submission_schema_version_is_rejected(self):
        payload = make_submission()
        payload["schema_version"] = "jarvis.intent-submission.v0"
        result = evaluate(json.dumps(payload))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("UNSUPPORTED_SCHEMA_VERSION",))

    def test_bare_proposal_is_not_a_submission(self):
        result = evaluate(json.dumps(make_proposal()))
        self.assertFalse(result.accepted)
        codes = set(result.error_codes)
        self.assertIn("UNSUPPORTED_FIELD", codes)
        self.assertIn("MISSING_FIELD", codes)
        self.assertIn("UNSUPPORTED_SCHEMA_VERSION", codes)

    def test_violation_records_are_immutable(self):
        result = evaluate("not json")
        with self.assertRaises(FrozenInstanceError):
            result.violations[0].code = "OTHER"

    def test_accepted_result_never_claims_execution(self):
        as_dict = evaluate().as_dict()
        self.assertEqual(as_dict["execution_status"], "NOT_EXECUTED")
        self.assertIs(as_dict["execution_admitted"], False)
        self.assertEqual(as_dict["submission_schema"], SUBMISSION_SCHEMA_VERSION)


class SchemaBoundaryTests(unittest.TestCase):
    """Layers 3-4: size/depth bounds and the strict intent schema."""

    def test_unknown_intent_field_is_rejected(self):
        proposal = make_proposal()
        proposal["intents"][0]["extra"] = True
        result = evaluate(raw(intent=proposal))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("UNSUPPORTED_FIELD",))
        self.assertEqual(result.violations[0].path, "$.intent.intents[0].extra")

    def test_unknown_proposal_field_is_rejected(self):
        proposal = make_proposal()
        proposal["surprise"] = "x"
        result = evaluate(raw(intent=proposal))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("UNSUPPORTED_FIELD",))
        self.assertEqual(result.violations[0].path, "$.intent.surprise")

    def test_oversized_string_value_is_rejected(self):
        proposal = make_proposal(receipt={"blob": "x" * (guard.MAX_VALUE_LENGTH + 1)})
        result = evaluate(raw(intent=proposal))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("OVERSIZED_VALUE",))
        self.assertEqual(result.violations[0].path, "$.intent.receipt.blob")

    def test_huge_integer_value_is_rejected(self):
        proposal = make_proposal(receipt={"n": 10 ** (guard.MAX_NUMBER_DIGITS + 1)})
        result = evaluate(raw(intent=proposal))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("OVERSIZED_VALUE",))

    def test_non_finite_number_in_text_is_rejected(self):
        payload = raw(intent=make_proposal(receipt={"n": 0})).replace(
            '"n": 0', '"n": 1e400')
        result = evaluate(payload)
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("OVERSIZED_VALUE",))

    def test_excessive_nesting_is_rejected(self):
        receipt: dict = {}
        node = receipt
        for _ in range(guard.MAX_DEPTH + 4):
            child = {}
            node["n"] = child
            node = child
        result = evaluate(raw(intent=make_proposal(receipt=receipt)))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("MALFORMED_BOUNDARY",))
        self.assertTrue(result.violations[0].path.startswith("$.intent.receipt"))

    def test_moderate_nesting_is_accepted(self):
        receipt: dict = {}
        node = receipt
        for _ in range(3):
            child = {}
            node["n"] = child
            node = child
        self.assertTrue(evaluate(raw(intent=make_proposal(receipt=receipt))).accepted)

    def test_oversized_array_is_rejected(self):
        proposal = make_proposal()
        proposal["intents"][0]["evidence_needs"] = [
            f"need-{index}" for index in range(guard.MAX_CONTAINER_ITEMS + 1)
        ]
        result = evaluate(raw(intent=proposal))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("MALFORMED_BOUNDARY",))
        self.assertEqual(result.violations[0].path,
                         "$.intent.intents[0].evidence_needs")

    def test_oversized_object_is_rejected(self):
        receipt = {f"key-{index}": index
                   for index in range(guard.MAX_CONTAINER_ITEMS + 1)}
        result = evaluate(raw(intent=make_proposal(receipt=receipt)))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("MALFORMED_BOUNDARY",))
        self.assertEqual(result.violations[0].path, "$.intent.receipt")

    def test_non_object_envelope_is_rejected(self):
        result = evaluate(envelope=[])
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("MALFORMED_BOUNDARY",))
        self.assertEqual(result.violations[0].path, "envelope")

    def test_non_dict_intent_is_rejected(self):
        result = evaluate(raw(intent=[1, 2]))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("MALFORMED_PROPOSAL",))
        self.assertEqual(result.violations[0].path, "$.intent")

    def test_surrounding_whitespace_is_rejected_not_trimmed(self):
        proposal = make_proposal()
        proposal["intents"][0]["intent"] = " summarize"
        result = evaluate(raw(intent=proposal))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("INVALID_FIELD_VALUE",))
        self.assertEqual(result.violations[0].path, "$.intent.intents[0].intent")

    def test_wrong_typed_field_is_rejected_not_coerced(self):
        proposal = make_proposal()
        proposal["intents"][0]["intent_id"] = 1
        result = evaluate(raw(intent=proposal))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("INVALID_FIELD_VALUE",))

    def test_empty_intent_list_is_rejected(self):
        proposal = make_proposal()
        proposal["intents"] = []
        result = evaluate(raw(intent=proposal))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("EMPTY_INTENT_LIST",))

    def test_revoked_right_never_becomes_accepted_state(self):
        envelope = make_envelope()
        envelope["current_rights"]["r1"]["status"] = "revoked"
        result = evaluate(envelope=envelope)
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("RIGHT_REVOKED",))
        self.assertIsNone(result.intent_state)

    def test_boundary_layer_runs_before_schema_layer(self):
        proposal = make_proposal()
        proposal["intents"][0]["extra"] = True
        proposal["receipt"] = {"blob": "y" * (guard.MAX_VALUE_LENGTH + 1)}
        result = evaluate(raw(intent=proposal))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("OVERSIZED_VALUE",))
        self.assertIsNone(result.intent_state)

    def test_inputs_are_not_mutated(self):
        envelope = make_envelope()
        payload = raw()
        envelope_before = deepcopy(envelope)
        guard.evaluate_intent_submission(
            payload,
            envelope,
            source_refs=fresh_refs(),
            current_versions={"doc": "v1"},
            current_acl={"doc": True},
            reference_time=REFERENCE,
        )
        self.assertEqual(envelope, envelope_before)


class LineageBoundaryTests(unittest.TestCase):
    """Layer 5: malformed lineage refused, unverifiable lineage not promoted."""

    def test_valid_lineage_is_admitted(self):
        result = evaluate()
        self.assertTrue(result.accepted)
        self.assertEqual(result.intent_state["lineage_status"], "LINEAGE_ADMITTED")

    def test_malformed_lineage_envelope_is_rejected(self):
        payload = make_submission(lineage={"authorization": "auth:receipt-1"})
        result = evaluate(json.dumps(payload))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("LINEAGE_MALFORMED_ENVELOPE",))
        self.assertEqual(result.violations[0].path, "$.lineage")

    def test_malformed_lineage_evidence_is_rejected(self):
        payload = make_submission(evidence={"sources": "not-a-list"})
        result = evaluate(json.dumps(payload))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("LINEAGE_MALFORMED_EVIDENCE",))
        self.assertEqual(result.violations[0].path, "$.evidence")

    def test_malformed_lineage_node_is_rejected(self):
        broken = premise()
        del broken["claim"]
        result = evaluate(raw(lineage=make_lineage([broken, conclusion()])))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("LINEAGE_MALFORMED_NODE",))

    def test_duplicate_lineage_node_identity_is_rejected(self):
        nodes = [premise(), premise()]
        result = evaluate(raw(lineage=make_lineage(nodes)))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("LINEAGE_DUPLICATE_IDENTITY",))

    def test_premise_declaring_supports_is_rejected(self):
        bad = premise()
        bad["supports"] = []
        result = evaluate(raw(lineage=make_lineage([bad])))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("LINEAGE_PREMISE_CANNOT_INFER",))

    def test_derived_node_carrying_source_binding_is_rejected(self):
        bad = conclusion()
        bad["source"] = "src:config"
        result = evaluate(raw(lineage=make_lineage([premise(), bad])))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("LINEAGE_DERIVED_CANNOT_OBSERVE",))

    def test_disconnected_support_is_rejected(self):
        nodes = [premise(), conclusion(supports=("missing-node",))]
        result = evaluate(raw(lineage=make_lineage(nodes)))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("LINEAGE_DISCONNECTED_SUPPORT",))

    def test_support_cycle_is_rejected(self):
        nodes = [premise(), conclusion(supports=("c2",), asserts_complete=None),
                 conclusion(nid="c2", supports=("c1",), asserts_complete=None)]
        result = evaluate(raw(lineage=make_lineage(nodes)))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("LINEAGE_CYCLE",))

    def test_digest_mismatch_is_rejected(self):
        payload = make_submission(evidence=make_evidence(revisions={"r1": "b" * 64}))
        result = evaluate(json.dumps(payload))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("LINEAGE_DIGEST_MISMATCH",))

    def test_false_complete_conclusion_is_rejected(self):
        payload = make_submission(evidence=make_evidence(current_revision="r2"))
        result = evaluate(json.dumps(payload))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes,
                         ("LINEAGE_FALSE_COMPLETE_CONCLUSION",))

    def test_stale_lineage_premise_is_not_promoted(self):
        lineage = make_lineage([premise()])
        payload = make_submission(
            lineage=lineage,
            evidence=make_evidence(current_revision="r2"),
        )
        result = evaluate(json.dumps(payload))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("UNVERIFIABLE_LINEAGE",))
        self.assertIsNone(result.intent_state)

    def test_missing_lineage_source_is_not_promoted(self):
        payload = make_submission(lineage=make_lineage([premise()]),
                                  evidence={"sources": []})
        result = evaluate(json.dumps(payload))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("UNVERIFIABLE_LINEAGE",))

    def test_revoked_lineage_source_is_not_promoted_and_identity_is_masked(self):
        payload = make_submission(
            lineage=make_lineage([premise()]),
            evidence=make_evidence(rights="REVOKED"),
        )
        result = evaluate(json.dumps(payload))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("UNVERIFIABLE_LINEAGE",))
        self.assertNotIn("src:config", result.violations[0].message)

    def test_unverifiable_digest_is_not_promoted(self):
        payload = make_submission(
            lineage=make_lineage([premise()]),
            evidence=make_evidence(revisions={"r1": None}),
        )
        result = evaluate(json.dumps(payload))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("UNVERIFIABLE_LINEAGE",))

    def test_conflicting_lineage_claims_are_not_promoted(self):
        nodes = [premise(), premise(nid="p2", value=False)]
        payload = make_submission(lineage=make_lineage(nodes))
        result = evaluate(json.dumps(payload))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("UNVERIFIABLE_LINEAGE",))

    def test_lineage_codes_are_stable_and_deterministic(self):
        known = {code.value for code in guard.GuardCode}
        payload = make_submission(lineage=make_lineage([premise()]),
                                  evidence={"sources": []})
        first = evaluate(json.dumps(payload))
        second = evaluate(json.dumps(payload))
        self.assertEqual(first.error_codes, second.error_codes)
        self.assertIn(first.error_codes[0], known)
        self.assertEqual(guard.GuardCode.LINEAGE_CYCLE.value, "LINEAGE_CYCLE")
        self.assertEqual(guard.GuardCode.UNVERIFIABLE_LINEAGE.value,
                         "UNVERIFIABLE_LINEAGE")


class FreshnessBoundaryTests(unittest.TestCase):
    """Layer 6: stale or unauthorized source evidence never becomes intent."""

    def test_current_evidence_is_accepted(self):
        result = evaluate()
        self.assertTrue(result.accepted)
        self.assertEqual(result.violations, ())

    def test_stale_validity_cutoff_is_rejected(self):
        result = evaluate(refs=fresh_refs(valid_at="2026-12-25T00:00:00Z"))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("STALE_SOURCE_EVIDENCE",))

    def test_missing_provenance_reference_is_rejected(self):
        result = evaluate(refs={})
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("EVIDENCE_ABSENT",))

    def test_unauthorized_acl_is_rejected(self):
        result = evaluate(acl={"doc": False})
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("STALE_SOURCE_EVIDENCE",))

    def test_unknown_revision_is_rejected(self):
        result = evaluate(refs=fresh_refs(version="v2"),
                          versions={"doc": "v2"})
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("STALE_SOURCE_EVIDENCE",))

    def test_malformed_validity_cutoff_is_rejected(self):
        result = evaluate(refs=fresh_refs(valid_at="not-a-timestamp"))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("STALE_SOURCE_EVIDENCE",))

    def test_missing_reference_time_is_rejected(self):
        result = guard.evaluate_intent_submission(
            raw(),
            make_envelope(),
            source_refs=fresh_refs(),
            current_versions={"doc": "v1"},
            current_acl={"doc": True},
            reference_time=None,
        )
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("STALE_SOURCE_EVIDENCE",))

    def test_future_observation_is_rejected(self):
        refs = {"doc": guard.SourceRef("doc", "v1", CURRENT_VALID_AT,
                                       "2026-12-25T23:00:00Z")}
        result = evaluate(refs=refs)
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("STALE_SOURCE_EVIDENCE",))

    def test_superseded_source_is_rejected(self):
        result = evaluate(refs=fresh_refs(superseded=True))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("STALE_SOURCE_EVIDENCE",))

    def test_stale_source_never_produces_intent_state(self):
        result = evaluate(refs=fresh_refs(valid_at="2020-01-01T00:00:00Z"))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("STALE_SOURCE_EVIDENCE",))
        self.assertIsNone(result.intent_state)

    def test_non_mapping_source_refs_raise_type_error(self):
        with self.assertRaises(TypeError):
            guard.evaluate_intent_submission(
                raw(), make_envelope(), source_refs=["doc"],
                current_versions={"doc": "v1"}, current_acl={"doc": True},
                reference_time=REFERENCE)

    def test_non_source_ref_member_raises_type_error(self):
        with self.assertRaises(TypeError):
            guard.evaluate_intent_submission(
                raw(), make_envelope(), source_refs={"doc": "not-a-ref"},
                current_versions={"doc": "v1"}, current_acl={"doc": True},
                reference_time=REFERENCE)


class IdempotencyLedgerTests(unittest.TestCase):
    """One idempotency key, one accepted result, no side effects."""

    def test_first_accepted_submission_records_state_once(self):
        ledger = make_ledger()
        result = ledger.submit("k1", raw())
        self.assertTrue(result.accepted)
        self.assertFalse(result.duplicate)
        self.assertEqual(result.idempotency_key, "k1")
        self.assertEqual(ledger.accepted_count, 1)
        self.assertEqual(ledger.evaluation_count, 1)
        self.assertEqual(ledger.accepted_keys, ("k1",))
        self.assertIn("k1", ledger.state)

    def test_duplicate_key_produces_one_accepted_result_and_no_side_effects(self):
        ledger = make_ledger()
        first = ledger.submit("k1", raw())
        before = deepcopy(ledger.state)
        duplicate = ledger.submit("k1", raw())
        self.assertTrue(duplicate.accepted)
        self.assertTrue(duplicate.duplicate)
        self.assertEqual(duplicate.intent_state, first.intent_state)
        self.assertEqual(ledger.state, before)
        self.assertEqual(ledger.accepted_count, 1)
        self.assertEqual(ledger.evaluation_count, 1)
        self.assertEqual(ledger.accepted_keys, ("k1",))

    def test_reordered_and_reformatted_payload_is_the_same_submission(self):
        ledger = make_ledger()
        ledger.submit("k1", raw())
        reordered = make_submission()
        reordered = dict(reversed(list(reordered.items())))
        duplicate = ledger.submit("k1", json.dumps(reordered, indent=4))
        self.assertTrue(duplicate.accepted)
        self.assertTrue(duplicate.duplicate)
        self.assertEqual(ledger.evaluation_count, 1)

    def test_altered_replay_same_key_is_rejected_without_overwriting_result(self):
        ledger = make_ledger()
        accepted = ledger.submit("k1", raw())
        self.assertTrue(accepted.accepted)
        before = deepcopy(ledger.state)
        altered = make_submission()
        altered["intent"]["receipt"] = {"note": "altered"}
        replay = ledger.submit("k1", json.dumps(altered))
        self.assertFalse(replay.accepted)
        self.assertTrue(replay.duplicate)
        self.assertEqual(replay.error_codes, ("REPLAY_PAYLOAD_MISMATCH",))
        self.assertIsNone(replay.intent_state)
        self.assertEqual(ledger.state, before)
        self.assertEqual(ledger.accepted_count, 1)
        self.assertEqual(ledger.evaluation_count, 1)
        self.assertTrue(ledger.submit("k1", raw()).accepted)

    def test_altered_intent_field_is_rejected_not_re_evaluated(self):
        ledger = make_ledger()
        ledger.submit("k1", raw())
        altered = make_submission()
        altered["intent"]["intents"][0]["intent"] = "audit"
        replay = ledger.submit("k1", json.dumps(altered))
        self.assertFalse(replay.accepted)
        self.assertEqual(replay.error_codes, ("REPLAY_PAYLOAD_MISMATCH",))
        self.assertEqual(ledger.evaluation_count, 1)

    def test_malformed_replay_under_recorded_key_is_rejected(self):
        ledger = make_ledger()
        ledger.submit("k1", raw())
        replay = ledger.submit("k1", "{ this is not json")
        self.assertFalse(replay.accepted)
        self.assertTrue(replay.duplicate)
        self.assertEqual(replay.error_codes, ("REPLAY_PAYLOAD_MISMATCH",))
        self.assertEqual(ledger.evaluation_count, 1)

    def test_non_text_replay_under_recorded_key_is_rejected(self):
        ledger = make_ledger()
        ledger.submit("k1", raw())
        replay = ledger.submit("k1", {"anything": 1})
        self.assertFalse(replay.accepted)
        self.assertEqual(replay.error_codes, ("REPLAY_PAYLOAD_MISMATCH",))
        self.assertEqual(ledger.evaluation_count, 1)

    def test_rejected_first_submission_is_not_recorded(self):
        ledger = make_ledger()
        rejected = ledger.submit("k1", "{oops")
        self.assertFalse(rejected.accepted)
        self.assertEqual(rejected.error_codes, ("MALFORMED_JSON",))
        self.assertEqual(ledger.state, {})
        self.assertEqual(ledger.accepted_count, 0)
        accepted = ledger.submit("k1", raw())
        self.assertTrue(accepted.accepted)
        self.assertFalse(accepted.duplicate)
        self.assertEqual(ledger.evaluation_count, 2)
        self.assertEqual(ledger.accepted_keys, ("k1",))

    def test_rejection_is_reevaluated_not_served_from_ledger(self):
        ledger = make_ledger()
        bad = json.dumps({"schema_version": SUBMISSION_SCHEMA_VERSION})
        first = ledger.submit("k1", bad)
        second = ledger.submit("k1", bad)
        self.assertFalse(first.accepted)
        self.assertFalse(second.accepted)
        self.assertFalse(second.duplicate)
        self.assertEqual(second.error_codes, first.error_codes)
        self.assertEqual(ledger.state, {})
        self.assertEqual(ledger.evaluation_count, 2)
        self.assertEqual(ledger.accepted_keys, ())

    def test_invalid_idempotency_keys_fail_closed(self):
        ledger = make_ledger()
        invalid = ("", " padded", None, 7, "x" * (guard.MAX_IDEMPOTENCY_KEY_LENGTH + 1))
        for key in invalid:
            with self.subTest(key=key):
                result = ledger.submit(key, raw())
                self.assertFalse(result.accepted)
                self.assertEqual(result.error_codes, ("INVALID_IDEMPOTENCY_KEY",))
                self.assertIsNone(result.intent_state)
        self.assertEqual(ledger.accepted_keys, ())
        self.assertEqual(ledger.evaluation_count, 0)

    def test_repeated_invalid_key_is_not_treated_as_duplicate(self):
        ledger = make_ledger()
        ledger.submit("", raw())
        again = ledger.submit("", raw())
        self.assertFalse(again.duplicate)
        self.assertEqual(again.error_codes, ("INVALID_IDEMPOTENCY_KEY",))
        self.assertEqual(ledger.evaluation_count, 0)

    def test_distinct_keys_accumulate_independently(self):
        ledger = make_ledger()
        ledger.submit("k1", raw())
        ledger.submit("k2", raw())
        self.assertEqual(ledger.accepted_keys, ("k1", "k2"))
        self.assertEqual(ledger.accepted_count, 2)
        self.assertEqual(ledger.evaluation_count, 2)

    def test_state_property_returns_detached_copies(self):
        ledger = make_ledger()
        ledger.submit("k1", raw())
        snapshot = ledger.state
        snapshot["k1"]["intent"]["intents"].clear()
        self.assertTrue(ledger.state["k1"]["intent"]["intents"])

    def test_duplicate_result_carries_a_detached_state_copy(self):
        ledger = make_ledger()
        ledger.submit("k1", raw())
        duplicate = ledger.submit("k1", raw())
        duplicate.intent_state["intent"]["intents"].clear()
        self.assertTrue(ledger.state["k1"]["intent"]["intents"])
        self.assertTrue(ledger.submit("k1", raw()).intent_state["intent"]["intents"])

    def test_ledger_rejects_malformed_json_without_state(self):
        ledger = make_ledger()
        result = ledger.submit("k1", "{oops")
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("MALFORMED_JSON",))
        self.assertEqual(ledger.state, {})
        self.assertEqual(ledger.evaluation_count, 1)

    def test_ledger_rejects_stale_evidence_without_state(self):
        ledger = make_ledger(refs=fresh_refs(valid_at="2020-01-01T00:00:00Z"))
        result = ledger.submit("k1", raw())
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("STALE_SOURCE_EVIDENCE",))
        self.assertEqual(ledger.state, {})
        self.assertEqual(ledger.accepted_count, 0)


class FingerprintTests(unittest.TestCase):
    """Canonical payload fingerprints bind a key to exactly one submission."""

    def test_fingerprint_is_canonical_sha256(self):
        fingerprint = guard.payload_fingerprint(raw())
        self.assertIsNotNone(fingerprint)
        self.assertRegex(fingerprint, r"^[0-9a-f]{64}$")

    def test_whitespace_and_key_order_do_not_change_fingerprint(self):
        reordered = dict(reversed(list(make_submission().items())))
        self.assertEqual(guard.payload_fingerprint(raw()),
                         guard.payload_fingerprint(json.dumps(reordered, indent=8)))

    def test_altered_content_changes_fingerprint(self):
        altered = make_submission()
        altered["intent"]["receipt"] = {"note": "altered"}
        self.assertNotEqual(guard.payload_fingerprint(raw()),
                            guard.payload_fingerprint(json.dumps(altered)))

    def test_malformed_payload_has_no_fingerprint(self):
        for value in ("{oops", "", b"\xff\xfe", None, 7,
                      "x" * (guard.MAX_PAYLOAD_BYTES + 1)):
            with self.subTest(value=value):
                self.assertIsNone(guard.payload_fingerprint(value))


class AcceptanceCriteriaTests(unittest.TestCase):
    """The four mission acceptance statements, asserted end to end."""

    def test_unknown_malformed_lineage_and_stale_inputs_have_stable_codes(self):
        unknown = make_submission()
        unknown["surprise"] = 1
        malformed_lineage = make_submission(
            lineage={"authorization": "auth:receipt-1"})
        stale = make_submission()
        self.assertEqual(evaluate(json.dumps(unknown)).error_codes,
                         ("UNSUPPORTED_FIELD",))
        self.assertEqual(evaluate(json.dumps(malformed_lineage)).error_codes,
                         ("LINEAGE_MALFORMED_ENVELOPE",))
        self.assertEqual(
            evaluate(json.dumps(stale),
                     refs=fresh_refs(valid_at="2020-01-01T00:00:00Z")).error_codes,
            ("STALE_SOURCE_EVIDENCE",),
        )

    def test_duplicate_key_produces_one_accepted_result_and_no_side_effects(self):
        ledger = make_ledger()
        ledger.submit("k1", raw())
        ledger.submit("k1", raw())
        self.assertEqual(ledger.accepted_count, 1)
        self.assertEqual(ledger.evaluation_count, 1)
        self.assertEqual(sorted(ledger.state), ["k1"])

    def test_stale_source_is_never_promoted_to_accepted_intent(self):
        stale_intent = evaluate(
            refs=fresh_refs(valid_at="2020-01-01T00:00:00Z"))
        stale_lineage = evaluate(json.dumps(make_submission(
            lineage=make_lineage([premise()]),
            evidence=make_evidence(current_revision="r2"))))
        unverifiable = evaluate(json.dumps(make_submission(
            evidence=make_evidence(revisions={"r1": None}))))
        for result in (stale_intent, stale_lineage, unverifiable):
            with self.subTest(codes=result.error_codes):
                self.assertFalse(result.accepted)
                self.assertIsNone(result.intent_state)

    def test_altered_replay_is_rejected_rather_than_overwriting_prior_result(self):
        ledger = make_ledger()
        original = ledger.submit("k1", raw())
        state_after_accept = deepcopy(ledger.state)
        altered = make_submission()
        altered["lineage"]["authorization"] = "auth:other-receipt"
        altered["intent"]["receipt"] = {"note": "altered"}
        replay = ledger.submit("k1", json.dumps(altered))
        self.assertFalse(replay.accepted)
        self.assertEqual(replay.error_codes, ("REPLAY_PAYLOAD_MISMATCH",))
        self.assertEqual(ledger.state, state_after_accept)
        self.assertTrue(original.accepted)
        self.assertEqual(ledger.accepted_count, 1)


if __name__ == "__main__":
    unittest.main()
