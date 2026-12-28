"""External correction verification over scoped, fresh memory recall evidence.

Bridge component (V27/V28, M02) between the external correction verification
contract (PRODUCT:F08, see ``v27_external_correction_verifier``) and the read-
only memory recall scope (PRODUCT:F11, see ``m03/preflight1/memory_recall_scope``):
a writer claims a correction, every claim cites memory recall entries, and this
module decides only whether the supplied recall evidence can satisfy each claim
inside the caller-declared memory scope with proven source freshness.

It consumes the caller-supplied recall evidence items (the same descriptor
shape emitted by ``memory_recall_scope.recall``), never retrieves memory, never
calls a model, never mutates state and grants no authority.  Freshness follows
the fail-closed semantics of ``source_freshness.judge_source_freshness``: the
current version registry, the current ACL (allow-by-explicit-``True``), an
inclusive validity cutoff and an explicit reference time are authoritative;
missing, contradictory or passed-cutoff provenance is never accepted as fresh.

Machine-readable defect codes (report["defects"] entries, code field):

  OUT_OF_SCOPE_RECALL     the cited recall evidence belongs to a project
                          outside the declared memory scope
  UNKNOWN_MEMORY          a citation references a memory_id absent from the
                          supplied recall evidence
  CONFLICTING_RECALL_EVIDENCE  two supplied entries share a memory_id while
                               disagreeing on any lineage field (fail-closed)
  LINEAGE_MISMATCH        the cited evidence's source is not the source the
                          claim declares
  PERMISSION_REVOKED      the recall entry's access permission is revoked
  INACCESSIBLE_SOURCE     the current ACL does not explicitly grant the source
  MISSING_FRESHNESS_PROOF no attested current version or validity cutoff
                          exists for the source, so freshness cannot be proven
  FUTURE_EVIDENCE         the recall entry is stamped after the reference time
  CONTRADICTORY_RECALL    current=True while archived or carrying a
                          stale/superseded reason (internally inconsistent)
  NOT_CURRENT_MEMORY      the recall entry is not a current answer (stale,
                          superseded or archived) and can never satisfy a
                          correction claim
  STALE_VERSION           the recall entry's source version is not the
                          attested current version
  STALE_SOURCE            the attested validity cutoff is before the
                          reference time (inclusive cutoff, like source_freshness)
  DIGEST_MISMATCH         the recall digest differs from the attested digest
  MISSING_MEMORY_CITATION a claim has no citation or no passing citation
  COVERAGE_PARTIAL        only some claims are satisfied; the record never
                          silently passes
  NO_FACTUAL_CLAIMS       the correction record carries no claim at all

Structural admissions raise InvalidCorrection with the first deterministic
reason: MALFORMED_ENVELOPE, MALFORMED_CLAIM, MALFORMED_CITATION,
MALFORMED_EVIDENCE, MALFORMED_SCOPE, DUPLICATE_IDENTITY, DISCONNECTED_CITATION.

Verdict: report["status"] is CORRECTION_VERIFIED only with at least one claim,
every claim satisfied by at least one passing citation and zero defects; any
defect yields CORRECTION_REJECTED.  Every passing citation contributes a
lineage entry binding claim -> citation -> memory_id -> source/version/digest
under a deterministic sha256 lineage_id, so the verdict is lineage-linked.
Pure standard library, no I/O, no clock, no network, no model.  Scope: local
DEV candidate component for M02; not a product or model qualification.
"""
from __future__ import annotations

import hashlib
import re

_REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,95}\Z")

_MAX_CLAIMS = 64
_MAX_CITATIONS = 128
_MAX_EVIDENCE = 256
_MAX_SCOPE_SOURCES = 64
_MAX_PROJECTS = 32
_MAX_TOKEN_LENGTH = 128

VERIFIED = "CORRECTION_VERIFIED"
REJECTED = "CORRECTION_REJECTED"

OUT_OF_SCOPE_RECALL = "OUT_OF_SCOPE_RECALL"
UNKNOWN_MEMORY = "UNKNOWN_MEMORY"
CONFLICTING_RECALL_EVIDENCE = "CONFLICTING_RECALL_EVIDENCE"
LINEAGE_MISMATCH = "LINEAGE_MISMATCH"
PERMISSION_REVOKED = "PERMISSION_REVOKED"
INACCESSIBLE_SOURCE = "INACCESSIBLE_SOURCE"
MISSING_FRESHNESS_PROOF = "MISSING_FRESHNESS_PROOF"
FUTURE_EVIDENCE = "FUTURE_EVIDENCE"
CONTRADICTORY_RECALL = "CONTRADICTORY_RECALL"
NOT_CURRENT_MEMORY = "NOT_CURRENT_MEMORY"
STALE_VERSION = "STALE_VERSION"
STALE_SOURCE = "STALE_SOURCE"
DIGEST_MISMATCH = "DIGEST_MISMATCH"
MISSING_MEMORY_CITATION = "MISSING_MEMORY_CITATION"
COVERAGE_PARTIAL = "COVERAGE_PARTIAL"
NO_FACTUAL_CLAIMS = "NO_FACTUAL_CLAIMS"

# Recall reasons that can never satisfy a correction claim (memory_recall_scope
# emits both for entries that are not current answers).
_BLOCKED_REASONS = frozenset({"STALE", "SUPERSEDED_CONFLICTING_REVISION"})

_RECORD_KEYS = frozenset({"correction", "writer_family", "claims", "citations"})
_CLAIM_KEYS = frozenset({"id", "source"})
_CITATION_KEYS = frozenset({"id", "claim", "memory_id"})
_EVIDENCE_REQUIRED = frozenset({"memory_id", "project", "source_id", "source_version",
                                "source_digest", "timestamp", "archived", "current",
                                "permission", "reason"})
_SCOPE_REQUIRED = frozenset({"projects", "current_versions", "current_acl",
                             "valid_through", "reference_time"})
_SCOPE_OPTIONAL = frozenset({"attested_digests"})
_DEFECT_KEYS = ("code", "level", "claim", "citation", "memory", "source", "detail")


class InvalidCorrection(ValueError):
    """Refused correction admission; .reason names the first deterministic failure."""

    def __init__(self, reason, detail=""):
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


def _identifier(value):
    return type(value) is str and _REF.fullmatch(value) is not None


def _token(value):
    """Loose non-empty trimmed string: memory/project identities from recall."""
    return (type(value) is str and value and len(value) <= _MAX_TOKEN_LENGTH
            and value == value.strip())


def _hex(value, length):
    if type(value) is str and len(value) == length:
        return all(ch in "0123456789abcdef" for ch in value)
    return False


def _nonnegative_int(value):
    return type(value) is int and not isinstance(value, bool) and value >= 0


def _parse_envelope(record):
    if type(record) is not dict or set(record) != _RECORD_KEYS:
        raise InvalidCorrection("MALFORMED_ENVELOPE",
                                "record keys must be exactly correction, writer_family, claims, citations")
    cid, writer = record["correction"], record["writer_family"]
    if not _identifier(cid):
        raise InvalidCorrection("MALFORMED_ENVELOPE", "correction must be an identifier")
    if not _identifier(writer):
        raise InvalidCorrection("MALFORMED_ENVELOPE", "writer_family must be an identifier")
    claims, citations = record["claims"], record["citations"]
    if type(claims) is not list or len(claims) > _MAX_CLAIMS:
        raise InvalidCorrection("MALFORMED_ENVELOPE", f"claims must be a list of at most {_MAX_CLAIMS} entries")
    if type(citations) is not list or len(citations) > _MAX_CITATIONS:
        raise InvalidCorrection("MALFORMED_ENVELOPE", f"citations must be a list of at most {_MAX_CITATIONS} entries")
    return cid, writer, claims, citations


def _parse_claims(raw_claims):
    claims = {}
    for raw in raw_claims:
        if type(raw) is not dict or set(raw) != _CLAIM_KEYS:
            raise InvalidCorrection("MALFORMED_CLAIM", "claim keys must be exactly id and source")
        nid = raw["id"]
        if not _identifier(nid):
            raise InvalidCorrection("MALFORMED_CLAIM", "claim id must be an identifier")
        if nid in claims:
            raise InvalidCorrection("DUPLICATE_IDENTITY", f"duplicate claim id {nid}")
        if not _identifier(raw["source"]):
            raise InvalidCorrection("MALFORMED_CLAIM", f"claim {nid} source must be an identifier")
        claims[nid] = raw["source"]
    return claims


def _parse_citations(raw_citations, claims):
    citations = {}
    for raw in raw_citations:
        if type(raw) is not dict or set(raw) != _CITATION_KEYS:
            raise InvalidCorrection("MALFORMED_CITATION", "citation keys must be exactly id, claim and memory_id")
        nid = raw["id"]
        if not _identifier(nid):
            raise InvalidCorrection("MALFORMED_CITATION", "citation id must be an identifier")
        if nid in citations:
            raise InvalidCorrection("DUPLICATE_IDENTITY", f"duplicate citation id {nid}")
        if not _identifier(raw["claim"]):
            raise InvalidCorrection("MALFORMED_CITATION", f"citation {nid} claim must be an identifier")
        if raw["claim"] not in claims:
            raise InvalidCorrection("DISCONNECTED_CITATION", f"citation {nid} references unknown claim {raw['claim']}")
        if not _token(raw["memory_id"]):
            raise InvalidCorrection("MALFORMED_CITATION",
                                    f"citation {nid} memory_id must be a non-empty trimmed string")
        citations[nid] = {"id": nid, "claim": raw["claim"], "memory_id": raw["memory_id"]}
    return citations


def _parse_evidence(recall_evidence):
    if type(recall_evidence) is not list or len(recall_evidence) > _MAX_EVIDENCE:
        raise InvalidCorrection("MALFORMED_EVIDENCE",
                                f"recall evidence must be a list of at most {_MAX_EVIDENCE} items")
    entries = []
    for raw in recall_evidence:
        if type(raw) is not dict or not _EVIDENCE_REQUIRED <= set(raw):
            raise InvalidCorrection("MALFORMED_EVIDENCE",
                                    "recall item must carry memory_id, project, source_id, source_version,"
                                    " source_digest, timestamp, archived, current, permission, reason")
        item = {key: raw[key] for key in _EVIDENCE_REQUIRED}
        if (not _token(item["memory_id"]) or not _token(item["project"])
                or not _identifier(item["source_id"])
                or not _hex(item["source_version"], 40) or not _hex(item["source_digest"], 64)
                or not _nonnegative_int(item["timestamp"])
                or type(item["archived"]) is not bool or type(item["current"]) is not bool
                or item["permission"] not in ("granted", "revoked")
                or not _token(item["reason"])):
            raise InvalidCorrection("MALFORMED_EVIDENCE", f"malformed recall descriptor for {item.get('memory_id')!r}")
        entries.append(item)
    return entries


def _parse_scope(scope):
    if type(scope) is not dict or not _SCOPE_REQUIRED <= set(scope) \
            or not set(scope) <= _SCOPE_REQUIRED | _SCOPE_OPTIONAL:
        raise InvalidCorrection("MALFORMED_SCOPE",
                                "scope keys must be projects, current_versions, current_acl, valid_through,"
                                " reference_time and optionally attested_digests")
    projects = scope["projects"]
    if type(projects) is not list or len(projects) > _MAX_PROJECTS \
            or not all(_token(p) for p in projects):
        raise InvalidCorrection("MALFORMED_SCOPE", f"projects must be a list of at most {_MAX_PROJECTS} names")
    reference_time = scope["reference_time"]
    if not _nonnegative_int(reference_time):
        raise InvalidCorrection("MALFORMED_SCOPE", "reference_time must be a non-negative unix timestamp")
    registries = {}
    for key, check in (("current_versions", lambda v: _hex(v, 40)),
                       ("current_acl", lambda v: type(v) is bool),
                       ("valid_through", _nonnegative_int)):
        table = scope[key]
        if type(table) is not dict or len(table) > _MAX_SCOPE_SOURCES:
            raise InvalidCorrection("MALFORMED_SCOPE", f"{key} must be an object of at most {_MAX_SCOPE_SOURCES} entries")
        for source, value in table.items():
            if not _identifier(source) or not check(value):
                raise InvalidCorrection("MALFORMED_SCOPE", f"malformed {key} entry for {source!r}")
        registries[key] = table
    attested = scope.get("attested_digests", {})
    if type(attested) is not dict or len(attested) > _MAX_SCOPE_SOURCES:
        raise InvalidCorrection("MALFORMED_SCOPE", f"attested_digests must be an object of at most {_MAX_SCOPE_SOURCES} entries")
    for source, digest in attested.items():
        if not _identifier(source) or not _hex(digest, 64):
            raise InvalidCorrection("MALFORMED_SCOPE", f"malformed attested_digests entry for {source!r}")
    return {"projects": frozenset(projects), "reference_time": reference_time,
            "current_versions": registries["current_versions"],
            "current_acl": registries["current_acl"],
            "valid_through": registries["valid_through"],
            "attested_digests": attested}


def _index_evidence(entries):
    """memory_id -> (entry, conflicting) with identical duplicates deduplicated."""
    index = {}
    for item in entries:
        signature = (item["project"], item["source_id"], item["source_version"],
                     item["source_digest"], item["timestamp"], item["archived"],
                     item["current"], item["permission"], item["reason"])
        known = index.get(item["memory_id"])
        if known is None:
            index[item["memory_id"]] = [item, signature, False]
        elif known[1] != signature:
            known[2] = True
    return index


def _defect(code, level, claim=None, citation=None, memory=None, source=None, detail=""):
    return {"code": code, "level": level, "claim": claim, "citation": citation,
            "memory": memory, "source": source, "detail": detail}


def _lineage_id(claim, memory_id, source_id, source_version, source_digest):
    canonical = "|".join(("lineage", claim, memory_id, source_id, source_version, source_digest))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _citation_defect(citation, claims, memory, conflicting, scope):
    """First fail-closed refusal for one citation, or None when it passes."""
    if memory is None:
        return UNKNOWN_MEMORY, f"cited memory {citation['memory_id']} was not supplied as recall evidence"
    if conflicting:
        return CONFLICTING_RECALL_EVIDENCE, f"recall evidence for {citation['memory_id']} is internally contradictory"
    source = memory["source_id"]
    if memory["project"] not in scope["projects"]:
        return OUT_OF_SCOPE_RECALL, f"recall evidence project {memory['project']} is outside the declared memory scope"
    if claims[citation["claim"]] != source:
        return LINEAGE_MISMATCH, f"claim {citation['claim']} declares source {claims[citation['claim']]} but evidence cites source {source}"
    if memory["permission"] == "revoked":
        return PERMISSION_REVOKED, "recall entry permission is revoked"
    if scope["current_acl"].get(source) is not True:
        return INACCESSIBLE_SOURCE, "current ACL does not explicitly grant this source"
    current_version = scope["current_versions"].get(source)
    valid_through = scope["valid_through"].get(source)
    if current_version is None or valid_through is None:
        return MISSING_FRESHNESS_PROOF, "no attested current version and validity cutoff for this source"
    if memory["timestamp"] > scope["reference_time"]:
        return FUTURE_EVIDENCE, "recall entry is stamped after the reference time"
    if memory["current"] and (memory["archived"] or memory["reason"] in _BLOCKED_REASONS):
        return CONTRADICTORY_RECALL, "recall entry claims current while archived or carrying a stale/superseded reason"
    if not memory["current"]:
        return NOT_CURRENT_MEMORY, "stale, superseded or archived recall entries can never satisfy a correction claim"
    if memory["source_version"] != current_version:
        return STALE_VERSION, "recall entry does not carry the attested current source version"
    if valid_through < scope["reference_time"]:
        return STALE_SOURCE, "attested validity cutoff is before the reference time"
    attested_digest = scope["attested_digests"].get(source)
    if attested_digest is not None and attested_digest != memory["source_digest"]:
        return DIGEST_MISMATCH, "recall digest differs from the attested source digest"
    return None, ""


def verify_correction(record, recall_evidence, scope):
    """Check one correction record against supplied recall evidence and scope.

    Returns the deterministic verification report with lineage-linked verdict
    and machine-readable defect codes, or raises InvalidCorrection with the
    first structural refusal reason.  Pure function: no I/O, no clock, no
    model, no authority granted.
    """
    cid, writer_family, raw_claims, raw_citations = _parse_envelope(record)
    claims = _parse_claims(raw_claims)
    citations = _parse_citations(raw_citations, claims)
    evidence_index = _index_evidence(_parse_evidence(recall_evidence))
    parsed_scope = _parse_scope(scope)

    defects = []
    lineage = []
    passing_by_claim = {nid: [] for nid in claims}
    for nid in sorted(citations):
        citation = citations[nid]
        known = evidence_index.get(citation["memory_id"])
        memory = known[0] if known is not None else None
        conflicting = known[2] if known is not None else False
        code, detail = _citation_defect(citation, claims, memory, conflicting, parsed_scope)
        if code is not None:
            defects.append(_defect(code, "citation", claim=citation["claim"], citation=nid,
                                   memory=citation["memory_id"],
                                   source=memory["source_id"] if memory is not None else None,
                                   detail=detail))
            continue
        passing_by_claim[citation["claim"]].append(nid)
        lineage.append({
            "claim": citation["claim"],
            "citation": nid,
            "memory_id": memory["memory_id"],
            "source_id": memory["source_id"],
            "source_version": memory["source_version"],
            "source_digest": memory["source_digest"],
            "valid_through": parsed_scope["valid_through"][memory["source_id"]],
            "lineage_id": _lineage_id(citation["claim"], memory["memory_id"], memory["source_id"],
                                      memory["source_version"], memory["source_digest"]),
        })

    total = len(claims)
    satisfied = sorted(nid for nid in passing_by_claim if passing_by_claim[nid])
    if total == 0:
        defects.append(_defect(NO_FACTUAL_CLAIMS, "record", detail="correction record carries no claim"))
    else:
        for nid in sorted(claims):
            if not passing_by_claim[nid]:
                cited = any(c["claim"] == nid for c in citations.values())
                defects.append(_defect(MISSING_MEMORY_CITATION, "claim", claim=nid,
                                       source=claims[nid],
                                       detail="claim has no recall citation" if not cited
                                       else "no recall citation of this claim passed scope and freshness checks"))
        if satisfied and len(satisfied) < total:
            defects.append(_defect(COVERAGE_PARTIAL, "record",
                                   detail=f"{len(satisfied)} of {total} claims are satisfied by fresh in-scope recall evidence"))

    lineage.sort(key=lambda e: (e["claim"], e["citation"]))
    defects.sort(key=lambda d: (d["code"], d["claim"] or "", d["citation"] or "", d["detail"]))
    return {
        "status": VERIFIED if not defects and total and len(satisfied) == total else REJECTED,
        "correction": cid,
        "writer_family": writer_family,
        "claims_total": total,
        "claims_satisfied": len(satisfied),
        "coverage_complete": bool(total) and len(satisfied) == total,
        "reference_time": parsed_scope["reference_time"],
        "lineage": lineage,
        "defects": defects,
        "authority_granted": False,
    }
