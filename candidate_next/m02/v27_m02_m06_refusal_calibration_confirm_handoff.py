"""M02 refusal calibration -> M06 mobile confirm receipt handoff (V27).

Pure, deterministic, stdlib-only DEV candidate.  Both sides of the narrow
refusal -> confirm handoff contract live here:

* M02 side -- ``build_refusal_handoff`` seals a calibration receipt over the
  refusal identity, reason, score, calibration bucket, refusal epoch and
  calibration instant; ``refusal_from_abstention_decision`` turns the caller's
  abstention decision into that handoff.
* M06 side -- ``m06_confirm`` validates the handoff *before* any activation and
  before any receipt is emitted, then emits one mobile confirm receipt that
  carries the refusal reason and the calibration bucket verbatim.

Acceptance mapping (SFD V27-AI-M02-M02-M06-REFUSAL-CALIBRATIO-a6af1ef8):

* "Caller candidate_next/m01/test_v27_m01_m02_context_health_abstention_bridge.py
  drives M02 refusal into M06 confirm receipt; refusal reason and calibration
  bucket are preserved end to end" -- ``refusal_from_abstention_decision``
  consumes the caller-shaped abstention decision (verdict + reasons) and the
  ``m06_confirm`` receipt reproduces the refusal reason and calibration bucket
  unchanged.
* "A new regression test fails on current candidate because M06 confirm receipt
  omits M02 refusal calibration, and passes only when the handoff carries it" --
  ``current_candidate_m06_confirm`` reproduces that pre-fix receipt: it accepts
  the handoff but emits no calibration field, so a preservation assertion fails
  on it while the fixed path passes only when the handoff carries the
  calibration receipt.
* "M02 refusal without calibration receipt must cause M06 confirm to reject
  with missing-calibration error and no activation" -- a missing or empty
  ``calibration`` raises ``ConfirmRefusal(MISSING_CALIBRATION_RECEIPT)`` before
  the activation seam is called and before any receipt reaches the sink.
* "Stale or mismatched refusal epoch must not be accepted by M06 confirm; no
  receipt is emitted" -- a handoff epoch below/above the declared M06
  ``current_epoch`` raises ``STALE_REFUSAL_EPOCH`` /
  ``MISMATCHED_REFUSAL_EPOCH`` before activation, so no confirm receipt is
  emitted.

``current_candidate_m06_confirm`` is a local counterexample modelling the
pre-fix candidate only; it is never the fixed confirmation path.

Hard boundaries (DEV_CANDIDATE_ONLY): pure stdlib, deterministic (``now`` and
``current_epoch`` are always supplied by the caller -- no wall clock), no
network, no subprocess, no filesystem access, no production mutation, no
secrets.  Local DEV evidence only, not product qualification
(PRODUCT:F02, PRODUCT:F06).
"""
from __future__ import annotations

from collections.abc import Mapping
import hashlib
import json
import math
import re
from typing import Any

SCHEMA = "jarvis.m02.m06.refusal_calibration_confirm_handoff/1"
SOURCE_REFS = ("PRODUCT:F02", "PRODUCT:F06")

REPO = "JARVIS"
SOURCE = "M02"
TARGET = "M06"
MOBILE_CHANNEL = "mobile"

DEFAULT_MAX_AGE_SECONDS = 300.0

# Mirrored literal of v27_adaptive_abstention_rubric (never imported here, so
# this module stays a pure consumer of the decision shape).
RUBRIC_ABSTAIN = "ABSTAIN"

BUCKET_LOW = "LOW"
BUCKET_MEDIUM = "MEDIUM"
BUCKET_HIGH = "HIGH"
MEDIUM_AT = 0.5
HIGH_AT = 0.8

DIGEST_FIELD = "receipt_sha256"
CONFIRM_DIGEST_FIELD = "confirm_receipt_sha256"

_HEX_64 = re.compile(r"[0-9a-f]{64}\Z")

# Stable refusal reasons (machine-readable, never rewritten into prose).
ERROR_INVALID_REQUEST = "INVALID_REQUEST"
ERROR_INVALID_REPO = "INVALID_REPO"
ERROR_INVALID_SOURCE = "INVALID_SOURCE"
ERROR_INVALID_TARGET = "INVALID_TARGET"
ERROR_MISSING_IDENTIFIERS = "MISSING_REFUSAL_IDENTIFIERS"
ERROR_MISSING_REASON = "MISSING_REFUSAL_REASON"
ERROR_MISSING_CALIBRATION = "MISSING_CALIBRATION_RECEIPT"
ERROR_INVALID_CALIBRATION = "INVALID_CALIBRATION_RECEIPT"
ERROR_INVALID_SCORE = "INVALID_CALIBRATION_SCORE"
ERROR_INVALID_BUCKET = "INVALID_CALIBRATION_BUCKET"
ERROR_INVALID_TIME = "INVALID_CALIBRATION_TIME"
ERROR_FUTURE_TIME = "FUTURE_CALIBRATION_TIME"
ERROR_STALE_CALIBRATION = "STALE_CALIBRATION_RECEIPT"
ERROR_INVALID_DIGEST = "INVALID_CALIBRATION_DIGEST"
ERROR_DIGEST_MISMATCH = "CALIBRATION_DIGEST_MISMATCH"
ERROR_REASON_MISMATCH = "REFUSAL_REASON_MISMATCH"
ERROR_REFUSAL_ID_MISMATCH = "REFUSAL_CALIBRATION_MISMATCH"
ERROR_JOURNEY_MISMATCH = "REFUSAL_JOURNEY_MISMATCH"
ERROR_EPOCH_BINDING_MISMATCH = "REFUSAL_EPOCH_MISMATCH"
ERROR_INVALID_EPOCH = "INVALID_REFUSAL_EPOCH"
ERROR_STALE_EPOCH = "STALE_REFUSAL_EPOCH"
ERROR_MISMATCHED_EPOCH = "MISMATCHED_REFUSAL_EPOCH"
ERROR_MISSING_CURRENT_EPOCH = "MISSING_CURRENT_EPOCH"
ERROR_INVALID_CURRENT_EPOCH = "INVALID_CURRENT_EPOCH"
ERROR_INVALID_CLOCK = "INVALID_CLOCK"
ERROR_INVALID_MAX_AGE = "INVALID_MAX_AGE"
ERROR_INVALID_ACTIVATION = "INVALID_ACTIVATION"
ERROR_ACTIVATION_FAILED = "ACTIVATION_FAILED"
ERROR_INVALID_SINK = "INVALID_RECEIPT_SINK"
ERROR_INVALID_DECISION = "INVALID_DECISION"
ERROR_DECISION_NOT_REFUSAL = "DECISION_NOT_ABSTAIN"


class ConfirmRefusal(ValueError):
    """Deterministic fail-closed refusal with a stable machine-readable reason."""

    def __init__(self, reason: str, detail: str) -> None:
        self.reason = reason
        self.detail = detail
        super().__init__(f"{reason}: {detail}")


def canonical(value: Any) -> str:
    """Byte-stable JSON (sorted keys, compact, no NaN/Infinity)."""
    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _seal(payload: Mapping[str, Any]) -> str:
    return sha256_hex(canonical(payload))


def _number(name: str, value: Any, code: str) -> float:
    if type(value) not in (int, float):
        raise ConfirmRefusal(code, f"{name} must be a finite number, got {type(value).__name__}")
    number = float(value)
    if not math.isfinite(number):
        raise ConfirmRefusal(code, f"{name} must be a finite number")
    return number


def _epoch(name: str, value: Any, code: str) -> int:
    if type(value) is not int or value < 0:
        raise ConfirmRefusal(code, f"{name} must be a non-negative integer, got {value!r}")
    return value


def _identifier(name: str, value: Any) -> str:
    if type(value) is not str or not value or value != value.strip():
        raise ConfirmRefusal(
            ERROR_MISSING_IDENTIFIERS, f"{name} must be a non-empty trimmed string"
        )
    return value


def _reason_text(value: Any) -> str:
    if type(value) is not str or not value or value != value.strip():
        raise ConfirmRefusal(
            ERROR_MISSING_REASON, "refusal reason must be a non-empty trimmed string"
        )
    return value


def _bucket_for(score: float) -> str:
    if score < MEDIUM_AT:
        return BUCKET_LOW
    if score < HIGH_AT:
        return BUCKET_MEDIUM
    return BUCKET_HIGH


def calibration_bucket(score: Any) -> str:
    """Map a calibration score onto its stable bucket (0.5 / 0.8 edges)."""
    number = _number("score", score, ERROR_INVALID_SCORE)
    if not 0.0 <= number <= 1.0:
        raise ConfirmRefusal(ERROR_INVALID_SCORE, "score must be within [0, 1]")
    return _bucket_for(number)


def build_calibration_receipt(
    *,
    journey_id: Any,
    refusal_id: Any,
    reason: Any,
    score: Any,
    calibrated_at: Any,
    refusal_epoch: Any,
) -> dict:
    """Seal the M02 calibration receipt over the exact refusal it calibrates."""
    number = _number("score", score, ERROR_INVALID_SCORE)
    if not 0.0 <= number <= 1.0:
        raise ConfirmRefusal(ERROR_INVALID_SCORE, "score must be within [0, 1]")
    receipt = {
        "repo": REPO,
        "source": SOURCE,
        "journey_id": _identifier("journey_id", journey_id),
        "refusal_id": _identifier("refusal_id", refusal_id),
        "reason": _reason_text(reason),
        "score": number,
        "bucket": _bucket_for(number),
        "calibrated_at": _number("calibrated_at", calibrated_at, ERROR_INVALID_TIME),
        "refusal_epoch": _epoch("refusal_epoch", refusal_epoch, ERROR_INVALID_EPOCH),
    }
    receipt[DIGEST_FIELD] = _seal(receipt)
    return receipt


def build_refusal_handoff(
    *,
    journey_id: Any,
    refusal_id: Any,
    reason: Any,
    score: Any,
    calibrated_at: Any,
    refusal_epoch: Any,
) -> dict:
    """Build the M02 -> M06 refusal handoff carrying its calibration receipt."""
    identifiers = {
        "journey_id": _identifier("journey_id", journey_id),
        "refusal_id": _identifier("refusal_id", refusal_id),
    }
    refusal_reason = _reason_text(reason)
    epoch = _epoch("refusal_epoch", refusal_epoch, ERROR_INVALID_EPOCH)
    return {
        "schema": SCHEMA,
        "repo": REPO,
        "source": SOURCE,
        "target": TARGET,
        **identifiers,
        "reason": refusal_reason,
        "refusal_epoch": epoch,
        "calibration": build_calibration_receipt(
            journey_id=identifiers["journey_id"],
            refusal_id=identifiers["refusal_id"],
            reason=refusal_reason,
            score=score,
            calibrated_at=calibrated_at,
            refusal_epoch=epoch,
        ),
    }


def refusal_from_abstention_decision(
    decision: Any,
    *,
    journey_id: Any,
    refusal_id: Any,
    score: Any,
    calibrated_at: Any,
    refusal_epoch: Any,
) -> dict:
    """Turn a rubric-shaped ABSTAIN decision into a sealed refusal handoff.

    ``decision`` is an ``AbstentionDecision`` (or its ``as_dict()`` mapping).
    Its verdict must be ``ABSTAIN`` -- an answered decision is never a refusal --
    and every reason code is preserved verbatim inside the refusal reason so it
    survives the handoff end to end.
    """
    if isinstance(decision, Mapping):
        getter = decision.get
    else:
        getter = lambda name: getattr(decision, name, None)  # noqa: E731
    verdict = getter("verdict")
    if not isinstance(verdict, str):
        raise ConfirmRefusal(
            ERROR_INVALID_DECISION,
            f"abstention decision must expose a verdict, got {type(decision).__name__}",
        )
    if verdict != RUBRIC_ABSTAIN:
        raise ConfirmRefusal(
            ERROR_DECISION_NOT_REFUSAL,
            f"only an {RUBRIC_ABSTAIN} decision is an M02 refusal, got {verdict!r}",
        )
    reasons = getter("reasons")
    if (
        isinstance(reasons, (str, bytes))
        or not isinstance(reasons, (list, tuple))
        or not reasons
        or any(type(item) is not str or not item or item != item.strip() for item in reasons)
    ):
        raise ConfirmRefusal(
            ERROR_INVALID_DECISION,
            "abstention decision must carry a non-empty list of reason codes",
        )
    return build_refusal_handoff(
        journey_id=journey_id,
        refusal_id=refusal_id,
        reason="; ".join(reasons),
        score=score,
        calibrated_at=calibrated_at,
        refusal_epoch=refusal_epoch,
    )


def m06_confirm(
    request: Any,
    *,
    current_epoch: Any = None,
    now: Any = None,
    max_age_seconds: Any = DEFAULT_MAX_AGE_SECONDS,
    activate: Any = None,
    receipt_sink: Any = None,
) -> dict:
    """Validate an M02 refusal handoff and emit exactly one mobile confirm receipt.

    Every validation runs before the activation seam: a rejected refusal raises
    ``ConfirmRefusal``, never calls ``activate`` and never appends a receipt to
    ``receipt_sink``.  In particular a refusal without its calibration receipt
    is rejected with ``MISSING_CALIBRATION_RECEIPT``, and a stale or mismatched
    refusal epoch is rejected with ``STALE_REFUSAL_EPOCH`` /
    ``MISMATCHED_REFUSAL_EPOCH`` -- no receipt is emitted in any of those
    cases.  ``current_epoch`` is the M06-declared current refusal epoch and
    ``now`` the evaluation clock for the ``max_age_seconds`` freshness bound;
    neither is ever guessed.
    """
    # --- structural validation -------------------------------------------
    if not isinstance(request, Mapping):
        raise ConfirmRefusal(
            ERROR_INVALID_REQUEST,
            f"confirm request must be a mapping, got {type(request).__name__}",
        )
    if request.get("repo") != REPO:
        raise ConfirmRefusal(ERROR_INVALID_REPO, f"handoff repo must be {REPO!r}")
    if request.get("source") != SOURCE:
        raise ConfirmRefusal(ERROR_INVALID_SOURCE, f"handoff source must be {SOURCE!r}")
    if request.get("target") != TARGET:
        raise ConfirmRefusal(ERROR_INVALID_TARGET, f"handoff target must be {TARGET!r}")

    journey_id = _identifier("journey_id", request.get("journey_id"))
    refusal_id = _identifier("refusal_id", request.get("refusal_id"))
    reason = _reason_text(request.get("reason"))
    refusal_epoch = _epoch("refusal_epoch", request.get("refusal_epoch"), ERROR_INVALID_EPOCH)

    calibration = request.get("calibration")
    if calibration is None or (isinstance(calibration, Mapping) and len(calibration) == 0):
        raise ConfirmRefusal(
            ERROR_MISSING_CALIBRATION,
            "M02 refusal must carry a calibration receipt before M06 confirms",
        )
    if not isinstance(calibration, Mapping):
        raise ConfirmRefusal(
            ERROR_INVALID_CALIBRATION,
            f"calibration receipt must be a mapping, got {type(calibration).__name__}",
        )

    # --- evaluation context ----------------------------------------------
    clock = _number("now", now, ERROR_INVALID_CLOCK)
    if type(max_age_seconds) not in (int, float) or not math.isfinite(float(max_age_seconds)):
        raise ConfirmRefusal(ERROR_INVALID_MAX_AGE, "max_age_seconds must be a finite number")
    if float(max_age_seconds) < 0.0:
        raise ConfirmRefusal(ERROR_INVALID_MAX_AGE, "max_age_seconds must be non-negative")
    age_bound = float(max_age_seconds)
    if current_epoch is None:
        raise ConfirmRefusal(
            ERROR_MISSING_CURRENT_EPOCH, "M06 current_epoch must be supplied explicitly"
        )
    current = _epoch("current_epoch", current_epoch, ERROR_INVALID_CURRENT_EPOCH)

    # --- calibration receipt: identity bindings ---------------------------
    if calibration.get("repo") != REPO:
        raise ConfirmRefusal(ERROR_INVALID_REPO, f"calibration repo must be {REPO!r}")
    if calibration.get("source") != SOURCE:
        raise ConfirmRefusal(ERROR_INVALID_SOURCE, f"calibration source must be {SOURCE!r}")
    if calibration.get("journey_id") != journey_id:
        raise ConfirmRefusal(
            ERROR_JOURNEY_MISMATCH, "calibration receipt is bound to another journey"
        )
    if calibration.get("refusal_id") != refusal_id:
        raise ConfirmRefusal(
            ERROR_REFUSAL_ID_MISMATCH, "calibration receipt is bound to another refusal"
        )
    if calibration.get("reason") != reason:
        raise ConfirmRefusal(
            ERROR_REASON_MISMATCH,
            "calibration receipt is bound to a different refusal reason",
        )
    calibration_epoch = _epoch(
        "calibration refusal_epoch",
        calibration.get("refusal_epoch"),
        ERROR_INVALID_EPOCH,
    )
    if calibration_epoch != refusal_epoch:
        raise ConfirmRefusal(
            ERROR_EPOCH_BINDING_MISMATCH,
            "calibration refusal_epoch does not match the handoff refusal_epoch",
        )

    # --- calibration receipt: score, bucket, freshness, integrity ----------
    score = _number("score", calibration.get("score"), ERROR_INVALID_SCORE)
    if not 0.0 <= score <= 1.0:
        raise ConfirmRefusal(ERROR_INVALID_SCORE, "score must be within [0, 1]")
    bucket = calibration.get("bucket")
    if bucket != _bucket_for(score):
        raise ConfirmRefusal(
            ERROR_INVALID_BUCKET,
            f"calibration bucket {bucket!r} does not match score {score}",
        )
    calibrated_at = _number(
        "calibrated_at", calibration.get("calibrated_at"), ERROR_INVALID_TIME
    )
    age = clock - calibrated_at
    if age < 0.0:
        raise ConfirmRefusal(
            ERROR_FUTURE_TIME,
            f"calibration timestamp is {abs(age)} s after the evaluation clock",
        )
    if age > age_bound:
        raise ConfirmRefusal(
            ERROR_STALE_CALIBRATION,
            f"calibration age {age} s exceeds bound {age_bound} s",
        )
    declared = calibration.get(DIGEST_FIELD)
    if type(declared) is not str or _HEX_64.fullmatch(declared) is None:
        raise ConfirmRefusal(
            ERROR_INVALID_DIGEST,
            f"{DIGEST_FIELD} must be exactly 64 lowercase hexadecimal characters",
        )
    sealed = _seal({k: v for k, v in calibration.items() if k != DIGEST_FIELD})
    if declared != sealed:
        raise ConfirmRefusal(
            ERROR_DIGEST_MISMATCH, "calibration receipt digest does not match its content"
        )

    # --- refusal epoch against the M06-declared current epoch -------------
    if refusal_epoch < current:
        raise ConfirmRefusal(
            ERROR_STALE_EPOCH,
            f"handoff refusal_epoch {refusal_epoch} is older than M06 current_epoch {current}",
        )
    if refusal_epoch > current:
        raise ConfirmRefusal(
            ERROR_MISMATCHED_EPOCH,
            f"handoff refusal_epoch {refusal_epoch} does not match M06 current_epoch {current}",
        )

    # --- activation seam: only ever reached by a fully valid handoff ------
    if activate is not None and not callable(activate):
        raise ConfirmRefusal(ERROR_INVALID_ACTIVATION, "activate must be callable")
    if receipt_sink is not None and not isinstance(receipt_sink, list):
        raise ConfirmRefusal(
            ERROR_INVALID_SINK, "receipt_sink must be a list to append the emitted receipt"
        )
    ack = None
    if activate is not None:
        try:
            ack = activate()
        except Exception as exc:  # activation failure must not emit a receipt
            raise ConfirmRefusal(
                ERROR_ACTIVATION_FAILED, f"{type(exc).__name__}: {exc}"
            ) from exc
        if ack is None or ack is False or ack == "":
            raise ConfirmRefusal(
                ERROR_ACTIVATION_FAILED, "M06 activation returned no acknowledgement"
            )

    receipt = {
        "schema": SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "repo": REPO,
        "source": SOURCE,
        "target": TARGET,
        "channel": MOBILE_CHANNEL,
        "journey_id": journey_id,
        "refusal_id": refusal_id,
        "reason": reason,
        "refusal_epoch": refusal_epoch,
        "calibration": dict(calibration),
        "calibration_bucket": calibration.get("bucket"),
        "calibration_score": score,
        "calibration_receipt_sha256": declared,
        "current_epoch": current,
        "activated": True,
        "ack": ack,
    }
    receipt[CONFIRM_DIGEST_FIELD] = _seal(
        {k: v for k, v in receipt.items() if k != CONFIRM_DIGEST_FIELD}
    )
    if receipt_sink is not None:
        receipt_sink.append(receipt)
    return receipt


def current_candidate_m06_confirm(
    request: Any,
    *,
    current_epoch: Any = None,
    now: Any = None,
    max_age_seconds: Any = DEFAULT_MAX_AGE_SECONDS,
    activate: Any = None,
    receipt_sink: Any = None,
) -> dict:
    """Reproduce the pre-fix candidate: its confirm receipt omits M02 calibration.

    The current candidate kept only the refusal identity checks and dropped the
    whole calibration receipt (bucket, score, sealed digest) as well as the
    epoch/freshness gates, so its emitted receipt cannot preserve the refusal's
    calibration bucket.  This function exists solely as the local regression
    counterexample; ``m06_confirm`` is the fixed confirmation path.
    """
    if not isinstance(request, Mapping):
        raise ConfirmRefusal(
            ERROR_INVALID_REQUEST,
            f"confirm request must be a mapping, got {type(request).__name__}",
        )
    reason = _reason_text(request.get("reason"))
    ack = None
    if activate is not None:
        if not callable(activate):
            raise ConfirmRefusal(ERROR_INVALID_ACTIVATION, "activate must be callable")
        ack = activate()
    receipt = {
        "schema": SCHEMA,
        "source_refs": list(SOURCE_REFS),
        "repo": request.get("repo"),
        "source": SOURCE,
        "target": TARGET,
        "channel": MOBILE_CHANNEL,
        "journey_id": request.get("journey_id"),
        "refusal_id": request.get("refusal_id"),
        "reason": reason,
        "refusal_epoch": request.get("refusal_epoch"),
        "activated": True,
        "ack": ack,
    }
    receipt[CONFIRM_DIGEST_FIELD] = _seal(
        {k: v for k, v in receipt.items() if k != CONFIRM_DIGEST_FIELD}
    )
    if receipt_sink is not None:
        receipt_sink.append(receipt)
    return receipt


__all__ = [
    "SCHEMA",
    "SOURCE_REFS",
    "REPO",
    "SOURCE",
    "TARGET",
    "MOBILE_CHANNEL",
    "DEFAULT_MAX_AGE_SECONDS",
    "RUBRIC_ABSTAIN",
    "BUCKET_LOW",
    "BUCKET_MEDIUM",
    "BUCKET_HIGH",
    "MEDIUM_AT",
    "HIGH_AT",
    "DIGEST_FIELD",
    "CONFIRM_DIGEST_FIELD",
    "ERROR_INVALID_REQUEST",
    "ERROR_INVALID_REPO",
    "ERROR_INVALID_SOURCE",
    "ERROR_INVALID_TARGET",
    "ERROR_MISSING_IDENTIFIERS",
    "ERROR_MISSING_REASON",
    "ERROR_MISSING_CALIBRATION",
    "ERROR_INVALID_CALIBRATION",
    "ERROR_INVALID_SCORE",
    "ERROR_INVALID_BUCKET",
    "ERROR_INVALID_TIME",
    "ERROR_FUTURE_TIME",
    "ERROR_STALE_CALIBRATION",
    "ERROR_INVALID_DIGEST",
    "ERROR_DIGEST_MISMATCH",
    "ERROR_REASON_MISMATCH",
    "ERROR_REFUSAL_ID_MISMATCH",
    "ERROR_JOURNEY_MISMATCH",
    "ERROR_EPOCH_BINDING_MISMATCH",
    "ERROR_INVALID_EPOCH",
    "ERROR_STALE_EPOCH",
    "ERROR_MISMATCHED_EPOCH",
    "ERROR_MISSING_CURRENT_EPOCH",
    "ERROR_INVALID_CURRENT_EPOCH",
    "ERROR_INVALID_CLOCK",
    "ERROR_INVALID_MAX_AGE",
    "ERROR_INVALID_ACTIVATION",
    "ERROR_ACTIVATION_FAILED",
    "ERROR_INVALID_SINK",
    "ERROR_INVALID_DECISION",
    "ERROR_DECISION_NOT_REFUSAL",
    "ConfirmRefusal",
    "canonical",
    "sha256_hex",
    "calibration_bucket",
    "build_calibration_receipt",
    "build_refusal_handoff",
    "refusal_from_abstention_decision",
    "m06_confirm",
    "current_candidate_m06_confirm",
]
