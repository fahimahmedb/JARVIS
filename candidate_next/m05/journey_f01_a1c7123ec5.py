"""Journey F01: release-readiness gate -> evidence pack adapter.

Imports the two real modules (no copied implementations, no mocks):

* ``candidate_next/m01/v27_m01_release_readiness_gate.py`` exposes
  :func:`evaluate_release_readiness` (PRODUCT:F01 gate composition),
* ``candidate_next/m05/v27_m05_finish_evidence_pack.py`` exposes
  :func:`build` (deterministic evidence pack, fail-closed).

The minimal explicit adapter :func:`readiness_to_pack` turns a PASS readiness
report into the exact pack shape consumed by ``build`` and binds the gate's
``gate_sha256`` into every recorded check so both steps stay traceable.
Non-PASS reports never reach the pack builder: a refusal is raised first so no
partial success can be emitted.
"""
from __future__ import annotations

import hashlib
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "m01"))

from v27_m01_release_readiness_gate import (  # noqa: E402
    DECISION_PASS,
    ReadinessGateError,
    canonical,
    evaluate_release_readiness,
    gate_hash,
    is_pass,
)
from v27_m05_finish_evidence_pack import (  # noqa: E402
    REQUIRED_ITEMS,
    RESULT_PASS,
    build as build_evidence_pack,
)

JOURNEY_REFUSED = "JOURNEY_REFUSED"
JOURNEY_INVALID_REPORT = "JOURNEY_INVALID_REPORT"


def _make_receipt(criterion: str, check: str, result: str, receipt_id: str,
                  gate_sha256: str) -> tuple:
    """Deterministic receipt keyed by the SHA-256 of its canonical payload."""
    payload = {
        "criterion": criterion,
        "check": check,
        "result": result,
        "issued": f"readiness-gate:{gate_sha256}",
        "receipt_id": receipt_id,
    }
    sha = hashlib.sha256(canonical(payload).encode("utf-8")).hexdigest()
    return sha, payload


def readiness_to_pack(report: dict) -> dict:
    """Convert a PASS readiness report into a valid evidence pack for build().

    Refuses (``ReadinessGateError``) any non-PASS, malformed or tampered report
    before any item or receipt is produced.
    """
    if not isinstance(report, dict):
        raise ReadinessGateError(JOURNEY_INVALID_REPORT, "report must be a dict")
    if not is_pass(report) or report.get("decision") != DECISION_PASS:
        raise ReadinessGateError(
            JOURNEY_REFUSED,
            f"non-PASS report never builds a pack: decision={report.get('decision')!r}",
        )
    gate_sha = report.get("gate_sha256")
    if not isinstance(gate_sha, str) or not gate_sha:
        raise ReadinessGateError(JOURNEY_INVALID_REPORT, "PASS report must carry gate_sha256")
    if gate_hash(report) != gate_sha:
        raise ReadinessGateError(JOURNEY_INVALID_REPORT, "gate_sha256 does not match report payload")

    items = []
    receipts = {}
    for criterion in REQUIRED_ITEMS:
        check = f"gate:readiness:{criterion}"
        result = RESULT_PASS
        receipt_id = f"rcpt-{criterion.replace(':', '-')}"
        sha, receipt_payload = _make_receipt(criterion, check, result, receipt_id, gate_sha)
        receipts[sha] = receipt_payload
        items.append({
            "criterion": criterion,
            "check": check,
            "result": result,
            "observed": f"readiness gate PASS gate_sha256={gate_sha}",
            "receipt_sha256": sha,
            "qualified": True,
        })
    return {"items": items, "receipts": receipts}


def journey_evaluate_then_build(frontier=None, health=None, judgment=None, *,
                                now=None, stale_after_s=60.0):
    """Full F01 journey: evaluate readiness, adapt, build evidence pack.

    Returns ``(report, evidence)`` only when the real gate emits PASS and the
    real pack builder accepts the adapted pack. Any failure refuses before a
    pack is returned; no partial EvidencePack escapes.
    """
    report = evaluate_release_readiness(
        frontier, health, judgment, now=now, stale_after_s=stale_after_s
    )
    if not is_pass(report):
        raise ReadinessGateError(
            JOURNEY_REFUSED,
            f"readiness decision={report.get('decision')!r} "
            f"blocking_gates={report.get('blocking_gates')!r}",
        )
    pack = readiness_to_pack(report)
    evidence = build_evidence_pack(pack)
    if not evidence.complete or set(evidence.criteria) != set(REQUIRED_ITEMS):
        raise ReadinessGateError(JOURNEY_REFUSED, "evidence pack incomplete after build")
    return report, evidence
