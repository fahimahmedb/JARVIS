"""M02 refusal calibration handoff to M06.

Pure, deterministic routing helper. Validation happens before M06 acknowledgement;
negative outcomes never emit a connected user journey receipt.
"""
from __future__ import annotations

import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Dict, Optional

REPO = "JARVIS"
SOURCE = "M02"
TARGET = "M06"
MAX_AGE_SECONDS = 300.0


@dataclass(frozen=True)
class HandoffResult:
    ok: bool
    receipt: Optional[Dict[str, Any]]
    negative: Optional[Dict[str, str]]


def _negative(code: str, detail: str) -> HandoffResult:
    return HandoffResult(False, None, {"code": code, "detail": detail})


def _text(value: Any) -> Optional[str]:
    if isinstance(value, str) and value.strip():
        return value
    return None


def route_m02_refusal_to_m06(
    event: Mapping[str, Any],
    acknowledge: Callable[[Dict[str, Any]], Any],
    *,
    now: Optional[float] = None,
    repo: str = REPO,
    max_age_seconds: float = MAX_AGE_SECONDS,
) -> HandoffResult:
    """Validate an M02 refusal and deliver it once to M06."""
    if not isinstance(event, Mapping):
        return _negative("invalid_event", "refusal event must be a mapping")
    if event.get("repo") != repo or repo != REPO:
        return _negative("cross_repo", "refusal repository does not match JARVIS")
    if event.get("source") != SOURCE:
        return _negative("invalid_source", "refusal source must be M02")
    if event.get("target") != TARGET:
        return _negative("invalid_target", "refusal target must be M06")

    journey_id = _text(event.get("journey_id"))
    refusal_id = _text(event.get("refusal_id"))
    reason = _text(event.get("reason"))
    if journey_id is None or refusal_id is None or reason is None:
        return _negative("incomplete_refusal", "journey_id, refusal_id, and reason are required")

    calibration = event.get("calibration")
    if not isinstance(calibration, Mapping) or not calibration:
        return _negative("missing_calibration", "calibration metadata is required")
    if calibration.get("repo") != repo:
        return _negative("cross_repo", "calibration repository does not match refusal repository")
    if calibration.get("refusal_id") != refusal_id:
        return _negative(
            "refusal_calibration_mismatch",
            "calibration refusal_id does not match refusal_id",
        )

    calibration_id = _text(calibration.get("calibration_id"))
    if calibration_id is None:
        return _negative("missing_calibration_id", "calibration_id is required")

    score = calibration.get("score")
    if isinstance(score, bool) or not isinstance(score, (int, float)):
        return _negative("invalid_calibration_score", "calibration score must be numeric")
    if not 0.0 <= float(score) <= 1.0:
        return _negative("invalid_calibration_score", "calibration score must be within [0, 1]")

    calibrated_at = calibration.get("calibrated_at")
    if isinstance(calibrated_at, bool) or not isinstance(calibrated_at, (int, float)):
        return _negative("invalid_calibration_time", "calibrated_at must be numeric")
    clock = time.time() if now is None else now
    age = clock - float(calibrated_at)
    if age < -1e-6:
        return _negative("invalid_calibration_time", "calibration timestamp is in the future")
    if age > max_age_seconds:
        return _negative("stale_calibration", "calibration metadata is stale")

    if not callable(acknowledge):
        return _negative("invalid_acknowledger", "M06 acknowledge callable is required")

    payload = {
        "repo": repo,
        "source": SOURCE,
        "target": TARGET,
        "journey_id": journey_id,
        "refusal_id": refusal_id,
        "reason": reason,
        "calibration_id": calibration_id,
        "calibration_score": float(score),
        "calibrated_at": calibrated_at,
    }
    try:
        ack = acknowledge(dict(payload))
    except Exception as exc:  # acknowledgement failure must not emit success
        return _negative("acknowledgement_failed", f"{type(exc).__name__}: {exc}")
    if ack is None or ack is False or ack == "":
        return _negative("acknowledgement_rejected", "M06 returned no acknowledgement")

    receipt = {
        "receipt_id": f"{journey_id}:{refusal_id}:{calibration_id}:M06",
        "journey_id": journey_id,
        "source": SOURCE,
        "target": TARGET,
        "refusal_id": refusal_id,
        "reason": reason,
        "calibration_id": calibration_id,
        "calibration_score": float(score),
        "m06_ack": ack,
        "connected_user_journey": True,
        "connected_journey_receipts": 1,
        "hop_count": 1,
    }
    return HandoffResult(True, receipt, None)


route_refusal = route_m02_refusal_to_m06
handoff = route_m02_refusal_to_m06
