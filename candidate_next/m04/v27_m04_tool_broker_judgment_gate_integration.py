"""Deterministic integration of M04 tool broker requests with the M02 judgment gate.

This connector reuses three already-validated candidate components unchanged:

* ``v27_schema_boundary_idempotency_f12`` (M02): strict JSON transport decoding
  (duplicate keys, non-finite constants, size bound, object root) and the
  bounded depth/size ``check_schema_boundaries`` walk;
* ``v28_w1_tool_broker`` (M04): the wave 1 authority guard returning a
  deterministic GRANT/UNKNOWN/REFUSE decision document per call;
* ``v28_w7_judgment_gate`` (M02): the claim provenance gate; one claim is built
  per broker call and judged against caller-supplied evidence and source pins.

Pipeline order is fixed and short-circuits at the first failing layer, so a
request can only reach execution after both the schema boundary validated its
shape and the judgment gate authorized every call:

  1. ``gate_material``     caller gate material shape (project, base_sha, pins,
                           per-call evidence lists);
  2. ``transport``         strict JSON decode reused from the schema boundary;
  3. ``schema_boundary``   bounded size/depth walk reused from the same module;
  4. ``broker_envelope``   the payload must be exactly ``{"request","policy"}``;
  5. ``broker_assessment`` reused broker URL canonicalization and SSRF guard;
  6. ``judgment_scope``    broker project must equal the gate material project;
  7. ``judgment_gate``     every call's claim must be ATTESTED and the graph
                           decision must be COMPLETE;
  8. ``execution``         reached only when every call is broker GRANT and gate
                           ATTESTED; the caller-supplied pure executor runs
                           once per call and its results are recorded.

The request is atomic: any denial denies the whole request and the executor is
never invoked, so a denied request has zero side effects. Broker UNKNOWN, a
PARTIAL/UNKNOWN graph, any refusal and any malformed input are denials, never
grants. The outcome document is deterministic (same inputs give the same
canonical JSON and the same ``integration_sha256``) and records the gate reason
for every denial stage.

Scope: isolated DEV candidate (candidate_next/m04), refs PRODUCT:F05/F06. Pure
stdlib, no I/O, no network, no wall clock, no randomness, no secrets, no model
call, no production mutation. This is integration wiring, not a product
qualification.
"""

from __future__ import annotations

import copy
import hashlib
import json
import pathlib
import re
import sys

_HERE = pathlib.Path(__file__).resolve().parent
_M02 = _HERE.parent / "m02"
for _directory in (str(_M02), str(_HERE)):
    if _directory not in sys.path:
        sys.path.insert(0, _directory)

import v27_schema_boundary_idempotency_f12 as boundary
import v28_w1_tool_broker as broker
import v28_w7_judgment_gate as gate

INTEGRATION_SCHEMA = "JARVIS-M04-V27-TOOL-BROKER-JUDGMENT-GATE/1"
ALLOW = "ALLOW"
DENY = "DENY"
PASSED = "PASSED"
UNKNOWN = "UNKNOWN"
EXECUTED = "EXECUTED"
NOT_EXECUTED = "NOT_EXECUTED"
GATE_COMPLETE_REASON = "JUDGMENT_GATE_COMPLETE"

COMPONENTS = ("v28_w1_tool_broker", "v27_schema_boundary_idempotency_f12",
              "v28_w7_judgment_gate")
STAGES = ("gate_material", "transport", "schema_boundary", "broker_envelope",
          "broker_assessment", "judgment_scope", "judgment_gate", "execution")
# The tool identifiers the reused broker admits; anything else is an unknown
# tool and is denied at the broker layer before execution (PRODUCT:F06).
ALLOWED_TOOLS = frozenset(broker.TOOLS)
MATERIAL_KEYS = frozenset({"project", "base_sha", "pins", "evidence"})

_PROJECT_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
_BASE_SHA_RE = re.compile(r"[0-9a-f]{40}")

LIMITS = [
    "NO_SIDE_EFFECT: a denied request never reaches the executor; only an "
    "ALLOW outcome executes, once per call, through the caller-supplied pure "
    "executor (the default only builds an in-memory simulation record).",
    "FAIL_CLOSED: any transport, boundary, envelope, broker, scope or gate "
    "failure denies the whole request atomically and is recorded as a stage "
    "denial with its reason codes.",
    "UNKNOWN_IS_NOT_ALLOW: broker UNKNOWN, a PARTIAL or UNKNOWN graph, or any "
    "claim that is not ATTESTED is a denial, never a grant.",
    "NO_EXTERNAL_EFFECT: no I/O, network, wall clock, randomness, model call "
    "or production mutation; every input is a caller-supplied in-memory value.",
    "REUSE: validation reuses the M02 schema boundary, the M04 wave 1 broker "
    "and the M02 judgment gate unchanged; this module adds wiring only.",
]

__all__ = [
    "ALLOW",
    "ALLOWED_TOOLS",
    "COMPONENTS",
    "DENY",
    "EXECUTED",
    "GATE_COMPLETE_REASON",
    "INTEGRATION_SCHEMA",
    "LIMITS",
    "NOT_EXECUTED",
    "PASSED",
    "STAGES",
    "UNKNOWN",
    "build_gate_claims",
    "canonical_json",
    "integration_digest",
    "process_broker_request",
    "simulate_execution",
]


def canonical_json(value):
    """Strict canonical JSON: sorted keys, compact separators, no NaN."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False)


def integration_digest(document):
    """Recompute the integration digest, excluding only its self-reference."""
    body = {key: value for key, value in document.items()
            if key != "integration_sha256"}
    return hashlib.sha256(canonical_json(body).encode("utf-8")).hexdigest()


def simulate_execution(record):
    """Default executor: a pure in-memory record, never any real effect."""
    return {
        "status": "SIMULATED",
        "tool": record.get("tool", UNKNOWN),
        "url_sha256": record.get("url_sha256", UNKNOWN),
    }


def build_gate_claims(calls, evidence_per_call):
    """One deterministic claim per broker call record, index-keyed.

    Claim ids are positional (``call-00`` …) so malformed call identifiers
    from a denied envelope can never collide with the gate's claim-id rule.
    """
    claims = []
    for index, call in enumerate(calls):
        evidence = evidence_per_call[index]
        claim_id = "call-%02d" % index
        text = "tool-broker call %d tool %s url_sha256 %s" % (
            index, call.get("tool", UNKNOWN), call.get("url_sha256", UNKNOWN))
        claims.append({"id": claim_id, "text": text, "evidence": evidence})
    return claims


class _Run:
    """Mutable accumulator for one pipeline pass; never escapes the module."""

    def __init__(self):
        self.stages = []
        self.calls = []
        self.project = UNKNOWN
        self.gate_graph_sha256 = UNKNOWN
        self.policy_manifest_sha256 = UNKNOWN
        self.envelope_sha256 = UNKNOWN
        self.execution = _denied_execution()

    def record(self, stage, status, reasons=()):
        self.stages.append({"stage": stage, "status": status,
                            "reasons": sorted({str(reason) for reason in reasons})})

    def finalize(self, outcome, gate_reason):
        document = {
            "schema": INTEGRATION_SCHEMA,
            "outcome": outcome,
            "gate_reason": gate_reason,
            "project": self.project,
            "stages": self.stages,
            "calls": self.calls,
            "execution": self.execution,
            "provenance": {
                "envelope_sha256": self.envelope_sha256,
                "policy_manifest_sha256": self.policy_manifest_sha256,
                "gate_graph_sha256": self.gate_graph_sha256,
            },
            "components": list(COMPONENTS),
            "limits": list(LIMITS),
        }
        document["integration_sha256"] = integration_digest(document)
        return document


def _denied_execution():
    return {"execution_status": NOT_EXECUTED, "execution_admitted": False,
            "executed_call_ids": [], "results": []}


def _codes(violations):
    return [violation.code for violation in violations] or ["SCHEMA_BOUNDARY"]


def _union_codes(reasons, prefix=""):
    return sorted({"%s%s" % (prefix, reason) for reason in reasons})


def _parse_gate_material(material):
    """Return (material, None) or (None, denial_code); never raises."""
    if type(material) is not dict:
        return None, "GATE_MATERIAL_SHAPE_INVALID"
    if set(material) != MATERIAL_KEYS:
        return None, "GATE_MATERIAL_FIELDS_INVALID"
    project = material["project"]
    if type(project) is not str or _PROJECT_RE.fullmatch(project) is None:
        return None, "GATE_MATERIAL_PROJECT_INVALID"
    base_sha = material["base_sha"]
    if type(base_sha) is not str or _BASE_SHA_RE.fullmatch(base_sha) is None:
        return None, "GATE_MATERIAL_BASE_SHA_INVALID"
    pins = material["pins"]
    if (type(pins) is not list or len(pins) > gate.MAX_SOURCE_PINS
            or any(type(entry) is not dict for entry in pins)):
        return None, "GATE_MATERIAL_PINS_INVALID"
    evidence = material["evidence"]
    if (type(evidence) is not list or len(evidence) > broker.MAX_CALLS
            or any(type(entry) is not list or len(entry) > gate.MAX_EVIDENCE_PER_CLAIM
                   for entry in evidence)):
        return None, "GATE_MATERIAL_EVIDENCE_INVALID"
    return material, None


def _process(run, raw, material, executor):
    # 2. transport: strict JSON decode reused from the M02 schema boundary.
    payload, violations = boundary.parse_intent_payload(raw)
    if payload is None:
        codes = _codes(violations)
        run.record("transport", DENY, codes)
        return run.finalize(DENY, ",".join(codes))
    run.record("transport", PASSED)

    # 3. schema boundary: bounded size/depth walk reused from the same module.
    context = {"stage": "m04_tool_broker_integration",
               "project": material["project"], "base_sha": material["base_sha"]}
    violations = boundary.check_schema_boundaries(payload, context)
    if violations:
        codes = _codes(violations)
        run.record("schema_boundary", DENY, codes)
        return run.finalize(DENY, ",".join(codes))
    run.record("schema_boundary", PASSED)
    run.envelope_sha256 = broker.safe_digest(payload)

    # 4. broker envelope: the payload must be exactly a broker request/policy pair.
    if set(payload) != {"request", "policy"}:
        run.record("broker_envelope", DENY, ["BROKER_ENVELOPE_SHAPE_INVALID"])
        return run.finalize(DENY, "BROKER_ENVELOPE_SHAPE_INVALID")
    run.record("broker_envelope", PASSED)

    # 5. broker assessment: reused wave 1 URL canonicalization and SSRF guard.
    decision = broker.assess(payload)
    run.project = decision["project"]
    run.policy_manifest_sha256 = decision["provenance"]["policy_manifest_sha256"]
    run.calls = [
        {"index": index, "id": call["id"], "tool": call["tool"],
         "broker_decision": call["decision"], "url_sha256": call["url_sha256"],
         "reasons": sorted(set(call["reasons"])), "gate_status": UNKNOWN,
         "outcome": DENY}
        for index, call in enumerate(decision["calls"])
    ]
    # Only an explicit broker GRANT passes: UNKNOWN (absent or stale resolution
    # evidence) is a denial here, never a grant that slips to the gate.
    if decision["decision"] != broker.GRANT:
        reasons = list(decision["reasons"])
        for call in decision["calls"]:
            reasons.extend(call["reasons"])
        codes = _union_codes(reasons, prefix="BROKER_") or ["BROKER_NOT_GRANT"]
        run.record("broker_assessment", DENY, codes)
        return run.finalize(DENY, ",".join(codes))
    run.record("broker_assessment", PASSED)

    # 6. judgment scope: the broker project must be the gate material project.
    if run.project != material["project"]:
        run.record("judgment_scope", DENY, ["PROJECT_SCOPE_MISMATCH"])
        return run.finalize(DENY, "PROJECT_SCOPE_MISMATCH")
    run.record("judgment_scope", PASSED)

    # 7. judgment gate: every call becomes one claim; execution requires a
    # COMPLETE graph, i.e. every claim ATTESTED against current source pins.
    calls = decision["calls"]
    evidence = material["evidence"]
    if len(evidence) != len(calls):
        run.record("judgment_gate", DENY, ["GATE_MATERIAL_COUNT_MISMATCH"])
        return run.finalize(DENY, "GATE_MATERIAL_COUNT_MISMATCH")
    envelope = {
        "schema": gate.INPUT_SCHEMA,
        "project": material["project"],
        "base_sha": material["base_sha"],
        "claims": build_gate_claims(calls, evidence),
        "pins": material["pins"],
    }
    try:
        graph = gate.build_claim_provenance_graph(envelope)
    except gate.ProvenanceRefusal as refusal:
        code = "GATE_" + refusal.code
        run.record("judgment_gate", DENY, ["%s@%s" % (code, refusal.path)])
        return run.finalize(DENY, code)
    run.gate_graph_sha256 = graph["graph_sha256"]
    status_by_claim = {claim["id"]: claim["provenance_status"]
                       for claim in graph["claims"]}
    for index, record in enumerate(run.calls):
        status = status_by_claim.get("call-%02d" % index, UNKNOWN)
        record["gate_status"] = status
    if graph["decision"] != gate.COMPLETE:
        for record in run.calls:
            if record["gate_status"] != gate.ATTESTED:
                record["reasons"] = sorted(
                    set(record["reasons"]) | {"GATE_CLAIM_NOT_ATTESTED"})
        code = "GATE_" + graph["decision"]
        run.record("judgment_gate", DENY, [code])
        return run.finalize(DENY, code)
    run.record("judgment_gate", PASSED, [gate.COMPLETE])

    # 8. execution: only ALLOW-approved calls run, once each, via the
    # caller-supplied pure executor; inputs are never handed over by aliasing.
    executed = []
    results = []
    for record in run.calls:
        record["outcome"] = ALLOW
        executed.append(record["id"])
        try:
            value = executor(copy.deepcopy(record))
            canonical_json(value)
        except Exception as failure:  # noqa: BLE001 - caller code is untrusted
            value = {"execution_error": type(failure).__name__}
        results.append({"call_index": record["index"], "call_id": record["id"],
                        "result": value})
    run.execution = {"execution_status": EXECUTED, "execution_admitted": True,
                     "executed_call_ids": executed, "results": results}
    run.record("execution", PASSED, [gate.COMPLETE])
    return run.finalize(ALLOW, GATE_COMPLETE_REASON)


def process_broker_request(raw, gate_material, *, executor=None):
    """Deterministic ALLOW/DENY document for one broker request; never raises.

    ``raw`` is the broker envelope as a JSON string or UTF-8 bytes.
    ``gate_material`` is ``{"project", "base_sha", "pins", "evidence"}`` where
    ``evidence`` is one list of gate evidence references per broker call, by
    position. ``executor`` is an optional pure callable receiving one detached
    call record; it is invoked only when the outcome is ALLOW.
    """
    run = _Run()
    if executor is None or not callable(executor):
        executor = simulate_execution
    material, code = _parse_gate_material(gate_material)
    if material is None:
        run.record("gate_material", DENY, [code])
        return run.finalize(DENY, code)
    run.record("gate_material", PASSED)
    try:
        return _process(run, raw, material, executor)
    except (TypeError, ValueError, KeyError, AttributeError,
            RecursionError, UnicodeError) as failure:
        run.record("execution", DENY,
                   ["INTEGRATION_FAULT_" + type(failure).__name__])
        return run.finalize(DENY, "INTEGRATION_FAULT")


if __name__ == "__main__":
    print(canonical_json(process_broker_request("", {"project": UNKNOWN})))
