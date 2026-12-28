"""Deterministic tests for the V27 structured-intent schema boundary guard.

Local DEV candidate tests only: synthetic fixtures, no I/O, no network, no
model, no authority.  Run from the repository root exactly as the Controller:

    python3 -m unittest discover -s candidate_next/m02 -p test_v27_intent_schema_boundary_guard.py
"""
from __future__ import annotations

import copy
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from structured_intent_schema import SCHEMA_VERSION

from v27_intent_schema_boundary_guard import (
    GUARD_SCHEMA_VERSION,
    GuardCode,
    LINEAGE_ABSENT,
    LINEAGE_ADMITTED,
    LINEAGE_REFUSED,
    MAX_CONTAINER_ITEMS,
    MAX_DEPTH,
    MAX_KEY_LENGTH,
    MAX_NUMBER_DIGITS,
    MAX_PAYLOAD_BYTES,
    MAX_VALUE_LENGTH,
    NOT_EXECUTED,
    check_schema_boundaries,
    evaluate_schema_boundary_guard,
    guard_intent_input,
    parse_intent_payload,
    validate_intent_boundary,
)

DA = "a" * 64
DB = "b" * 64


def _proposal():
    return {
        "schema_version": SCHEMA_VERSION,
        "intents": [
            {
                "intent_id": "read-synthetic-note",
                "intent": "read",
                "source": "synthetic-note",
                "revision": "rev-1",
                "right": "right-read-synthetic-note",
                "evidence_needs": ["source_content", "source_revision"],
                "actual_effect": "none",
            }
        ],
        "receipt": {
            "receipt_id": "synthetic-receipt-v27",
            "producer": "already-produced-synthetic-output",
            "original": {"unchanged": True, "scores": [3, 2, 1]},
        },
    }


def _envelope():
    return {
        "schema_version": SCHEMA_VERSION,
        "allowed_intents": [
            {
                "intent_id": "read-synthetic-note",
                "intent": "read",
                "source": "synthetic-note",
                "revision": "rev-1",
                "right": "right-read-synthetic-note",
            }
        ],
        "minimal_evidence_needs": {
            "read-synthetic-note": ["source_content", "source_revision"]
        },
        "sources": {"synthetic-note": ["rev-1"]},
        "current_rights": {
            "right-read-synthetic-note": {
                "intent": "read",
                "source": "synthetic-note",
                "revision": "rev-1",
                "status": "active",
            }
        },
    }


def _lineage():
    result = {
        "authorization": "auth:synthetic-1",
        "nodes": [
            {
                "id": "p1",
                "kind": "PREMISE",
                "fact": "OBSERVED",
                "claim": "config_flag_enabled",
                "source": "src:config",
                "revision": "r1",
                "digest": DA,
                "value": True,
            },
            {
                "id": "c1",
                "kind": "CONCLUSION",
                "fact": "INFERRED",
                "supports": ["p1"],
                "asserts_complete": True,
            },
        ],
    }
    evidence = {
        "sources": [
            {
                "source": "src:config",
                "rights": "ACTIVE",
                "current_revision": "r1",
                "revisions": {"r1": DA},
            }
        ]
    }
    return result, evidence


def _submission(lineage=True, **overrides):
    proposal = _proposal()
    envelope = _envelope()
    raw = overrides.pop("raw", json.dumps(proposal, sort_keys=True))
    if lineage:
        lineage_result, lineage_evidence = _lineage()
    else:
        lineage_result = lineage_evidence = None
    kwargs = {
        "lineage_result": overrides.pop("lineage_result", lineage_result),
        "lineage_evidence": overrides.pop("lineage_evidence", lineage_evidence),
    }
    kwargs.update(overrides)
    return raw, envelope, kwargs


class GuardNominalTests(unittest.TestCase):
    def test_valid_submission_is_accepted_without_execution(self):
        raw, envelope, kwargs = _submission()

        result = guard_intent_input(raw, envelope, **kwargs)

        self.assertTrue(result.accepted, result.as_dict())
        self.assertEqual(result.violations, ())
        self.assertEqual(result.error_codes, ())
        self.assertEqual(result.execution_status, NOT_EXECUTED)
        self.assertFalse(result.execution_admitted)
        self.assertEqual(result.intent_state["schema_version"], SCHEMA_VERSION)
        self.assertEqual(result.intent_state["execution_status"], NOT_EXECUTED)
        self.assertFalse(result.intent_state["execution_admitted"])
        self.assertEqual(len(result.intent_state["intents"]), 1)
        self.assertEqual(result.lineage_audit.status, LINEAGE_ADMITTED)
        self.assertIsNone(result.lineage_audit.reason)
        self.assertEqual(result.lineage_audit.authorization, "auth:synthetic-1")
        self.assertEqual(result.lineage_audit.supported_conclusions, ("c1",))
        self.assertEqual(result.lineage_audit.non_supported_conclusions, ())
        self.assertIsNotNone(result.lineage_audit.result_digest)
        self.assertIsNotNone(result.lineage_audit.evidence_digest)
        self.assertEqual(len(result.input_digest), 64)

    def test_valid_utf8_bytes_and_str_produce_identical_verdicts(self):
        raw, envelope, kwargs = _submission()
        from_str = guard_intent_input(raw, envelope, **kwargs)
        from_bytes = guard_intent_input(raw.encode("utf-8"), envelope, **kwargs)

        # Same semantic verdict and lineage audit; digests track raw bytes.
        self.assertTrue(from_str.accepted)
        self.assertTrue(from_bytes.accepted)
        self.assertEqual(from_str.intent_state, from_bytes.intent_state)
        self.assertEqual(from_str.lineage_audit.as_dict(),
                         from_bytes.lineage_audit.as_dict())
        self.assertEqual(from_str.input_digest, from_bytes.input_digest)

    def test_as_dict_exposes_version_and_explicit_execution_boundary(self):
        raw, envelope, kwargs = _submission()
        payload = guard_intent_input(raw, envelope, **kwargs).as_dict()

        self.assertEqual(payload["guard_schema"], GUARD_SCHEMA_VERSION)
        self.assertTrue(payload["accepted"])
        self.assertEqual(payload["execution_status"], NOT_EXECUTED)
        self.assertFalse(payload["execution_admitted"])
        self.assertEqual(payload["violations"], [])
        self.assertEqual(payload["lineage_audit"]["status"], LINEAGE_ADMITTED)
        self.assertIn("intent_state", payload)

    def test_deterministic_verdict_and_stable_diagnostics_for_same_input(self):
        raw, envelope, kwargs = _submission(lineage=False)
        first = guard_intent_input(raw, envelope, **kwargs)
        second = guard_intent_input(raw, envelope, **kwargs)

        self.assertEqual(first.as_dict(), second.as_dict())
        self.assertEqual(first.error_codes, second.error_codes)

    def test_inputs_are_not_mutated(self):
        raw, envelope, kwargs = _submission()
        envelope_before = copy.deepcopy(envelope)
        lineage_before = copy.deepcopy(
            (kwargs["lineage_result"], kwargs["lineage_evidence"])
        )

        result = guard_intent_input(raw, envelope, **kwargs)

        self.assertTrue(result.accepted)
        self.assertEqual(envelope, envelope_before)
        self.assertEqual(
            (kwargs["lineage_result"], kwargs["lineage_evidence"]), lineage_before
        )

    def test_accepted_state_is_detached_from_envelope_and_audit(self):
        raw, envelope, kwargs = _submission()
        result = guard_intent_input(raw, envelope, **kwargs)

        state = result.as_dict()
        state["intent_state"]["intents"][0]["intent"] = "tampered"
        state["lineage_audit"]["evaluation"]["authorization"] = "tampered"

        fresh = result.as_dict()
        self.assertEqual(fresh["intent_state"]["intents"][0]["intent"], "read")
        self.assertEqual(
            fresh["lineage_audit"]["evaluation"]["authorization"],
            "auth:synthetic-1",
        )

    def test_descriptive_aliases_point_to_guard(self):
        raw, envelope, kwargs = _submission()
        self.assertIs(evaluate_schema_boundary_guard, guard_intent_input)
        self.assertIs(validate_intent_boundary, guard_intent_input)
        self.assertTrue(evaluate_schema_boundary_guard(raw, envelope, **kwargs).accepted)
        self.assertTrue(validate_intent_boundary(raw, envelope, **kwargs).accepted)


class TransportBoundaryTests(unittest.TestCase):
    def test_non_text_payload_is_malformed_payload(self):
        for raw in (None, 12, 1.5, True, [], {}, object()):
            with self.subTest(raw=repr(raw)):
                payload, violations = parse_intent_payload(raw)
                self.assertIsNone(payload)
                self.assertEqual(violations[0].code, GuardCode.MALFORMED_PAYLOAD.value)

    def test_invalid_utf8_bytes_are_malformed_json(self):
        payload, violations = parse_intent_payload(b"\xff\xfe{}")
        self.assertIsNone(payload)
        self.assertEqual(violations[0].code, GuardCode.MALFORMED_JSON.value)

    def test_surrogate_text_is_malformed_json(self):
        payload, violations = parse_intent_payload('{"a": "\ud800"}')
        self.assertIsNone(payload)
        self.assertEqual(violations[0].code, GuardCode.MALFORMED_JSON.value)

    def test_malformed_json_is_rejected_not_repaired(self):
        for raw in ("", "{", '{"a": }', "not json", "{'a': 1}", '{"a": 1,}'):
            with self.subTest(raw=raw):
                payload, violations = parse_intent_payload(raw)
                self.assertIsNone(payload)
                self.assertEqual(violations[0].code, GuardCode.MALFORMED_JSON.value)
                self.assertEqual(violations[0].path, "$")

    def test_non_object_root_is_malformed_boundary(self):
        for raw in ("[]", '"text"', "42", "null", "true"):
            with self.subTest(raw=raw):
                payload, violations = parse_intent_payload(raw)
                self.assertIsNone(payload)
                self.assertEqual(
                    violations[0].code, GuardCode.MALFORMED_BOUNDARY.value
                )

    def test_duplicate_keys_fail_closed_at_any_level(self):
        cases = (
            '{"a": 1, "a": 2}',
            '{"outer": {"k": 1, "k": 2}}',
            '{"items": [{"x": 1, "x": 1}]}',
        )
        for raw in cases:
            with self.subTest(raw=raw):
                payload, violations = parse_intent_payload(raw)
                self.assertIsNone(payload)
                self.assertEqual(violations[0].code, GuardCode.DUPLICATE_KEY.value)

    def test_non_finite_constants_and_overflow_fail_closed(self):
        for raw in (
            '{"a": NaN}',
            '{"a": Infinity}',
            '{"a": -Infinity}',
            '{"a": 1e999}',
            '{"a": -1e999}',
        ):
            with self.subTest(raw=raw):
                payload, violations = parse_intent_payload(raw)
                self.assertIsNone(payload)
                self.assertEqual(
                    violations[0].code, GuardCode.NON_FINITE_NUMBER.value
                )

    def test_payload_byte_cap(self):
        raw = '{"a": "' + "x" * MAX_PAYLOAD_BYTES + '"}'
        payload, violations = parse_intent_payload(raw)
        self.assertIsNone(payload)
        self.assertEqual(violations[0].code, GuardCode.PAYLOAD_TOO_LARGE.value)

    def test_payload_at_byte_cap_is_parsed(self):
        # Valid small object padded inside a string up to exactly the cap.
        prefix = '{"a": "'
        suffix = '"}'
        body = "x" * (MAX_PAYLOAD_BYTES - len(prefix) - len(suffix))
        raw = prefix + body + suffix
        self.assertEqual(len(raw.encode("utf-8")), MAX_PAYLOAD_BYTES)
        payload, violations = parse_intent_payload(raw)
        self.assertEqual(violations, ())
        self.assertEqual(payload, {"a": body})

    def test_integer_digit_cap(self):
        raw = '{"a": ' + "9" * (MAX_NUMBER_DIGITS + 1) + "}"
        payload, violations = parse_intent_payload(raw)
        self.assertIsNone(payload)
        self.assertEqual(violations[0].code, GuardCode.OVERSIZED_VALUE.value)
        ok = '{"a": ' + "9" * MAX_NUMBER_DIGITS + "}"
        payload, violations = parse_intent_payload(ok)
        self.assertEqual(violations, ())
        self.assertIsInstance(payload["a"], int)


class StructuralBoundaryTests(unittest.TestCase):
    def test_excessive_nesting_boundary(self):
        def nested(depth):
            value = 1
            for _ in range(depth):
                value = {"a": value}
            return value

        self.assertEqual(check_schema_boundaries(nested(MAX_DEPTH)), ())
        violations = check_schema_boundaries(nested(MAX_DEPTH + 1))
        self.assertTrue(violations)
        self.assertEqual(violations[0].code, GuardCode.EXCESSIVE_NESTING.value)

    def test_excessive_nesting_through_json_payload(self):
        raw = '{"a": ' * (MAX_DEPTH + 2) + "1" + "}" * (MAX_DEPTH + 2)
        result = guard_intent_input(
            raw, _envelope(),
            lineage_result=None, lineage_evidence=None,
        )
        self.assertFalse(result.accepted)
        self.assertIn(GuardCode.EXCESSIVE_NESTING.value, result.error_codes)

    def test_container_size_cap(self):
        big_list = list(range(MAX_CONTAINER_ITEMS + 1))
        violations = check_schema_boundaries({"items": big_list}, "$")
        self.assertEqual(violations[0].code, GuardCode.CONTAINER_TOO_LARGE.value)
        big_dict = {f"k{i}": i for i in range(MAX_CONTAINER_ITEMS + 1)}
        violations = check_schema_boundaries(big_dict, "$")
        self.assertEqual(violations[0].code, GuardCode.CONTAINER_TOO_LARGE.value)
        at_cap = list(range(MAX_CONTAINER_ITEMS))
        self.assertEqual(check_schema_boundaries({"items": at_cap}, "$"), ())

    def test_oversized_string_and_integer_values(self):
        violations = check_schema_boundaries({"s": "x" * (MAX_VALUE_LENGTH + 1)})
        self.assertEqual(violations[0].code, GuardCode.OVERSIZED_VALUE.value)
        self.assertEqual(
            check_schema_boundaries({"s": "x" * MAX_VALUE_LENGTH}), ()
        )
        violations = check_schema_boundaries({"n": 10 ** MAX_NUMBER_DIGITS})
        self.assertEqual(violations[0].code, GuardCode.OVERSIZED_VALUE.value)
        self.assertEqual(
            check_schema_boundaries({"n": 10 ** (MAX_NUMBER_DIGITS - 1) - 1}), ()
        )

    def test_key_boundaries_reject_untrimmed_empty_and_oversized_keys(self):
        cases = (
            {"": 1},
            {" a": 1},
            {"a ": 1},
            {"a" * (MAX_KEY_LENGTH + 1): 1},
        )
        for value in cases:
            with self.subTest(value=repr(value)):
                violations = check_schema_boundaries(value)
                self.assertEqual(violations[0].code, GuardCode.MALFORMED_BOUNDARY.value)
        self.assertEqual(check_schema_boundaries({"a" * MAX_KEY_LENGTH: 1}), ())

    def test_type_confusion_outside_json_data_model(self):
        cases = (
            {1: "x"},
            {True: "x"},
            {(1, 2): "x"},
            {"a": (1, 2)},
            {"a": {1, 2}},
            {"a": object()},
            {"a": b"bytes"},
            {"a": complex(1, 2)},
        )
        for value in cases:
            with self.subTest(value=repr(value)):
                violations = check_schema_boundaries(value)
                self.assertIn(GuardCode.TYPE_CONFUSION.value,
                              [v.code for v in violations])

    def test_bool_is_not_confused_with_int(self):
        self.assertEqual(
            check_schema_boundaries({"flag": True, "off": False, "n": 3}), ()
        )

    def test_non_finite_float_in_memory_value(self):
        violations = check_schema_boundaries({"a": float("nan")})
        self.assertEqual(violations[0].code, GuardCode.NON_FINITE_NUMBER.value)
        violations = check_schema_boundaries({"a": float("inf")})
        self.assertEqual(violations[0].code, GuardCode.NON_FINITE_NUMBER.value)

    def test_cyclic_structures_fail_closed(self):
        cyclic_dict = {}
        cyclic_dict["self"] = cyclic_dict
        violations = check_schema_boundaries(cyclic_dict)
        self.assertEqual(violations[0].code, GuardCode.MALFORMED_BOUNDARY.value)

        cyclic_list = []
        cyclic_list.append(cyclic_list)
        violations = check_schema_boundaries({"items": cyclic_list})
        self.assertEqual(violations[0].code, GuardCode.MALFORMED_BOUNDARY.value)

    def test_shared_non_cyclic_reference_is_allowed(self):
        shared = {"a": 1}
        self.assertEqual(
            check_schema_boundaries({"x": shared, "y": shared}), ()
        )

    def test_boundary_check_does_not_mutate_input(self):
        value = {"outer": [1, 2, {"k": "v"}]}
        before = copy.deepcopy(value)
        check_schema_boundaries(value)
        self.assertEqual(value, before)


class LineageAuditTests(unittest.TestCase):
    def test_absent_lineage_is_rejected_with_audit(self):
        raw, envelope, _ = _submission()
        result = guard_intent_input(
            raw, envelope, lineage_result=None, lineage_evidence=None
        )

        self.assertFalse(result.accepted)
        self.assertIsNone(result.intent_state)
        self.assertIn(GuardCode.LINEAGE_ABSENT.value, result.error_codes)
        self.assertEqual(result.lineage_audit.status, LINEAGE_ABSENT)

    def test_partial_lineage_input_is_rejected(self):
        raw, envelope, kwargs = _submission()
        result = guard_intent_input(
            raw, envelope,
            lineage_result=kwargs["lineage_result"],
            lineage_evidence=None,
        )
        self.assertFalse(result.accepted)
        self.assertIsNone(result.intent_state)
        self.assertEqual(
            result.lineage_audit.status, LINEAGE_ABSENT
        )
        self.assertIn(GuardCode.LINEAGE_ABSENT.value, result.error_codes)

    def test_lineage_refusal_reason_is_preserved_and_audited(self):
        raw, envelope, kwargs = _submission()
        bad_result = copy.deepcopy(kwargs["lineage_result"])
        bad_result["nodes"][0]["digest"] = DB
        result = guard_intent_input(
            raw, envelope,
            lineage_result=bad_result,
            lineage_evidence=kwargs["lineage_evidence"],
        )

        self.assertFalse(result.accepted)
        self.assertIsNone(result.intent_state)
        self.assertEqual(result.lineage_audit.status, LINEAGE_REFUSED)
        self.assertEqual(result.lineage_audit.reason, "DIGEST_MISMATCH")
        self.assertIn("DIGEST_MISMATCH", result.error_codes)
        self.assertIsNotNone(result.lineage_audit.result_digest)
        self.assertIsNotNone(result.lineage_audit.evidence_digest)

    def test_malformed_lineage_evidence_is_refused(self):
        raw, envelope, kwargs = _submission()
        result = guard_intent_input(
            raw, envelope,
            lineage_result=kwargs["lineage_result"],
            lineage_evidence={"sources": "not-a-list"},
        )
        self.assertFalse(result.accepted)
        self.assertEqual(result.lineage_audit.status, LINEAGE_REFUSED)
        self.assertEqual(result.lineage_audit.reason, "MALFORMED_EVIDENCE")

    def test_lineage_malformed_boundary_fails_closed(self):
        raw, envelope, kwargs = _submission()
        result = guard_intent_input(
            raw, envelope,
            lineage_result=kwargs["lineage_result"],
            lineage_evidence={"sources": [object()]},
        )
        self.assertFalse(result.accepted)
        self.assertIsNone(result.intent_state)
        self.assertEqual(result.lineage_audit.status, LINEAGE_REFUSED)
        self.assertEqual(result.lineage_audit.reason, "LINEAGE_MALFORMED_BOUNDARY")
        self.assertIn(GuardCode.TYPE_CONFUSION.value, result.error_codes)

    def test_lineage_runs_even_when_transport_fails(self):
        # Duplicate keys break transport; lineage must still be evaluated and audited.
        bad_result = {"authorization": "auth:synthetic-1", "nodes": []}
        result = guard_intent_input(
            '{"a": 1, "a": 2}', _envelope(),
            lineage_result=bad_result,
            lineage_evidence=_lineage()[1],
        )

        self.assertFalse(result.accepted)
        self.assertIsNone(result.intent_state)
        self.assertIn(GuardCode.DUPLICATE_KEY.value, result.error_codes)
        self.assertEqual(result.lineage_audit.status, LINEAGE_REFUSED)
        self.assertEqual(result.lineage_audit.reason, "MALFORMED_ENVELOPE")
        self.assertIsNotNone(result.lineage_audit.result_digest)

    def test_lineage_runs_even_when_payload_boundary_fails(self):
        raw, envelope, kwargs = _submission()
        bad_lineage = copy.deepcopy(kwargs["lineage_result"])
        bad_lineage["nodes"][0]["claim"] = "different_claim"
        # Boundary failure: oversized string in payload.
        payload = _proposal()
        payload["receipt"]["blob"] = "x" * (MAX_VALUE_LENGTH + 1)
        result = guard_intent_input(
            json.dumps(payload), envelope,
            lineage_result=bad_lineage,
            lineage_evidence=kwargs["lineage_evidence"],
        )

        self.assertFalse(result.accepted)
        self.assertIsNone(result.intent_state)
        self.assertIn(GuardCode.OVERSIZED_VALUE.value, result.error_codes)
        # Lineage evaluated despite the schema boundary violation.
        self.assertEqual(result.lineage_audit.status, LINEAGE_ADMITTED)

    def test_lineage_runs_even_when_schema_validation_fails(self):
        raw, envelope, kwargs = _submission(lineage=False)
        envelope["current_rights"]["right-read-synthetic-note"]["status"] = "revoked"
        lineage_result, lineage_evidence = _lineage()
        result = guard_intent_input(
            raw, envelope,
            lineage_result=lineage_result,
            lineage_evidence=lineage_evidence,
        )

        self.assertFalse(result.accepted)
        self.assertIsNone(result.intent_state)
        self.assertIn("RIGHT_REVOKED", result.error_codes)
        self.assertEqual(result.lineage_audit.status, LINEAGE_ADMITTED)

    def test_lineage_failure_alone_rejects_valid_schema(self):
        raw, envelope, kwargs = _submission(lineage=False)
        lineage_result, _ = _lineage()
        result = guard_intent_input(
            raw, envelope,
            lineage_result=lineage_result,
            lineage_evidence={"sources": []},
        )

        self.assertFalse(result.accepted)
        self.assertIsNone(result.intent_state)
        self.assertIn("FALSE_COMPLETE_CONCLUSION", result.error_codes)
        # Lineage refusal for missing evidence source, not transport absence.
        self.assertEqual(result.lineage_audit.status, LINEAGE_REFUSED)
        self.assertEqual(
            result.lineage_audit.reason, "FALSE_COMPLETE_CONCLUSION"
        )


class RejectionCompletenessTests(unittest.TestCase):
    def test_schema_rejection_never_exposes_partial_state(self):
        raw, envelope, kwargs = _submission()
        envelope["current_rights"]["right-read-synthetic-note"]["status"] = "revoked"

        result = guard_intent_input(raw, envelope, **kwargs)

        self.assertFalse(result.accepted)
        self.assertIsNone(result.intent_state)
        self.assertIsNone(result.as_dict()["intent_state"])
        self.assertIn("RIGHT_REVOKED", result.error_codes)

    def test_duplicate_key_cannot_bypass_lineage_or_partial_accept(self):
        raw = '{"schema_version": "jarvis.structured-intent.v1", "schema_version": "jarvis.structured-intent.v1"}'
        result = guard_intent_input(
            raw, _envelope(), lineage_result=None, lineage_evidence=None
        )
        self.assertFalse(result.accepted)
        self.assertIsNone(result.intent_state)
        self.assertIn(GuardCode.DUPLICATE_KEY.value, result.error_codes)
        self.assertIn(GuardCode.LINEAGE_ABSENT.value, result.error_codes)
        self.assertEqual(result.lineage_audit.status, LINEAGE_ABSENT)

    def test_non_object_envelope_rejected_with_lineage_audit(self):
        raw, _, kwargs = _submission()
        for envelope in (None, [], "envelope", 5):
            with self.subTest(envelope=repr(envelope)):
                result = guard_intent_input(raw, envelope, **kwargs)
                self.assertFalse(result.accepted)
                self.assertIsNone(result.intent_state)
                self.assertIn(
                    GuardCode.MALFORMED_BOUNDARY.value, result.error_codes
                )
                self.assertEqual(result.lineage_audit.status, LINEAGE_ADMITTED)

    def test_envelope_boundary_violation_fails_closed(self):
        raw, envelope, kwargs = _submission()
        envelope["minimal_evidence_needs"]["read-synthetic-note"].append(
            "x" * (MAX_VALUE_LENGTH + 1)
        )
        result = guard_intent_input(raw, envelope, **kwargs)
        self.assertFalse(result.accepted)
        self.assertIsNone(result.intent_state)
        self.assertIn(GuardCode.OVERSIZED_VALUE.value, result.error_codes)

    def test_all_rejection_codes_are_stable_strings(self):
        codes = {member.value for member in GuardCode}
        for value in codes:
            self.assertIsInstance(value, str)
            self.assertEqual(value, value.strip())
            self.assertRegex(value, r"^[A-Z0-9_]+$")

    def test_rejected_result_is_never_admitted(self):
        cases = (
            ("not json", _envelope()),
            ('{"a": 1, "a": 2}', _envelope()),
            ('{"a": NaN}', _envelope()),
            ("[]", _envelope()),
        )
        for raw, envelope in cases:
            with self.subTest(raw=raw):
                result = guard_intent_input(
                    raw, envelope, lineage_result=None, lineage_evidence=None
                )
                self.assertFalse(result.accepted)
                self.assertEqual(result.execution_status, NOT_EXECUTED)
                self.assertFalse(result.execution_admitted)
                self.assertIsNone(result.intent_state)


if __name__ == "__main__":
    unittest.main()
