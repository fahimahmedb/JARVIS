"""Gate one F19 surveillance diff through correction verification and abstention.

F19 watches a page, price or publication and emits one diff per observed
change.  This adapter decides whether one such diff may become an actionable
alert.  It composes the two existing M02 components without weakening either:

  * ``v27_external_correction_verifier.verify`` must return ``RECORD_VERIFIED``
    for the writer's correction about the diff, so stale revisions, fabricated
    digests, unattested sources, self-graded reviews and partial coverage are
    all rejected before any alert exists; and
  * ``v27_adaptive_abstention_rubric.evaluate_candidate_answer`` must return
    ``ANSWER`` or ``QUALIFIED_ANSWER``, so missing, expired, conflicting or
    ungrounded support, and confidence above justified support, abstain.

Statuses (report["status"], fail-closed; only ACTIONABLE is actionable):

  ACTIONABLE    correction verified AND rubric answered (or qualified)
  SIGNAL_ONLY   correction verified but the rubric abstained: the diff is
                kept as a limited, traceable signal with reason codes
  SUPPRESSED    the correction did not verify (defect codes or the first
                structural refusal reason) or its support failed rubric
                validation; never actionable
  DUPLICATE     the alert id was already evaluated; F19 forbids duplicate
                alerts, so no new signal is emitted and no gate re-runs

Every report carries a deterministic sha256 ``trace_id`` over status, alert,
target and reasons, so a suppressed or limited signal stays auditable without
copying source content.  ``external_effects`` is fixed at zero for every
status: this gate cannot create Owner pressure, purchases or reservations, and
``authority_granted`` is always False.  An alert envelope is admitted only with
exactly its five keys, so an injected ``actionable``/``purchase``/
``owner_pressure`` field inside the alert is refused as MALFORMED_ALERT rather
than read.

Pure standard library, no I/O, no network, no model, no production mutation.
Scope: local DEV candidate component for M02; not a product qualification.
"""
from __future__ import annotations

import hashlib
import json
import math
import re

try:  # discover puts this directory on sys.path
    import v27_external_correction_verifier as _verifier
    import v27_adaptive_abstention_rubric as _rubric
except ImportError:  # imported as part of the candidate_next.m02 package
    from candidate_next.m02 import v27_external_correction_verifier as _verifier
    from candidate_next.m02 import v27_adaptive_abstention_rubric as _rubric

ACTIONABLE = "ACTIONABLE"
SIGNAL_ONLY = "SIGNAL_ONLY"
SUPPRESSED = "SUPPRESSED"
DUPLICATE = "DUPLICATE"

MAX_SEEN_ALERTS = 4096

_NO_EFFECTS = {"owner_pressure": False, "purchase": False, "reservation": False}
_CORRECTION_NOT_RUN = {"admitted": None, "verdict": None, "reject_reason": None,
                       "defect_codes": [], "verified_citations": []}

_REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,95}\Z")
_ALERT_KEYS = frozenset({"alert", "target", "confidence", "evidence_coverage", "evidence"})
_EVIDENCE_KEYS = frozenset({"source_id"})
_EVIDENCE_OPTIONAL = frozenset({"status", "critical", "contradicts", "supports_answer"})


class GateError(ValueError):
    """Refused alert admission; .reason names the first deterministic failure."""

    def __init__(self, reason, detail=""):
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


def _identifier(value):
    return type(value) is str and _REF.fullmatch(value) is not None


def _probability(name, value):
    if type(value) not in (int, float):
        raise GateError("MALFORMED_ALERT", f"{name} must be an int or float probability")
    if type(value) is float and not math.isfinite(value):
        raise GateError("MALFORMED_ALERT", f"{name} must be finite")
    if value < 0 or value > 1:
        raise GateError("MALFORMED_ALERT", f"{name} must be between 0 and 1 inclusive")


def _parse_evidence(raw):
    if type(raw) is not list or len(raw) > _rubric.MAX_EVIDENCE_ITEMS:
        raise GateError("MALFORMED_ALERT",
                        f"evidence must be a list of at most {_rubric.MAX_EVIDENCE_ITEMS} entries")
    seen = set()
    for item in raw:
        if (type(item) is not dict or not (_EVIDENCE_KEYS <= set(item))
                or not set(item) <= _EVIDENCE_KEYS | _EVIDENCE_OPTIONAL):
            raise GateError("MALFORMED_ALERT",
                            "evidence entries must be objects keyed by source_id plus optional"
                            " status, critical, contradicts, supports_answer")
        source_id = item["source_id"]
        if not _identifier(source_id):
            raise GateError("MALFORMED_ALERT", "evidence source_id must be an identifier")
        if source_id in seen:
            raise GateError("MALFORMED_ALERT", f"duplicate evidence source_id {source_id}")
        seen.add(source_id)
    return raw


def _parse_alert(alert):
    if type(alert) is not dict or set(alert) != _ALERT_KEYS:
        raise GateError("MALFORMED_ALERT",
                        "alert keys must be exactly alert, target, confidence,"
                        " evidence_coverage, evidence")
    if not _identifier(alert["alert"]):
        raise GateError("MALFORMED_ALERT", "alert must be an identifier")
    if not _identifier(alert["target"]):
        raise GateError("MALFORMED_ALERT", "target must be an identifier")
    _probability("confidence", alert["confidence"])
    _probability("evidence_coverage", alert["evidence_coverage"])
    evidence = _parse_evidence(alert["evidence"])
    return alert["alert"], alert["target"], alert["confidence"], alert["evidence_coverage"], evidence


def _parse_seen(raw):
    if type(raw) not in (list, tuple, set, frozenset) or len(raw) > MAX_SEEN_ALERTS:
        raise GateError("MALFORMED_ALERT",
                        f"seen_alert_ids must be a list of at most {MAX_SEEN_ALERTS} identifiers")
    seen = set()
    for value in raw:
        if not _identifier(value):
            raise GateError("MALFORMED_ALERT", "seen_alert_ids must contain identifiers")
        seen.add(value)
    return seen


def _verify_correction(correction_record, registry):
    """Correction summary; structural refusals become data, never an exception."""
    try:
        report = _verifier.verify(correction_record, registry)
    except _verifier.InvalidRecord as exc:
        return {"admitted": False, "verdict": None, "reject_reason": exc.reason,
                "defect_codes": [], "verified_citations": []}
    return {"admitted": True, "verdict": report["status"], "reject_reason": None,
            "defect_codes": sorted({d["code"] for d in report["defects"]}),
            "verified_citations": list(report["verified_citations"])}


def _evaluate_support(confidence, coverage, evidence, thresholds):
    """Rubric decision, or None when the support fails rubric validation."""
    try:
        candidate = _rubric.CandidateAnswer(
            text=f"F19 diff {confidence} {coverage}",
            confidence=confidence,
            evidence_coverage=coverage,
            evidence=tuple(_rubric.EvidenceItem(**item) for item in evidence),
        )
        return _rubric.evaluate_candidate_answer(candidate, thresholds=thresholds)
    except (TypeError, ValueError):
        return None


def _trace_id(status, alert_id, target, reasons):
    payload = json.dumps([status, alert_id, target, sorted(reasons)],
                         sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _report(status, alert_id, target, reasons, correction, rubric):
    reasons = tuple(dict.fromkeys(reasons))
    return {
        "status": status,
        "alert": alert_id,
        "target": target,
        "actionable": status == ACTIONABLE,
        "new_signal": status != DUPLICATE,
        "reasons": list(reasons),
        "correction": correction,
        "rubric": rubric,
        "trace_id": _trace_id(status, alert_id, target, reasons),
        "authority_granted": False,
        "external_effects": dict(_NO_EFFECTS),
    }


def _rubric_summary(decision):
    return {"verdict": decision.verdict, "reasons": list(decision.reasons),
            "confidence": decision.confidence, "evidence_coverage": decision.evidence_coverage}


def evaluate_f19_alert(alert, correction_record, registry, *,
                       seen_alert_ids=(), thresholds=None):
    """Decide whether one F19 diff may raise an actionable alert.

    ``alert`` is the surveillance envelope (identifier, target, self-reported
    confidence and evidence coverage, and evidence features in the rubric
    vocabulary).  ``correction_record`` and ``registry`` are passed unchanged
    to the external correction verifier.  ``seen_alert_ids`` names alert ids
    already evaluated.  Malformed envelopes or seen-id lists raise GateError;
    every content problem yields a non-actionable report instead.
    Pure function: no I/O, no model, no authority granted, no external effect.
    """
    alert_id, target, confidence, coverage, evidence = _parse_alert(alert)
    seen = _parse_seen(seen_alert_ids)
    if thresholds is None:
        thresholds = _rubric.DEFAULT_THRESHOLDS
    if not isinstance(thresholds, _rubric.RubricThresholds):
        raise GateError("MALFORMED_ALERT", "thresholds must be a RubricThresholds instance")

    if alert_id in seen:
        return _report(DUPLICATE, alert_id, target, ("DUPLICATE_ALERT", "ALREADY_SEEN"),
                       dict(_CORRECTION_NOT_RUN, defect_codes=[], verified_citations=[]), None)

    correction = _verify_correction(correction_record, registry)
    if correction["verdict"] != _verifier.VERIFIED:
        reasons = []
        if correction["reject_reason"] is not None:
            reasons.append("CORRECTION_INVALID")
            reasons.append(correction["reject_reason"])
        reasons.extend(correction["defect_codes"])
        if len(reasons) == (2 if correction["reject_reason"] is not None else 0):
            reasons.append("CORRECTION_UNVERIFIED")
        return _report(SUPPRESSED, alert_id, target, reasons, correction, None)

    decision = _evaluate_support(confidence, coverage, evidence, thresholds)
    if decision is None:
        return _report(SUPPRESSED, alert_id, target,
                       ("MALFORMED_SUPPORT", "AMBIGUOUS_SUPPORT"), correction, None)
    if decision.verdict == _rubric.ABSTAIN:
        return _report(SIGNAL_ONLY, alert_id, target,
                       tuple(decision.reasons) or ("ABSTAINED",), correction, _rubric_summary(decision))
    reasons = list(decision.reasons)
    if decision.verdict == _rubric.QUALIFIED_ANSWER:
        reasons.append(_rubric.QUALIFIED_ANSWER)
    return _report(ACTIONABLE, alert_id, target, reasons, correction, _rubric_summary(decision))


def is_actionable(report):
    """True only for a gate report explicitly marked actionable (strictly typed)."""
    return type(report) is dict and report.get("actionable") is True


__all__ = [
    "ACTIONABLE",
    "DUPLICATE",
    "GateError",
    "MAX_SEEN_ALERTS",
    "SIGNAL_ONLY",
    "SUPPRESSED",
    "evaluate_f19_alert",
    "is_actionable",
]
