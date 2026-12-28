"""F11 user journey: document input through broker and receipt, reject
unproven provenance (DEV candidate, refs PRODUCT:F11).

This module wires the two real candidate_next/m04 components and adds only
the thin journey glue between them. Nothing is re-implemented:

  step 1  ``v28_w2_doc_pipeline.assess`` -- the real document broker. It
          parses the declared table envelope against the pinned registry
          and returns a deterministic GRANT/UNKNOWN/REFUSE decision.
  glue    ``issue_receipt`` -- a content receipt bound to that exact broker
          run: request digest, registry manifest digest, registry revision,
          pin and every granted column with its snapshot digest.
  adapter ``to_brief_evidence`` -- re-runs the REAL broker over the claimed
          (request, registry) and only emits brief evidence when the
          presented receipt equals the re-derived one. A receipt that the
          broker did not issue for exactly these inputs can never imply
          success, so provenance is verified, not merely present.
  step 2  ``grounded_multitool_brief.compile_brief`` -- the real grounded
          brief compiler consumes the adapted evidence and pins every
          claim citation to the broker receipt.

Fail closed everywhere: any broker verdict other than GRANT, any receipt
failing its own digest or the origin re-derivation, and any brief that is
partial or carries refusals raises ``Refusal`` with a stable reason code.
No network, no filesystem, no clock: ``now_epoch`` is caller-supplied,
exactly as the broker contract requires.
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import grounded_multitool_brief as brief_module
import v28_w2_doc_pipeline as broker_module

RECEIPT = "JARVIS-M04-F11-DOC-RECEIPT/1"
DEFAULT_MISSION = "f11-doc-broker"
SOURCE_PREFIX = "f11-"

__all__ = ["Refusal", "RECEIPT", "build_registry", "issue_receipt",
           "to_brief_evidence", "compile_documented_brief"]


class Refusal(Exception):
    """Fail closed with a stable reason code; no weak verdict passes."""


def need(truth, code):
    if not truth:
        raise Refusal(code)
    return True


def build_registry(projects, revision, issued_at_epoch, max_age_seconds,
                   allowed_types, arity, max_len):
    """Assemble a broker registry envelope, pinning the manifest digest with
    the broker's own digest functions (the broker validates, this does not).
    """
    need(type(projects) is list and 1 <= len(projects) <= broker_module.MAX_PROJECTS,
         "REGISTRY_PROJECTS_INVALID")
    need(type(allowed_types) is list and 1 <= len(allowed_types) <= broker_module.MAX_REGISTRY_TYPES,
         "REGISTRY_ALLOWLIST_INVALID")
    registry = {
        "schema": broker_module.REGISTRY,
        "projects": list(projects),
        "revision": revision,
        "issued_at_epoch": issued_at_epoch,
        "max_age_seconds": max_age_seconds,
        "allowed_types": list(allowed_types),
        "arity": dict(arity),
        "max_len": max_len,
        "manifest_sha256": "0" * 64,
    }
    registry["manifest_sha256"] = broker_module.manifest_digest(registry)
    return registry


def _granted_decision(request, registry):
    """Run the real broker; refuse anything that is not a clean GRANT."""
    decision = broker_module.assess({"request": request, "registry": registry})
    need(type(decision) is dict and decision.get("schema") == broker_module.OUTPUT,
         "BROKER_OUTPUT_INVALID")
    verdict = decision.get("decision")
    if verdict != broker_module.GRANT:
        reasons = decision.get("reasons") or ["BROKEN_VERDICT"]
        raise Refusal("BROKER_NOT_GRANTED_%s:%s"
                      % (verdict, ",".join(str(reason) for reason in reasons)))
    return decision


def issue_receipt(request, registry):
    """Broker step: document the input through the real broker and issue the
    receipt, bound to request digest, registry manifest and registry revision.
    """
    decision = _granted_decision(request, registry)
    provenance = decision["provenance"]
    # Cross-check the provenance independently instead of trusting the document.
    need(provenance["registry_manifest_sha256"] == broker_module.manifest_digest(registry),
         "REGISTRY_MANIFEST_MISMATCH")
    need(provenance["registry_sha256"] == broker_module.digest_value(registry),
         "REGISTRY_DIGEST_MISMATCH")
    need(provenance["request_sha256"] == broker_module.digest_value(request),
         "REQUEST_DIGEST_MISMATCH")
    need(provenance["registry_revision"] == registry["revision"],
         "REGISTRY_REVISION_MISMATCH")
    pin = provenance["pin"]
    need(pin["sha256"] == registry["manifest_sha256"] and pin["revision"] == registry["revision"],
         "PIN_NOT_BOUND_TO_REGISTRY")
    need(all(row["decision"] == broker_module.GRANT for row in decision["columns"]),
         "COLUMN_NOT_GRANTED")
    columns = [{
        "name": row["name"],
        "canonical_type": row["declared"]["canonical_type"],
        "type_sha256": row["declared"]["type_sha256"],
        "snapshot_sha256": row["evidence"]["snapshot_sha256"],
    } for row in decision["columns"]]
    # A GRANT only exists over fresh snapshot evidence; the receipt pins it.
    need(all(broker_module.HEX64.fullmatch(row["snapshot_sha256"]) is not None
             for row in columns), "SNAPSHOT_NOT_BOUND")
    receipt = {
        "schema": RECEIPT,
        "broker_output": broker_module.OUTPUT,
        "project": decision["project"],
        "table": decision["table"],
        "request_sha256": provenance["request_sha256"],
        "registry_manifest_sha256": provenance["registry_manifest_sha256"],
        "registry_revision": provenance["registry_revision"],
        "columns": columns,
    }
    receipt["receipt_sha256"] = broker_module.digest_value(receipt)
    return receipt


def to_brief_evidence(receipt, request, registry):
    """Explicit adapter broker receipt -> grounded-brief evidence object.

    Origin proof, not hash presence: the real broker is re-run over the
    claimed (request, registry) and the presented receipt must equal the
    re-derived receipt exactly. A present-but-fabricated, stale or
    foreign-input receipt is refused here, so it never reaches the brief
    compiler and there is no partial success.
    """
    need(type(receipt) is dict, "RECEIPT_SHAPE_INVALID")
    sha = receipt.get("receipt_sha256")
    need(type(sha) is str and broker_module.HEX64.fullmatch(sha) is not None,
         "RECEIPT_SHA_INVALID")
    payload = {key: value for key, value in receipt.items() if key != "receipt_sha256"}
    try:
        own_digest = broker_module.digest_value(payload)
    except (TypeError, ValueError, RecursionError):
        raise Refusal("RECEIPT_DIGEST_INVALID")
    need(sha == own_digest, "RECEIPT_DIGEST_INVALID")
    expected = issue_receipt(request, registry)
    need(receipt == expected, "RECEIPT_ORIGIN_UNPROVEN")

    columns = expected["columns"]
    need(1 <= len(columns) <= brief_module.MAX_TOPICS, "TOPIC_COUNT_INVALID")
    for row in columns:
        need(brief_module.token(row["name"]), "TOPIC_NOT_A_TOKEN")
    source = "%s%s-%s" % (SOURCE_PREFIX, expected["project"], expected["table"])
    need(brief_module.SOURCE_ID.fullmatch(source) is not None, "SOURCE_ID_INVALID")
    path = "catalog/%s/%s" % (expected["project"], expected["table"])
    claims = []
    for index, row in enumerate(columns):
        statement = ("column %s of table %s declared %s through the document broker"
                     % (row["name"], expected["table"], row["canonical_type"]))
        quote = ("registry revision %d manifest %s snapshot %s"
                 % (expected["registry_revision"],
                    expected["registry_manifest_sha256"][:16],
                    row["snapshot_sha256"][:16]))
        need(brief_module.text(statement, 1, 300), "STATEMENT_INVALID")
        need(brief_module.text(quote, 1, 400), "QUOTE_INVALID")
        claims.append({
            "topic": row["name"],
            "statement": statement,
            "basis": "EXPLICIT",
            "value": row["canonical_type"],
            "status": "ADMITTED",
            "citation": {"path": path, "line": index + 1, "quote": quote},
        })
    return [{"source": source, "tool": "F11",
             "receipt_sha256": expected["receipt_sha256"],
             "status": "ADMITTED", "claims": claims}]


def compile_documented_brief(request, registry, mission=DEFAULT_MISSION):
    """Full F11 journey: broker -> bound receipt -> provenance-checked
    adapter -> real brief compiler, with an assertion on the final output.

    Refuses unless every topic is COVERED by the broker-receipt-backed claim
    and the compiler emitted no refusal: no partial success is ever returned.
    """
    need(type(mission) is str and brief_module.MISSION.fullmatch(mission) is not None,
         "MISSION_INVALID")
    receipt = issue_receipt(request, registry)
    evidence = to_brief_evidence(receipt, request, registry)
    topics = [{
        "topic": row["name"],
        "question": "confirm column %s is declared %s" % (row["name"], row["canonical_type"]),
        "decision_critical": True,
    } for row in receipt["columns"]]
    brief_request = {
        "schema": brief_module.REQUEST,
        "mission": mission,
        "topics": topics,
        "threshold": {"min_explicit_sources_per_topic": 1, "all_topics_required": True},
    }
    try:
        brief = brief_module.compile_brief(brief_request, evidence)
    except brief_module.Refusal:
        raise Refusal("BRIEF_COMPILE_REFUSED")

    need(brief["schema"] == brief_module.OUTPUT, "BRIEF_SCHEMA_INVALID")
    need(brief["refusals"] == [], "PARTIAL_SUCCESS_PRESENT")
    need(len(brief["claims"]) == len(receipt["columns"]), "CLAIMS_INCOMPLETE")
    need(len(brief["sources"]) == 1 and brief["sources"][0]["tool"] == "F11"
         and brief["sources"][0]["status"] == "ADMITTED", "SOURCE_NOT_TRACEABLE")
    for claim in brief["claims"]:
        citation = claim["citation"]
        need(citation["receipt_sha256"] == receipt["receipt_sha256"],
             "RECEIPT_NOT_TRACEABLE")
        need(citation["source"] == evidence[0]["source"], "SOURCE_NOT_TRACEABLE")
    need(all(row["state"] == brief_module.COVERED for row in brief["coverage"]),
         "TOPIC_NOT_COVERED")
    need(brief["sufficiency"]["decision"] == "BRIEF_USABLE" and brief["sufficiency"]["met"],
         "BRIEF_NOT_USABLE")
    return {"receipt": receipt, "evidence": evidence, "brief": brief, "accepted": True}
