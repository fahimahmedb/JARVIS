"""Independent claim/citation alignment check with anti self-grading (V27-M02).

The caller supplies (1) a writer-produced correction record: factual claims,
citations binding claims to source revisions, and the writer family, and (2)
the current attestation registry for the cited sources.  This module never
retrieves content, paraphrases, grades quality, calls a model or grants any
authority: it only verifies that every factual claim maps to at least one
citation whose quoted digest, source revision and independent reviewer family
all check out against the registry, and it emits machine-readable defect
codes instead of a silent pass.

Machine-readable defect codes (report["defects"] entries, code field):

  MISSING_CITATION       a factual claim carries no citation
  COVERAGE_PARTIAL       some but not all factual claims are cited; the
                         overall record is never silently passed
  EMPTY_CITATION_SET     factual claims exist and no citation was emitted
  DIGEST_MISMATCH        the cited digest is not the digest attested for the
                         cited source revision (fabricated proof digest)
  DIGEST_UNATTESTED      the cited revision is attested without a verifiable
                         digest, so the quote cannot be confirmed
  SOURCE_UNATTESTED      the cited source is absent from the current registry
  REVISION_UNATTESTED    the cited revision is absent from the source record
  STALE_REVISION         the cited revision is not the attested current one
  UNSUPPORTED_PARAPHRASE a paraphrase is not backed by an independently
                         verified quote of the same claim, source and revision
  CIRCULAR_SELF_REVIEW   a citation's reviewer family equals the writer
                         family (self-grading), which is never accepted; a
                         QUOTE so flagged also fails to back its paraphrases

Structural admissions raise InvalidRecord with the first deterministic reason:

  MALFORMED_ENVELOPE     bad record envelope (keys, identifiers, bounds)
  MALFORMED_CLAIM        bad claim shape
  MALFORMED_CITATION     bad citation shape, kind, digest format or self-back
  MALFORMED_REGISTRY     bad attestation registry record
  DUPLICATE_IDENTITY     twice the same claim id, citation id or source
  DISCONNECTED_CITATION  a citation references an unknown claim

A citation is QUOTE (verbatim binding: requires a lowercase sha256 digest) or
PARAPHRASE (interpretive binding: requires backed_by naming one independently
verified QUOTE citation on the same claim, source and revision, and carries
no digest of its own).
The paraphrase chain is therefore depth-1 and cannot be circular.

Verdict: report["status"] is RECORD_VERIFIED only with zero defects; any
defect yields RECORD_REJECTED, so partial coverage, fabricated digests,
empty citation sets and circular self-review can never pass.  Pure standard
library, no I/O, no network, no model.  Scope: local DEV candidate component
for M02; not a product or model qualification.
"""
from __future__ import annotations

import re

_REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,95}\Z")
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")

_MAX_CLAIMS = 64
_MAX_CITATIONS = 64
_MAX_SOURCES = 32

QUOTE = "QUOTE"
PARAPHRASE = "PARAPHRASE"
_KINDS = frozenset({QUOTE, PARAPHRASE})

VERIFIED = "RECORD_VERIFIED"
REJECTED = "RECORD_REJECTED"

MISSING_CITATION = "MISSING_CITATION"
COVERAGE_PARTIAL = "COVERAGE_PARTIAL"
EMPTY_CITATION_SET = "EMPTY_CITATION_SET"
DIGEST_MISMATCH = "DIGEST_MISMATCH"
DIGEST_UNATTESTED = "DIGEST_UNATTESTED"
SOURCE_UNATTESTED = "SOURCE_UNATTESTED"
REVISION_UNATTESTED = "REVISION_UNATTESTED"
STALE_REVISION = "STALE_REVISION"
UNSUPPORTED_PARAPHRASE = "UNSUPPORTED_PARAPHRASE"
CIRCULAR_SELF_REVIEW = "CIRCULAR_SELF_REVIEW"

_RECORD_KEYS = frozenset({"record", "writer_family", "claims", "citations"})
_CLAIM_KEYS = frozenset({"id", "factual"})
_CITATION_COMMON = frozenset({"id", "claim", "source", "revision", "kind", "reviewer_family"})
_CITATION_KEYS = {_CITATION_COMMON | frozenset({"digest"}),
                  _CITATION_COMMON | frozenset({"backed_by"})}
_REGISTRY_KEYS = frozenset({"sources"})
_SOURCE_REQUIRED = frozenset({"source"})
_SOURCE_OPTIONAL = frozenset({"current_revision", "revisions"})
_DEFECT_KEYS = ("code", "level", "claim", "citation", "source", "revision", "detail")


class InvalidRecord(ValueError):
    """Refused record admission; .reason names the first deterministic failure."""

    def __init__(self, reason, detail=""):
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


def _identifier(value):
    return type(value) is str and _REF.fullmatch(value) is not None


def _sha256(value):
    return type(value) is str and _SHA256.fullmatch(value)


def _kind(value):
    """Known citation kind; a str type test first keeps unhashable values out of the set."""
    return type(value) is str and value in _KINDS is not None


def _parse_envelope(record):
    if type(record) is not dict or set(record) != _RECORD_KEYS:
        raise InvalidRecord("MALFORMED_ENVELOPE", "record keys must be exactly record, writer_family, claims, citations")
    rid, writer = record["record"], record["writer_family"]
    if not _identifier(rid):
        raise InvalidRecord("MALFORMED_ENVELOPE", "record must be an identifier")
    if not _identifier(writer):
        raise InvalidRecord("MALFORMED_ENVELOPE", "writer_family must be an identifier")
    claims, citations = record["claims"], record["citations"]
    if type(claims) is not list or len(claims) > _MAX_CLAIMS:
        raise InvalidRecord("MALFORMED_ENVELOPE", f"claims must be a list of at most {_MAX_CLAIMS} entries")
    if type(citations) is not list or len(citations) > _MAX_CITATIONS:
        raise InvalidRecord("MALFORMED_ENVELOPE", f"citations must be a list of at most {_MAX_CITATIONS} entries")
    return rid, writer, claims, citations


def _parse_claims(raw_claims):
    claims = {}
    for raw in raw_claims:
        if type(raw) is not dict or set(raw) != _CLAIM_KEYS:
            raise InvalidRecord("MALFORMED_CLAIM", "claim keys must be exactly id and factual")
        nid = raw["id"]
        if not _identifier(nid):
            raise InvalidRecord("MALFORMED_CLAIM", "claim id must be an identifier")
        if nid in claims:
            raise InvalidRecord("DUPLICATE_IDENTITY", f"duplicate claim id {nid}")
        if type(raw["factual"]) is not bool:
            raise InvalidRecord("MALFORMED_CLAIM", f"claim {nid} factual must be a boolean")
        claims[nid] = raw["factual"]
    return claims


def _parse_citations(raw_citations, claims):
    citations = {}
    for raw in raw_citations:
        if type(raw) is not dict or not _kind(raw.get("kind")) or set(raw) not in _CITATION_KEYS:
            raise InvalidRecord("MALFORMED_CITATION",
                                "citation keys must be id, claim, source, revision, kind, reviewer_family plus digest for QUOTE or backed_by for PARAPHRASE")
        nid = raw["id"]
        if not _identifier(nid):
            raise InvalidRecord("MALFORMED_CITATION", "citation id must be an identifier")
        if nid in citations:
            raise InvalidRecord("DUPLICATE_IDENTITY", f"duplicate citation id {nid}")
        for key in ("claim", "source", "revision", "reviewer_family"):
            if not _identifier(raw[key]):
                raise InvalidRecord("MALFORMED_CITATION", f"citation {nid} {key} must be an identifier")
        if raw["claim"] not in claims:
            raise InvalidRecord("DISCONNECTED_CITATION", f"citation {nid} references unknown claim {raw['claim']}")
        if raw["kind"] == QUOTE:
            if not _sha256(raw["digest"]):
                raise InvalidRecord("MALFORMED_CITATION", f"citation {nid} digest must be lowercase sha256 hex")
            citations[nid] = {"id": nid, "claim": raw["claim"], "source": raw["source"],
                              "revision": raw["revision"], "kind": QUOTE,
                              "reviewer_family": raw["reviewer_family"],
                              "digest": raw["digest"], "backed_by": None}
        else:
            backed_by = raw["backed_by"]
            if not _identifier(backed_by):
                raise InvalidRecord("MALFORMED_CITATION", f"citation {nid} backed_by must be an identifier")
            if backed_by == nid:
                raise InvalidRecord("MALFORMED_CITATION", f"citation {nid} cannot back itself")
            citations[nid] = {"id": nid, "claim": raw["claim"], "source": raw["source"],
                              "revision": raw["revision"], "kind": PARAPHRASE,
                              "reviewer_family": raw["reviewer_family"],
                              "digest": None, "backed_by": backed_by}
    return citations


def _parse_registry(registry):
    if type(registry) is not dict or set(registry) != _REGISTRY_KEYS:
        raise InvalidRecord("MALFORMED_REGISTRY", "registry keys must be exactly sources")
    records = registry["sources"]
    if type(records) is not list or len(records) > _MAX_SOURCES:
        raise InvalidRecord("MALFORMED_REGISTRY", f"sources must be a list of at most {_MAX_SOURCES} records")
    attested = {}
    for record in records:
        if type(record) is not dict or not (_SOURCE_REQUIRED <= set(record)
                                            and set(record) <= _SOURCE_REQUIRED | _SOURCE_OPTIONAL):
            raise InvalidRecord("MALFORMED_REGISTRY", "source record keys must be source, current_revision?, revisions?")
        sid = record["source"]
        if not _identifier(sid):
            raise InvalidRecord("MALFORMED_REGISTRY", "source must be an identifier")
        if sid in attested:
            raise InvalidRecord("DUPLICATE_IDENTITY", f"duplicate registry source {sid}")
        current = record.get("current_revision")
        if current is not None and not _identifier(current):
            raise InvalidRecord("MALFORMED_REGISTRY", "current_revision must be an identifier or absent")
        revisions = record.get("revisions", {})
        if type(revisions) is not dict:
            raise InvalidRecord("MALFORMED_REGISTRY", "revisions must be an object")
        digests = {}
        for revision, digest in revisions.items():
            if not _identifier(revision) or (digest is not None and not _sha256(digest)):
                raise InvalidRecord("MALFORMED_REGISTRY", f"malformed attested revision for {sid}")
            digests[revision] = digest
        attested[sid] = {"current_revision": current, "digests": digests}
    return attested


def _defect(code, level, claim=None, citation=None, source=None, revision=None, detail=""):
    return {"code": code, "level": level, "claim": claim, "citation": citation,
            "source": source, "revision": revision, "detail": detail}


def _attribution_defect(citation, attested):
    """First attribution failure for one citation, or None when attributable."""
    record = attested.get(citation["source"])
    if record is None:
        return SOURCE_UNATTESTED
    if citation["revision"] not in record["digests"]:
        return REVISION_UNATTESTED
    if record["current_revision"] is not None and citation["revision"] != record["current_revision"]:
        return STALE_REVISION
    return None


def _digest_defect(citation, attested):
    """Digest verification failure for one QUOTE citation, or None when verified."""
    record = attested[citation["source"]]
    attested_digest = record["digests"][citation["revision"]]
    if attested_digest is None:
        return DIGEST_UNATTESTED
    if attested_digest != citation["digest"]:
        return DIGEST_MISMATCH
    return None


def _citation_defects(citations, attested, writer_family):
    defects = []
    broken_quotes = set()
    for nid in sorted(citations):
        citation = citations[nid]
        if citation["reviewer_family"] == writer_family:
            defects.append(_defect(CIRCULAR_SELF_REVIEW, "citation", claim=citation["claim"],
                                   citation=nid, source=citation["source"], revision=citation["revision"],
                                   detail=f"reviewer family equals writer family {writer_family}"))
            if citation["kind"] == QUOTE:
                broken_quotes.add(nid)
        code = _attribution_defect(citation, attested)
        if code is not None:
            defects.append(_defect(code, "citation", claim=citation["claim"], citation=nid,
                                   source=citation["source"], revision=citation["revision"],
                                   detail="citation is not attributable to an attested current source revision"))
            if citation["kind"] == QUOTE and code != STALE_REVISION:
                broken_quotes.add(nid)
            continue
        if citation["kind"] == QUOTE:
            code = _digest_defect(citation, attested)
            if code is not None:
                detail = ("no digest is attested for the cited revision, the quote cannot be confirmed"
                          if code == DIGEST_UNATTESTED else
                          "digest does not match the digest attested for the cited revision")
                defects.append(_defect(code, "citation", claim=citation["claim"], citation=nid,
                                       source=citation["source"], revision=citation["revision"],
                                       detail=detail))
                broken_quotes.add(nid)
    for nid in sorted(citations):
        citation = citations[nid]
        if citation["kind"] != PARAPHRASE:
            continue
        backing = citations.get(citation["backed_by"])
        if (backing is None or backing["kind"] != QUOTE
                or backing["claim"] != citation["claim"]
                or backing["source"] != citation["source"]
                or backing["revision"] != citation["revision"]):
            defects.append(_defect(UNSUPPORTED_PARAPHRASE, "citation", claim=citation["claim"], citation=nid,
                                   source=citation["source"], revision=citation["revision"],
                                   detail="paraphrase is not backed by a QUOTE citation on the same claim, source and revision"))
        elif backing["id"] in broken_quotes:
            defects.append(_defect(UNSUPPORTED_PARAPHRASE, "citation", claim=citation["claim"], citation=nid,
                                   source=citation["source"], revision=citation["revision"],
                                   detail=f"backing quote {backing['id']} failed verification"))
    return defects


def _coverage_defects(claims, citations):
    factual = sorted(nid for nid in claims if claims[nid])
    total = len(factual)
    cited = sorted({c["claim"] for c in citations.values() if claims[c["claim"]]})
    cited_count = len(cited)
    defects = []
    if total and not citations:
        defects.append(_defect(EMPTY_CITATION_SET, "record", detail=f"{total} factual claims and no citation"))
    else:
        for nid in factual:
            if nid not in cited:
                defects.append(_defect(MISSING_CITATION, "claim", claim=nid,
                                       detail="factual claim carries no citation"))
        if cited_count < total:
            defects.append(_defect(COVERAGE_PARTIAL, "record",
                                   detail=f"{cited_count} of {total} factual claims are cited"))
    return defects, total, cited_count


def _sort_defects(defects):
    return sorted(defects, key=lambda d: (d["code"], d["claim"] or "", d["citation"] or "", d["detail"]))


def verify(record, registry):
    """Check one supplied writer record against the attestation registry.

    Returns the deterministic verification report with machine-readable defect
    codes, or raises InvalidRecord with the first structural refusal reason.
    Pure function: no I/O, no model, no authority granted.
    """
    rid, writer_family, raw_claims, raw_citations = _parse_envelope(record)
    claims = _parse_claims(raw_claims)
    citations = _parse_citations(raw_citations, claims)
    attested = _parse_registry(registry)
    defects = _citation_defects(citations, attested, writer_family)
    coverage, factual_total, cited_total = _coverage_defects(claims, citations)
    defects.extend(coverage)
    defects = _sort_defects(defects)
    flagged = {d["citation"] for d in defects if d["citation"] is not None}
    return {
        "status": VERIFIED if not defects else REJECTED,
        "record": rid,
        "writer_family": writer_family,
        "factual_claims": factual_total,
        "cited_factual_claims": cited_total,
        "coverage_complete": cited_total == factual_total,
        "defects": defects,
        "verified_citations": sorted(nid for nid in citations if nid not in flagged),
        "authority_granted": False,
    }
