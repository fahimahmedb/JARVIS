"""Synthetic V27 tests: schema boundaries and idempotent replay gating."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import FrozenInstanceError
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import structured_intent_schema as schema_mod  # noqa: E402
import v27_schema_boundary_idempotency_f12 as boundary  # noqa: E402

SCHEMA_VERSION = schema_mod.SCHEMA_VERSION
REFERENCE = "2026-12-25T12:00:00Z"
CURRENT_VALID_AT = "2026-12-26T00:00:00Z"
OBSERVED_AT = "2026-12-25T11:00:00Z"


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
    proposal = {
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
    return proposal


def raw(proposal=None):
    return json.dumps(make_proposal() if proposal is None else proposal)


def fresh_refs(valid_at=CURRENT_VALID_AT, *, identity="doc", version="v1"):
    return {identity: boundary.SourceRef(identity, version, valid_at, OBSERVED_AT)}


def evaluate(payload, *, envelope=None, refs=None, versions=None, acl=None):
    return boundary.evaluate_intent_input(
        payload,
        make_envelope() if envelope is None else envelope,
        source_refs=fresh_refs() if refs is None else refs,
        current_versions={"doc": "v1"} if versions is None else versions,
        current_acl={"doc": True} if acl is None else acl,
        reference_time=REFERENCE,
    )


def make_gate(refs=None, versions=None, acl=None):
    return boundary.IntentReplayGate(
        make_envelope(),
        source_refs=fresh_refs() if refs is None else refs,
        current_versions={"doc": "v1"} if versions is None else versions,
        current_acl={"doc": True} if acl is None else acl,
        reference_time=REFERENCE,
    )


class TransportBoundaryTests(unittest.TestCase):
    def test_nominal_payload_is_accepted(self):
        result = evaluate(raw())
        self.assertTrue(result.accepted)
        self.assertEqual(result.violations, ())
        self.assertEqual(result.intent_state["intents"][0]["intent_id"], "i1")
        self.assertEqual(result.execution_status, "NOT_EXECUTED")
        self.assertIs(result.execution_admitted, False)

    def test_evaluation_is_deterministic(self):
        first = evaluate(raw()).as_dict()
        second = evaluate(raw()).as_dict()
        self.assertEqual(first, second)

    def test_truncated_json_is_rejected(self):
        result = evaluate(raw()[:-3])
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("MALFORMED_JSON",))
        self.assertIsNone(result.intent_state)

    def test_empty_string_is_rejected(self):
        result = evaluate("")
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("MALFORMED_JSON",))

    def test_single_quoted_json_is_rejected(self):
        result = evaluate("{'schema_version': 'x'}")
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("MALFORMED_JSON",))

    def test_nan_and_infinity_literals_are_rejected(self):
        for literal in ("NaN", "Infinity", "-Infinity"):
            with self.subTest(literal=literal):
                payload = raw().replace('"note": "synthetic"', f'"note": {literal}')
                result = evaluate(payload)
                self.assertFalse(result.accepted)
                self.assertEqual(result.error_codes, ("MALFORMED_JSON",))

    def test_duplicate_object_keys_are_rejected(self):
        payload = raw().replace(
            '"receipt": {"note": "synthetic"}',
            '"receipt": {"note": "one", "note": "two"}',
        )
        self.assertIn('"note": "one"', payload)
        result = evaluate(payload)
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("MALFORMED_JSON",))

    def test_invalid_utf8_bytes_are_rejected(self):
        result = evaluate(b"\xff\xfe not json")
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("MALFORMED_JSON",))

    def test_valid_utf8_bytes_are_decoded(self):
        result = evaluate(raw().encode("utf-8"))
        self.assertTrue(result.accepted)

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
        result = evaluate("x" * (boundary.MAX_PAYLOAD_BYTES + 1))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("PAYLOAD_TOO_LARGE",))

    def test_payload_at_size_limit_is_still_parsed(self):
        filler = "x" * (boundary.MAX_PAYLOAD_BYTES - 12)
        text = '{"note": "' + filler + '"}'
        self.assertEqual(len(text), boundary.MAX_PAYLOAD_BYTES)
        payload, violations = boundary.parse_intent_payload(text)
        self.assertIsNotNone(payload)
        self.assertEqual(violations, ())
        self.assertEqual(payload["note"], filler)

    def test_payload_over_size_limit_is_rejected_before_parsing(self):
        payload, violations = boundary.parse_intent_payload(
            "{" + "x" * boundary.MAX_PAYLOAD_BYTES
        )
        self.assertIsNone(payload)
        self.assertEqual([v.code for v in violations], ["PAYLOAD_TOO_LARGE"])

    def test_parse_returns_none_on_malformed_input(self):
        payload, violations = boundary.parse_intent_payload("{")
        self.assertIsNone(payload)
        self.assertEqual([v.code for v in violations], ["MALFORMED_JSON"])


class SizeAndDepthBoundaryTests(unittest.TestCase):
    def test_unknown_top_level_field_is_rejected(self):
        proposal = make_proposal()
        proposal["surprise"] = "x"
        result = evaluate(raw(proposal))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("UNSUPPORTED_FIELD",))
        self.assertIsNone(result.intent_state)

    def test_unknown_intent_field_is_rejected(self):
        proposal = make_proposal()
        proposal["intents"][0]["extra"] = True
        result = evaluate(raw(proposal))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("UNSUPPORTED_FIELD",))
        self.assertIsNone(result.intent_state)

    def test_oversized_string_value_is_rejected(self):
        proposal = make_proposal(receipt={"blob": "x" * (boundary.MAX_VALUE_LENGTH + 1)})
        result = evaluate(raw(proposal))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("OVERSIZED_VALUE",))
        self.assertEqual(result.violations[0].path, "$.receipt.blob")

    def test_oversized_intent_identifier_is_rejected_as_boundary(self):
        proposal = make_proposal(intent_id="i" * (boundary.MAX_VALUE_LENGTH + 1))
        result = evaluate(raw(proposal))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("OVERSIZED_VALUE",))
        self.assertEqual(result.violations[0].path, "$.intents[0].intent_id")

    def test_huge_integer_value_is_rejected(self):
        proposal = make_proposal(receipt={"n": 10 ** (boundary.MAX_NUMBER_DIGITS + 1)})
        result = evaluate(raw(proposal))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("OVERSIZED_VALUE",))
        self.assertEqual(result.violations[0].path, "$.receipt.n")

    def test_non_finite_number_in_text_is_rejected(self):
        payload = raw(make_proposal(receipt={"n": 0})).replace('"n": 0', '"n": 1e400')
        self.assertIn('"n": 1e400', payload)
        result = evaluate(payload)
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("OVERSIZED_VALUE",))
        self.assertEqual(result.violations[0].path, "$.receipt.n")

    def test_excessive_nesting_is_rejected(self):
        receipt: dict = {}
        node = receipt
        for _ in range(boundary.MAX_DEPTH + 4):
            child = {}
            node["n"] = child
            node = child
        result = evaluate(raw(make_proposal(receipt=receipt)))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("MALFORMED_BOUNDARY",))
        self.assertTrue(result.violations[0].path.startswith("$.receipt"))

    def test_moderate_nesting_is_accepted(self):
        receipt: dict = {}
        node = receipt
        for _ in range(3):
            child = {}
            node["n"] = child
            node = child
        result = evaluate(raw(make_proposal(receipt=receipt)))
        self.assertTrue(result.accepted)

    def test_oversized_array_is_rejected(self):
        proposal = make_proposal()
        proposal["intents"][0]["evidence_needs"] = [
            f"need-{index}" for index in range(boundary.MAX_CONTAINER_ITEMS + 1)
        ]
        result = evaluate(raw(proposal))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("MALFORMED_BOUNDARY",))
        self.assertEqual(result.violations[0].path, "$.intents[0].evidence_needs")

    def test_oversized_object_is_rejected(self):
        receipt = {
            f"key-{index}": index for index in range(boundary.MAX_CONTAINER_ITEMS + 1)
        }
        result = evaluate(raw(make_proposal(receipt=receipt)))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("MALFORMED_BOUNDARY",))
        self.assertEqual(result.violations[0].path, "$.receipt")

    def test_non_object_envelope_is_rejected(self):
        result = evaluate(raw(), envelope=[])
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("MALFORMED_BOUNDARY",))
        self.assertEqual(result.violations[0].path, "envelope")

    def test_boundary_violation_never_produces_intent_state(self):
        proposal = make_proposal()
        proposal["intents"][0]["extra"] = "x"
        proposal["receipt"] = {"blob": "y" * (boundary.MAX_VALUE_LENGTH + 1)}
        result = evaluate(raw(proposal))
        self.assertFalse(result.accepted)
        self.assertIsNone(result.intent_state)
        self.assertEqual(len(result.violations), 1)

    def test_envelope_and_payload_are_not_mutated(self):
        payload = raw()
        envelope = make_envelope()
        before = deepcopy(envelope)
        boundary.evaluate_intent_input(
            payload,
            envelope,
            source_refs=fresh_refs(),
            current_versions={"doc": "v1"},
            current_acl={"doc": True},
            reference_time=REFERENCE,
        )
        self.assertEqual(envelope, before)

    def test_violation_records_are_immutable(self):
        result = evaluate("not json")
        with self.assertRaises(FrozenInstanceError):
            result.violations[0].code = "OTHER"


class NoNormalizationTests(unittest.TestCase):
    def test_surrounding_whitespace_field_is_rejected_not_trimmed(self):
        proposal = make_proposal()
        proposal["intents"][0]["intent"] = " summarize"
        result = evaluate(raw(proposal))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("INVALID_FIELD_VALUE",))
        self.assertEqual(result.violations[0].path, "$.intents[0].intent")

    def test_wrong_typed_field_is_rejected_not_coerced(self):
        proposal = make_proposal()
        proposal["intents"][0]["intent_id"] = 1
        result = evaluate(raw(proposal))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("INVALID_FIELD_VALUE",))

    def test_empty_string_field_is_rejected(self):
        proposal = make_proposal()
        proposal["intents"][0]["right"] = ""
        result = evaluate(raw(proposal))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("INVALID_FIELD_VALUE",))

    def test_revoked_right_never_becomes_accepted_state(self):
        envelope = make_envelope()
        envelope["current_rights"]["r1"]["status"] = "revoked"
        result = evaluate(raw(), envelope=envelope)
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("RIGHT_REVOKED",))
        self.assertIsNone(result.intent_state)

    def test_empty_intent_list_is_rejected(self):
        payload = json.dumps(
            {
                "schema_version": SCHEMA_VERSION,
                "intents": [],
                "receipt": {"note": "synthetic"},
            }
        )
        result = evaluate(payload)
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("EMPTY_INTENT_LIST",))

    def test_accepted_result_never_claims_execution(self):
        result = evaluate(raw())
        as_dict = result.as_dict()
        self.assertEqual(as_dict["execution_status"], "NOT_EXECUTED")
        self.assertIs(as_dict["execution_admitted"], False)
        self.assertEqual(as_dict["boundary_schema"], boundary.BOUNDARY_SCHEMA_VERSION)


class FreshnessBoundaryTests(unittest.TestCase):
    def test_current_evidence_is_accepted(self):
        result = evaluate(raw())
        self.assertTrue(result.accepted)
        self.assertEqual(result.violations, ())

    def test_stale_validity_cutoff_is_rejected(self):
        stale = "2026-12-25T00:00:00Z"
        result = evaluate(raw(), refs=fresh_refs(valid_at=stale))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("STALE_SOURCE_EVIDENCE",))
        self.assertIsNone(result.intent_state)

    def test_missing_provenance_reference_is_rejected(self):
        result = evaluate(raw(), refs={})
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("EVIDENCE_ABSENT",))

    def test_unauthorized_acl_is_rejected(self):
        result = evaluate(raw(), acl={"doc": False})
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("STALE_SOURCE_EVIDENCE",))

    def test_unknown_revision_is_rejected(self):
        result = evaluate(
            raw(),
            refs=fresh_refs(version="v2"),
            versions={"doc": "v2"},
        )
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("STALE_SOURCE_EVIDENCE",))

    def test_malformed_validity_cutoff_is_rejected(self):
        result = evaluate(raw(), refs=fresh_refs(valid_at="not-a-timestamp"))
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("STALE_SOURCE_EVIDENCE",))

    def test_missing_reference_time_is_rejected(self):
        result = boundary.evaluate_intent_input(
            raw(),
            make_envelope(),
            source_refs=fresh_refs(),
            current_versions={"doc": "v1"},
            current_acl={"doc": True},
            reference_time=None,
        )
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("STALE_SOURCE_EVIDENCE",))

    def test_stale_evidence_never_produces_intent_state(self):
        result = evaluate(raw(), refs=fresh_refs(valid_at="2020-01-01T00:00:00Z"))
        self.assertFalse(result.accepted)
        self.assertIsNone(result.intent_state)


class ReplayIdempotencyTests(unittest.TestCase):
    def test_first_submission_records_state_once(self):
        gate = make_gate()
        result = gate.submit("r1", raw())
        self.assertTrue(result.accepted)
        self.assertFalse(result.duplicate)
        self.assertEqual(result.replay_id, "r1")
        self.assertEqual(gate.accepted_count, 1)
        self.assertEqual(gate.evaluation_count, 1)
        self.assertEqual(gate.accepted_replay_ids, ("r1",))
        self.assertIn("r1", gate.state)

    def test_duplicate_replay_is_ignored_without_state_mutation(self):
        gate = make_gate()
        gate.submit("r1", raw())
        before = deepcopy(gate.state)
        duplicate = gate.submit("r1", json.dumps(make_proposal(receipt={"x": 1})))
        self.assertTrue(duplicate.accepted)
        self.assertTrue(duplicate.duplicate)
        self.assertEqual(duplicate.replay_id, "r1")
        self.assertEqual(gate.state, before)
        self.assertEqual(gate.accepted_count, 1)
        self.assertEqual(gate.evaluation_count, 1)
        self.assertEqual(gate.accepted_replay_ids, ("r1",))

    def test_duplicate_of_malformed_payload_keeps_recorded_verdict(self):
        gate = make_gate()
        accepted = gate.submit("r1", raw())
        self.assertTrue(accepted.accepted)
        duplicate = gate.submit("r1", "{ this is not json")
        self.assertTrue(duplicate.accepted)
        self.assertTrue(duplicate.duplicate)
        self.assertEqual(gate.evaluation_count, 1)

    def test_duplicate_returns_a_detached_state_copy(self):
        gate = make_gate()
        gate.submit("r1", raw())
        duplicate = gate.submit("r1", raw())
        duplicate.intent_state["intents"].clear()
        self.assertTrue(gate.state["r1"]["intents"])
        self.assertTrue(gate.submit("r1", raw()).intent_state["intents"])

    def test_state_property_returns_detached_copies(self):
        gate = make_gate()
        gate.submit("r1", raw())
        snapshot = gate.state
        snapshot["r1"]["intents"].clear()
        self.assertTrue(gate.state["r1"]["intents"])

    def test_rejected_submission_is_not_recorded_as_state(self):
        gate = make_gate()
        rejected = gate.submit("r1", json.dumps({"schema_version": SCHEMA_VERSION}))
        self.assertFalse(rejected.accepted)
        self.assertEqual(gate.state, {})
        self.assertEqual(gate.accepted_count, 0)
        self.assertEqual(gate.evaluation_count, 1)

    def test_rejection_does_not_consume_the_replay_id(self):
        gate = make_gate()
        gate.submit("r1", json.dumps({"schema_version": SCHEMA_VERSION}))
        accepted = gate.submit("r1", raw())
        self.assertFalse(accepted.duplicate)
        self.assertTrue(accepted.accepted)
        self.assertEqual(gate.accepted_count, 1)
        self.assertEqual(gate.evaluation_count, 2)
        self.assertEqual(gate.accepted_replay_ids, ("r1",))

    def test_rejection_is_not_recorded_and_is_re_evaluated(self):
        gate = make_gate()
        bad = json.dumps({"schema_version": SCHEMA_VERSION})
        first = gate.submit("r1", bad)
        second = gate.submit("r1", bad)
        self.assertFalse(first.accepted)
        self.assertFalse(second.accepted)
        self.assertFalse(second.duplicate)
        self.assertEqual(second.error_codes, first.error_codes)
        self.assertEqual(gate.state, {})
        self.assertEqual(gate.evaluation_count, 2)
        self.assertEqual(gate.accepted_replay_ids, ())

    def test_distinct_replay_ids_accumulate_independently(self):
        gate = make_gate()
        gate.submit("r1", raw())
        gate.submit("r2", raw())
        self.assertEqual(gate.accepted_replay_ids, ("r1", "r2"))
        self.assertEqual(gate.accepted_count, 2)
        self.assertEqual(gate.evaluation_count, 2)

    def test_invalid_replay_ids_fail_closed_without_ledger_entry(self):
        gate = make_gate()
        invalid = ("", " padded", None, 7, "x" * (boundary.MAX_REPLAY_ID_LENGTH + 1))
        for replay_id in invalid:
            with self.subTest(replay_id=replay_id):
                result = gate.submit(replay_id, raw())
                self.assertFalse(result.accepted)
                self.assertEqual(result.error_codes, ("INVALID_REPLAY_ID",))
                self.assertIsNone(result.intent_state)
        self.assertEqual(gate.accepted_replay_ids, ())
        self.assertEqual(gate.evaluation_count, 0)

    def test_repeated_invalid_replay_id_is_not_treated_as_duplicate(self):
        gate = make_gate()
        gate.submit("", raw())
        again = gate.submit("", raw())
        self.assertFalse(again.duplicate)
        self.assertEqual(again.error_codes, ("INVALID_REPLAY_ID",))
        self.assertEqual(gate.evaluation_count, 0)

    def test_gate_rejects_malformed_json_without_state(self):
        gate = make_gate()
        result = gate.submit("r1", "{oops")
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("MALFORMED_JSON",))
        self.assertEqual(gate.state, {})

    def test_gate_rejects_stale_evidence_without_state(self):
        gate = make_gate(refs=fresh_refs(valid_at="2020-01-01T00:00:00Z"))
        result = gate.submit("r1", raw())
        self.assertFalse(result.accepted)
        self.assertEqual(result.error_codes, ("STALE_SOURCE_EVIDENCE",))
        self.assertEqual(gate.state, {})
        self.assertEqual(gate.accepted_count, 0)


if __name__ == "__main__":
    unittest.main()
