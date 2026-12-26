"""Local nominal/negative tests for the pure modality decision policy.

DEV_CANDIDATE_ONLY: fixture record shaped like the R09 verified capabilities
record (DS free text/file, Qwen free image/video/file text output, native speech
conditional). No live/API/provider/production call, no native qualification
without a native test, no paid beyond watchdog (the policy admits no paid route),
no legacy replay. Freshness (B42), queueing (R07) and real model evaluation
(M06) are asserted to stay out of this module.
"""

import ast
import copy
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import modality_decision_policy as mdp


def capabilities():
    return {
        "record_id": "R09_VERIFIED_CAPABILITIES_RECORD",
        "verification": {"receipt_id": "r09-caps-1", "state": "verified"},
        "routes": [
            {
                "route": "DS",
                "price": "free",
                "cap": {"limit": 1000, "remaining": 900},
                "input": ["text", "file"],
                "output": "text",
                "source_policy": ["public"],
                "auth": {"receipt_id": "ds-auth-1", "state": "verified"},
            },
            {
                "route": "QWEN",
                "price": "free",
                "cap": {"limit": 500, "remaining": 400},
                "input": ["image", "video", "file"],
                "output": "text",
                "source_policy": ["public"],
                "auth": {"receipt_id": "qwen-auth-1", "state": "verified"},
            },
            {
                "route": "NATIVE_SPEECH",
                "price": "free",
                "cap": {"limit": 100, "remaining": 100},
                "input": ["speech"],
                "output": "text",
                "source_policy": ["public"],
                "auth": {"receipt_id": "ns-auth-1", "state": "verified"},
                "conditional": {
                    "kind": "native_admission",
                    "admission": {"receipt_id": "ns-adm-1", "state": "admitted"},
                },
            },
        ],
    }


def paid_route():
    return {
        "route": "PAID_REMOTE",
        "price": "paid",
        "cap": {"limit": 10, "remaining": 10},
        "input": ["text"],
        "output": "text",
        "source_policy": ["public"],
        "auth": {"receipt_id": "paid-auth-1", "state": "verified"},
    }


def request(modality="text", output="text", **overrides):
    req = {
        "modality": modality,
        "output": output,
        "permission": {
            "state": "granted",
            "scopes": ["text", "file", "image", "video", "speech", "audio"],
        },
        "source": {"data_class": "public", "state": "active"},
    }
    req.update(overrides)
    return req


def route_of(record, name):
    return next(route for route in record["routes"] if route["route"] == name)


class NominalTests(unittest.TestCase):
    def test_text_nominal_selects_free_ds_route(self):
        decision = mdp.classify(request("text"), capabilities())
        self.assertEqual(decision["decision"], "ROUTE")
        self.assertEqual(decision["state"], "ADMITTED")
        self.assertEqual(decision["reason"], "ROUTE_ADMITTED")
        self.assertEqual(decision["route"], {
            "route": "DS",
            "price": "free",
            "cap": {"limit": 1000, "remaining": 900},
            "output": "text",
        })
        self.assertIsNone(decision["proposal"])
        self.assertEqual(decision["output_kind"], "ROUTE_CLASSIFICATION")

    def test_vision_nominal_selects_free_qwen_route(self):
        decision = mdp.classify(request("image"), capabilities())
        self.assertEqual(decision["decision"], "ROUTE")
        self.assertEqual(decision["route"]["route"], "QWEN")
        self.assertEqual(decision["route"]["price"], "free")
        self.assertEqual(decision["route"]["cap"], {"limit": 500, "remaining": 400})

    def test_file_nominal_selects_first_exact_declared_route(self):
        decision = mdp.classify(request("file"), capabilities())
        self.assertEqual(decision["decision"], "ROUTE")
        self.assertEqual(decision["route"]["route"], "DS")
        self.assertEqual(decision["route"]["output"], "text")

    def test_native_speech_conditional_admitted_routes(self):
        decision = mdp.classify(request("speech"), capabilities())
        self.assertEqual(decision["decision"], "ROUTE")
        self.assertEqual(decision["route"]["route"], "NATIVE_SPEECH")
        self.assertEqual(decision["route"]["price"], "free")


class ExactModalityTests(unittest.TestCase):
    def test_exact_output_required_no_guessed_transcode(self):
        decision = mdp.classify(request("file", output="speech"), capabilities())
        self.assertEqual(decision["decision"], "BLOCK")
        self.assertEqual(decision["state"], "BLOCKED")
        self.assertEqual(decision["reason"], "MODALITY_UNSUPPORTED")
        self.assertIsNone(decision["route"])

    def test_unsupported_audio_not_guessed_into_speech(self):
        decision = mdp.classify(request("audio", output="text"), capabilities())
        self.assertEqual(decision["decision"], "BLOCK")
        self.assertEqual(decision["state"], "BLOCKED")
        self.assertEqual(decision["reason"], "MODALITY_UNSUPPORTED")
        self.assertIsNone(decision["route"])

    def test_partial_declaration_is_unknown_not_absence(self):
        record = {"record_id": "R09_VERIFIED_CAPABILITIES_RECORD",
                  "verification": {"receipt_id": "r09-caps-1", "state": "verified"},
                  "routes": [{"route": "MYSTERY", "price": "free",
                              "cap": {"limit": 1, "remaining": 1},
                              "output": "text", "source_policy": ["public"],
                              "auth": {"receipt_id": "m-1", "state": "verified"}}]}
        decision = mdp.classify(request("audio", output="text"), record)
        self.assertEqual(decision["decision"], "BLOCK")
        self.assertEqual(decision["state"], "UNKNOWN")
        self.assertEqual(decision["reason"], "MODALITY_SUPPORT_UNVERIFIED")
        self.assertNotIn("UNSUPPORTED", decision["reason"])

    def test_extra_field_is_refused_not_guessed(self):
        smuggled = request("text")
        smuggled["execute"] = "director"
        with self.assertRaises(mdp.PolicyInputError):
            mdp.classify(smuggled, capabilities())
        record = capabilities()
        record["routes"][0]["fallback"] = "paid"
        with self.assertRaises(mdp.PolicyInputError):
            mdp.classify(request("text"), record)


class NativeSpeechConditionalTests(unittest.TestCase):
    def test_missing_admission_receipt_is_unknown_with_proposal(self):
        record = capabilities()
        route_of(record, "NATIVE_SPEECH")["conditional"] = {"kind": "native_admission"}
        decision = mdp.classify(request("speech"), record)
        self.assertEqual(decision["decision"], "BLOCK")
        self.assertEqual(decision["state"], "UNKNOWN")
        self.assertEqual(decision["reason"], "NATIVE_ADMISSION_MISSING")
        self.assertEqual(decision["proposal"]["to"], "native_admission")

    def test_refused_admission_is_hard_block(self):
        record = capabilities()
        route_of(record, "NATIVE_SPEECH")["conditional"] = {
            "kind": "native_admission",
            "admission": {"receipt_id": "ns-adm-1", "state": "refused"},
        }
        decision = mdp.classify(request("speech"), record)
        self.assertEqual(decision["decision"], "BLOCK")
        self.assertEqual(decision["state"], "BLOCKED")
        self.assertEqual(decision["reason"], "NATIVE_ADMISSION_REFUSED")


class PermissionAndSourceTests(unittest.TestCase):
    def test_revoked_permission_blocks_verified_free_route(self):
        decision = mdp.classify(
            request("text", permission={"state": "revoked",
                                        "scopes": ["text", "file"]}),
            capabilities())
        self.assertEqual(decision["decision"], "BLOCK")
        self.assertEqual(decision["state"], "BLOCKED")
        self.assertEqual(decision["reason"], "PERMISSION_REVOKED")

    def test_permission_scope_exclusion_is_hard_block(self):
        decision = mdp.classify(
            request("text", permission={"state": "granted", "scopes": ["image"]}),
            capabilities())
        self.assertEqual(decision["state"], "BLOCKED")
        self.assertEqual(decision["reason"], "PERMISSION_SCOPE_EXCLUDED")

    def test_missing_permission_is_unknown_not_implicit_grant(self):
        decision = mdp.classify(request("text", permission=None), capabilities())
        self.assertEqual(decision["decision"], "BLOCK")
        self.assertEqual(decision["state"], "UNKNOWN")
        self.assertEqual(decision["reason"], "PERMISSION_MISSING")
        self.assertEqual(decision["output_kind"], "CLASSIFICATION_ONLY")

    def test_sensitive_data_blocked_by_public_source_policy(self):
        decision = mdp.classify(
            request("text", source={"data_class": "sensitive", "state": "active"}),
            capabilities())
        self.assertEqual(decision["decision"], "BLOCK")
        self.assertEqual(decision["state"], "BLOCKED")
        self.assertEqual(decision["reason"], "SENSITIVE_DATA_NOT_ADMITTED")

    def test_revoked_source_blocks(self):
        decision = mdp.classify(
            request("text", source={"data_class": "public", "state": "revoked"}),
            capabilities())
        self.assertEqual(decision["state"], "BLOCKED")
        self.assertEqual(decision["reason"], "SOURCE_REVOKED")

    def test_missing_source_policy_is_unknown(self):
        decision = mdp.classify(request("text", source=None), capabilities())
        self.assertEqual(decision["state"], "UNKNOWN")
        self.assertEqual(decision["reason"], "SOURCE_POLICY_MISSING")


class CapabilitiesReceiptTests(unittest.TestCase):
    def test_missing_capabilities_receipt_is_unknown_not_absence(self):
        record = capabilities()
        del record["verification"]
        decision = mdp.classify(request("text"), record)
        self.assertEqual(decision["decision"], "BLOCK")
        self.assertEqual(decision["state"], "UNKNOWN")
        self.assertEqual(decision["reason"], "CAPABILITIES_VERIFICATION_MISSING")
        self.assertNotIn("UNSUPPORTED", decision["reason"])
        self.assertIsNone(decision["route"])

    def test_unverified_capabilities_record_is_unknown(self):
        record = capabilities()
        record["verification"] = {"receipt_id": "r09-caps-1", "state": "unverified"}
        decision = mdp.classify(request("text"), record)
        self.assertEqual(decision["state"], "UNKNOWN")
        self.assertEqual(decision["reason"], "CAPABILITIES_VERIFICATION_UNVERIFIED")
        record["verification"] = {"state": "verified"}
        decision = mdp.classify(request("text"), record)
        self.assertEqual(decision["state"], "UNKNOWN")
        self.assertEqual(decision["reason"], "CAPABILITIES_VERIFICATION_UNVERIFIED")

    def test_missing_record_is_unknown_not_absence(self):
        decision = mdp.classify(request("text"), None)
        self.assertEqual(decision["decision"], "BLOCK")
        self.assertEqual(decision["state"], "UNKNOWN")
        self.assertEqual(decision["reason"], "CAPABILITIES_RECORD_MISSING")
        self.assertEqual(decision["proposal"]["to"], "native_admission")


class RouteRequirementTests(unittest.TestCase):
    def test_missing_route_price_is_unknown_not_free(self):
        record = capabilities()
        del route_of(record, "DS")["price"]
        decision = mdp.classify(request("text"), record)
        self.assertEqual(decision["state"], "UNKNOWN")
        self.assertEqual(decision["reason"], "ROUTE_PRICE_MISSING")

    def test_missing_route_cap_is_unknown_not_unlimited(self):
        record = capabilities()
        del route_of(record, "DS")["cap"]
        decision = mdp.classify(request("text"), record)
        self.assertEqual(decision["state"], "UNKNOWN")
        self.assertEqual(decision["reason"], "ROUTE_CAP_MISSING")

    def test_unverified_route_auth_blocks_with_native_admission_proposal(self):
        record = capabilities()
        route_of(record, "DS")["auth"] = {"receipt_id": "ds-auth-1"}
        decision = mdp.classify(request("text"), record)
        self.assertEqual(decision["decision"], "BLOCK")
        self.assertEqual(decision["state"], "UNKNOWN")
        self.assertEqual(decision["reason"], "ROUTE_AUTH_UNVERIFIED")
        self.assertEqual(decision["output_kind"], "PROPOSAL_TO_NATIVE_ADMISSION")
        self.assertEqual(decision["proposal"]["to"], "native_admission")
        self.assertNotIn("director", json.dumps(decision).lower())

    def test_refused_route_auth_is_hard_block(self):
        record = capabilities()
        route_of(record, "DS")["auth"] = {
            "receipt_id": "ds-auth-1", "state": "refused"}
        decision = mdp.classify(request("text"), record)
        self.assertEqual(decision["decision"], "BLOCK")
        self.assertEqual(decision["state"], "BLOCKED")
        self.assertEqual(decision["reason"], "ROUTE_AUTH_REFUSED")


class PriceAndCapTests(unittest.TestCase):
    def test_cap_exhausted_free_route_blocks(self):
        record = {"record_id": "R09_VERIFIED_CAPABILITIES_RECORD",
                  "verification": {"receipt_id": "r09-caps-1", "state": "verified"},
                  "routes": [route_of(capabilities(), "DS")]}
        route_of(record, "DS")["cap"] = {"limit": 1000, "remaining": 0}
        decision = mdp.classify(request("text"), record)
        self.assertEqual(decision["decision"], "BLOCK")
        self.assertEqual(decision["state"], "BLOCKED")
        self.assertEqual(decision["reason"], "CAP_EXHAUSTED")

    def test_no_free_to_paid_fallback_when_free_cap_exhausted(self):
        record = capabilities()
        route_of(record, "DS")["cap"] = {"limit": 1000, "remaining": 0}
        record["routes"].append(paid_route())
        decision = mdp.classify(request("text"), record)
        self.assertEqual(decision["decision"], "BLOCK")
        self.assertIsNone(decision["route"])
        self.assertEqual(decision["reason"], "NO_FREE_TO_PAID_FALLBACK")
        self.assertEqual(decision["state"], "BLOCKED")
        reasons = {finding["reason"] for finding in decision["findings"]}
        self.assertEqual(reasons, {"CAP_EXHAUSTED", "PAID_ROUTE_NOT_ADMISSIBLE"})

    def test_paid_route_alone_is_never_selected(self):
        record = {"record_id": "R09_VERIFIED_CAPABILITIES_RECORD",
                  "verification": {"receipt_id": "r09-caps-1", "state": "verified"},
                  "routes": [paid_route()]}
        decision = mdp.classify(request("text"), record)
        self.assertEqual(decision["decision"], "BLOCK")
        self.assertIsNone(decision["route"])
        self.assertEqual(decision["reason"], "NO_FREE_TO_PAID_FALLBACK")


class PurityAndSeparationTests(unittest.TestCase):
    def test_decision_is_classification_not_evaluation_or_execution(self):
        decision = mdp.classify(request("text"), capabilities())
        self.assertEqual(decision["kind"], "MODALITY_ROUTE_CLASSIFICATION")
        self.assertIsNone(decision["execution_target"])
        self.assertEqual(decision["side_effects"], [])
        self.assertEqual(
            set(decision),
            {"kind", "decision", "state", "reason", "route", "findings",
             "proposal", "output_kind", "execution_target", "side_effects"})
        for absent in ("enqueue", "dequeue", "evaluate", "infer", "generate",
                       "execute", "dispatch", "probe", "run", "main"):
            self.assertFalse(hasattr(mdp, absent), absent)

    def test_module_is_pure_no_import_io_clock_queue_or_model(self):
        source = Path(mdp.__file__).read_text(encoding="utf-8")
        tree = ast.parse(source)
        roots = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                roots.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                roots.add(node.module.split(".")[0])
        self.assertEqual(roots, set())
        called = {node.func.id for node in ast.walk(tree)
                  if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
        forbidden = {"open", "eval", "exec", "__import__", "compile", "input",
                     "print", "breakpoint", "time", "sleep"}
        self.assertEqual(called & forbidden, set())

    def test_classify_is_deterministic_and_mutates_nothing(self):
        req, record = request("text"), capabilities()
        before_req, before_record = copy.deepcopy(req), copy.deepcopy(record)
        first = mdp.classify(req, record)
        second = mdp.classify(req, record)
        self.assertEqual(first, second)
        self.assertEqual(req, before_req)
        self.assertEqual(record, before_record)

    def test_block_outputs_proposal_to_native_admission_never_director(self):
        record_unverified_auth = capabilities()
        route_of(record_unverified_auth, "DS")["auth"] = {"state": "unverified"}
        record_no_receipt = capabilities()
        del record_no_receipt["verification"]
        cases = [
            mdp.classify(request("audio", output="text"), capabilities()),
            mdp.classify(request("text"), record_unverified_auth),
            mdp.classify(request("text"), record_no_receipt),
            mdp.classify(request("text"), None),
        ]
        for decision in cases:
            self.assertEqual(decision["decision"], "BLOCK")
            self.assertEqual(decision["output_kind"], "PROPOSAL_TO_NATIVE_ADMISSION")
            self.assertEqual(decision["proposal"]["to"], "native_admission")
            self.assertIsNone(decision["execution_target"])
            self.assertNotIn("director", json.dumps(decision).lower())


if __name__ == "__main__":
    unittest.main()
