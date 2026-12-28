"""Dependency readback refresh: a gap report for one documentary-batch source.

``jarvis/document_batch_fixture.py::_recheck_dependency_source`` answers one
boolean for the source of a declared dependency: is the acknowledged result of
that source still current?  This candidate turns that readback into a bounded
*gap report* built from two independent sides:

* **retained reference** -- what the controller kept when the dependency source
  was acknowledged: the order's binding digests, the batch's retained source
  revision snapshot, and the ten acknowledged anchor fields
  (``BATCH_ARCHIVE_FIELDS`` = ``ANCHOR`` + archive/review digests);
* **synthetic observation** -- a fresh, read-only re-execution of the four
  checks the recheck performs (resolver binding, source revision, local archive
  receipt, review lineage) plus the applicable STOP scan, followed by the real
  ``_recheck_dependency_source`` used as ground truth.

Every gap is classified as ``ABSENCE`` (one side is missing or unobservable,
so freshness cannot be established) or ``DIVERGENCE`` (both sides are present
and disagree, so the source changed).  ``UP_TO_DATE`` requires an empty gap
set, no applicable STOP after the review lineage *and* an underlying recheck
that is itself fresh, so a modified source is never declared up to date.

Read-only by construction: no document byte is read (only stored digests,
``head()`` and event rows), no lease is claimed, no admission decision is taken
and no product qualification is claimed.  The report returns hashes, counters
and refusal codes only.
"""
from __future__ import annotations

from pathlib import Path
import sqlite3
import sys
import tempfile

# Allow this candidate to be executed directly from any working directory.
_ROOT = str(Path(__file__).resolve().parents[2])
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from jarvis.core import Refusal, _D04_REVIEW, canonical, digest
from jarvis.document_batch_fixture import BATCH_ARCHIVE_FIELDS, FixtureBatch
from jarvis.document_bundle_fixture import current, need
from jarvis.document_findings_policy import RequiresFinding
from jarvis.document_service import verify_local_archive
from jarvis.m06_review import ANCHOR
from jarvis.model import strict_json

SCHEMA = "JARVIS-M03-D04-DEPENDENCY-READBACK-REFRESH/1"
ABSENCE = "ABSENCE"
DIVERGENCE = "DIVERGENCE"
UP_TO_DATE = "UP_TO_DATE"
NOT_UP_TO_DATE = "NOT_UP_TO_DATE"

BINDING_FIELDS = ("request_digest", "envelope_sha256")
ARCHIVE_FIELDS = ("archive_sha256", "attempt_id", "review_sha256")
SUBJECT_FIELDS = tuple(ANCHOR) + ("review_sha256",)
REVISION_FIELDS = ("commit",)
CHECKS = ("binding", "revision", "archive", "subject")
_SCRATCH = Path("/tmp/opencode")

__all__ = ["SCHEMA", "ABSENCE", "DIVERGENCE", "UP_TO_DATE", "NOT_UP_TO_DATE",
           "CHECKS", "retained_reference", "observe_recheck", "gap_report", "main"]


def retained_reference(batch, task_id):
    """What the controller retained for one dependency source, or why it is absent.

    Pure batch-state read: no resolver call, no event read, no document access.
    """
    need(type(batch) is FixtureBatch and type(task_id) is str, "READBACK_BATCH_REQUIRED")
    order = batch._orders.get(task_id)
    if order is None:
        return {"present": False, "reason": "ORDER_NOT_RETAINED", "project": None,
                "binding": None, "revision": None, "anchor": None}
    binding = {field: getattr(order, field) for field in BINDING_FIELDS}
    snapshot = batch._snapshots.get(order.project)
    revision = {"commit": snapshot.commit} if snapshot is not None else None
    raw = batch._acknowledged.get(task_id)
    if raw is None:
        return {"present": False, "reason": "ACKNOWLEDGEMENT_NOT_RETAINED",
                "project": order.project, "binding": binding, "revision": revision,
                "anchor": None}
    try:
        stored = strict_json(raw)
    except Refusal:
        stored = None
    if type(stored) is not dict or any(key not in stored for key in BATCH_ARCHIVE_FIELDS):
        return {"present": False, "reason": "REFERENCE_FIELDS_MISSING",
                "project": order.project, "binding": binding, "revision": revision,
                "anchor": None}
    return {"present": True, "reason": None, "project": order.project,
            "binding": binding, "revision": revision,
            "anchor": {key: stored[key] for key in BATCH_ARCHIVE_FIELDS}}


def _observe_revision(batch, order):
    if order is None:
        return {"status": "NOT_OBSERVABLE", "reason": "ORDER_NOT_RETAINED"}
    memory = next((m for m in batch._catalog if m.project == order.project), None)
    if memory is None:
        return {"status": "ABSENT", "reason": "MEMORY_NOT_RETAINED"}
    try:
        head = memory.head()
    except Refusal as exc:
        return {"status": "ABSENT", "reason": str(exc)}
    return {"status": "OBSERVED", "commit": head}


def _observe_subject(batch, task_id):
    try:
        rows = batch._db.db.execute(
            "SELECT seq,detail FROM events WHERE task_id=? AND kind=? ORDER BY seq",
            (task_id, _D04_REVIEW)).fetchall()
    except sqlite3.Error:
        return {"status": "UNREADABLE", "reason": "EVENT_QUERY_FAILED"}
    if not rows:
        return {"status": "ABSENT", "reason": "SUBJECT_NOT_RECORDED", "count": 0}
    if len(rows) > 1:
        return {"status": "AMBIGUOUS", "reason": "SUBJECT_LINEAGE_DUPLICATED",
                "count": len(rows)}
    try:
        review = strict_json(rows[0]["detail"])
        expected, review_sha256 = review["expected"], review["review_sha256"]
        need(type(expected) is dict and all(key in expected for key in ANCHOR)
             and type(review_sha256) is str, "SUBJECT_FIELDS_MISSING")
    except (Refusal, KeyError, TypeError):
        return {"status": "UNREADABLE", "reason": "SUBJECT_EVENT_INVALID", "count": 1}
    return {"status": "OBSERVED", "count": 1, "seq": rows[0]["seq"],
            "expected": {key: expected[key] for key in ANCHOR},
            "review_sha256": review_sha256}


def _observe_stops(batch, order, subject):
    if subject.get("status") != "OBSERVED":
        return {"status": "NOT_OBSERVABLE", "reason": "SUBJECT_NOT_OBSERVED"}
    try:
        rows = batch._db.db.execute(
            "SELECT seq,detail FROM events WHERE kind='STOP' AND seq>?",
            (subject["seq"],)).fetchall()
        applicable = []
        for row in rows:
            project = strict_json(row["detail"])["project"]
            if project in (None, order.project):
                applicable.append({"seq": row["seq"], "project": project})
    except (sqlite3.Error, Refusal, KeyError, TypeError, ValueError):
        return {"status": "UNREADABLE", "reason": "STOP_EVENT_INVALID"}
    return {"status": "OBSERVED", "scanned": len(rows), "applicable": applicable}


def observe_recheck(batch, task_id):
    """Synthetic, read-only observation of the recheck's four checks plus STOP.

    Mirrors ``_recheck_dependency_source`` step by step but records *why* a step
    could not be observed instead of collapsing everything into one boolean.
    """
    need(type(batch) is FixtureBatch and type(task_id) is str, "READBACK_BATCH_REQUIRED")
    order = batch._orders.get(task_id)
    observation = {"resolver": {"status": "NOT_OBSERVABLE", "reason": "ORDER_NOT_RETAINED"},
                   "revision": _observe_revision(batch, order),
                   "archive": {"status": "NOT_OBSERVABLE", "reason": "ORDER_NOT_RETAINED"},
                   "subject": {"status": "NOT_OBSERVABLE", "reason": "ORDER_NOT_RETAINED"},
                   "stops": {"status": "NOT_OBSERVABLE", "reason": "ORDER_NOT_RETAINED"}}
    if order is None:
        return observation
    try:
        auth = current(order.resolve, order.project, task_id)
    except Refusal as exc:
        observation["resolver"] = {"status": "ABSENT", "reason": str(exc)}
    else:
        observation["resolver"] = {"status": "OBSERVED",
                                   "request_digest": digest(auth.request),
                                   "envelope_sha256": digest(auth.envelope)}
    try:
        receipt = verify_local_archive(batch._db, task_id)
    except Refusal as exc:
        observation["archive"] = {"status": "ABSENT", "reason": str(exc)}
    else:
        observation["archive"] = {"status": "OBSERVED",
                                 **{key: receipt[key] for key in ARCHIVE_FIELDS}}
    observation["subject"] = _observe_subject(batch, task_id)
    observation["stops"] = _observe_stops(batch, order, observation["subject"])
    return observation


def _gap(check, kind, side, reason, reference=None, observed=None, fields=()):
    return {"check": check, "kind": kind, "side": side, "reason": reason,
            "fields": list(fields), "reference": reference, "observed": observed}


def _compare(check, reference, observed, fields, reasons):
    """One gap per check: absence wins over silence, divergence needs both sides.

    Whichever side exists is always carried into the gap, so the report shows
    the surviving evidence instead of only naming the missing one.
    """
    if reference is None and observed is None:
        return _gap(check, ABSENCE, "both", "REFERENCE_AND_OBSERVATION_ABSENT")
    if reference is None:
        return _gap(check, ABSENCE, "reference", reasons["reference"], observed=observed)
    if observed is None:
        return _gap(check, ABSENCE, "observation", reasons["observation"], reference=reference)
    changed = [field for field in fields if reference.get(field) != observed.get(field)]
    if not changed:
        return None
    return _gap(check, DIVERGENCE, "both", reasons["divergence"],
                reference={field: reference[field] for field in changed},
                observed={field: observed[field] for field in changed}, fields=changed)


def _run_recheck(batch, task_id):
    """Ground truth: the real ``_recheck_dependency_source``, outcome recorded.

    A refusal or a missing retained reference is an *unavailable* recheck, never
    a fresh one.  Unexpected programming errors still propagate.
    """
    try:
        outcome = batch._recheck_dependency_source(task_id)
    except Refusal as exc:
        return {"performed": True, "outcome": "REFUSED", "refusal": str(exc)}
    except KeyError:
        return {"performed": True, "outcome": "REFERENCE_ABSENT",
                "refusal": "ACKNOWLEDGEMENT_NOT_RETAINED"}
    except (sqlite3.Error, OSError):
        return {"performed": True, "outcome": "UNOBSERVABLE", "refusal": "OBSERVATION_FAILED"}
    except (AttributeError, TypeError, ValueError, IndexError, StopIteration):
        return {"performed": True, "outcome": "UNOBSERVABLE", "refusal": "OBSERVATION_INVALID"}
    if type(outcome) is not bool:
        return {"performed": True, "outcome": "UNOBSERVABLE", "refusal": "OBSERVATION_INVALID"}
    return {"performed": True, "outcome": "FRESH" if outcome else "STALE", "refusal": None}


def _dependents(batch, task_id):
    """Declared input edges only; nothing here admits, withholds or dispatches."""
    return sorted(other for other in batch._orders
                  if any(edge.source_task_id == task_id
                         for edge in batch._requirements.inputs(other)))


def gap_report(batch, task_id):
    """Gap report between the retained dependency reference and a fresh readback.

    Returns a canonicalisable dict: verdicts are freshness observations only
    (``UP_TO_DATE`` / ``NOT_UP_TO_DATE``), never an admission decision.
    """
    need(type(batch) is FixtureBatch and type(task_id) is str, "READBACK_BATCH_REQUIRED")
    reference = retained_reference(batch, task_id)
    observation = observe_recheck(batch, task_id)
    order = batch._orders.get(task_id)
    anchor = reference["anchor"]
    reference_subject = (None if anchor is None else
                         dict({key: anchor[key] for key in ANCHOR},
                              review_sha256=anchor["review_sha256"]))
    resolver = observation["resolver"]
    revision = observation["revision"]
    archive = observation["archive"]
    subject = observation["subject"]
    observed_binding = ({key: resolver[key] for key in BINDING_FIELDS}
                        if resolver.get("status") == "OBSERVED" else None)
    observed_revision = ({"commit": revision["commit"]}
                         if revision.get("status") == "OBSERVED" else None)
    observed_archive = ({key: archive[key] for key in ARCHIVE_FIELDS}
                       if archive.get("status") == "OBSERVED" else None)
    observed_subject = (None if subject.get("status") != "OBSERVED" else
                         dict(subject["expected"], review_sha256=subject["review_sha256"]))
    reference_reason = reference["reason"]
    reasons = {
        "binding": {"reference": reference_reason or "ORDER_NOT_RETAINED",
                    "observation": resolver.get("reason") or "RESOLVER_NOT_OBSERVED",
                    "divergence": "SOURCE_BINDING_CHANGED"},
        "revision": {"reference": reference_reason or "REVISION_REFERENCE_NOT_RETAINED",
                     "observation": revision.get("reason") or "REVISION_NOT_OBSERVED",
                     "divergence": "SOURCE_REVISION_CHANGED"},
        "archive": {"reference": reference_reason or "REFERENCE_UNAVAILABLE",
                    "observation": archive.get("reason") or "ARCHIVE_NOT_OBSERVED",
                    "divergence": "ARCHIVE_ANCHOR_DIVERGED"},
        "subject": {"reference": reference_reason or "REFERENCE_UNAVAILABLE",
                    "observation": subject.get("reason") or "SUBJECT_NOT_OBSERVED",
                    "divergence": "SUBJECT_LINEAGE_CHANGED"},
    }
    sides = {"binding": (reference["binding"], observed_binding, BINDING_FIELDS),
             "revision": (reference["revision"], observed_revision, REVISION_FIELDS),
             "archive": (None if anchor is None else {key: anchor[key] for key in ARCHIVE_FIELDS},
                         observed_archive, ARCHIVE_FIELDS),
             "subject": (reference_subject, observed_subject, SUBJECT_FIELDS)}
    gaps = []
    for check in CHECKS:
        if check == "subject" and subject.get("status") == "AMBIGUOUS" and reference_subject is not None:
            # One retained subject versus several recorded ones: both sides exist.
            gap = _gap("subject", DIVERGENCE, "observation", "SUBJECT_LINEAGE_DUPLICATED",
                       reference={"review_event_count": 1},
                       observed={"review_event_count": subject["count"]})
        else:
            ref, obs, fields = sides[check]
            gap = _compare(check, ref, obs, fields, reasons[check])
        if gap is not None:
            gaps.append(gap)
    stops = observation["stops"]
    revocations = (list(stops.get("applicable", []))
                   if stops.get("status") == "OBSERVED" else [])
    divergence = next((g for g in gaps if g["kind"] == DIVERGENCE), None)
    absence = next((g for g in gaps if g["kind"] == ABSENCE), None)
    if divergence is not None:
        gap_verdict, freshness, reason = NOT_UP_TO_DATE, "STALE", divergence["reason"]
    elif absence is not None:
        gap_verdict, freshness, reason = NOT_UP_TO_DATE, "UNDETERMINED", absence["reason"]
    elif revocations:
        gap_verdict, freshness, reason = NOT_UP_TO_DATE, "STALE", "STOP_AFTER_SUBJECT"
    else:
        gap_verdict, freshness, reason = UP_TO_DATE, "CURRENT", "NO_GAP"
    recheck = _run_recheck(batch, task_id)
    clean, fresh = gap_verdict == UP_TO_DATE, recheck["outcome"] == "FRESH"
    verdict = UP_TO_DATE if (clean and fresh) else NOT_UP_TO_DATE
    downgraded = clean and not fresh
    if downgraded:
        freshness, reason = "UNDETERMINED", "RECHECK_NOT_FRESH"
    return {
        "schema": SCHEMA,
        "project": reference["project"],
        "task_id": task_id,
        "checks": list(CHECKS),
        "reference": reference,
        "observation": observation,
        "gaps": gaps,
        "summary": {"gaps": len(gaps),
                    "absence": sum(1 for g in gaps if g["kind"] == ABSENCE),
                    "divergence": sum(1 for g in gaps if g["kind"] == DIVERGENCE),
                    "revocations": len(revocations)},
        "revocations": revocations,
        "recheck": recheck,
        "gap_verdict": gap_verdict,
        "verdict": verdict,
        "freshness": freshness,
        "reason": reason,
        "agreement": clean == fresh,
        "downgraded": downgraded,
        "dependents": _dependents(batch, task_id),
        "authority_granted": False,
        "live_mission_finish": "NOT_EXECUTED",
        "admission": "NOT_CONSULTED",
        "document_access": "NONE",
    }


def main(argv=None):
    """Acknowledge one synthetic dependency source and print its gap report."""
    from tools.m03_autonomy_dev import Scenario

    directory = tempfile.TemporaryDirectory(
        prefix="jarvis-m03-readback-", dir=str(_SCRATCH) if _SCRATCH.is_dir() else None)
    try:
        scenario = Scenario(Path(directory.name))
        with scenario.store:
            edge = RequiresFinding(scenario.orders[0].task_id,
                                   scenario.orders[1].task_id, "confirmed")
            batch = FixtureBatch(scenario.supervisor, tuple(scenario.orders),
                                 requirements=(edge,))
            result = batch.advance(limit=1)
            task_id = result["steps"][0]["task_id"]
            report = gap_report(batch, task_id)
    finally:
        directory.cleanup()
    print(canonical(report))
    return report


if __name__ == "__main__":
    main()
