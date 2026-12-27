"""Tests for the M04 tool broker / M02 judgment gate integration.

Nominal acceptance: tool broker requests are validated by the schema boundary
and authorized by the judgment gate before execution; the outcome is a
deterministic ALLOW or DENY document with the gate reason recorded.
Negative acceptance: a denied request never reaches the executor (zero side
effects) and a malformed or unknown tool request is rejected before execution.

Pure stdlib unittest, fixed epochs, no wall clock, no network, no skips.
"""

from __future__ import annotations

import copy
import json
import pathlib
import sys
import unittest
from unittest import mock

_HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))
sys.path.insert(0, str(_HERE.parent / "m02"))

import v27_m04_tool_broker_judgment_gate_integration as integration  # noqa: E402
import v27_schema_boundary_idempotency_f12 as boundary  # noqa: E402
import v28_w1_tool_broker as broker  # noqa: E402
import v28_w7_judgment_gate as gate  # noqa: E402

PROJECT = "jarvis-m04"
OTHER_PROJECT = "jarvis-other"
BASE_SHA = "a" * 40
PIN_SHA = "b" * 64
RECEIPT_SHA = "c" * 64
SOURCE = "specs/broker_policy.md"
NOW = 1_800_000_000
_URL_A = "https://api.example.com/v1/data"
_URL_B = "https://api.example.com/v2/data"

_MISSING = object()


def resolution_evidence(**overrides):
    evidence = {"addresses": ["93.184.216.34"], "receipt_sha256": RECEIPT_SHA,
                "observed_at_epoch": NOW - 10}
    evidence.update(overrides)
    return evidence


def make_policy(*, tools=None, schemes=None, allowed_hosts=None,
                allow_ip_literals=False, revision=7):
    policy = {
        "schema": broker.POLICY,
        "projects": [PROJECT],
        "revision": revision,
        "issued_at_epoch": NOW - 100,
        "max_age_seconds": 3600,
        "schemes": list(schemes or ["https"]),
        "tools": list(tools or ["F06", "F07", "F15"]),
        "allowed_hosts": list(allowed_hosts or ["api.example.com"]),
        "blocked_host_suffixes": [],
        "blocked_cidrs": [],
        "allowed_ports": [443],
        "allow_ip_literals": allow_ip_literals,
    }
    policy["manifest_sha256"] = broker.manifest_digest(policy)
    return policy


def make_call(call_id="call-alpha", tool="F06", url=_URL_A, evidence=_MISSING):
    if evidence is _MISSING:
        evidence = resolution_evidence()
    return {"id": call_id, "tool": tool, "url": url,
            "resolution_evidence": evidence}


def make_envelope(calls=None, *, policy=None, project=PROJECT, revision=7):
    policy = policy if policy is not None else make_policy(revision=revision)
    request = {
        "schema": broker.REQUEST,
        "project": project,
        "calls": list(calls or [make_call()]),
        "pin": {"sha256": policy["manifest_sha256"], "revision": revision,
                "observed_at_epoch": NOW - 60},
        "now_epoch": NOW,
    }
    return {"request": request, "policy": policy}


def make_raw(calls=None, **overrides):
    return json.dumps(make_envelope(calls, **overrides))


def gate_pin(**overrides):
    pin = {"source": SOURCE, "project": PROJECT, "base_sha": BASE_SHA,
           "sha256": PIN_SHA}
    pin.update(overrides)
    return pin


def gate_evidence(**overrides):
    evidence = {"source": SOURCE, "locator": "line:12", "sha256": PIN_SHA}
    evidence.update(overrides)
    return evidence


def make_material(*, evidence_per_call=None, project=PROJECT,
                  base_sha=BASE_SHA, pins=None):
    if evidence_per_call is None:
        evidence_per_call = [[gate_evidence()]]
    if pins is None:
        pin_list = [gate_pin()]
    elif type(pins) is list:
        pin_list = list(pins)
    else:
        # Hostile admission cases pass non-list pins through untouched.
        pin_list = pins
    return {
        "project": project,
        "base_sha": base_sha,
        "pins": pin_list,
        "evidence": [list(entry) for entry in evidence_per_call],
    }


class RecordingExecutor:
    """Caller-side executor spy; also proves detachment of its input."""

    def __init__(self, raises=None, returns=_MISSING):
        self.seen = []
        self.raises = raises
        self.returns = returns

    def __call__(self, record):
        self.seen.append(record)
        if self.raises is not None:
            raise self.raises
        if self.returns is not _MISSING:
            return self.returns
        return {"done": record["id"]}


class IntegrationTestCase(unittest.TestCase):
    def assert_denied(self, document):
        self.assertEqual(document["outcome"], integration.DENY)
        execution = document["execution"]
        self.assertEqual(execution["execution_status"], integration.NOT_EXECUTED)
        self.assertFalse(execution["execution_admitted"])
        self.assertEqual(execution["executed_call_ids"], [])
        self.assertEqual(execution["results"], [])
        self.assertTrue(document["gate_reason"])
        self.assertNotEqual(document["gate_reason"],
                            integration.GATE_COMPLETE_REASON)
        self.assertEqual(integration.integration_digest(document),
                         document["integration_sha256"])
        integration.canonical_json(document)

    def stage(self, document, name):
        for entry in document["stages"]:
            if entry["stage"] == name:
                return entry
        return None


# --------------------------------------------------------------------------
# Nominal acceptance
# --------------------------------------------------------------------------


class TestNominalAllow(IntegrationTestCase):
    def test_allow_end_to_end(self):
        document = integration.process_broker_request(make_raw(), make_material())
        self.assertEqual(document["outcome"], integration.ALLOW)
        self.assertEqual(document["gate_reason"],
                         integration.GATE_COMPLETE_REASON)
        self.assertEqual(document["project"], PROJECT)
        self.assertEqual([entry["stage"] for entry in document["stages"]],
                         list(integration.STAGES))
        self.assertTrue(all(entry["status"] == integration.PASSED
                            for entry in document["stages"]))
        execution = document["execution"]
        self.assertEqual(execution["execution_status"], integration.EXECUTED)
        self.assertTrue(execution["execution_admitted"])
        self.assertEqual(execution["executed_call_ids"], ["call-alpha"])
        self.assertEqual(len(execution["results"]), 1)
        self.assertEqual(execution["results"][0]["call_id"], "call-alpha")
        self.assertEqual(execution["results"][0]["result"]["status"],
                         "SIMULATED")
        self.assertEqual(document["calls"][0]["gate_status"], gate.ATTESTED)
        self.assertEqual(document["calls"][0]["outcome"], integration.ALLOW)
        self.assertNotEqual(document["provenance"]["gate_graph_sha256"],
                            integration.UNKNOWN)
        self.assertNotEqual(document["provenance"]["envelope_sha256"],
                            integration.UNKNOWN)
        self.assertEqual(integration.integration_digest(document),
                         document["integration_sha256"])

    def test_allow_executes_every_granted_call_once(self):
        raw = make_raw([make_call(),
                        make_call(call_id="call-beta", tool="F07", url=_URL_B)])
        material = make_material(evidence_per_call=[[gate_evidence()],
                                                    [gate_evidence()]])
        executor = RecordingExecutor()
        document = integration.process_broker_request(raw, material,
                                                      executor=executor)
        self.assertEqual(document["outcome"], integration.ALLOW)
        self.assertEqual(len(executor.seen), 2)
        self.assertEqual(document["execution"]["executed_call_ids"],
                         ["call-alpha", "call-beta"])
        self.assertEqual([call["outcome"] for call in document["calls"]],
                         [integration.ALLOW, integration.ALLOW])

    def test_allow_accepts_utf8_bytes_payload(self):
        raw = make_raw()
        from_text = integration.process_broker_request(raw, make_material())
        from_bytes = integration.process_broker_request(raw.encode("utf-8"),
                                                        make_material())
        self.assertEqual(integration.canonical_json(from_bytes),
                         integration.canonical_json(from_text))
        self.assertEqual(from_bytes["outcome"], integration.ALLOW)

    def test_default_executor_is_pure_simulation(self):
        document = integration.process_broker_request(make_raw(), make_material())
        result = document["execution"]["results"][0]["result"]
        self.assertEqual(result["status"], "SIMULATED")
        self.assertEqual(result["tool"], "F06")
        self.assertNotEqual(result["url_sha256"], integration.UNKNOWN)

    def test_non_callable_executor_falls_back_to_simulation(self):
        document = integration.process_broker_request(
            make_raw(), make_material(), executor="not-callable")
        self.assertEqual(document["outcome"], integration.ALLOW)
        self.assertEqual(
            document["execution"]["results"][0]["result"]["status"],
            "SIMULATED")

    def test_executor_receives_detached_copy(self):
        executor = RecordingExecutor()
        document = integration.process_broker_request(make_raw(),
                                                      make_material(),
                                                      executor=executor)
        self.assertEqual(document["outcome"], integration.ALLOW)
        executor.seen[0]["mutated"] = True
        executor.seen[0]["tool"] = "TAMPERED"
        self.assertNotIn("mutated", document["calls"][0])
        self.assertEqual(document["calls"][0]["tool"], "F06")

    def test_document_shape_and_canonical_serialization(self):
        document = integration.process_broker_request(make_raw(), make_material())
        self.assertEqual(
            set(document),
            {"schema", "outcome", "gate_reason", "project", "stages", "calls",
             "execution", "provenance", "components", "limits",
             "integration_sha256"})
        self.assertEqual(document["schema"], integration.INTEGRATION_SCHEMA)
        self.assertEqual(document["components"], list(integration.COMPONENTS))
        self.assertEqual(document["limits"], list(integration.LIMITS))
        round_tripped = json.loads(integration.canonical_json(document))
        self.assertEqual(round_tripped["outcome"], integration.ALLOW)


# --------------------------------------------------------------------------
# Deterministic outcome with recorded gate reason
# --------------------------------------------------------------------------


class TestDeterminism(IntegrationTestCase):
    def test_same_inputs_give_identical_documents(self):
        first = integration.process_broker_request(make_raw(), make_material())
        second = integration.process_broker_request(make_raw(), make_material())
        self.assertEqual(integration.canonical_json(first),
                         integration.canonical_json(second))
        self.assertEqual(first["integration_sha256"], second["integration_sha256"])

    def test_denial_is_reproducible_and_reason_recorded(self):
        raw = json.dumps({"nope": True})
        first = integration.process_broker_request(raw, make_material())
        second = integration.process_broker_request(raw, make_material())
        self.assert_denied(first)
        self.assertEqual(integration.canonical_json(first),
                         integration.canonical_json(second))
        self.assertIn("BROKER_ENVELOPE_SHAPE_INVALID", first["gate_reason"])

    def test_digest_excludes_only_self_reference(self):
        document = integration.process_broker_request(make_raw(), make_material())
        tampered = dict(document)
        tampered["outcome"] = integration.DENY
        self.assertNotEqual(integration.integration_digest(tampered),
                            document["integration_sha256"])

    def test_different_inputs_give_different_digests(self):
        allowed = integration.process_broker_request(make_raw(), make_material())
        denied = integration.process_broker_request("not json", make_material())
        self.assertNotEqual(allowed["integration_sha256"],
                            denied["integration_sha256"])

    def test_deny_stage_records_non_empty_sorted_reasons(self):
        document = integration.process_broker_request(
            make_raw([make_call(tool="F99")]), make_material())
        entry = self.stage(document, "broker_assessment")
        self.assertIsNotNone(entry)
        self.assertEqual(entry["status"], integration.DENY)
        self.assertTrue(entry["reasons"])
        self.assertEqual(entry["reasons"], sorted(set(entry["reasons"])))


# --------------------------------------------------------------------------
# Negative acceptance: malformed input rejected before execution
# --------------------------------------------------------------------------


class TestTransportRejection(IntegrationTestCase):
    def run_case(self, raw):
        executor = RecordingExecutor()
        document = integration.process_broker_request(raw, make_material(),
                                                      executor=executor)
        self.assert_denied(document)
        self.assertEqual(executor.seen, [])
        self.assertEqual([entry["stage"] for entry in document["stages"]],
                         ["gate_material", "transport"])
        return document

    def test_malformed_json_denied(self):
        document = self.run_case("not json{")
        self.assertIn("MALFORMED_JSON", document["gate_reason"])

    def test_duplicate_object_keys_denied(self):
        document = self.run_case('{"request": 1, "request": 2}')
        self.assertIn("MALFORMED_JSON", document["gate_reason"])

    def test_non_finite_constant_denied(self):
        document = self.run_case('{"request": NaN}')
        self.assertIn("MALFORMED_JSON", document["gate_reason"])

    def test_non_object_root_denied(self):
        document = self.run_case("[1, 2, 3]")
        self.assertIn("MALFORMED_PAYLOAD", document["gate_reason"])

    def test_non_text_payload_denied(self):
        for raw in (None, 123, 4.5, True, {"request": {}}, b"\xff\xfe"):
            with self.subTest(raw=repr(raw)):
                document = self.run_case(raw)
                self.assertIn(document["gate_reason"],
                              ("MALFORMED_PAYLOAD", "MALFORMED_JSON"))

    def test_invalid_utf8_bytes_denied(self):
        document = self.run_case(b'{"request": \xff}')
        self.assertIn("MALFORMED_JSON", document["gate_reason"])

    def test_oversized_payload_denied_before_parsing(self):
        document = self.run_case("x" * (boundary.MAX_PAYLOAD_BYTES + 1))
        self.assertIn("PAYLOAD_TOO_LARGE", document["gate_reason"])


class TestSchemaBoundaryRejection(IntegrationTestCase):
    def assert_boundary_denied(self, payload):
        executor = RecordingExecutor()
        document = integration.process_broker_request(json.dumps(payload),
                                                      make_material(),
                                                      executor=executor)
        self.assert_denied(document)
        self.assertEqual(executor.seen, [])
        entry = self.stage(document, "schema_boundary")
        self.assertIsNotNone(entry)
        self.assertEqual(entry["status"], integration.DENY)
        return document

    def test_oversized_string_denied_by_boundary(self):
        payload = make_envelope([make_call(
            url="https://api.example.com/" + "a" * boundary.MAX_VALUE_LENGTH)])
        document = self.assert_boundary_denied(payload)
        self.assertIn("OVERSIZED_VALUE", document["gate_reason"])

    def test_excess_depth_denied_by_boundary(self):
        nested = []
        for _ in range(boundary.MAX_DEPTH + 1):
            nested = [nested]
        document = self.assert_boundary_denied({"request": nested,
                                                "policy": {}})
        self.assertIn("MALFORMED_BOUNDARY", document["gate_reason"])

    def test_within_depth_reaches_broker_layer(self):
        # The walk starts at depth 0 for the payload root, so the value under
        # "request" must nest at most MAX_DEPTH-1 further levels to stay
        # within the boundary (MAX_DEPTH+1 wraps deny, see the excess test).
        nested = []
        for _ in range(boundary.MAX_DEPTH - 1):
            nested = [nested]
        document = integration.process_broker_request(
            json.dumps({"request": nested, "policy": {}}), make_material(),
            executor=RecordingExecutor())
        self.assert_denied(document)
        boundary_entry = self.stage(document, "schema_boundary")
        self.assertEqual(boundary_entry["status"], integration.PASSED)
        broker_entry = self.stage(document, "broker_assessment")
        self.assertEqual(broker_entry["status"], integration.DENY)
        self.assertIn("BROKER_REQUEST_SHAPE_INVALID", broker_entry["reasons"])

    def test_wrong_envelope_keys_denied_before_broker(self):
        executor = RecordingExecutor()
        envelope = make_envelope()
        raw_missing = json.dumps({"request": envelope["request"]})
        document = integration.process_broker_request(raw_missing,
                                                      make_material(),
                                                      executor=executor)
        self.assert_denied(document)
        self.assertEqual(executor.seen, [])
        self.assertEqual(document["gate_reason"],
                         "BROKER_ENVELOPE_SHAPE_INVALID")
        self.assertEqual([entry["stage"] for entry in document["stages"]],
                         ["gate_material", "transport", "schema_boundary",
                          "broker_envelope"])

    def test_extra_envelope_key_denied_before_broker(self):
        envelope = make_envelope()
        envelope["extra"] = True
        document = integration.process_broker_request(json.dumps(envelope),
                                                      make_material(),
                                                      executor=RecordingExecutor())
        self.assert_denied(document)
        self.assertEqual(document["gate_reason"],
                         "BROKER_ENVELOPE_SHAPE_INVALID")


# --------------------------------------------------------------------------
# Broker layer: unknown tools and SSRF are denials, never executions
# --------------------------------------------------------------------------


class TestBrokerRejection(IntegrationTestCase):
    def assert_broker_denied(self, raw, reason, material=None):
        executor = RecordingExecutor()
        document = integration.process_broker_request(
            raw, material if material is not None else make_material(),
            executor=executor)
        self.assert_denied(document)
        self.assertEqual(executor.seen, [])
        entry = self.stage(document, "broker_assessment")
        self.assertIsNotNone(entry)
        self.assertEqual(entry["status"], integration.DENY)
        self.assertIn(reason, document["gate_reason"])
        return document

    def test_unknown_tool_denied_before_execution(self):
        self.assert_broker_denied(make_raw([make_call(tool="F99")]),
                                  "BROKER_TOOL_NOT_ADMITTED")

    def test_tool_outside_policy_denied(self):
        policy = make_policy(tools=["F06"])
        raw = make_raw([make_call(tool="F07")], policy=policy)
        self.assert_broker_denied(raw, "BROKER_TOOL_NOT_PERMITTED")

    def test_missing_resolution_evidence_denied_as_unknown(self):
        document = self.assert_broker_denied(
            make_raw([make_call(evidence=None)]),
            "BROKER_RESOLUTION_EVIDENCE_ABSENT")
        self.assertEqual(document["calls"][0]["broker_decision"], broker.UNKNOWN)
        self.assertIsNone(self.stage(document, "judgment_scope"))

    def test_stale_resolution_evidence_denied(self):
        stale = resolution_evidence(observed_at_epoch=NOW - 10_000)
        self.assert_broker_denied(make_raw([make_call(evidence=stale)]),
                                  "BROKER_RESOLUTION_EVIDENCE_STALE")

    def test_unknown_never_grants_partial_request(self):
        raw = make_raw([make_call(),
                        make_call(call_id="call-beta", tool="F07", url=_URL_B,
                                  evidence=None)])
        material = make_material(evidence_per_call=[[gate_evidence()],
                                                    [gate_evidence()]])
        document = self.assert_broker_denied(raw,
                                             "BROKER_RESOLUTION_EVIDENCE_ABSENT",
                                             material=material)
        self.assertEqual(document["calls"][0]["broker_decision"], broker.GRANT)
        self.assertEqual(document["calls"][1]["broker_decision"], broker.UNKNOWN)
        self.assertEqual(document["calls"][0]["outcome"], integration.DENY)

    def test_loopback_hostname_denied_even_if_allowlisted(self):
        policy = make_policy(allowed_hosts=["api.example.com", "localhost"])
        raw = make_raw([make_call(url="https://localhost/v1")], policy=policy)
        self.assert_broker_denied(raw, "BROKER_HOST_ALWAYS_BLOCKED")

    def test_ip_literal_denied_when_literals_disallowed(self):
        raw = make_raw([make_call(url="https://127.0.0.1/v1")])
        self.assert_broker_denied(raw, "BROKER_HOST_LITERAL_NOT_ALLOWED")

    def test_blocked_ip_literal_denied_even_when_literals_allowed(self):
        policy = make_policy(allow_ip_literals=True)
        raw = make_raw([make_call(url="https://127.0.0.1/v1")], policy=policy)
        self.assert_broker_denied(raw, "BROKER_HOST_LITERAL_BLOCKED")

    def test_declared_evidence_hiding_blocked_address_denied(self):
        evidence = resolution_evidence(addresses=["10.0.0.1"])
        self.assert_broker_denied(
            make_raw([make_call(evidence=evidence)]),
            "BROKER_RESOLUTION_EVIDENCE_BLOCKED")

    def test_unlisted_host_denied(self):
        raw = make_raw([make_call(url="https://evil.example.net/v1")])
        self.assert_broker_denied(raw, "BROKER_HOST_NOT_ALLOWED")

    def test_scheme_not_permitted_denied(self):
        self.assert_broker_denied(make_raw([make_call(
            url="http://api.example.com/v1")]), "BROKER_SCHEME_NOT_PERMITTED")

    def test_unsupported_scheme_denied(self):
        self.assert_broker_denied(
            make_raw([make_call(url="file:///etc/passwd")]),
            "BROKER_URL_SCHEME_NOT_PERMITTED")

    def test_userinfo_url_refused_not_normalized(self):
        self.assert_broker_denied(
            make_raw([make_call(url="https://user@api.example.com/v1")]),
            "BROKER_URL_USERINFO_REFUSED")

    def test_tampered_policy_digest_denied(self):
        policy = make_policy()
        policy["allowed_hosts"] = ["api.example.com", "evil.example.net"]
        raw = json.dumps({"request": make_envelope()["request"],
                          "policy": policy})
        document = self.assert_broker_denied(raw,
                                             "BROKER_POLICY_DIGEST_MISMATCH")
        self.assertEqual(document["calls"], [])

    def test_request_pin_digest_mismatch_denied(self):
        policy = make_policy()
        envelope = make_envelope(policy=policy)
        envelope["request"]["pin"]["sha256"] = "f" * 64
        self.assert_broker_denied(json.dumps(envelope),
                                  "BROKER_PIN_DIGEST_MISMATCH")

    def test_stale_request_pin_denied(self):
        policy = make_policy()
        envelope = make_envelope(policy=policy)
        envelope["request"]["pin"]["observed_at_epoch"] = NOW - 10_000
        self.assert_broker_denied(json.dumps(envelope), "BROKER_STALE_SHA_PIN")

    def test_too_many_calls_denied(self):
        calls = [make_call(call_id="call-%02d" % index,
                           url="https://api.example.com/v1/%d" % index)
                 for index in range(broker.MAX_CALLS + 1)]
        self.assert_broker_denied(make_raw(calls), "BROKER_REQUEST_TOO_MANY_CALLS")


# --------------------------------------------------------------------------
# Judgment gate authorization
# --------------------------------------------------------------------------


class TestJudgmentGate(IntegrationTestCase):
    def assert_gate_denied(self, raw, material, reason):
        executor = RecordingExecutor()
        document = integration.process_broker_request(raw, material,
                                                      executor=executor)
        self.assert_denied(document)
        self.assertEqual(executor.seen, [])
        entry = self.stage(document, "judgment_gate")
        self.assertIsNotNone(entry)
        self.assertEqual(entry["status"], integration.DENY)
        self.assertEqual(document["gate_reason"], reason)
        return document

    def test_project_scope_mismatch_denied_before_gate(self):
        executor = RecordingExecutor()
        document = integration.process_broker_request(
            make_raw(), make_material(project=OTHER_PROJECT),
            executor=executor)
        self.assert_denied(document)
        self.assertEqual(executor.seen, [])
        self.assertEqual(document["gate_reason"], "PROJECT_SCOPE_MISMATCH")
        entry = self.stage(document, "judgment_scope")
        self.assertEqual(entry["status"], integration.DENY)
        self.assertIsNone(self.stage(document, "judgment_gate"))

    def test_evidence_count_mismatch_denied(self):
        raw = make_raw([make_call(),
                        make_call(call_id="call-beta", tool="F07", url=_URL_B)])
        document = self.assert_gate_denied(raw, make_material(),
                                           "GATE_MATERIAL_COUNT_MISMATCH")
        self.assertEqual(len(document["calls"]), 2)

    def test_absent_claim_evidence_is_unknown_never_attested(self):
        document = self.assert_gate_denied(make_raw(),
                                           make_material(evidence_per_call=[[]]),
                                           "GATE_UNKNOWN")
        self.assertEqual(document["calls"][0]["gate_status"], gate.UNKNOWN)
        self.assertIn("GATE_CLAIM_NOT_ATTESTED", document["calls"][0]["reasons"])

    def test_partial_attestation_denies_whole_request(self):
        raw = make_raw([make_call(),
                        make_call(call_id="call-beta", tool="F07", url=_URL_B)])
        material = make_material(evidence_per_call=[[gate_evidence()], []])
        document = self.assert_gate_denied(raw, material, "GATE_PARTIAL")
        self.assertEqual(document["calls"][0]["gate_status"], gate.ATTESTED)
        self.assertEqual(document["calls"][0]["outcome"], integration.DENY)
        self.assertEqual(document["calls"][1]["gate_status"], gate.UNKNOWN)
        self.assertIn("GATE_CLAIM_NOT_ATTESTED", document["calls"][1]["reasons"])

    def test_stale_source_pin_sha_denied(self):
        material = make_material(
            evidence_per_call=[[gate_evidence(sha256="f" * 64)]])
        self.assert_gate_denied(make_raw(), material,
                                "GATE_STALE_SOURCE_SHA_PIN")

    def test_missing_source_pin_denied(self):
        material = make_material(pins=[],
                                 evidence_per_call=[[gate_evidence()]])
        self.assert_gate_denied(make_raw(), material, "GATE_SOURCE_PIN_MISSING")

    def test_unknown_evidence_source_denied(self):
        material = make_material(
            evidence_per_call=[[gate_evidence(source="src/ghost.py")]])
        self.assert_gate_denied(make_raw(), material, "GATE_SOURCE_PIN_MISSING")

    def test_malformed_evidence_item_denied(self):
        material = make_material(evidence_per_call=[["not-a-dict"]])
        self.assert_gate_denied(make_raw(), material,
                                "GATE_EVIDENCE_SHAPE_INVALID")

    def test_pin_base_sha_mismatch_denied(self):
        material = make_material(pins=[gate_pin(base_sha="e" * 40)])
        self.assert_gate_denied(make_raw(), material,
                                "GATE_STALE_BASE_SHA_PIN")

    def test_pin_project_scope_denied_by_gate(self):
        material = make_material(pins=[gate_pin(project=OTHER_PROJECT)])
        self.assert_gate_denied(make_raw(), material,
                                "GATE_PROJECT_SCOPE_MISMATCH")


# --------------------------------------------------------------------------
# Gate material admission
# --------------------------------------------------------------------------


class TestGateMaterialAdmission(IntegrationTestCase):
    def assert_material_denied(self, material, reason):
        executor = RecordingExecutor()
        document = integration.process_broker_request(make_raw(), material,
                                                      executor=executor)
        self.assert_denied(document)
        self.assertEqual(executor.seen, [])
        self.assertEqual([entry["stage"] for entry in document["stages"]],
                         ["gate_material"])
        self.assertEqual(document["gate_reason"], reason)

    def test_non_mapping_material_denied(self):
        for material in (None, "material", 7, [gate_evidence()]):
            with self.subTest(material=repr(material)):
                self.assert_material_denied(material,
                                            "GATE_MATERIAL_SHAPE_INVALID")

    def test_unexpected_material_fields_denied(self):
        material = make_material()
        material["executor"] = lambda record: record
        self.assert_material_denied(material, "GATE_MATERIAL_FIELDS_INVALID")

    def test_invalid_project_denied(self):
        for project in ("", "J A R V I S", "-lead", "p" * 65, 5):
            with self.subTest(project=project):
                self.assert_material_denied(make_material(project=project),
                                            "GATE_MATERIAL_PROJECT_INVALID")

    def test_invalid_base_sha_denied(self):
        for base_sha in ("", "abc", "A" * 40, 5):
            with self.subTest(base_sha=base_sha):
                self.assert_material_denied(make_material(base_sha=base_sha),
                                            "GATE_MATERIAL_BASE_SHA_INVALID")

    def test_invalid_pins_denied(self):
        oversized_pins = [gate_pin(source="src/s%03d.py" % index)
                          for index in range(gate.MAX_SOURCE_PINS + 1)]
        cases = [5, "pins", {"source": SOURCE},
                 [gate_pin()] + oversized_pins]
        for pins in cases:
            with self.subTest(pins=type(pins).__name__):
                if type(pins) is list and len(pins) > gate.MAX_SOURCE_PINS:
                    material = make_material(pins=pins[:1],
                                             evidence_per_call=[[]])
                    material["pins"] = pins
                else:
                    material = make_material(pins=pins)
                self.assert_material_denied(material,
                                            "GATE_MATERIAL_PINS_INVALID")

    def test_invalid_evidence_container_denied(self):
        oversized = [[gate_evidence()]] * (broker.MAX_CALLS + 1)
        cases = [
            (5, "evidence not a list"),
            ("evidence", "evidence not a list"),
            [dict(), dict()],  # entries must be lists, not dicts
        ]
        for evidence, _label in cases:
            with self.subTest(evidence=type(evidence).__name__):
                material = make_material()
                material["evidence"] = evidence
                self.assert_material_denied(material,
                                            "GATE_MATERIAL_EVIDENCE_INVALID")
        material = make_material()
        material["evidence"] = oversized
        self.assert_material_denied(material, "GATE_MATERIAL_EVIDENCE_INVALID")

    def test_oversized_claim_evidence_denied(self):
        evidence = [gate_evidence(locator="line:%d" % index)
                    for index in range(gate.MAX_EVIDENCE_PER_CLAIM + 1)]
        material = make_material(evidence_per_call=[evidence])
        self.assert_material_denied(material, "GATE_MATERIAL_EVIDENCE_INVALID")

    def test_material_never_mutated(self):
        raw = make_raw()
        material = make_material()
        snapshot = copy.deepcopy(material)
        integration.process_broker_request(raw, material,
                                           executor=RecordingExecutor())
        self.assertEqual(material, snapshot)

    def test_raw_string_never_mutated(self):
        raw = make_raw()
        snapshot = str(raw)
        integration.process_broker_request(raw, make_material())
        self.assertEqual(raw, snapshot)


# --------------------------------------------------------------------------
# Failure containment
# --------------------------------------------------------------------------


class TestFailureContainment(IntegrationTestCase):
    def test_executor_exception_recorded_without_crash(self):
        executor = RecordingExecutor(raises=RuntimeError("boom"))
        document = integration.process_broker_request(make_raw(),
                                                      make_material(),
                                                      executor=executor)
        self.assertEqual(document["outcome"], integration.ALLOW)
        result = document["execution"]["results"][0]["result"]
        self.assertEqual(result, {"execution_error": "RuntimeError"})
        self.assertEqual(len(executor.seen), 1)

    def test_executor_non_json_result_recorded(self):
        executor = RecordingExecutor(returns=float("nan"))
        document = integration.process_broker_request(make_raw(),
                                                      make_material(),
                                                      executor=executor)
        self.assertEqual(document["outcome"], integration.ALLOW)
        result = document["execution"]["results"][0]["result"]
        self.assertEqual(result, {"execution_error": "ValueError"})
        integration.canonical_json(document)

    def test_unexpected_internal_fault_denies_fail_closed(self):
        with mock.patch.object(integration.broker, "assess",
                               side_effect=TypeError("injected")):
            document = integration.process_broker_request(
                make_raw(), make_material(), executor=RecordingExecutor())
        self.assert_denied(document)
        self.assertEqual(document["gate_reason"], "INTEGRATION_FAULT")
        last = document["stages"][-1]
        self.assertEqual(last["stage"], "execution")
        self.assertEqual(last["status"], integration.DENY)
        self.assertEqual(last["reasons"], ["INTEGRATION_FAULT_TypeError"])

    def test_process_never_raises_on_hostile_input(self):
        hostile = ["", "{}", "[]", b"", b"\x00\x01", "null", "true",
                   json.dumps({"request": None, "policy": None}),
                   json.dumps(make_envelope()),]
        hostile_raw = hostile[:len(hostile) - 1]
        for raw in hostile_raw:
            with self.subTest(raw=repr(raw)):
                document = integration.process_broker_request(raw,
                                                              make_material())
                self.assertIn(document["outcome"],
                              (integration.ALLOW, integration.DENY))

    def test_hostile_material_never_raises(self):
        materials = [{}, {"project": PROJECT}, None,
                     make_material(pins=["x"]),
                     make_material(evidence_per_call=[[{"source": SOURCE}]])]
        for material in materials:
            with self.subTest(material=repr(material)[:40]):
                document = integration.process_broker_request(make_raw(),
                                                              material)
                self.assertEqual(document["outcome"], integration.DENY)


class TestPublicSurface(unittest.TestCase):
    def test_allowed_tools_mirror_broker_registry(self):
        self.assertEqual(set(integration.ALLOWED_TOOLS), set(broker.TOOLS))
        self.assertIn("F06", integration.ALLOWED_TOOLS)

    def test_stages_cover_full_pipeline(self):
        self.assertEqual(integration.STAGES,
                         ("gate_material", "transport", "schema_boundary",
                          "broker_envelope", "broker_assessment",
                          "judgment_scope", "judgment_gate", "execution"))

    def test_exports_resolve(self):
        for name in integration.__all__:
            self.assertTrue(hasattr(integration, name), name)


if __name__ == "__main__":
    unittest.main()
