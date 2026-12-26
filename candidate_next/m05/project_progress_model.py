"""B22 — M05 project progress screen model (DEV_CANDIDATE_ONLY).

Pure, deterministic, standard-library-only view model that groups the current
project roadmap by exact unique milestone ID and the observed evidence status
of authoritative receipts. No runtime, no I/O, no network, no secrets.

Contract (negative acceptance, B46-M05-PROJECT-PROGRESS):
- Group roadmap state by exact unique milestone ID and observed evidence
  status: design, local_test, received_scope, qualified, deployed.
- Show counts and blockers; timeline built from receipts only.
- Explicit unknown total; never fabricate a percentage from test counts or
  duplicate receipts. Percentage (evidence coverage) is computed only from
  unique milestones, and only when nothing is unknown and access is current.
- Current project access and matching revision are required; on revoke or
  stale/missing revision the projection is redacted (no milestone content).
- Distinct voices: this screen aggregates under voice "B22"; every entry
  derived from a receipt is a receipt projection tagged voice "B21".
  The two voices are never conflated in one record.

Source refs: PRODUCT:F20, PRODUCT:F21, PRODUCT:F30, INT:INT07.
Consumers: M05 UI (screen), M03 definitive queue (counts), M06 independent.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, List, Mapping, Sequence

SCREEN_VOICE = "B22"
RECEIPT_VOICE = "B21"

# Ordered observed evidence statuses (lowest -> highest observed progress).
EVIDENCE_STATUSES: Sequence[str] = (
    "design",
    "local_test",
    "received_scope",
    "qualified",
    "deployed",
)
_STATUS_RANK = {name: i for i, name in enumerate(EVIDENCE_STATUSES)}

# Milestone status when no valid observed evidence exists for it.
UNKNOWN = "unknown"

# Terminal projection states.
STATE_OK = "OK"
STATE_REDACTED_REVOKED = "REDACTED_ACCESS_REVOKED"
STATE_REDACTED_STALE = "REDACTED_STALE_OR_MISSING_REVISION"


class ModelInputError(ValueError):
    """Raised for structurally unusable input (not for honest unknowns)."""


def _canonical_fingerprint(record: Mapping[str, Any]) -> str:
    payload = json.dumps(record, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _redacted(reason: str, revision_ok: bool) -> Dict[str, Any]:
    """Redacted projection: carries no milestone, blocker or receipt content."""
    return {
        "voice": SCREEN_VOICE,
        "state": STATE_REDACTED_REVOKED if reason == "revoked" else STATE_REDACTED_STALE,
        "reason": reason,
        "redacted": True,
        "revision_ok": revision_ok,
        "milestones": [],
        "status_counts": {},
        "blockers": [],
        "timeline": [],
        "undated": [],
        "unknown_total": None,
        "total_milestones": None,
        "percent_complete": None,
        "percent_basis": None,
    }


def build_project_progress(
    access: Mapping[str, Any],
    roadmap: Sequence[Mapping[str, Any]],
    receipts: Sequence[Mapping[str, Any]],
) -> Dict[str, Any]:
    """Build the B22 project progress screen from authoritative inputs.

    Parameters
    ----------
    access:
        {"revoked": bool, "revision": str|None, "required_revision": str|None}
        Current access AND an exact revision match are required; otherwise the
        whole projection is redacted (no project data is disclosed).
    roadmap:
        Unique milestone records: {"milestone_id": str, "depends_on": [str] (optional)}.
        Duplicate milestone IDs in the roadmap are a data defect: they are
        counted once and flagged as a blocker, never summed.
    receipts:
        Authoritative receipt records: {"receipt_id": str, "milestone_id": str,
        "status": one of EVIDENCE_STATUSES, "ts": optional ISO-8601 str,
        "detail": optional str}. Each receipt is one observed evidence fact.
    """
    if not isinstance(access, Mapping):
        raise ModelInputError("access must be a mapping")
    for name, seq in (("roadmap", roadmap), ("receipts", receipts)):
        if not isinstance(seq, Sequence) or isinstance(seq, (str, bytes)):
            raise ModelInputError(f"{name} must be a sequence of mappings")

    revoked = bool(access.get("revoked"))
    revision = access.get("revision")
    required_revision = access.get("required_revision")
    revision_ok = (
        isinstance(revision, str)
        and isinstance(required_revision, str)
        and revision == required_revision
        and revision != ""
    )
    if revoked:
        return _redacted("revoked", revision_ok)
    if not revision_ok:
        return _redacted("stale_or_missing_revision", False)

    # ---- Roadmap: exact unique milestone IDs ------------------------------
    milestone_order: List[str] = []
    duplicate_milestones: List[str] = []
    dependencies: Dict[str, List[str]] = {}
    blockers: List[Dict[str, Any]] = []

    for item in roadmap:
        if not isinstance(item, Mapping):
            raise ModelInputError("roadmap items must be mappings")
        mid = item.get("milestone_id")
        if not isinstance(mid, str) or not mid:
            raise ModelInputError("roadmap item missing milestone_id")
        if mid in dependencies:
            if mid not in duplicate_milestones:
                duplicate_milestones.append(mid)
                blockers.append({
                    "milestone_id": mid,
                    "kind": "duplicate_roadmap_entry",
                    "voice": SCREEN_VOICE,
                    "note": "milestone counted once; duplicates never summed",
                })
            continue
        dependencies[mid] = [
            d for d in item.get("depends_on", ()) if isinstance(d, str) and d
        ]
        milestone_order.append(mid)

    # ---- Receipts: dedupe, validate, group --------------------------------
    seen_receipts: Dict[str, Mapping[str, Any]] = {}
    duplicate_receipts = 0
    conflicting_receipts: List[Dict[str, Any]] = []
    malformed: List[Dict[str, Any]] = []
    orphan_receipts: List[Dict[str, Any]] = []
    observed: Dict[str, Dict[str, int]] = {mid: {} for mid in dependencies}

    for receipt in receipts:
        if not isinstance(receipt, Mapping):
            raise ModelInputError("receipts must be mappings")
        rid = receipt.get("receipt_id")
        mid = receipt.get("milestone_id")
        status = receipt.get("status")
        if not isinstance(rid, str) or not rid or not isinstance(mid, str) or not mid:
            malformed.append({"receipt_id": rid, "milestone_id": mid,
                              "reason": "missing_receipt_or_milestone_id"})
            continue
        if status not in _STATUS_RANK:
            malformed.append({"receipt_id": rid, "milestone_id": mid,
                              "reason": "unobserved_status"})
            continue

        previous = seen_receipts.get(rid)
        if previous is not None:
            duplicate_receipts += 1
            if _canonical_fingerprint(previous) != _canonical_fingerprint(receipt):
                conflicting_receipts.append({"receipt_id": rid, "milestone_id": mid})
            continue  # exact duplicates are inert; never counted twice
        seen_receipts[rid] = receipt

        if mid not in observed:
            orphan_receipts.append({"receipt_id": rid, "milestone_id": mid,
                                    "voice": RECEIPT_VOICE})
            continue
        observed[mid][status] = observed[mid].get(status, 0) + 1

    # ---- Milestone resolution ---------------------------------------------
    milestones: List[Dict[str, Any]] = []
    status_counts: Dict[str, int] = {name: 0 for name in EVIDENCE_STATUSES}
    unknown_total = 0
    for mid in milestone_order:
        statuses = observed[mid]
        conflict = any(
            c["milestone_id"] == mid for c in conflicting_receipts
        )
        # A dependency that exists but is itself unresolved is flagged in the
        # second pass below, using the resolved status map.
        if conflict or not statuses:
            resolved = UNKNOWN
            unknown_total += 1
            if conflict:
                blockers.append({
                    "milestone_id": mid,
                    "kind": "conflicting_duplicate_receipt",
                    "voice": SCREEN_VOICE,
                    "note": "same receipt_id with divergent content; milestone is unknown",
                })
        else:
            resolved = max(statuses, key=lambda s: _STATUS_RANK[s])
            status_counts[resolved] += 1
        milestones.append({
            "milestone_id": mid,
            "status": resolved,
            "observed_statuses": sorted(statuses, key=lambda s: _STATUS_RANK[s]),
            "depends_on": sorted(dependencies[mid]),
            "unknown_dependencies": sorted(
                d for d in dependencies[mid] if d not in dependencies
            ),
            "voice": SCREEN_VOICE,
        })

    # Second pass: dependency unknown-ness (dependency not yet resolved).
    resolved_by_id = {m["milestone_id"]: m["status"] for m in milestones}
    dependency_unknown_total = 0
    for milestone in milestones:
        unmet = sorted(
            d for d in milestone["depends_on"]
            if resolved_by_id.get(d) in (None, UNKNOWN)
        )
        milestone["unknown_dependencies"] = unmet
        if unmet:
            dependency_unknown_total += len(unmet)
            if milestone["status"] != UNKNOWN:
                blockers.append({
                    "milestone_id": milestone["milestone_id"],
                    "kind": "dependency_unknown",
                    "voice": SCREEN_VOICE,
                    "note": "dependency absent or unresolved: " + ",".join(unmet),
                })

    for record in malformed:
        blockers.append({
            "milestone_id": record.get("milestone_id"),
            "kind": "malformed_receipt",
            "voice": SCREEN_VOICE,
            "note": record["reason"],
        })
    for record in orphan_receipts:
        blockers.append({
            "milestone_id": record["milestone_id"],
            "kind": "orphan_receipt",
            "voice": SCREEN_VOICE,
            "note": "receipt references milestone absent from roadmap: "
                    + record["receipt_id"],
        })

    # ---- Timeline from receipts only (voice B21) ---------------------------
    # Only receipts attached to roadmap milestones enter the project timeline;
    # orphan receipts are surfaced as blockers, never projected as progress.
    dated: List[Dict[str, Any]] = []
    undated: List[Dict[str, Any]] = []
    for rid, receipt in seen_receipts.items():
        if receipt.get("milestone_id") not in observed:
            continue
        entry = {
            "ts": receipt.get("ts"),
            "receipt_id": rid,
            "milestone_id": receipt.get("milestone_id"),
            "status": receipt.get("status"),
            "voice": RECEIPT_VOICE,
        }
        if isinstance(entry["ts"], str) and _looks_iso(entry["ts"]):
            dated.append(entry)
        else:
            entry["ts"] = None
            undated.append(entry)
    dated.sort(key=lambda e: (e["ts"], e["receipt_id"]))
    undated.sort(key=lambda e: e["receipt_id"])

    # ---- Percentage: unique milestones only, and only when nothing unknown -
    total = len(milestone_order)
    nothing_unknown = (
        unknown_total == 0
        and dependency_unknown_total == 0
        and not conflicting_receipts
        and not duplicate_milestones
        and not malformed
        and not orphan_receipts
        and total > 0
    )
    if nothing_unknown:
        evidence_backed = sum(
            1 for m in milestones if m["status"] != UNKNOWN
        )
        percent_complete = round(100.0 * evidence_backed / total, 2)
        percent_basis = "unique_milestones_with_observed_evidence"
    else:
        percent_complete = None
        percent_basis = None

    blockers.sort(key=lambda b: (b["milestone_id"] or "", b["kind"]))
    return {
        "voice": SCREEN_VOICE,
        "state": STATE_OK,
        "redacted": False,
        "revision_ok": True,
        "milestones": milestones,
        "status_counts": status_counts,
        "blockers": blockers,
        "timeline": dated,
        "undated": undated,
        "duplicate_receipts_ignored": duplicate_receipts,
        "unknown_total": unknown_total,
        "unknown_dependencies_total": dependency_unknown_total,
        "total_milestones": total,
        "percent_complete": percent_complete,
        "percent_basis": percent_basis,
    }


def _looks_iso(ts: str) -> bool:
    return len(ts) >= 8 and ts[4] == "-" and ts[7] == "-"
