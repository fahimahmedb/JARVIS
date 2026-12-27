"""Deterministic acceptance tests for the F02 adversarial lineage boundary gate.

Run from the repository root exactly as the Controller does:

    python3 -m unittest discover -s candidate_next/r08 -p test_v27_f02_lineage_boundary_gate.py

Local DEV candidate tests only: synthetic fixtures, no I/O, no network, no
model, no authority, zero skipped tests.  The suite asserts the F02 contract:

* unknown fields, type drift and oversized nested lineage payloads are
  refused with deterministic error codes;
* a valid lineage receipt passes through unchanged and records schema
  version plus input digest;
* malformed JSON, duplicate keys, NaN and Infinity are refused without
  partial acceptance or side effects;
* a missing required field or a schema-version mismatch refuses and never
  coerces or repairs the input.

Cross-field rules of ``argument_lineage`` (fact/kind coherence, derived
source bindings) stay with that layer and are asserted here only as explicit
boundary deferrals, never as boundary admissions of a repaired payload.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_f02_lineage_boundary_gate import (  # noqa: E402
    CONCLUSION,
    INFERENCE,
    LINEAGE_SCHEMA_VERSION,
    MAX_NODES,
    MAX_NUMBER_DIGITS,
    MAX_PAYLOAD_BYTES,
    MAX_SUPPORTS,
    MAX_VALUE_LENGTH,
    OBSERVED,
    INFERRED,
    PREMISE,
    SUBCLAIM,
    BoundaryCode,
    check_lineage_boundary,
)

DIGEST_A = "a" * 64


def valid_payload():
    """Shape-valid receipt mirroring the argument_lineage envelope and nodes."""

    return {
        "schema_version": LINEAGE_SCHEMA_VERSION,
        "authorization": "auth:receipt-1",
        "nodes": [
            {
                "id": "p1",
                "kind": PREMISE,
                "fact": OBSERVED,
                "claim": "config_flag_enabled",
                "source": "src:config",
                "revision": "r1",
                "digest": DIGEST_A,
                "value": True,
            },
            {"id": "s1", "kind": SUBCLAIM, "fact": INFERRED, "supports": ["p1"]},
            {
                "id": "c1",
                "kind": CONCLUSION,
                "fact": INFERRED,
                "supports": ["s1"],
                "asserts_complete": True,
            },
        ],
    }


def premise_node(index):
    return {
        "id": f"p{index}",
        "kind": PREMISE,
        "fact": OBSERVED,
        "claim": f"claim_{index}",
        "source": f"src:{index}",
        "revision": "r1",
        "digest": DIGEST_A,
    }


def to_raw(payload):
    return json.dumps(payload)


class LineageBoundaryGateTests(unittest.TestCase):
    def mutated(self, mutate):
        payload = valid_payload()
        mutate(payload)
        return to_raw(payload)

    def assert_refused(self, raw, expected_code=None, expected_path=None):
        """Refusal carries violations only: no payload, version or digest."""

        receipt = check_lineage_boundary(raw)
        self.assertFalse(receipt.accepted)
        self.assertIsNone(receipt.lineage)
        self.assertIsNone(receipt.schema_version)
        self.assertIsNone(receipt.input_digest)
        self.assertGreaterEqual(len(receipt.violations), 1)
        if expected_code is not None:
            self.assertIn(expected_code, receipt.error_codes)
        if expected_path is not None:
            self.assertIn(expected_path, [violation.path for violation in receipt.violations])
        return receipt

    # --- nominal acceptance --------------------------------------------

    def test_valid_receipt_accepted_unchanged_with_schema_and_digest(self):
        payload = valid_payload()
        raw = to_raw(payload)
        receipt = check_lineage_boundary(raw)
        self.assertTrue(receipt.accepted)
        self.assertEqual(receipt.violations, ())
        self.assertEqual(receipt.error_codes, ())
        self.assertEqual(receipt.schema_version, LINEAGE_SCHEMA_VERSION)
        self.assertEqual(
            receipt.input_digest, hashlib.sha256(raw.encode("utf-8")).hexdigest()
        )
        # Passes unchanged: deep equality, key order, field set, byte round-trip.
        self.assertEqual(receipt.lineage, json.loads(raw))
        self.assertEqual(list(receipt.lineage), list(payload))
        self.assertEqual(set(receipt.lineage), set(payload))
        self.assertEqual(json.dumps(receipt.lineage), raw)

    def test_valid_receipt_bytes_input_matches_str_digest(self):
        raw = to_raw(valid_payload())
        from_text = check_lineage_boundary(raw)
        from_bytes = check_lineage_boundary(raw.encode("utf-8"))
        self.assertTrue(from_bytes.accepted)
        self.assertEqual(from_bytes.input_digest, from_text.input_digest)
        self.assertEqual(from_bytes.lineage, from_text.lineage)

    def test_valid_receipt_all_node_kinds_and_optional_fields(self):
        payload = valid_payload()
        payload["nodes"] = [
            premise_node(1),
            {"id": "s1", "kind": SUBCLAIM, "fact": INFERRED, "supports": ["p1"]},
            {
                "id": "i1",
                "kind": INFERENCE,
                "fact": INFERRED,
                "supports": ["p1"],
                "asserts_complete": False,
            },
            {
                "id": "c1",
                "kind": CONCLUSION,
                "fact": INFERRED,
                "supports": ["i1"],
                "asserts_complete": True,
            },
        ]
        receipt = check_lineage_boundary(to_raw(payload))
        self.assertTrue(receipt.accepted)
        # Absent optionals stay absent: no defaulting, no repair.
        self.assertNotIn("value", receipt.lineage["nodes"][0])
        self.assertNotIn("asserts_complete", receipt.lineage["nodes"][0])
        # Present optionals keep their exact values: no coercion.
        self.assertIs(receipt.lineage["nodes"][2]["asserts_complete"], False)
        self.assertIs(receipt.lineage["nodes"][3]["asserts_complete"], True)

    def test_repeat_calls_are_deterministic(self):
        good = to_raw(valid_payload())
        bad = to_raw(
            {
                "schema_version": LINEAGE_SCHEMA_VERSION,
                "authorization": "auth:receipt-1",
                "nodes": [{"id": "p1", "kind": PREMISE, "confidence": 0.9}],
            }
        )
        for raw in (good, bad):
            with self.subTest(accepted=raw == good):
                first = check_lineage_boundary(raw)
                second = check_lineage_boundary(raw)
                self.assertEqual(
                    json.dumps(first.as_dict(), sort_keys=True),
                    json.dumps(second.as_dict(), sort_keys=True),
                )

    def test_unknown_field_violations_independent_of_input_order(self):
        first_order = valid_payload()
        first_order["nodes"][0]["zzz"] = 1
        first_order["nodes"][0]["aaa"] = 2
        second_order = valid_payload()
        second_order["nodes"][0]["aaa"] = 2
        second_order["nodes"][0]["zzz"] = 1
        receipt_a = check_lineage_boundary(to_raw(first_order))
        receipt_b = check_lineage_boundary(to_raw(second_order))
        self.assertEqual(
            [violation.as_dict() for violation in receipt_a.violations],
            [violation.as_dict() for violation in receipt_b.violations],
        )
        self.assertEqual(
            receipt_a.error_codes,
            (BoundaryCode.UNKNOWN_FIELD, BoundaryCode.UNKNOWN_FIELD),
        )
        # Unknown fields are reported sorted, not in insertion order.
        self.assertEqual(
            [violation.path for violation in receipt_a.violations],
            ["$.nodes[0].aaa", "$.nodes[0].zzz"],
        )

    # --- boundary values (at and over the limit) ------------------------

    def test_exact_scalar_limits_accepted(self):
        cases = [
            ("string at length limit", lambda p: p["nodes"][0].update(value="x" * MAX_VALUE_LENGTH)),
            ("integer at digit limit", lambda p: p["nodes"][0].update(value=10 ** (MAX_NUMBER_DIGITS - 1))),
            ("identifier at length limit", lambda p: p["nodes"][0].update(claim="c" * 96)),
            ("digest at hex length", lambda p: p["nodes"][0].update(digest="d" * 64)),
            ("supports at count limit", lambda p: p["nodes"][1].update(supports=[f"p{i}" for i in range(MAX_SUPPORTS)])),
        ]
        for label, mutate in cases:
            with self.subTest(case=label):
                receipt = check_lineage_boundary(self.mutated(mutate))
                self.assertTrue(receipt.accepted, receipt.error_codes)
                self.assertEqual(receipt.violations, ())

    def test_one_over_scalar_limit_refused(self):
        cases = [
            (lambda p: p["nodes"][0].update(value="x" * (MAX_VALUE_LENGTH + 1)), BoundaryCode.OVERSIZED_VALUE, "$.nodes[0].value"),
            (lambda p: p["nodes"][0].update(value=10 ** MAX_NUMBER_DIGITS), BoundaryCode.EXCEEDED_BOUND, "$.nodes[0].value"),
            (lambda p: p["nodes"][0].update(claim="c" * 97), BoundaryCode.INVALID_VALUE, "$.nodes[0].claim"),
            (lambda p: p["nodes"][0].update(digest="d" * 63), BoundaryCode.INVALID_VALUE, "$.nodes[0].digest"),
        ]
        for mutate, code, path in cases:
            with self.subTest(code=code.value):
                receipt = self.assert_refused(self.mutated(mutate), code, path)
                self.assertEqual(receipt.error_codes, (code.value,))

    def test_payload_byte_size_boundary(self):
        raw = to_raw(valid_payload())
        padded = raw + " " * (MAX_PAYLOAD_BYTES - len(raw))
        self.assertEqual(len(padded), MAX_PAYLOAD_BYTES)
        receipt = check_lineage_boundary(padded)
        self.assertTrue(receipt.accepted)
        self.assertEqual(
            receipt.input_digest, hashlib.sha256(padded.encode("utf-8")).hexdigest()
        )
        over_limit = padded + " "
        refused = self.assert_refused(over_limit, BoundaryCode.PAYLOAD_TOO_LARGE)
        self.assertEqual(refused.error_codes, (BoundaryCode.PAYLOAD_TOO_LARGE,))
        self.assert_refused("x" * (MAX_PAYLOAD_BYTES + 1), BoundaryCode.PAYLOAD_TOO_LARGE)

    def test_node_count_boundary(self):
        payload = valid_payload()
        payload["nodes"] = [premise_node(i) for i in range(MAX_NODES)]
        at_limit = check_lineage_boundary(to_raw(payload))
        self.assertTrue(at_limit.accepted, at_limit.error_codes)

        payload["nodes"].append(premise_node(MAX_NODES))
        over_limit = self.assert_refused(to_raw(payload), BoundaryCode.EXCEEDED_BOUND, "$.nodes")
        self.assertEqual(over_limit.error_codes, (BoundaryCode.EXCEEDED_BOUND,))

        empty = valid_payload()
        empty["nodes"] = []
        refused = self.assert_refused(to_raw(empty), BoundaryCode.INVALID_VALUE, "$.nodes")
        self.assertEqual(refused.error_codes, (BoundaryCode.INVALID_VALUE,))

    def test_support_count_boundary(self):
        receipt = self.assert_refused(
            self.mutated(
                lambda p: p["nodes"][1].update(
                    supports=[f"p{i}" for i in range(MAX_SUPPORTS + 1)]
                )
            ),
            BoundaryCode.EXCEEDED_BOUND,
            "$.nodes[1].supports",
        )
        self.assertEqual(receipt.error_codes, (BoundaryCode.EXCEEDED_BOUND,))

    def test_deeply_nested_payload_refused(self):
        payload = valid_payload()
        nested = 1
        for _ in range(20):
            nested = [nested]
        payload["nodes"][0]["value"] = nested
        receipt = self.assert_refused(to_raw(payload), BoundaryCode.EXCEEDED_BOUND)
        # The size/depth layer decides before any schema layer runs.
        self.assertEqual(receipt.error_codes, (BoundaryCode.EXCEEDED_BOUND,))

    def test_recursion_bomb_refused(self):
        # A nesting bomb that survives decoding is stopped by the depth
        # boundary layer; a bomb deep enough to blow the decoder's own
        # recursion budget is refused at transport. Both are deterministic.
        for depth, expected in (
            (1500, BoundaryCode.EXCEEDED_BOUND),
            (20000, BoundaryCode.MALFORMED_JSON),
        ):
            with self.subTest(depth=depth):
                raw = (
                    '{"schema_version": '
                    + json.dumps(LINEAGE_SCHEMA_VERSION)
                    + ', "authorization": "auth:receipt-1", "nodes": [{"value": '
                    + "[" * depth
                    + "1"
                    + "]" * depth
                    + "}]}"
                )
                receipt = self.assert_refused(raw, expected)
                self.assertEqual(receipt.error_codes, (expected,))

    def test_oversized_hidden_container_refused(self):
        payload = valid_payload()
        payload["hidden"] = list(range(200))
        receipt = self.assert_refused(to_raw(payload), BoundaryCode.EXCEEDED_BOUND)
        # Oversized member is caught even inside an unknown field, walk layer first.
        self.assertEqual(receipt.error_codes, (BoundaryCode.EXCEEDED_BOUND,))
        self.assertEqual(
            [violation.path for violation in receipt.violations], ["$.hidden"]
        )

    # --- transport adversarial cases --------------------------------------

    def test_malformed_json_refused(self):
        cases = [
            "not json",
            '{"schema_version": ',
            "'{\"schema_version\": \"x\"}'",
            '{"schema_version": "x"} trailing',
            '{"schema_version": "x",}',
            "\x00\x01not json",
        ]
        for raw in cases:
            with self.subTest(raw=raw[:32]):
                receipt = self.assert_refused(raw, BoundaryCode.MALFORMED_JSON)
                self.assertEqual(receipt.error_codes, (BoundaryCode.MALFORMED_JSON,))

    def test_duplicate_keys_refused(self):
        envelope_dup = (
            '{"schema_version": '
            + json.dumps(LINEAGE_SCHEMA_VERSION)
            + ', "schema_version": '
            + json.dumps(LINEAGE_SCHEMA_VERSION)
            + ', "authorization": "auth:receipt-1", "nodes": []}'
        )
        node_dup = (
            '{"schema_version": '
            + json.dumps(LINEAGE_SCHEMA_VERSION)
            + ', "authorization": "auth:receipt-1", "nodes": ['
            + '{"id": "p1", "id": "p2", "kind": "PREMISE", "fact": "OBSERVED", '
            + '"claim": "c", "source": "src:x", "revision": "r1", "digest": "'
            + DIGEST_A
            + '"}]}'
        )
        for raw in (envelope_dup, node_dup):
            with self.subTest(level=raw[:40]):
                receipt = self.assert_refused(raw, BoundaryCode.MALFORMED_JSON)
                self.assertEqual(receipt.error_codes, (BoundaryCode.MALFORMED_JSON,))

    def test_nan_and_infinity_literals_refused(self):
        raw = to_raw(valid_payload())
        for literal in ("NaN", "Infinity", "-Infinity"):
            with self.subTest(literal=literal):
                # The first `true` in the serialized fixture is the premise value.
                mutated = raw.replace("true", literal, 1)
                receipt = self.assert_refused(mutated, BoundaryCode.MALFORMED_JSON)
                self.assertEqual(receipt.error_codes, (BoundaryCode.MALFORMED_JSON,))

    def test_non_finite_overflow_number_refused(self):
        raw = to_raw(valid_payload())
        for literal in ("1e400", "-1e400"):
            with self.subTest(literal=literal):
                receipt = self.assert_refused(
                    raw.replace("true", literal, 1), BoundaryCode.NON_FINITE_NUMBER
                )
                self.assertEqual(receipt.error_codes, (BoundaryCode.NON_FINITE_NUMBER,))
                self.assertEqual(
                    [violation.path for violation in receipt.violations],
                    ["$.nodes[0].value"],
                )

    def test_invalid_utf8_bytes_refused(self):
        receipt = self.assert_refused(
            to_raw(valid_payload()).encode("utf-8") + b"\xff",
            BoundaryCode.MALFORMED_JSON,
        )
        self.assertEqual(receipt.error_codes, (BoundaryCode.MALFORMED_JSON,))

    def test_non_string_transport_refused(self):
        for raw in ({}, [], None, 42, True, 3.5, pathlib.Path(".")):
            with self.subTest(raw=type(raw).__name__):
                receipt = self.assert_refused(raw, BoundaryCode.MALFORMED_PAYLOAD)
                self.assertEqual(receipt.error_codes, (BoundaryCode.MALFORMED_PAYLOAD,))

    def test_non_object_root_refused(self):
        for raw in ("[]", '"lineage"', "42", "null", "true", "[1, 2]"):
            with self.subTest(raw=raw):
                receipt = self.assert_refused(raw, BoundaryCode.MALFORMED_PAYLOAD)
                self.assertEqual(receipt.error_codes, (BoundaryCode.MALFORMED_PAYLOAD,))

    # --- schema boundary: unknown fields ---------------------------------

    def test_unknown_envelope_field_refused(self):
        receipt = self.assert_refused(
            self.mutated(lambda p: p.update(confidence=0.9)),
            BoundaryCode.UNKNOWN_FIELD,
            "$.confidence",
        )
        self.assertEqual(receipt.error_codes, (BoundaryCode.UNKNOWN_FIELD,))

    def test_unknown_node_fields_refused(self):
        receipt = self.assert_refused(
            self.mutated(
                lambda p: (
                    p["nodes"][0].update(confidence=0.9),
                    p["nodes"][1].update(lineage_ref="x"),
                )
            ),
            BoundaryCode.UNKNOWN_FIELD,
            "$.nodes[0].confidence",
        )
        self.assertIn("$.nodes[1].lineage_ref", [v.path for v in receipt.violations])
        for violation in receipt.violations:
            self.assertEqual(violation.code, BoundaryCode.UNKNOWN_FIELD)

    def test_premise_supports_is_unknown_field_not_coerced(self):
        # A premise declaring supports is refused as-is; never rewritten.
        receipt = self.assert_refused(
            self.mutated(lambda p: p["nodes"][0].update(supports=["p1"])),
            BoundaryCode.UNKNOWN_FIELD,
            "$.nodes[0].supports",
        )
        self.assertEqual(receipt.error_codes, (BoundaryCode.UNKNOWN_FIELD,))
        self.assertIsNone(receipt.lineage)

    def test_derived_claim_is_unknown_field(self):
        receipt = self.assert_refused(
            self.mutated(lambda p: p["nodes"][1].update(claim="x")),
            BoundaryCode.UNKNOWN_FIELD,
            "$.nodes[1].claim",
        )
        self.assertEqual(receipt.error_codes, (BoundaryCode.UNKNOWN_FIELD,))

    # --- schema boundary: type drift -------------------------------------

    def test_type_drift_matrix(self):
        cases = [
            ("authorization integer", lambda p: p.update(authorization=7), "$.authorization"),
            ("authorization boolean", lambda p: p.update(authorization=True), "$.authorization"),
            ("schema_version integer", lambda p: p.update(schema_version=1), "$.schema_version"),
            ("nodes object", lambda p: p.update(nodes={"n": 1}), "$.nodes"),
            ("node not an object", lambda p: p["nodes"].__setitem__(0, ["p1"]), "$.nodes[0]"),
            ("node id integer", lambda p: p["nodes"][0].update(id=7), "$.nodes[0].id"),
            ("node kind integer", lambda p: p["nodes"][0].update(kind=5), "$.nodes[0].kind"),
            ("fact integer", lambda p: p["nodes"][0].update(fact=1), "$.nodes[0].fact"),
            ("digest integer", lambda p: p["nodes"][0].update(digest=42), "$.nodes[0].digest"),
            ("value list", lambda p: p["nodes"][0].update(value=[1, 2]), "$.nodes[0].value"),
            ("value object", lambda p: p["nodes"][0].update(value={"a": 1}), "$.nodes[0].value"),
            ("supports string", lambda p: p["nodes"][1].update(supports="p1"), "$.nodes[1].supports"),
            ("supports item integer", lambda p: p["nodes"][1].update(supports=["p1", 3]), "$.nodes[1].supports[1]"),
            ("asserts_complete integer", lambda p: p["nodes"][2].update(asserts_complete=1), "$.nodes[2].asserts_complete"),
            ("asserts_complete string", lambda p: p["nodes"][2].update(asserts_complete="true"), "$.nodes[2].asserts_complete"),
        ]
        for label, mutate, path in cases:
            with self.subTest(case=label):
                receipt = self.assert_refused(self.mutated(mutate), BoundaryCode.TYPE_DRIFT, path)
                self.assertIn(BoundaryCode.TYPE_DRIFT, receipt.error_codes)

    def test_invalid_value_matrix(self):
        cases = [
            ("unknown kind", lambda p: p["nodes"][0].update(kind="THEORY"), "$.nodes[0].kind"),
            ("kind case drift", lambda p: p["nodes"][0].update(kind="premise"), "$.nodes[0].kind"),
            ("fact case drift", lambda p: p["nodes"][0].update(fact="observed"), "$.nodes[0].fact"),
            ("unknown fact", lambda p: p["nodes"][0].update(fact="INFER"), "$.nodes[0].fact"),
            ("digest uppercase", lambda p: p["nodes"][0].update(digest="D" * 64), "$.nodes[0].digest"),
            ("digest non hex", lambda p: p["nodes"][0].update(digest="z" * 64), "$.nodes[0].digest"),
            ("empty id", lambda p: p["nodes"][0].update(id=""), "$.nodes[0].id"),
            ("id with space", lambda p: p["nodes"][0].update(id="not an id"), "$.nodes[0].id"),
            ("id leading dash", lambda p: p["nodes"][0].update(id="-p1"), "$.nodes[0].id"),
            ("revision with space", lambda p: p["nodes"][0].update(revision="r 1"), "$.nodes[0].revision"),
            ("empty authorization", lambda p: p.update(authorization=""), "$.authorization"),
            ("oversized authorization", lambda p: p.update(authorization="a" * 97), "$.authorization"),
            ("duplicate support", lambda p: p["nodes"][1].update(supports=["p1", "p1"]), "$.nodes[1].supports[1]"),
            ("empty supports", lambda p: p["nodes"][1].update(supports=[]), "$.nodes[1].supports"),
        ]
        for label, mutate, path in cases:
            with self.subTest(case=label):
                receipt = self.assert_refused(self.mutated(mutate), BoundaryCode.INVALID_VALUE, path)
                self.assertIn(BoundaryCode.INVALID_VALUE, receipt.error_codes)

    # --- schema boundary: missing fields and schema version ---------------

    def test_missing_required_fields_refused(self):
        cases = [
            ("missing nodes", lambda p: p.pop("nodes"), "$.nodes"),
            ("missing authorization", lambda p: p.pop("authorization"), "$.authorization"),
            ("missing schema_version", lambda p: p.pop("schema_version"), "$.schema_version"),
            ("premise missing digest", lambda p: p["nodes"][0].pop("digest"), "$.nodes[0].digest"),
            ("premise missing claim", lambda p: p["nodes"][0].pop("claim"), "$.nodes[0].claim"),
            ("premise missing fact", lambda p: p["nodes"][0].pop("fact"), "$.nodes[0].fact"),
            ("derived missing supports", lambda p: p["nodes"][1].pop("supports"), "$.nodes[1].supports"),
            ("node missing kind", lambda p: p["nodes"][1].pop("kind"), "$.nodes[1].kind"),
        ]
        for label, mutate, path in cases:
            with self.subTest(case=label):
                receipt = self.assert_refused(self.mutated(mutate), BoundaryCode.MISSING_FIELD, path)
                self.assertIn(BoundaryCode.MISSING_FIELD, receipt.error_codes)

    def test_schema_version_mismatch_refused_without_coercion(self):
        for version in (
            "jarvis.lineage-boundary.v2",
            "jarvis.intent-boundary.v1",
            "jarvis.lineage-boundary.v1 ",
            "jarvis.lineage-boundary.V1",
            "",
        ):
            with self.subTest(version=version):
                receipt = self.assert_refused(
                    self.mutated(lambda p: p.update(schema_version=version)),
                    BoundaryCode.SCHEMA_VERSION_MISMATCH,
                    "$.schema_version",
                )
                # Refused as-is: never trimmed, re-cased or upgraded to the
                # expected version, and no partial payload is recorded.
                self.assertEqual(
                    receipt.error_codes, (BoundaryCode.SCHEMA_VERSION_MISMATCH,)
                )

    def test_missing_and_mismatched_version_never_recorded(self):
        missing = check_lineage_boundary(
            self.mutated(lambda p: p.pop("schema_version"))
        )
        mismatched = check_lineage_boundary(
            self.mutated(lambda p: p.update(schema_version="jarvis.lineage-boundary.v2"))
        )
        for receipt in (missing, mismatched):
            self.assertFalse(receipt.accepted)
            self.assertIsNone(receipt.schema_version)
            self.assertIsNone(receipt.input_digest)
            self.assertIsNone(receipt.lineage)

    # --- no partial acceptance / no side effects --------------------------

    def test_refusals_record_no_partial_artifacts(self):
        bad_inputs = [
            "not json",
            "{}",
            "[]",
            to_raw(valid_payload() | {"confidence": 0.9}),
            self.mutated(lambda p: p["nodes"][0].update(id=7)),
            self.mutated(lambda p: p["nodes"][0].pop("digest")),
            self.mutated(lambda p: p.update(schema_version="jarvis.lineage-boundary.v2")),
            self.mutated(lambda p: p["nodes"][0].update(value="x" * (MAX_VALUE_LENGTH + 1))),
            "x" * (MAX_PAYLOAD_BYTES + 1),
            {},
        ]
        for raw in bad_inputs:
            with self.subTest(raw=repr(raw)[:48]):
                receipt = check_lineage_boundary(raw)
                self.assertFalse(receipt.accepted)
                self.assertIsNone(receipt.lineage)
                self.assertIsNone(receipt.schema_version)
                self.assertIsNone(receipt.input_digest)
                self.assertTrue(receipt.violations)

    def test_gate_is_stateless_and_returns_isolated_payloads(self):
        raw = to_raw(valid_payload())
        first = check_lineage_boundary(raw)
        check_lineage_boundary("not json")  # a refusal in between changes nothing
        third = check_lineage_boundary(raw)
        self.assertEqual(
            json.dumps(first.as_dict(), sort_keys=True),
            json.dumps(third.as_dict(), sort_keys=True),
        )
        first.lineage["authorization"] = "tampered"
        fourth = check_lineage_boundary(raw)
        self.assertEqual(fourth.lineage["authorization"], "auth:receipt-1")
        self.assertEqual(raw, to_raw(valid_payload()))

    def test_error_codes_belong_to_deterministic_code_set(self):
        known = {code.value for code in BoundaryCode}
        self.assertEqual(len(known), len(BoundaryCode))
        bad_inputs = [
            "not json",
            '{"x": 1}',
            to_raw(valid_payload() | {"confidence": 0.9}),
            self.mutated(lambda p: p["nodes"][0].update(kind="THEORY")),
            self.mutated(lambda p: p.update(schema_version="v9")),
        ]
        for raw in bad_inputs:
            receipt = check_lineage_boundary(raw)
            self.assertTrue(receipt.violations)
            for violation in receipt.violations:
                self.assertIn(violation.code, known)
                self.assertTrue(violation.path.startswith("$"))
                self.assertTrue(violation.message)

    # --- explicit boundary deferrals (not boundary admissions) ------------

    def test_cross_field_semantics_deferred_to_lineage_layer(self):
        """Shape-valid but semantically wrong inputs pass the boundary only.

        ``argument_lineage`` still refuses these (MALFORMED_NODE /
        DERIVED_CANNOT_OBSERVE): the boundary gate checks local shape and
        transport, cross-field semantics stay downstream.
        """
        cases = [
            ("conclusion marked observed", lambda p: p["nodes"][2].update(fact=OBSERVED)),
            ("premise marked inferred", lambda p: p["nodes"][0].update(fact=INFERRED)),
            (
                "derived source binding",
                lambda p: p["nodes"][1].update(source="src:config", revision="r1"),
            ),
        ]
        for label, mutate in cases:
            with self.subTest(case=label):
                payload = valid_payload()
                mutate(payload)
                receipt = check_lineage_boundary(to_raw(payload))
                self.assertTrue(receipt.accepted, receipt.error_codes)
                self.assertEqual(receipt.lineage, payload)


if __name__ == "__main__":
    unittest.main()
