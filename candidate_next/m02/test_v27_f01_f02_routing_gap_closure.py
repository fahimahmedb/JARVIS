"""Tests for the deterministic F01/F02 conversation routing matrix (V27 M02 DEV).

Covers nominal route selection for both functions across every canonical role,
boundary payloads, malformed/adversarial inputs and negative guarantees:
deterministic fallback without cross-role leakage and no external model call.
"""

import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_f01_f02_routing_gap_closure as routing  # noqa: E402


class MatrixCoverageTests(unittest.TestCase):
    def test_matrix_has_exactly_one_route_per_role_and_function(self):
        self.assertEqual(len(routing.ROUTING_MATRIX), len(routing.ROLES) * 2)
        for role in routing.ROLES:
            for function_ref in routing.FUNCTIONS:
                spec = routing.ROUTING_MATRIX[(role, function_ref)]
                self.assertEqual(spec.role, role)
                self.assertEqual(spec.function_ref, function_ref)
                self.assertTrue(spec.route)
                self.assertTrue(spec.handler)

    def test_matrix_routes_and_handlers_are_unique(self):
        snapshot = routing.matrix_snapshot()
        routes = [spec.route for spec in snapshot]
        self.assertEqual(len(routes), len(set(routes)))
        f01_handlers = {
            routing.ROUTING_MATRIX[(r, routing.F01)].handler for r in routing.ROLES
        }
        f02_handlers = {
            routing.ROUTING_MATRIX[(r, routing.F02)].handler for r in routing.ROLES
        }
        self.assertEqual(f01_handlers, {"role_context_handler"})
        self.assertEqual(f02_handlers, {"task_queue_handler"})

    def test_matrix_operations_match_function_vocabulary(self):
        for role in routing.ROLES:
            f01 = routing.ROUTING_MATRIX[(role, routing.F01)]
            f02 = routing.ROUTING_MATRIX[(role, routing.F02)]
            self.assertEqual(tuple(f01.operations), routing.F01_OPERATIONS)
            self.assertEqual(tuple(f02.operations), routing.F02_OPERATIONS)
            self.assertTrue(set(f01.operations).isdisjoint(f02.operations))

    def test_matrix_is_immutable(self):
        with self.assertRaises(TypeError):
            routing.ROUTING_MATRIX[("M01", routing.F01)] = None


class NominalRoutingTests(unittest.TestCase):
    def test_every_role_routes_f01_operations(self):
        for role in routing.ROLES:
            for operation in routing.F01_OPERATIONS:
                decision = routing.select_route(role, routing.F01, operation)
                self.assertTrue(decision.routed, (role, operation))
                self.assertEqual(decision.status, routing.STATUS_ROUTED)
                self.assertFalse(decision.fallback)
                self.assertEqual(decision.role, role)
                self.assertEqual(decision.function_ref, routing.F01)
                self.assertEqual(decision.operation, operation)
                self.assertEqual(decision.handler, "role_context_handler")
                self.assertEqual(decision.reasons, ())
                self.assertEqual(
                    decision.route, f"conversation.{role.lower()}.f01.role_context"
                )

    def test_every_role_routes_f02_operations(self):
        for role in routing.ROLES:
            for operation in routing.F02_OPERATIONS:
                decision = routing.select_route(role, routing.F02, operation)
                self.assertTrue(decision.routed, (role, operation))
                self.assertEqual(decision.role, role)
                self.assertEqual(decision.function_ref, routing.F02)
                self.assertEqual(decision.operation, operation)
                self.assertEqual(decision.handler, "task_queue_handler")
                self.assertEqual(
                    decision.route, f"conversation.{role.lower()}.f02.task_queue"
                )

    def test_payload_entrypoint_matches_select_route(self):
        payload = {
            "role": "M03",
            "function_ref": routing.F01,
            "operation": "skill",
        }
        decision = routing.route_payload(payload)
        self.assertTrue(decision.routed)
        self.assertEqual(decision.role, "M03")
        self.assertEqual(decision.route, "conversation.m03.f01.role_context")

    def test_json_entrypoint_str_bytes_and_bytearray(self):
        raw = json.dumps(
            {"role": "M05", "function_ref": routing.F02, "operation": "resume"}
        )
        for candidate in (raw, raw.encode("utf-8"), bytearray(raw.encode("utf-8"))):
            decision = routing.route_json(candidate)
            self.assertTrue(decision.routed)
            self.assertEqual(decision.role, "M05")
            self.assertEqual(decision.route, "conversation.m05.f02.task_queue")

    def test_approved_free_model_is_metadata_only(self):
        for model in sorted(routing.APPROVED_FREE_MODELS):
            decision = routing.select_route(
                "M02", routing.F01, "mandate", requested_model=model
            )
            self.assertTrue(decision.routed)
            self.assertEqual(decision.requested_model, model)
            self.assertFalse(decision.model_invoked)
            self.assertEqual(decision.model_policy, routing.MODEL_POLICY)
            self.assertFalse(decision.external_effect)
            self.assertFalse(decision.executable)

    def test_none_model_keeps_routed_decision(self):
        decision = routing.select_route("M01", routing.F01, "role", requested_model=None)
        self.assertTrue(decision.routed)
        self.assertIsNone(decision.requested_model)

    def test_record_is_serializable_and_stable(self):
        decision = routing.select_route("M04", routing.F02, "assign")
        record = decision.record()
        self.assertEqual(record["schema"], routing.DECISION_SCHEMA)
        self.assertEqual(record["status"], routing.STATUS_ROUTED)
        self.assertEqual(record["reasons"], [])
        self.assertFalse(record["model_invoked"])
        self.assertFalse(record["external_effect"])
        self.assertFalse(record["executable"])
        self.assertEqual(json.loads(json.dumps(record)), record)
        self.assertEqual(
            json.dumps(record, sort_keys=True),
            json.dumps(decision.record(), sort_keys=True),
        )


class RoutingTestBase(unittest.TestCase):
    def assert_fallback(self, decision, reason):
        self.assertFalse(decision.routed)
        self.assertEqual(decision.status, routing.STATUS_FALLBACK)
        self.assertTrue(decision.fallback)
        self.assertEqual(decision.role, routing.FALLBACK_ROLE)
        self.assertEqual(decision.function_ref, routing.FALLBACK_FUNCTION)
        self.assertEqual(decision.handler, routing.FALLBACK_HANDLER)
        self.assertEqual(decision.route, routing.FALLBACK_ROUTE)
        self.assertIsNone(decision.operation)
        self.assertIn(reason, decision.reasons)
        self.assertFalse(decision.model_invoked)
        self.assertFalse(decision.external_effect)
        self.assertFalse(decision.executable)


class FallbackDeterminismTests(RoutingTestBase):
    def test_fallback_decision_shape(self):
        decision = routing.fallback_decision()
        self.assert_fallback(decision, routing.INVALID_PAYLOAD)
        self.assertEqual(decision.reasons, (routing.INVALID_PAYLOAD,))

    def test_unknown_role_falls_back(self):
        for bad_role in ("M07", "m01", "OWNER", "", "M01 "):
            decision = routing.select_route(bad_role, routing.F01, "mandate")
            self.assert_fallback(decision, routing.INVALID_ROLE)

    def test_non_string_and_oversized_fields_fall_back(self):
        for bad in (None, 1, "x" * (routing.MAX_FIELD_LENGTH + 1), ["M01"]):
            decision = routing.select_route(bad, routing.F01, "mandate")
            self.assert_fallback(decision, routing.INVALID_ROLE)

    def test_unknown_function_falls_back(self):
        for bad_function in ("F03", "f01", "", None, "F01;rm"):
            decision = routing.select_route("M01", bad_function, "mandate")
            self.assert_fallback(decision, routing.INVALID_FUNCTION)

    def test_unknown_operation_falls_back(self):
        for bad_operation in ("launch", "", "MANDATE", None, "skill; id"):
            decision = routing.select_route("M01", routing.F01, bad_operation)
            self.assert_fallback(decision, routing.INVALID_OPERATION)

    def test_cross_function_operation_is_refused(self):
        # F02 operation declared under F01 and the reverse both fail closed.
        decision = routing.select_route("M01", routing.F01, "enqueue")
        self.assert_fallback(decision, routing.OPERATION_FUNCTION_MISMATCH)
        decision = routing.select_route("M01", routing.F02, "mandate")
        self.assert_fallback(decision, routing.OPERATION_FUNCTION_MISMATCH)

    def test_unapproved_model_falls_back_even_on_valid_route(self):
        for model in ("gpt-4o", "qwen3.8-flash-next", "", " ", 42, ["x"]):
            decision = routing.select_route(
                "M01", routing.F01, "mandate", requested_model=model
            )
            self.assert_fallback(decision, routing.UNAPPROVED_MODEL)

    def test_multiple_errors_use_fixed_reason_precedence(self):
        decision = routing.select_route("BAD", "BAD", "BAD", requested_model="BAD")
        self.assertEqual(
            decision.reasons,
            (
                routing.INVALID_ROLE,
                routing.INVALID_FUNCTION,
                routing.INVALID_OPERATION,
                routing.UNAPPROVED_MODEL,
            ),
        )

    def test_fallback_is_deterministic_across_calls(self):
        first = routing.select_route("BAD", routing.F01, "mandate").record()
        second = routing.select_route("BAD", routing.F01, "mandate").record()
        self.assertEqual(first, second)
        self.assertEqual(first["route"], routing.FALLBACK_ROUTE)

    def test_select_route_never_raises_on_unhashable_values(self):
        decision = routing.select_route({"role": "M01"}, ["F01"], {"op": "x"})
        self.assert_fallback(decision, routing.INVALID_ROLE)
        self.assertIn(routing.INVALID_FUNCTION, decision.reasons)
        self.assertIn(routing.INVALID_OPERATION, decision.reasons)


class MalformedPayloadTests(RoutingTestBase):
    def test_non_mapping_payloads_fall_back(self):
        for payload in (None, [], "M01", 3, 3.5, True):
            decision = routing.route_payload(payload)
            self.assert_fallback(decision, routing.INVALID_PAYLOAD)

    def test_missing_required_fields_fall_back(self):
        for payload in (
            {},
            {"role": "M01"},
            {"role": "M01", "function_ref": routing.F01},
            {"function_ref": routing.F01, "operation": "mandate"},
        ):
            decision = routing.route_payload(payload)
            self.assert_fallback(decision, routing.INVALID_PAYLOAD)

    def test_unknown_field_falls_back(self):
        decision = routing.route_payload(
            {
                "role": "M01",
                "function_ref": routing.F01,
                "operation": "mandate",
                "extra": "x",
            }
        )
        self.assert_fallback(decision, routing.UNKNOWN_FIELD)

    def test_non_string_key_falls_back(self):
        decision = routing.route_payload(
            {1: "x", "role": "M01", "function_ref": routing.F01, "operation": "mandate"}
        )
        self.assert_fallback(decision, routing.UNKNOWN_FIELD)

    def test_route_json_rejects_bad_types(self):
        for raw in (None, 5, {"role": "M01"}, ["x"]):
            decision = routing.route_json(raw)
            self.assert_fallback(decision, routing.INVALID_PAYLOAD)

    def test_route_json_rejects_invalid_utf8(self):
        decision = routing.route_json(b"\xff\xfe\xfd")
        self.assert_fallback(decision, routing.INVALID_UTF8)
        decision = routing.route_json("\ud800")
        self.assert_fallback(decision, routing.INVALID_UTF8)

    def test_route_json_rejects_oversized_payload(self):
        padding = " " * (routing.MAX_PAYLOAD_BYTES + 1)
        raw = (
            '{"role":"M01","function_ref":"F01","operation":"mandate"}'
            + padding
        )
        decision = routing.route_json(raw)
        self.assert_fallback(decision, routing.PAYLOAD_TOO_LARGE)

    def test_route_json_rejects_empty_and_invalid_json(self):
        for raw in ("", "   ", "{", "not json", '{"role": }'):
            decision = routing.route_json(raw)
            self.assert_fallback(decision, routing.INVALID_JSON)

    def test_route_json_rejects_duplicate_keys(self):
        raw = (
            '{"role":"M01","role":"M02","function_ref":"F01","operation":"mandate"}'
        )
        decision = routing.route_json(raw)
        self.assert_fallback(decision, routing.DUPLICATE_JSON_KEY)

    def test_route_json_rejects_non_finite_numbers(self):
        for constant in ("NaN", "Infinity", "-Infinity"):
            raw = (
                '{"role":"M01","function_ref":"F01","operation":"mandate",'
                f'"requested_model":{constant}}}'
            )
            decision = routing.route_json(raw)
            self.assert_fallback(decision, routing.NON_FINITE_NUMBER)

    def test_route_json_rejects_non_object_json(self):
        for raw in ("[]", '"M01"', "null", "42"):
            decision = routing.route_json(raw)
            self.assert_fallback(decision, routing.INVALID_PAYLOAD)


class NegativeGuaranteeTests(unittest.TestCase):
    def test_malformed_f01_input_never_leaks_to_any_role_route(self):
        valid_routes = {spec.route for spec in routing.matrix_snapshot()}
        cases = [
            routing.select_route("M02", routing.F01, "enqueue"),
            routing.select_route("M02", routing.F02, "mandate"),
            routing.select_route("M02", "F09", "mandate"),
            routing.select_route("M02", routing.F01, "assign"),
            routing.select_route("", routing.F01, "mandate"),
            routing.route_payload({"role": "M02", "function_ref": routing.F01}),
            routing.route_json("{bad"),
        ]
        for decision in cases:
            self.assertTrue(decision.fallback)
            self.assertNotIn(decision.route, valid_routes)
            self.assertEqual(decision.role, routing.FALLBACK_ROLE)
            self.assertEqual(decision.handler, routing.FALLBACK_HANDLER)

    def test_routed_decision_is_strictly_scoped_to_requested_role(self):
        for role in routing.ROLES:
            decision = routing.select_route(role, routing.F02, "enqueue")
            for other in routing.ROLES:
                if other == role:
                    continue
                self.assertNotIn(f".{other.lower()}.", decision.route)
                self.assertNotEqual(decision.role, other)

    def test_selection_never_invokes_model_or_external_effect(self):
        decisions = [
            routing.select_route("M01", routing.F01, "mandate"),
            routing.select_route(
                "M01",
                routing.F01,
                "mandate",
                requested_model="qwen3.8-flash-next:free",
            ),
            routing.select_route("BAD", routing.F01, "mandate"),
            routing.fallback_decision(),
        ]
        for decision in decisions:
            self.assertFalse(decision.model_invoked)
            self.assertFalse(decision.external_effect)
            self.assertFalse(decision.executable)
            self.assertEqual(decision.model_policy, routing.MODEL_POLICY)

    def test_module_source_has_no_network_or_model_client_imports(self):
        source = (
            pathlib.Path(routing.__file__).read_text(encoding="utf-8")
        )
        forbidden = (
            "import socket",
            "import urllib",
            "import http",
            "import requests",
            "from socket",
            "from urllib",
            "from http",
            "subprocess",
        )
        for token in forbidden:
            self.assertNotIn(token, source)

    def test_route_json_does_not_mutate_input_bytes(self):
        raw = bytearray(
            b'{"role":"M01","function_ref":"F01","operation":"mandate"}'
        )
        before = bytes(raw)
        decision = routing.route_json(raw)
        self.assertTrue(decision.routed)
        self.assertEqual(bytes(raw), before)

    def test_decision_is_frozen(self):
        decision = routing.select_route("M01", routing.F01, "mandate")
        with self.assertRaises(Exception):
            decision.role = "M02"


if __name__ == "__main__":
    unittest.main()
