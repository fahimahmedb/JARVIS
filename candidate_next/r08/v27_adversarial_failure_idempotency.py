"""Adversarial failure and idempotency audit for the correction verifier (R08).

Mission V27-AI-R08-ADVERSARIAL-FAILURE-IDEMPO: exercise adversarial external
failures (timeout, partial response, stale source, ambiguous response) against
a correction verification flow with deterministic idempotency keys, record the
negative-path evidence, and prove that failed verification never advances the
verified state.

Scope: local, pure, deterministic DEV candidate component.  Standard library
only: no I/O, no network, no model, no secrets, no production mutation, no wall
clock (the caller supplies the explicit reference time), no authority granted,
and no product or model qualification claim.  PRODUCT:F07, PRODUCT:F08 and
PRODUCT:F09 are traceability references only.

Interfaces were aligned by read-only inspection of the reference integration
targets ``candidate_next/m02/v27_external_correction_verifier.py``,
``candidate_next/m02/test_v27_external_correction_verifier.py`` and
``candidate_next/m02/source_freshness.py``:

* the attestation registry keeps the exact M02 shape (``sources`` entries with
  ``source``, optional ``current_revision`` and ``revisions`` digest map) and
  the machine-readable codes SOURCE_UNATTESTED, REVISION_UNATTESTED,
  STALE_REVISION, DIGEST_UNATTESTED and DIGEST_MISMATCH are reused;
* freshness follows the source_freshness semantics: ``valid_at`` is an
  inclusive valid-through cutoff, ``valid_at < reference_time`` is stale and
  ``valid_at == reference_time`` is fresh; missing or unparseable provenance
  never becomes fresh evidence;
* structural admission raises with a deterministic ``.reason`` (InvalidRecord
  style) instead of silently passing.

Deterministic idempotency
-------------------------
``idempotency_key(correction)`` is derived only from the correction *identity*
(correction, source, revision), so every retry of the same logical operation
-- successful or timed out -- derives the same key.  ``payload_digest(correction)``
covers the full normalized payload (including the source digest and the
freshness cutoff), so a replay that alters the source digest keeps the key but
changes the payload digest and is refused.

Order of checks in :meth:`CorrectionLedger.submit` (fail closed):

1. structural admission of correction, registry and reference time (raises);
2. evidence ledger capacity (raises ``LedgerFull``);
3. idempotency conflict: key already verified with a different payload digest
   is ``ALTERED_REPLAY``;
4. freshness window: expired ``valid_at`` is ``FRESHNESS_EXPIRED``;
5. external response classification: ``EXTERNAL_TIMEOUT`` and
   ``PARTIAL_RESPONSE`` are rejected, an ambiguous response ``ABORTS`` with
   ``AMBIGUOUS_EXTERNAL_RESPONSE`` and preserves the prior verified state;
6. idempotent replay: an identical retry of an already verified correction
   returns ``CORRECTION_VERIFIED`` without advancing the state;
7. source attestation checks (stale/unattested/mismatched digest);
8. the injected verifier (if any): report, exception or malformed return all
   fail closed without state advance;
9. success: state advances exactly once and a receipt binds the key to the
   verified payload digest.

Every non-raising submit appends exactly one evidence entry recording the
outcome and both state sequences, so negative paths are auditable without any
state advance.  Pure standard library, no I/O, no network, no model.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone

_REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,95}\Z")
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")

MAX_SOURCES = 32
MAX_RECEIPTS = 64
MAX_EVIDENCE = 128
MAX_TIMESTAMP_LENGTH = 64

_VERIFICATION_STATUS = "RECORD_VERIFIED"
_DOMAIN_IDEMPOTENCY = "jarvis.v27.r08.idempotency/1:"
_DOMAIN_PAYLOAD = "jarvis.v27.r08.payload/1:"

# Verdict statuses.
VERIFIED = "CORRECTION_VERIFIED"
REJECTED = "CORRECTION_REJECTED"
ABORTED = "CORRECTION_ABORTED"

# External response kinds returned by classify_external_response.
RESPONSE_OK = "ok"
RESPONSE_TIMEOUT = "timeout"
RESPONSE_PARTIAL = "partial"
RESPONSE_AMBIGUOUS = "ambiguous"
RESPONSE_EXTERNAL_REJECTED = "external_rejected"

# Machine-readable defect codes.
EXTERNAL_TIMEOUT = "EXTERNAL_TIMEOUT"
PARTIAL_RESPONSE = "PARTIAL_RESPONSE"
AMBIGUOUS_EXTERNAL_RESPONSE = "AMBIGUOUS_EXTERNAL_RESPONSE"
EXTERNAL_REJECTED = "EXTERNAL_REJECTED"
FRESHNESS_EXPIRED = "FRESHNESS_EXPIRED"
ALTERED_REPLAY = "ALTERED_REPLAY"
SOURCE_UNATTESTED = "SOURCE_UNATTESTED"
REVISION_UNATTESTED = "REVISION_UNATTESTED"
STALE_REVISION = "STALE_REVISION"
DIGEST_UNATTESTED = "DIGEST_UNATTESTED"
DIGEST_MISMATCH = "DIGEST_MISMATCH"
VERIFIER_REJECTED = "VERIFIER_REJECTED"
VERIFIER_ERROR = "VERIFIER_ERROR"
VERIFIER_MALFORMED = "VERIFIER_MALFORMED"

_CORRECTION_KEYS = frozenset({"correction", "source", "revision", "digest", "valid_at"})
_REGISTRY_KEYS = frozenset({"sources"})
_SOURCE_REQUIRED = frozenset({"source"})
_SOURCE_OPTIONAL = frozenset({"current_revision", "revisions"})
_STATUS_KEYS = frozenset(
    {
        "status",
        "correction",
        "idempotency_key",
        "payload_digest",
        "state_sequence",
        "state_advanced",
        "replayed",
        "defects",
    }
)


class InvalidCorrection(ValueError):
    """Refused structural admission; .reason names the deterministic failure."""

    def __init__(self, reason, detail=""):
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


class LedgerFull(ValueError):
    """A bounded ledger would overflow; nothing is mutated before the raise."""

    def __init__(self, reason, detail=""):
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


@dataclass(frozen=True)
class VerifiedState:
    """Immutable snapshot of the last verified correction (sequence 0 = none)."""

    sequence: int
    correction: str | None
    idempotency_key: str | None
    payload_digest: str | None
    reference_time: str | None


def _identifier(value) -> bool:
    return type(value) is str and _REF.fullmatch(value) is not None


def _digest(value) -> bool:
    return type(value) is str and _SHA256.fullmatch(value) is not None


def _parse_time(value, field, reason):
    """Parse a bounded ISO-8601 timestamp or a datetime; explicit tz required."""
    if isinstance(value, datetime):
        parsed = value
    elif type(value) is str and value and len(value) <= MAX_TIMESTAMP_LENGTH:
        text = value[:-1] + "+00:00" if value.endswith("Z") else value
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError as exc:
            raise InvalidCorrection(reason, f"{field} must be an ISO-8601 timestamp") from exc
    else:
        raise InvalidCorrection(reason, f"{field} must be a bounded ISO-8601 timestamp string")
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise InvalidCorrection(reason, f"{field} requires an explicit timezone")
    return parsed.astimezone(timezone.utc)


def _format_time(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def _canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _parse_correction(correction):
    if type(correction) is not dict or set(correction) != _CORRECTION_KEYS:
        raise InvalidCorrection(
            "MALFORMED_CORRECTION",
            "correction keys must be exactly correction, source, revision, digest, valid_at",
        )
    for name in ("correction", "source", "revision"):
        if not _identifier(correction[name]):
            raise InvalidCorrection("MALFORMED_CORRECTION", f"{name} must be an identifier")
    if not _digest(correction["digest"]):
        raise InvalidCorrection("MALFORMED_CORRECTION", "digest must be lowercase sha256 hex")
    valid_at = _parse_time(correction["valid_at"], "valid_at", "MALFORMED_CORRECTION")
    return (
        correction["correction"],
        correction["source"],
        correction["revision"],
        correction["digest"],
        valid_at,
    )


def _parse_registry(registry):
    if type(registry) is not dict or set(registry) != _REGISTRY_KEYS:
        raise InvalidCorrection("MALFORMED_REGISTRY", "registry keys must be exactly sources")
    records = registry["sources"]
    if type(records) is not list or len(records) > MAX_SOURCES:
        raise InvalidCorrection(
            "MALFORMED_REGISTRY", f"sources must be a list of at most {MAX_SOURCES} records"
        )
    attested = {}
    for record in records:
        if type(record) is not dict or not (
            _SOURCE_REQUIRED <= set(record) and set(record) <= _SOURCE_REQUIRED | _SOURCE_OPTIONAL
        ):
            raise InvalidCorrection(
                "MALFORMED_REGISTRY", "source record keys must be source, current_revision?, revisions?"
            )
        sid = record["source"]
        if not _identifier(sid):
            raise InvalidCorrection("MALFORMED_REGISTRY", "source must be an identifier")
        if sid in attested:
            raise InvalidCorrection("DUPLICATE_IDENTITY", f"duplicate registry source {sid}")
        current = record.get("current_revision")
        if current is not None and not _identifier(current):
            raise InvalidCorrection(
                "MALFORMED_REGISTRY", "current_revision must be an identifier or absent"
            )
        revisions = record.get("revisions", {})
        if type(revisions) is not dict:
            raise InvalidCorrection("MALFORMED_REGISTRY", "revisions must be an object")
        digests = {}
        for revision, digest in revisions.items():
            if not _identifier(revision) or (digest is not None and not _digest(digest)):
                raise InvalidCorrection(
                    "MALFORMED_REGISTRY", f"malformed attested revision for {sid}"
                )
            digests[revision] = digest
        attested[sid] = {"current_revision": current, "digests": digests}
    return attested


def _idempotency_key(correction_id: str, source: str, revision: str) -> str:
    material = {"correction": correction_id, "source": source, "revision": revision}
    blob = _DOMAIN_IDEMPOTENCY + _canonical(material)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _payload_digest(
    correction_id: str, source: str, revision: str, digest: str, valid_at: datetime
) -> str:
    material = {
        "correction": correction_id,
        "source": source,
        "revision": revision,
        "digest": digest,
        "valid_at": _format_time(valid_at),
    }
    blob = _DOMAIN_PAYLOAD + _canonical(material)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def idempotency_key(correction) -> str:
    """Deterministic 64-hex key from the correction *identity* fields only.

    Every retry of the same logical operation derives the same key regardless
    of payload alterations or external failure modes; raises InvalidCorrection
    when the correction is structurally refused.
    """
    correction_id, source, revision, _digest_value, _valid_at = _parse_correction(correction)
    return _idempotency_key(correction_id, source, revision)


def payload_digest(correction) -> str:
    """Deterministic 64-hex digest of the full normalized correction payload.

    Equivalent timestamp spellings (``...Z`` vs ``...+00:00``) normalize to the
    same digest; any altered source digest or freshness cutoff changes it.
    """
    correction_id, source, revision, digest_value, valid_at = _parse_correction(correction)
    return _payload_digest(correction_id, source, revision, digest_value, valid_at)


def classify_external_response(response, *, correction, idempotency_key) -> str:
    """Classify an observed external response without trusting it.

    ``None`` models a timeout (no answer within the window).  A mapping missing
    required fields is partial.  Anything unattributable to this correction --
    an unknown status, a contradictory body, a mismatched identity or
    idempotency echo, or a non-mapping payload -- is ambiguous and must never
    be credited as success.  Pure, no I/O.
    """
    if response is None:
        return RESPONSE_TIMEOUT
    if type(response) is not dict:
        return RESPONSE_AMBIGUOUS
    status = response.get("status")
    if status == "timeout" or response.get("error") == "timeout":
        return RESPONSE_AMBIGUOUS if status == "applied" else RESPONSE_TIMEOUT
    if status is None or response.get("correction") is None:
        return RESPONSE_PARTIAL
    if status not in ("applied", "rejected"):
        return RESPONSE_AMBIGUOUS
    if response["correction"] != correction:
        return RESPONSE_AMBIGUOUS
    if response.get("idempotency", idempotency_key) != idempotency_key:
        return RESPONSE_AMBIGUOUS
    return RESPONSE_OK if status == "applied" else RESPONSE_EXTERNAL_REJECTED


def _defect(code: str, level: str, detail: str) -> dict:
    return {"code": code, "level": level, "detail": detail}


def _verifier_detail(report) -> str:
    defects = report.get("defects")
    if isinstance(defects, list):
        codes = sorted(
            {
                defect.get("code")
                for defect in defects
                if isinstance(defect, Mapping) and isinstance(defect.get("code"), str)
            }
        )[:8]
        if codes:
            return f"verifier reported {len(defects)} defect(s): {', '.join(codes)}"
    return "verifier did not report a verified verdict"


def _evidence_entry(
    index: int,
    key: str,
    correction_id: str,
    status: str,
    code: str | None,
    before: int,
    after: int,
    reference_time: str,
    attempt: int,
) -> dict:
    return {
        "index": index,
        "idempotency_key": key,
        "correction": correction_id,
        "outcome": status,
        "code": code,
        "state_sequence_before": before,
        "state_sequence_after": after,
        "state_advanced": after != before,
        "attempt": attempt,
        "reference_time": reference_time,
    }


class CorrectionLedger:
    """Idempotent, fail-closed verification ledger with append-only evidence.

    Guarantees: the verified state advances at most once per correction
    identity; a receipt binding a key to a payload digest is stored only on
    ``CORRECTION_VERIFIED``; every non-raising submit appends exactly one
    evidence entry; structural or capacity refusals mutate nothing.
    """

    def __init__(self, verifier: Callable[[dict, dict], object] | None = None) -> None:
        if verifier is not None and not callable(verifier):
            raise TypeError("verifier must be callable or None")
        self._verifier = verifier
        self._state = VerifiedState(0, None, None, None, None)
        self._receipts: dict[str, str] = {}
        self._evidence: list[dict] = []

    @property
    def state(self) -> VerifiedState:
        return self._state

    @property
    def evidence(self) -> tuple[dict, ...]:
        return tuple(dict(entry) for entry in self._evidence)

    @property
    def receipts(self) -> dict[str, str]:
        return dict(self._receipts)

    def evidence_for(self, idempotency_key: str) -> tuple[dict, ...]:
        return tuple(
            dict(entry) for entry in self._evidence if entry["idempotency_key"] == idempotency_key
        )

    def submit(
        self,
        correction: dict,
        external_response,
        *,
        registry: dict,
        reference_time,
    ) -> dict:
        """Verify one correction against the external response and registry.

        Returns the deterministic verdict (JSON-serializable, no wall clock).
        Raises InvalidCorrection for structurally refused inputs and LedgerFull
        on a bounded-ledger overflow; neither mutates state or evidence.
        """
        correction_id, source, revision, digest_value, valid_at = _parse_correction(correction)
        attested = _parse_registry(registry)
        reference = _parse_time(reference_time, "reference_time", "MALFORMED_REFERENCE_TIME")
        if len(self._evidence) >= MAX_EVIDENCE:
            raise LedgerFull("EVIDENCE_FULL", f"at most {MAX_EVIDENCE} evidence entries are retained")

        key = _idempotency_key(correction_id, source, revision)
        pdigest = _payload_digest(correction_id, source, revision, digest_value, valid_at)
        reference_str = _format_time(reference)
        before = self._state.sequence
        attempt = 1 + sum(1 for entry in self._evidence if entry["idempotency_key"] == key)
        receipt = self._receipts.get(key)

        def finish(status, defects, *, next_state=None, replayed=False, store=False):
            state_now = self._state if next_state is None else next_state
            if store and key not in self._receipts and len(self._receipts) >= MAX_RECEIPTS:
                raise LedgerFull(
                    "RECEIPTS_FULL", f"at most {MAX_RECEIPTS} verified corrections are retained"
                )
            if next_state is not None:
                self._state = next_state
            if store:
                self._receipts[key] = pdigest
            self._evidence.append(
                _evidence_entry(
                    len(self._evidence),
                    key,
                    correction_id,
                    status,
                    defects[0]["code"] if defects else None,
                    before,
                    state_now.sequence,
                    reference_str,
                    attempt,
                )
            )
            return {
                "status": status,
                "correction": correction_id,
                "idempotency_key": key,
                "payload_digest": pdigest,
                "state_sequence": state_now.sequence,
                "state_advanced": next_state is not None,
                "replayed": replayed,
                "defects": defects,
            }

        # 3. Same key, different payload: an altered replay never re-verifies.
        if receipt is not None and receipt != pdigest:
            return finish(
                REJECTED,
                [
                    _defect(
                        ALTERED_REPLAY,
                        "ledger",
                        "idempotency key was already verified with a different payload digest "
                        "(altered source digest or freshness window)",
                    )
                ],
            )

        # 4. Freshness window: inclusive valid-through cutoff.
        if valid_at < reference:
            return finish(
                REJECTED,
                [
                    _defect(
                        FRESHNESS_EXPIRED,
                        "freshness",
                        f"validity cutoff {_format_time(valid_at)} precedes reference time {reference_str}",
                    )
                ],
            )

        # 5. Adversarial external response handling.
        kind = classify_external_response(external_response, correction=correction_id, idempotency_key=key)
        if kind == RESPONSE_TIMEOUT:
            return finish(
                REJECTED,
                [_defect(EXTERNAL_TIMEOUT, "external", "external verification response timed out")],
            )
        if kind == RESPONSE_PARTIAL:
            return finish(
                REJECTED,
                [_defect(PARTIAL_RESPONSE, "external", "external response is missing required fields")],
            )
        if kind == RESPONSE_AMBIGUOUS:
            return finish(
                ABORTED,
                [
                    _defect(
                        AMBIGUOUS_EXTERNAL_RESPONSE,
                        "external",
                        "external response cannot be attributed to this correction; "
                        "prior verified state preserved",
                    )
                ],
            )
        if kind == RESPONSE_EXTERNAL_REJECTED:
            return finish(
                REJECTED,
                [
                    _defect(
                        EXTERNAL_REJECTED, "external", "external verification rejected the correction"
                    )
                ],
            )

        # 6. Identical retry of an already verified correction: no-op success.
        if receipt is not None:
            return finish(VERIFIED, [], replayed=True)

        # 7. Source attestation (mirrors the M02 correction verifier codes).
        record = attested.get(source)
        if record is None:
            return finish(
                REJECTED,
                [
                    _defect(
                        SOURCE_UNATTESTED,
                        "source",
                        "correction source is absent from the attestation registry",
                    )
                ],
            )
        if revision not in record["digests"]:
            return finish(
                REJECTED,
                [
                    _defect(
                        REVISION_UNATTESTED,
                        "source",
                        "correction revision is absent from the source record",
                    )
                ],
            )
        if record["current_revision"] is not None and revision != record["current_revision"]:
            return finish(
                REJECTED,
                [
                    _defect(
                        STALE_REVISION,
                        "source",
                        "correction revision is not the attested current revision (stale source)",
                    )
                ],
            )
        attested_digest = record["digests"][revision]
        if attested_digest is None:
            return finish(
                REJECTED,
                [
                    _defect(
                        DIGEST_UNATTESTED,
                        "source",
                        "no digest is attested for the cited revision, the correction cannot be confirmed",
                    )
                ],
            )
        if attested_digest != digest_value:
            return finish(
                REJECTED,
                [
                    _defect(
                        DIGEST_MISMATCH,
                        "source",
                        "correction digest does not match the digest attested for the cited revision",
                    )
                ],
            )

        # 8. Injected verifier: report, exception and malformed output fail closed.
        if self._verifier is not None:
            try:
                report = self._verifier(correction, registry)
            except Exception as exc:  # noqa: BLE001 - fail closed on any verifier fault
                return finish(
                    REJECTED,
                    [
                        _defect(
                            VERIFIER_ERROR,
                            "verifier",
                            f"{type(exc).__name__} raised during verification",
                        )
                    ],
                )
            if not isinstance(report, Mapping) or "status" not in report:
                return finish(
                    REJECTED,
                    [
                        _defect(
                            VERIFIER_MALFORMED,
                            "verifier",
                            "verifier report is not a mapping with a status field",
                        )
                    ],
                )
            if report["status"] != _VERIFICATION_STATUS:
                return finish(
                    REJECTED, [_defect(VERIFIER_REJECTED, "verifier", _verifier_detail(report))]
                )

        # 9. Success: advance exactly once and bind the key to the payload.
        next_state = VerifiedState(before + 1, correction_id, key, pdigest, reference_str)
        return finish(VERIFIED, [], next_state=next_state, store=True)


__all__ = [
    "ABORTED",
    "ALTERED_REPLAY",
    "AMBIGUOUS_EXTERNAL_RESPONSE",
    "CorrectionLedger",
    "DIGEST_MISMATCH",
    "DIGEST_UNATTESTED",
    "EXTERNAL_REJECTED",
    "EXTERNAL_TIMEOUT",
    "FRESHNESS_EXPIRED",
    "InvalidCorrection",
    "LedgerFull",
    "MAX_EVIDENCE",
    "MAX_RECEIPTS",
    "MAX_SOURCES",
    "MAX_TIMESTAMP_LENGTH",
    "PARTIAL_RESPONSE",
    "REJECTED",
    "RESPONSE_AMBIGUOUS",
    "RESPONSE_EXTERNAL_REJECTED",
    "RESPONSE_OK",
    "RESPONSE_PARTIAL",
    "RESPONSE_TIMEOUT",
    "REVISION_UNATTESTED",
    "SOURCE_UNATTESTED",
    "STALE_REVISION",
    "VERIFIED",
    "VERIFIER_ERROR",
    "VERIFIER_MALFORMED",
    "VERIFIER_REJECTED",
    "VerifiedState",
    "classify_external_response",
    "idempotency_key",
    "payload_digest",
]
