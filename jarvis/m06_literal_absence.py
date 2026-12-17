"""M06 independent single-source literal presence/absence, DEV only.

The caller supplies the authorized pages and independently pinned plan and
attempt subject. This verifier never fetches a source, signs, issues a lease, or
closes a task. A digest identifies bytes, not a person's or a service's authority.
"""
from __future__ import annotations

from .core import Refusal, canonical, digest
from .m04_dossier import parse_dossier
from .memory import HEX64, verify_document_pages
from .model import strict_json

SUBJECT = "JARVIS-M06-LITERAL-OBSERVATION-SUBJECT/1"
OUTPUT = "JARVIS-M06-LITERAL-OBSERVATION/1"
FIELDS = {"schema","plan_sha256","project","commit","mode","attempt_id",
          "path","blob","source_sha256","query"}
RESULT_KEYS = {"schema","status","subject_sha256","plan_sha256","project","commit","mode",
               "attempt_id","source_sha256","source_blob","source_bytes","pages_verified",
               "matching_lines","scope","model_used","authority_granted","task_finish","proof_sha256"}


def need(ok, reason):
    if not ok:
        raise Refusal(reason)


def is_hash(value):
    return type(value) is str and HEX64.fullmatch(value) is not None


def observe(plan_raw, *, expected_plan_sha256, subject_raw, expected_subject_sha256, pages):
    """Use complete pinned bytes and exact case-sensitive Unicode within LF lines."""
    plan = parse_dossier(plan_raw,expected_plan_sha256=expected_plan_sha256)
    need(type(subject_raw) is bytes and 0 < len(subject_raw) <= 8192
         and is_hash(expected_subject_sha256) and digest(subject_raw)==expected_subject_sha256,
         "M06_ABSENCE_SUBJECT_PIN")
    subject = strict_json(subject_raw.decode("utf-8"))
    need(type(subject) is dict and subject.keys()==FIELDS and subject["schema"]==SUBJECT
         and subject["plan_sha256"]==expected_plan_sha256 and subject["project"]==plan.grant.project
         and subject["commit"]==plan.grant.commit and subject["mode"]==plan.mode
         and is_hash(subject["attempt_id"]) and type(subject["path"]) is str
         and type(subject["query"]) is str, "M06_ABSENCE_SUBJECT_SCOPE")
    piece = next((p for p in plan.pieces if p.path==subject["path"]), None)
    need(piece is not None and piece.blob_oid==subject["blob"] and piece.sha256==subject["source_sha256"]
         and subject["query"] in piece.queries, "M06_ABSENCE_UNREQUESTED_OR_DIFFERENT_SOURCE")
    doc = verify_document_pages(plan.grant,piece.path,pages)
    # The producer's search is not used. Reassemble page segments before
    # splitting LF: a literal can cross a page cut within one document line.
    text = "".join(seg.text for seg in doc.segments)
    raw = text.encode("utf-8")
    need(doc.blob==piece.blob_oid and doc.sha256==piece.sha256
         and len(raw)==doc.size and digest(raw)==piece.sha256, "M06_ABSENCE_SOURCE_BYTES")
    matches = sum(subject["query"] in line for line in text.split("\n"))
    body = dict(
        schema=OUTPUT, status="LITERAL_MATCH_PRESENT" if matches else "LITERAL_NO_MATCH_FULL_COVERAGE",
        subject_sha256=expected_subject_sha256,plan_sha256=expected_plan_sha256,
        project=plan.grant.project,commit=plan.grant.commit,mode=plan.mode,
        attempt_id=subject["attempt_id"],source_blob=doc.blob,source_sha256=doc.sha256,
        source_bytes=doc.size,pages_verified=len(pages),matching_lines=matches,
        scope="EXACT_LITERAL_IN_ONE_PINNED_DOCUMENT_ONLY",
        model_used=False,authority_granted=False,task_finish="NOT_EXECUTED")
    return dict(body,proof_sha256=digest(canonical(body).encode("utf-8")))


def matches_absence(proof, *, expected_proof_sha256, expected_subject_sha256):
    """Trusted callers bind the exact issued proof; this is not signature checking."""
    return (type(proof) is dict and proof.keys()==RESULT_KEYS
            and is_hash(expected_subject_sha256) and is_hash(expected_proof_sha256)
            and proof["subject_sha256"]==expected_subject_sha256
            and proof["proof_sha256"]==expected_proof_sha256
            and proof["schema"]==OUTPUT and proof["status"]=="LITERAL_NO_MATCH_FULL_COVERAGE"
            and proof["scope"]=="EXACT_LITERAL_IN_ONE_PINNED_DOCUMENT_ONLY"
            and proof["task_finish"]=="NOT_EXECUTED" and proof["model_used"] is False
            and proof["authority_granted"] is False
            and type(proof["matching_lines"]) is int and proof["matching_lines"]==0
            and digest(canonical({k:v for k,v in proof.items() if k!="proof_sha256"}).encode("utf-8"))
               ==expected_proof_sha256)
