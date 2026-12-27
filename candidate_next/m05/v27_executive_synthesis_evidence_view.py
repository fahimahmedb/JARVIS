"""M05 DEV candidate (V27) - evidence-bound executive synthesis (PRODUCT:F05).

Project writer claims into a small, UI-independent executive view.  A claim is
summarized only when both of the following caller-supplied upstream artifacts
are present and internally consistent:

* M02 correction evidence: the original correction record and the report from
  ``v27_external_correction_verifier.verify``.  The record must cover this
  exact claim with at least one citation listed as verified by the report.
* M01 context evidence: a report from
  ``v27_context_budget_frontier.evaluate_frontier``, the frontier configuration
  relevant to the claim, its source reference and its observation time.  The
  frontier digest is recomputed and freshness is judged against an explicit
  ``now``; this module never reads a wall clock.

Unsupported claims are retained in a separate section with stable reason codes;
they are never silently promoted or dropped.  In particular, stale context
budget evidence is not labelled current and cannot support a summary.  Output
ordering, source references, full citation revisions/digests and the view digest
are deterministic under replay and input reordering.

This is a projector, not another correction verifier or frontier evaluator.  It
does not fetch sources, establish their truth, run a model, render HTML, mutate
production or grant authority.  The upstream artifacts remain the evidence of
those operations.  Pure standard library, no I/O and no external effects.
"""
from __future__ import annotations

import hashlib
import json
import math
import re

SCHEMA = "jarvis.m05.executive_synthesis_evidence_view/1"
PRODUCT_REF = "PRODUCT:F05"
CONTEXT_SCHEMA = "jarvis.m01.context_budget_frontier/1"

STATUS_READY = "READY"
STATUS_PARTIAL = "PARTIAL"
STATUS_UNSUPPORTED = "UNSUPPORTED"
STATUS_EMPTY = "EMPTY"

CORRECTION_VERIFIED = "RECORD_VERIFIED"
CONTEXT_ADMISSIBLE = "ADMISSIBLE"

MISSING_CORRECTION_EVIDENCE = "MISSING_CORRECTION_EVIDENCE"
MALFORMED_CORRECTION_EVIDENCE = "MALFORMED_CORRECTION_EVIDENCE"
CORRECTION_NOT_VERIFIED = "CORRECTION_NOT_VERIFIED"
CORRECTION_RECORD_MISMATCH = "CORRECTION_RECORD_MISMATCH"
CORRECTION_CLAIM_NOT_COVERED = "CORRECTION_CLAIM_NOT_COVERED"
CORRECTION_CITATION_MISSING = "CORRECTION_CITATION_MISSING"
MISSING_CONTEXT_EVIDENCE = "MISSING_CONTEXT_EVIDENCE"
MALFORMED_CONTEXT_EVIDENCE = "MALFORMED_CONTEXT_EVIDENCE"
CONTEXT_NOT_ADMISSIBLE = "CONTEXT_NOT_ADMISSIBLE"
CONTEXT_DIGEST_MISMATCH = "CONTEXT_DIGEST_MISMATCH"
CONTEXT_CONFIG_NOT_ON_FRONTIER = "CONTEXT_CONFIG_NOT_ON_FRONTIER"
CONTEXT_TIMESTAMP_MISSING = "CONTEXT_TIMESTAMP_MISSING"
CONTEXT_TIMESTAMP_IN_FUTURE = "CONTEXT_TIMESTAMP_IN_FUTURE"
STALE_CONTEXT_EVIDENCE = "STALE_CONTEXT_EVIDENCE"

INPUT_INVALID = "INPUT_INVALID"
DUPLICATE_CLAIM_ID = "DUPLICATE_CLAIM_ID"

DEFAULT_CONTEXT_MAX_AGE_SECONDS = 86400
MAX_CLAIMS = 64
MAX_TEXT = 1000
MAX_SOURCE_REF = 256
UNIT_BOUND = 2 ** 53 - 1

IDENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,95}\Z")
SHA256 = re.compile(r"[0-9a-f]{64}\Z")
CLAIM_KEYS = frozenset({"claim_id", "text", "correction", "context"})
CORRECTION_KEYS = frozenset({"source_ref", "record", "report"})
CONTEXT_KEYS = frozenset({"source_ref", "observed_at", "config_id", "report"})
FRONTIER_FIELDS = (
    "rank", "config_id", "context_tokens", "quality_score", "peak_ram_mib",
    "latency_ms", "memory_headroom_mib",
)


class ViewInputError(ValueError):
    """Structural refusal of the view request itself."""

    def __init__(self, reason, detail=""):
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


class _EvidenceProblem(Exception):
    """One claim-local evidence failure; never aborts unrelated claims."""

    def __init__(self, code, detail):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


def canonical(value):
    """Canonical JSON used for stable replay and digest computation."""
    return json.dumps(
        value, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
        allow_nan=False,
    )


def _digest(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def _identifier(value):
    return type(value) is str and IDENT.fullmatch(value) is not None


def _epoch(value):
    return type(value) is int and 0 <= value <= UNIT_BOUND


def _source_ref(value, malformed_code):
    if (type(value) is not str or not 1 <= len(value) <= MAX_SOURCE_REF
            or any(ord(ch) < 32 or ord(ch) == 127 for ch in value)):
        raise _EvidenceProblem(malformed_code, "source_ref must be bounded single-line text")
    return value


def _validate_request(claims, now, max_age):
    if type(claims) is not list or len(claims) > MAX_CLAIMS:
        raise ViewInputError(INPUT_INVALID, f"claims must be a list of at most {MAX_CLAIMS} entries")
    if not _epoch(now):
        raise ViewInputError(INPUT_INVALID, "now must be an epoch-seconds integer")
    if type(max_age) is not int or not 0 <= max_age <= UNIT_BOUND:
        raise ViewInputError(INPUT_INVALID, "max_context_age_seconds must be a non-negative integer")
    seen = set()
    for claim in claims:
        if type(claim) is not dict or not {"claim_id", "text"} <= set(claim) \
                or not set(claim) <= CLAIM_KEYS:
            raise ViewInputError(INPUT_INVALID, "claim keys are claim_id, text, correction?, context?")
        claim_id = claim["claim_id"]
        if not _identifier(claim_id):
            raise ViewInputError(INPUT_INVALID, "claim_id must be an identifier")
        if claim_id in seen:
            raise ViewInputError(DUPLICATE_CLAIM_ID, claim_id)
        seen.add(claim_id)
        text = claim["text"]
        if (type(text) is not str or not 1 <= len(text) <= MAX_TEXT
                or any(ord(ch) < 32 or ord(ch) == 127 for ch in text)):
            raise ViewInputError(INPUT_INVALID, f"claim {claim_id} text must be bounded single-line text")


def _problem(code, detail):
    raise _EvidenceProblem(code, detail)


def _correction_projection(raw, claim_id):
    if raw is None:
        _problem(MISSING_CORRECTION_EVIDENCE, "no M02 correction evidence was supplied")
    if type(raw) is not dict or set(raw) != CORRECTION_KEYS:
        _problem(MALFORMED_CORRECTION_EVIDENCE, "correction keys must be source_ref, record and report")
    source_ref = _source_ref(raw["source_ref"], MALFORMED_CORRECTION_EVIDENCE)
    record, report = raw["record"], raw["report"]
    if type(record) is not dict or type(report) is not dict:
        _problem(MALFORMED_CORRECTION_EVIDENCE, "record and report must be objects")

    # A rejected or internally inconsistent report is negative evidence, not a
    # detail that a presentation layer may ignore.
    factual = record.get("claims")
    citations = record.get("citations")
    if type(factual) is not list or type(citations) is not list:
        _problem(MALFORMED_CORRECTION_EVIDENCE, "record claims and citations must be lists")
    factual_ids = [entry.get("id") for entry in factual if type(entry) is dict]
    citation_ids = [entry.get("id") for entry in citations if type(entry) is dict]
    if (len(factual_ids) != len(factual) or len(citation_ids) != len(citations)
            or any(not _identifier(value) for value in factual_ids + citation_ids)
            or any(type(entry.get("factual")) is not bool for entry in factual)
            or any(not _identifier(entry.get("claim")) for entry in citations)
            or len(set(factual_ids)) != len(factual_ids)
            or len(set(citation_ids)) != len(citation_ids)):
        _problem(MALFORMED_CORRECTION_EVIDENCE, "record identities are missing, invalid or duplicated")
    verified = report.get("verified_citations")
    factual_by_id = {entry["id"]: entry for entry in factual}
    factual_total = sum(entry["factual"] is True for entry in factual)
    cited_total = len({entry["claim"] for entry in citations
                       if entry["claim"] in factual_by_id
                       and factual_by_id[entry["claim"]]["factual"] is True})
    if (report.get("status") != CORRECTION_VERIFIED
            or report.get("defects") != []
            or report.get("coverage_complete") is not True
            or report.get("authority_granted") is not False
            or type(report.get("factual_claims")) is not int
            or type(report.get("cited_factual_claims")) is not int
            or report["factual_claims"] != factual_total
            or report["cited_factual_claims"] != cited_total
            or type(verified) is not list
            or any(type(value) is not str for value in verified)
            or len(set(verified)) != len(verified)
            or set(verified) != set(citation_ids)):
        _problem(CORRECTION_NOT_VERIFIED, "M02 report is not a complete, defect-free verification")
    if (report.get("record") != record.get("record")
            or report.get("writer_family") != record.get("writer_family")
            or not _identifier(record.get("record"))
            or not _identifier(record.get("writer_family"))):
        _problem(CORRECTION_RECORD_MISMATCH, "report is not bound to the supplied correction record")

    matches = [entry for entry in factual
               if entry.get("id") == claim_id and entry.get("factual") is True]
    if len(matches) != 1:
        _problem(CORRECTION_CLAIM_NOT_COVERED, "the correction record does not cover this factual claim")
    selected = [entry for entry in citations
                if entry.get("claim") == claim_id and entry.get("id") in verified]
    if not selected:
        _problem(CORRECTION_CITATION_MISSING, "no verified citation is attached to this claim")

    projected_citations = []
    for citation in sorted(selected, key=lambda entry: entry["id"]):
        if (not _identifier(citation.get("source"))
                or not _identifier(citation.get("revision"))
                or not _identifier(citation.get("reviewer_family"))
                or citation.get("kind") not in ("QUOTE", "PARAPHRASE")):
            _problem(MALFORMED_CORRECTION_EVIDENCE, "a selected citation has invalid source metadata")
        if citation["kind"] == "QUOTE":
            if (type(citation.get("digest")) is not str
                    or not SHA256.fullmatch(citation["digest"])
                    or citation.get("backed_by") is not None):
                _problem(MALFORMED_CORRECTION_EVIDENCE, "a QUOTE citation has invalid digest metadata")
        elif (not _identifier(citation.get("backed_by"))
                or citation.get("digest") is not None):
            _problem(MALFORMED_CORRECTION_EVIDENCE, "a PARAPHRASE citation has invalid backing metadata")
        projected_citations.append({
            "citation_id": citation["id"],
            "source": citation["source"],
            "revision": citation["revision"],
            "kind": citation["kind"],
            "reviewer_family": citation["reviewer_family"],
            "digest": citation.get("digest"),
            "backed_by": citation.get("backed_by"),
        })
    return {
        "source_ref": source_ref,
        "record": record["record"],
        "report_status": report["status"],
        "coverage_complete": True,
        "citations": projected_citations,
    }


def _finite_number(value):
    if type(value) not in {int, float}:
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _context_projection(raw, claim_id, now, max_age):
    if raw is None:
        _problem(MISSING_CONTEXT_EVIDENCE, "no M01 context budget evidence was supplied")
    if type(raw) is not dict or set(raw) != CONTEXT_KEYS:
        _problem(MALFORMED_CONTEXT_EVIDENCE, "context keys must be source_ref, observed_at, config_id and report")
    source_ref = _source_ref(raw["source_ref"], MALFORMED_CONTEXT_EVIDENCE)
    observed_at = raw["observed_at"]
    if not _epoch(observed_at):
        _problem(CONTEXT_TIMESTAMP_MISSING, "context observed_at must be an epoch-seconds integer")
    config_id = raw["config_id"]
    if not _identifier(config_id):
        _problem(MALFORMED_CONTEXT_EVIDENCE, "context config_id must be an identifier")
    report = raw["report"]
    if type(report) is not dict:
        _problem(MALFORMED_CONTEXT_EVIDENCE, "context report must be an object")
    if report.get("status") != CONTEXT_ADMISSIBLE:
        _problem(CONTEXT_NOT_ADMISSIBLE, "M01 frontier report has no admitted context configuration")
    frontier = report.get("frontier")
    counts = report.get("counts")
    if (report.get("schema") != CONTEXT_SCHEMA
            or type(report.get("ceilings")) is not dict
            or type(frontier) is not list or not frontier
            or type(counts) is not dict
            or type(counts.get("frontier")) is not int
            or counts["frontier"] != len(frontier)
            or type(report.get("frontier_sha256")) is not str
            or not SHA256.fullmatch(report["frontier_sha256"])):
        _problem(MALFORMED_CONTEXT_EVIDENCE, "context frontier report is incomplete")
    try:
        expected_digest = _digest({
            "schema": report["schema"],
            "ceilings": report["ceilings"],
            "frontier": frontier,
        })
    except (TypeError, ValueError):
        _problem(MALFORMED_CONTEXT_EVIDENCE, "context frontier is not canonically serializable")
    if report["frontier_sha256"] != expected_digest:
        _problem(CONTEXT_DIGEST_MISMATCH, "frontier_sha256 does not match the supplied frontier")

    selected = [entry for entry in frontier
                if type(entry) is dict and entry.get("config_id") == config_id]
    if len(selected) != 1:
        _problem(CONTEXT_CONFIG_NOT_ON_FRONTIER,
                 f"configuration {config_id} is absent or duplicated on the verified frontier")
    point = selected[0]
    if (any(field not in point for field in FRONTIER_FIELDS)
            or type(point["rank"]) is not int or point["rank"] < 1
            or type(point["context_tokens"]) is not int or point["context_tokens"] <= 0
            or any(not _finite_number(point[field]) for field in FRONTIER_FIELDS[3:])):
        _problem(MALFORMED_CONTEXT_EVIDENCE, f"frontier point {config_id} has invalid measurements")
    if observed_at > now:
        _problem(CONTEXT_TIMESTAMP_IN_FUTURE, "context observation is later than the executive view instant")
    age = now - observed_at
    if age > max_age:
        _problem(STALE_CONTEXT_EVIDENCE,
                 f"context evidence is {age} seconds old; freshness bound is {max_age} seconds")
    evidence = {
        "source_ref": source_ref,
        "observed_at": observed_at,
        "age_seconds": age,
        "max_age_seconds": max_age,
        "current": True,
        "frontier_sha256": report["frontier_sha256"],
    }
    evidence.update({field: point[field] for field in FRONTIER_FIELDS})
    return evidence


def build_view(claims, *, now, max_context_age_seconds=DEFAULT_CONTEXT_MAX_AGE_SECONDS):
    """Build the deterministic executive view from normalized upstream evidence.

    ``claims`` is a list of ``{claim_id, text, correction?, context?}`` objects.
    Evidence failures are claim-local and appear in ``unsupported_claims``;
    malformed request envelopes and duplicate claim identities are refused.
    """
    _validate_request(claims, now, max_context_age_seconds)
    summarized, unsupported = [], []
    for claim in sorted(claims, key=lambda entry: entry["claim_id"]):
        correction = context = None
        reasons = []
        try:
            correction = _correction_projection(claim.get("correction"), claim["claim_id"])
        except _EvidenceProblem as exc:
            reasons.append({"code": exc.code, "detail": exc.detail})
        try:
            context = _context_projection(
                claim.get("context"), claim["claim_id"], now, max_context_age_seconds,
            )
        except _EvidenceProblem as exc:
            reasons.append({"code": exc.code, "detail": exc.detail})
        if reasons:
            entry = {
                "claim_id": claim["claim_id"],
                "text": claim["text"],
                "reasons": sorted(reasons, key=lambda reason: reason["code"]),
            }
            # Preserve any valid evidence for diagnosis without presenting the
            # claim itself as supported.  Failed/stale evidence is not projected.
            if correction is not None:
                entry["correction_evidence"] = correction
            if context is not None:
                entry["context_evidence"] = context
            unsupported.append(entry)
            continue
        source_refs = sorted({correction["source_ref"], context["source_ref"]})
        summarized.append({
            "claim_id": claim["claim_id"],
            "text": claim["text"],
            "correction_evidence": correction,
            "context_evidence": context,
            "source_refs": source_refs,
        })

    submitted = len(claims)
    if not submitted:
        status = STATUS_EMPTY
    elif not unsupported:
        status = STATUS_READY
    elif not summarized:
        status = STATUS_UNSUPPORTED
    else:
        status = STATUS_PARTIAL
    body = {
        "schema": SCHEMA,
        "product_ref": PRODUCT_REF,
        "as_of": now,
        "context_max_age_seconds": max_context_age_seconds,
        "status": status,
        "counts": {
            "submitted": submitted,
            "summarized": len(summarized),
            "unsupported": len(unsupported),
        },
        "claims": summarized,
        "unsupported_claims": unsupported,
        "source_refs": sorted({ref for entry in summarized for ref in entry["source_refs"]}),
        "authority_granted": False,
    }
    return dict(body, view_sha256=_digest(body))


def export_json(view):
    """Stable serialization suitable for replay comparison or a chat read model."""
    return canonical(view)


def render_text(view):
    """Render a plain-text projection for the existing text-oriented chat UI."""
    lines = [
        f"Synthèse dirigeant F05 · état {view['status']} · instant {view['as_of']}",
        "Affirmations étayées",
    ]
    if not view["claims"]:
        lines.append("  aucune")
    for claim in view["claims"]:
        correction, context = claim["correction_evidence"], claim["context_evidence"]
        lines.append(f"  {claim['claim_id']} · {claim['text']}")
        lines.append(
            f"    correction · {correction['report_status']} · dossier {correction['record']}"
            f" · source {correction['source_ref']}"
        )
        for citation in correction["citations"]:
            binding = citation["digest"] or f"backed_by {citation['backed_by']}"
            lines.append(
                f"    citation {citation['citation_id']} · {citation['source']}"
                f"@{citation['revision']} · {binding}"
            )
        lines.append(
            f"    contexte · courant · observé {context['observed_at']}"
            f" · âge {context['age_seconds']} s · configuration {context['config_id']}"
            f" · frontière {context['frontier_sha256']} · source {context['source_ref']}"
        )
    lines.append("Affirmations non étayées")
    if not view["unsupported_claims"]:
        lines.append("  aucune")
    for claim in view["unsupported_claims"]:
        codes = ", ".join(reason["code"] for reason in claim["reasons"])
        lines.append(f"  {claim['claim_id']} · NON ÉTAYÉE · {codes} · {claim['text']}")
    return "\n".join(lines)


def project(claims, now, max_context_age_seconds=DEFAULT_CONTEXT_MAX_AGE_SECONDS):
    """Compatibility spelling matching the other M05 executive projector."""
    return build_view(
        claims, now=now, max_context_age_seconds=max_context_age_seconds,
    )
