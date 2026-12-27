"""M01 rollback receipts retained by M06, including restart replay.

The real M01 primitive is :class:`v27_release_rollback_recovery.ReleaseStore`.
It atomically swaps a release pointer but intentionally returns only release
state: it has no M06 evidence-retention boundary.  This candidate adds that
narrow boundary without changing the release store or the conversation
service.  No M06 implementation exists at this base revision, so
:class:`RetainedEvidenceStore` is the explicit durable consumer contract that
an integrated M06 receipt store must satisfy.

A journey has three durable, sealed records in one M06 ledger:

``M01_RELEASE_EVIDENCE``
    Exact current/target release binding and caller evidence.  It is required
    *before* rollback.  A rollback requested without it receives an explicit
    negative M01->M06 boundary receipt and the M01 pointer is not touched.
``M01_ROLLBACK_INTENT``
    Durable pre-effect binding.  If a restart happens after the pointer swap
    but before the final receipt is retained, replay recognizes the post-state
    and retains the deterministic receipt instead of rolling back a second
    time (which would otherwise ping-pong to the release just replaced).
``M01_M06_ROLLBACK_RECEIPT``
    The retained M06 consumer receipt.  Replaying it after constructing fresh
    objects over the same root returns exactly the same canonical receipt.

Every record is canonical JSON with a SHA-256 seal.  Missing evidence is never
waived; malformed, conflicting or tampered durable evidence fails closed.
All writes are confined to the caller-designated scratch root.  There is no
network, subprocess, production path, secret or qualification claim.

PRODUCT:F01 -- restart/recovery and release-inventory evidence continuity.
PRODUCT:F02 -- rollback/drop-in evidence bound to the same generation receipt.
DEV_CANDIDATE_ONLY: local fixture evidence, not product qualification.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

try:  # unittest discovery puts this directory on sys.path in the test module.
    import v27_release_rollback_recovery as release_runtime
except ImportError:  # pragma: no cover - supports direct import from elsewhere.
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import v27_release_rollback_recovery as release_runtime

SCHEMA = "jarvis.v27.m01-m06.rollback-retained-evidence.v1"
LEDGER_SCHEMA = "jarvis.v27.m06.retained-evidence-ledger.v1"
BOUNDARY = "M01->M06"
CONSUMER = "M06"
SOURCE_REFS = ("PRODUCT:F01", "PRODUCT:F02")

KIND_RELEASE = "M01_RELEASE_EVIDENCE"
KIND_INTENT = "M01_ROLLBACK_INTENT"
KIND_ROLLBACK = "M01_M06_ROLLBACK_RECEIPT"
KIND_REJECTION = "M01_M06_BOUNDARY_RECEIPT"
RECORD_KINDS = (KIND_RELEASE, KIND_INTENT, KIND_ROLLBACK, KIND_REJECTION)
_SINGLETON_KINDS = frozenset((KIND_RELEASE, KIND_INTENT, KIND_ROLLBACK))

STATUS_RETAINED = "RETAINED"
STATUS_REJECTED = "REJECTED"

REASON_RETAINED_EVIDENCE_REQUIRED = "RETAINED_EVIDENCE_REQUIRED"
REASON_STALE_RETAINED_EVIDENCE = "STALE_RETAINED_EVIDENCE"
REASON_INTENT_CONFLICT = "ROLLBACK_INTENT_CONFLICT"
REASON_REPLAY_STATE_MISMATCH = "RESTART_REPLAY_STATE_MISMATCH"
REASON_M01_STATE_UNREADABLE = "M01_STATE_UNREADABLE"
REASON_M01_ROLLBACK_REFUSED = "M01_ROLLBACK_REFUSED"
REASON_INVALID_JOURNEY = "INVALID_JOURNEY_ID"
REASON_INVALID_EVIDENCE = "INVALID_RETAINED_EVIDENCE"
REASON_NO_CURRENT_RELEASE = "NO_CURRENT_RELEASE"
REASON_NO_PREVIOUS_RELEASE = "NO_PREVIOUS_RELEASE"
REASON_RECORD_CONFLICT = "RETAINED_RECORD_CONFLICT"
REASON_EVIDENCE_STORE_CORRUPT = "RETAINED_EVIDENCE_STORE_CORRUPT"

VIOLATION_MISSING_RETAINED = "MISSING_RETAINED_ROLLBACK_EVIDENCE"
VIOLATION_RESTART_DROP = "RESTART_DROPPED_ROLLBACK_EVIDENCE"
VIOLATION_RESTART_MISMATCH = "RESTART_RECEIPT_MISMATCH"

_JOURNEY_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z")
_LEDGER_FILE = "retained_receipts.json"


class EvidenceError(ValueError):
    """Typed fail-closed evidence-boundary error with a stable reason."""

    def __init__(self, reason: str, detail: str) -> None:
        self.reason = reason
        self.detail = detail
        super().__init__(f"{reason}: {detail}")


class SimulatedInterrupt(RuntimeError):
    """DEV crash injection after the real M01 swap, before M06 retention."""

    def __init__(self, journey_id: str) -> None:
        self.journey_id = journey_id
        super().__init__(f"simulated restart after M01 rollback for {journey_id}")


def canonical(value: Any) -> str:
    """Return deterministic strict JSON; NaN and non-JSON values are refused."""

    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def _sha256(value: Any) -> str:
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def receipt_digest(receipt: Mapping[str, Any]) -> str:
    """Hash every receipt field except its self-referential seal."""

    payload = {key: value for key, value in receipt.items() if key != "receipt_sha256"}
    return _sha256(payload)


def seal_receipt(receipt: Mapping[str, Any]) -> dict[str, Any]:
    """Return a detached, canonically serializable receipt with its seal."""

    sealed = copy.deepcopy(dict(receipt))
    sealed.pop("receipt_sha256", None)
    try:
        # JSON round-trip also detaches MappingProxyType and rejects non-string
        # key coercion rather than allowing a misleading persisted identity.
        normalized = json.loads(canonical(sealed))
        if canonical(normalized) != canonical(sealed):
            raise ValueError("JSON round-trip changes the receipt")
        sealed = normalized
        sealed["receipt_sha256"] = receipt_digest(sealed)
        canonical(sealed)
    except (TypeError, ValueError) as exc:
        raise EvidenceError(
            REASON_INVALID_EVIDENCE, f"receipt must be strict canonical JSON: {exc}"
        ) from exc
    return sealed


def _journey_id(value: Any) -> str:
    if not isinstance(value, str) or _JOURNEY_RE.fullmatch(value) is None:
        raise EvidenceError(
            REASON_INVALID_JOURNEY,
            "journey_id must be 1..64 path-safe ASCII letters, digits, '.', '_' or '-'",
        )
    return value


def validate_receipt(value: Any) -> dict[str, Any]:
    """Validate common identity and integrity before any receipt is consumed."""

    if not isinstance(value, Mapping):
        raise EvidenceError(REASON_EVIDENCE_STORE_CORRUPT, "receipt is not a mapping")
    if value.get("schema") != SCHEMA or value.get("kind") not in RECORD_KINDS:
        raise EvidenceError(REASON_EVIDENCE_STORE_CORRUPT, "receipt schema/kind is unknown")
    try:
        _journey_id(value.get("journey_id"))
        sealed = seal_receipt({k: v for k, v in value.items() if k != "receipt_sha256"})
    except EvidenceError as exc:
        if exc.reason == REASON_INVALID_JOURNEY:
            raise
        raise EvidenceError(
            REASON_EVIDENCE_STORE_CORRUPT, f"receipt is not canonical JSON: {exc.detail}"
        ) from exc
    if value.get("receipt_sha256") != sealed["receipt_sha256"]:
        raise EvidenceError(REASON_EVIDENCE_STORE_CORRUPT, "receipt_sha256 seal mismatch")
    return copy.deepcopy(dict(value))


def state_receipt(state: Mapping[str, Any]) -> dict[str, Any]:
    """Bind inventory *and* drop-ins to one immutable M01 generation."""

    inventory = state["inventory"]
    return {
        "generation_id": state["generation_id"],
        "previous_generation_id": state["previous_generation_id"],
        "generation": state["generation"],
        "record_sha256": state["record_sha256"],
        "inventory_sha256": inventory["inventory_sha256"],
        "dropins_sha256": _sha256(dict(sorted(dict(state["dropins"]).items()))),
    }


class RetainedEvidenceStore:
    """Append-only durable M06 receipt boundary in one caller-owned file.

    Singleton records (release binding, intent, final rollback) cannot be
    replaced by a conflicting record for the same journey.  Negative boundary
    receipts may accumulate, while an identical retry is idempotent.
    """

    def __init__(self, root: str | os.PathLike[str]) -> None:
        self.root = Path(root)
        self.path = self.root / _LEDGER_FILE

    def records(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        try:
            raw = self.path.read_text(encoding="utf-8")
            ledger = json.loads(raw)
            if not isinstance(ledger, dict) or ledger.get("schema") != LEDGER_SCHEMA:
                raise ValueError("unknown ledger schema")
            records = ledger.get("records")
            if not isinstance(records, list):
                raise ValueError("records is not a list")
            return [validate_receipt(record) for record in records]
        except EvidenceError:
            raise
        except (OSError, UnicodeDecodeError, ValueError, TypeError) as exc:
            raise EvidenceError(
                REASON_EVIDENCE_STORE_CORRUPT, f"cannot load M06 evidence ledger: {exc}"
            ) from exc

    def get(self, kind: str, journey_id: str) -> dict[str, Any] | None:
        _journey_id(journey_id)
        if kind not in _SINGLETON_KINDS:
            raise EvidenceError(REASON_INVALID_EVIDENCE, f"{kind!r} is not a singleton kind")
        found = [r for r in self.records() if r["kind"] == kind and r["journey_id"] == journey_id]
        if len(found) > 1:
            raise EvidenceError(REASON_EVIDENCE_STORE_CORRUPT, "duplicate singleton record")
        return found[0] if found else None

    def append(self, receipt: Mapping[str, Any]) -> dict[str, Any]:
        sealed = seal_receipt(receipt)
        kind = sealed.get("kind")
        journey_id = sealed.get("journey_id")
        _journey_id(journey_id)
        if kind not in RECORD_KINDS or sealed.get("schema") != SCHEMA:
            raise EvidenceError(REASON_INVALID_EVIDENCE, "unknown receipt schema or kind")
        records = self.records()
        for existing in records:
            if existing["receipt_sha256"] == sealed["receipt_sha256"]:
                if existing != sealed:
                    raise EvidenceError(REASON_RECORD_CONFLICT, "receipt digest collision")
                return existing
        if kind in _SINGLETON_KINDS and any(
            r["kind"] == kind and r["journey_id"] == journey_id for r in records
        ):
            raise EvidenceError(
                REASON_RECORD_CONFLICT,
                f"a different {kind} receipt already exists for {journey_id}",
            )
        records.append(sealed)
        self.root.mkdir(parents=True, exist_ok=True)
        payload = (canonical({"schema": LEDGER_SCHEMA, "records": records}) + "\n").encode("utf-8")
        temporary = self.path.with_name(self.path.name + ".tmp")
        with open(temporary, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, self.path)
        return copy.deepcopy(sealed)


class M01M06RollbackJourney:
    """Real M01 rollback caller with a durable M06 evidence boundary."""

    def __init__(self, root: str | os.PathLike[str]) -> None:
        self.root = Path(root)
        self.release = release_runtime.ReleaseStore(self.root / "release")
        self.evidence = RetainedEvidenceStore(self.root / "m06")

    def _current(self) -> dict[str, Any] | None:
        return self.release.current_state()

    def _reject(self, journey_id: str, reason: str, detail: str) -> dict[str, Any]:
        """Persist and return an explicit negative M01->M06 boundary receipt."""

        return self.evidence.append(
            {
                "schema": SCHEMA,
                "kind": KIND_REJECTION,
                "journey_id": journey_id,
                "boundary": BOUNDARY,
                "consumer": CONSUMER,
                "status": STATUS_REJECTED,
                "accepted": False,
                "rollback_executed": False,
                "retained": False,
                "reason": reason,
                "detail": detail,
                "source_refs": list(SOURCE_REFS),
            }
        )

    def retain_release_evidence(
        self, journey_id: str, evidence: Mapping[str, Any]
    ) -> dict[str, Any]:
        """Durably bind caller evidence to the exact current M01 rollback edge.

        The supplied evidence must be a non-empty JSON mapping.  M01 release
        facts are always taken from the real store, never trusted from caller
        fields.  Repeating an identical retention is a read-only idempotent
        operation, including after the rollback has completed.
        """

        _journey_id(journey_id)
        if not isinstance(evidence, Mapping) or not evidence:
            raise EvidenceError(
                REASON_INVALID_EVIDENCE, "evidence must be a non-empty JSON mapping"
            )
        try:
            detached = json.loads(canonical(evidence))
            if canonical(detached) != canonical(evidence):
                raise ValueError("JSON round-trip changes evidence")
        except (TypeError, ValueError) as exc:
            raise EvidenceError(REASON_INVALID_EVIDENCE, str(exc)) from exc

        existing = self.evidence.get(KIND_RELEASE, journey_id)
        if existing is not None:
            if existing["evidence"] != detached:
                raise EvidenceError(
                    REASON_RECORD_CONFLICT,
                    "the journey already retains different caller evidence",
                )
            return existing

        try:
            current = self._current()
        except release_runtime.RecoveryError as exc:
            raise EvidenceError(REASON_M01_STATE_UNREADABLE, str(exc)) from exc
        if current is None:
            raise EvidenceError(REASON_NO_CURRENT_RELEASE, "no M01 generation is committed")
        before = state_receipt(current)
        if before["previous_generation_id"] is None:
            raise EvidenceError(
                REASON_NO_PREVIOUS_RELEASE, "the current M01 generation has no rollback target"
            )
        return self.evidence.append(
            {
                "schema": SCHEMA,
                "kind": KIND_RELEASE,
                "journey_id": journey_id,
                "boundary": BOUNDARY,
                "consumer": CONSUMER,
                "retained": True,
                "before": before,
                "target_generation_id": before["previous_generation_id"],
                "evidence": detached,
                "source_refs": list(SOURCE_REFS),
            }
        )

    def rollback(
        self, journey_id: str, *, crash_after_rollback: bool = False
    ) -> dict[str, Any]:
        """Run or resume one evidence-retained rollback.

        Expected evidence/state refusals return ``KIND_REJECTION`` receipts.
        Store corruption and malformed caller identifiers raise
        :class:`EvidenceError`; neither path invokes M01 rollback.
        """

        _journey_id(journey_id)
        final = self.evidence.get(KIND_ROLLBACK, journey_id)
        if final is not None:
            try:
                current = self._current()
            except release_runtime.RecoveryError as exc:
                return self._reject(journey_id, REASON_M01_STATE_UNREADABLE, str(exc))
            if current is None or state_receipt(current) != final["after"]:
                return self._reject(
                    journey_id,
                    REASON_REPLAY_STATE_MISMATCH,
                    "retained rollback receipt no longer matches the committed M01 state",
                )
            return final

        release_evidence = self.evidence.get(KIND_RELEASE, journey_id)
        if release_evidence is None:
            return self._reject(
                journey_id,
                REASON_RETAINED_EVIDENCE_REQUIRED,
                "M01 rollback requires retained release evidence at the M06 boundary",
            )

        intent = self.evidence.get(KIND_INTENT, journey_id)
        if intent is not None and (
            intent["release_evidence_sha256"] != release_evidence["receipt_sha256"]
        ):
            return self._reject(
                journey_id,
                REASON_INTENT_CONFLICT,
                "durable rollback intent is bound to different retained evidence",
            )

        try:
            current = self._current()
        except release_runtime.RecoveryError as exc:
            return self._reject(journey_id, REASON_M01_STATE_UNREADABLE, str(exc))

        if intent is None:
            if current is None:
                return self._reject(
                    journey_id, REASON_NO_CURRENT_RELEASE, "no M01 generation is committed"
                )
            before = state_receipt(current)
            if (
                before != release_evidence["before"]
                or before["previous_generation_id"] != release_evidence["target_generation_id"]
            ):
                return self._reject(
                    journey_id,
                    REASON_STALE_RETAINED_EVIDENCE,
                    "current M01 rollback edge differs from the retained release evidence",
                )
            if before["previous_generation_id"] is None:
                return self._reject(
                    journey_id,
                    REASON_NO_PREVIOUS_RELEASE,
                    "the retained M01 generation has no rollback target",
                )
            intent = self.evidence.append(
                {
                    "schema": SCHEMA,
                    "kind": KIND_INTENT,
                    "journey_id": journey_id,
                    "boundary": BOUNDARY,
                    "before": before,
                    "from_generation_id": before["generation_id"],
                    "to_generation_id": before["previous_generation_id"],
                    "release_evidence_sha256": release_evidence["receipt_sha256"],
                    "source_refs": list(SOURCE_REFS),
                }
            )

        if current is None:
            return self._reject(
                journey_id, REASON_NO_CURRENT_RELEASE, "no M01 generation is committed"
            )
        observed = state_receipt(current)
        performed_now = False
        if (
            observed["generation_id"] == intent["from_generation_id"]
            and observed["previous_generation_id"] == intent["to_generation_id"]
        ):
            if observed != intent["before"]:
                return self._reject(
                    journey_id,
                    REASON_INTENT_CONFLICT,
                    "current generation id matches the intent but its evidence digest does not",
                )
            try:
                self.release.rollback()
                performed_now = True
                current = self._current()
            except release_runtime.RecoveryError as exc:
                return self._reject(journey_id, REASON_M01_ROLLBACK_REFUSED, str(exc))
            if current is None:
                return self._reject(
                    journey_id,
                    REASON_M01_STATE_UNREADABLE,
                    "M01 returned no committed state after rollback",
                )
            observed = state_receipt(current)
        elif not (
            observed["generation_id"] == intent["to_generation_id"]
            and observed["previous_generation_id"] == intent["from_generation_id"]
        ):
            return self._reject(
                journey_id,
                REASON_REPLAY_STATE_MISMATCH,
                "M01 state is neither the intent pre-state nor its exact rollback post-state",
            )

        expected_after = {
            "generation_id": intent["to_generation_id"],
            "previous_generation_id": intent["from_generation_id"],
        }
        if any(observed[key] != value for key, value in expected_after.items()):
            return self._reject(
                journey_id,
                REASON_REPLAY_STATE_MISMATCH,
                "M01 rollback result is not the retained target generation",
            )
        if crash_after_rollback and performed_now:
            raise SimulatedInterrupt(journey_id)

        # This record is deterministic across the normal and crash-recovery
        # paths: no clock, process id or replay counter enters its identity.
        return self.evidence.append(
            {
                "schema": SCHEMA,
                "kind": KIND_ROLLBACK,
                "journey_id": journey_id,
                "boundary": BOUNDARY,
                "consumer": CONSUMER,
                "status": STATUS_RETAINED,
                "accepted": True,
                "rollback_executed": True,
                "retained": True,
                "before": intent["before"],
                "after": observed,
                "release_evidence_sha256": release_evidence["receipt_sha256"],
                "evidence": release_evidence["evidence"],
                "source_refs": list(SOURCE_REFS),
            }
        )

    def replay_after_restart(self, journey_id: str) -> dict[str, Any]:
        """Replay from durable state only; never repeat a completed M01 swap."""

        return self.rollback(journey_id)

    def retained_receipt(self, journey_id: str) -> dict[str, Any] | None:
        """Read back the exact M06 rollback receipt, or ``None`` if absent."""

        return self.evidence.get(KIND_ROLLBACK, journey_id)


def run_m01_m06_rollback(
    root: str | os.PathLike[str],
    journey_id: str,
    evidence: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Real-caller convenience surface; ``evidence=None`` never bypasses gate."""

    journey = M01M06RollbackJourney(root)
    if evidence is not None:
        journey.retain_release_evidence(journey_id, evidence)
    return journey.rollback(journey_id)


def current_candidate_caller(release_store: Any) -> dict[str, Any]:
    """Pre-fix counterexample: real M01 rollback with no M06 retention.

    This function is deliberately *not* used by the fixed journey.  It makes
    the regression measurable: a successful pointer swap alone does not create
    a retained M06 receipt, and a fresh process has no receipt to replay.
    """

    before = state_receipt(release_store.current_state())
    after = state_receipt(release_store.rollback())
    return {
        "schema": SCHEMA,
        "kind": KIND_ROLLBACK,
        "journey_id": "current-candidate",
        "status": "ROLLED_BACK_WITHOUT_RETENTION",
        "accepted": True,
        "rollback_executed": True,
        "before": before,
        "after": after,
    }


def current_candidate_restart_replay(volatile_receipt: Any) -> None:
    """Model the pre-fix fresh process: its volatile M01 result is not evidence."""

    return None


def verify_retained_replay(first: Any, replay: Any) -> list[str]:
    """Return measured retention/replay violations; an empty list is clean."""

    violations: list[str] = []
    valid_first = False
    if isinstance(first, Mapping):
        try:
            validate_receipt(first)
            valid_first = (
                first.get("kind") == KIND_ROLLBACK
                and first.get("status") == STATUS_RETAINED
                and first.get("accepted") is True
                and first.get("rollback_executed") is True
                and first.get("consumer") == CONSUMER
                and first.get("retained") is True
                and isinstance(first.get("release_evidence_sha256"), str)
            )
        except EvidenceError:
            valid_first = False
    if not valid_first:
        violations.append(VIOLATION_MISSING_RETAINED)
    if replay is None:
        violations.append(VIOLATION_RESTART_DROP)
    elif not isinstance(replay, Mapping):
        violations.append(VIOLATION_RESTART_MISMATCH)
    else:
        try:
            validate_receipt(replay)
            replay_valid = (
                replay.get("kind") == KIND_ROLLBACK
                and replay.get("status") == STATUS_RETAINED
                and replay.get("retained") is True
            )
        except EvidenceError:
            replay_valid = False
        if not replay_valid:
            violations.append(VIOLATION_RESTART_DROP)
        elif valid_first and replay != first:
            violations.append(VIOLATION_RESTART_MISMATCH)
    return violations


__all__ = [
    "SCHEMA",
    "LEDGER_SCHEMA",
    "BOUNDARY",
    "CONSUMER",
    "SOURCE_REFS",
    "KIND_RELEASE",
    "KIND_INTENT",
    "KIND_ROLLBACK",
    "KIND_REJECTION",
    "STATUS_RETAINED",
    "STATUS_REJECTED",
    "REASON_RETAINED_EVIDENCE_REQUIRED",
    "REASON_STALE_RETAINED_EVIDENCE",
    "REASON_INTENT_CONFLICT",
    "REASON_REPLAY_STATE_MISMATCH",
    "REASON_M01_STATE_UNREADABLE",
    "REASON_M01_ROLLBACK_REFUSED",
    "REASON_INVALID_JOURNEY",
    "REASON_INVALID_EVIDENCE",
    "REASON_NO_CURRENT_RELEASE",
    "REASON_NO_PREVIOUS_RELEASE",
    "REASON_RECORD_CONFLICT",
    "REASON_EVIDENCE_STORE_CORRUPT",
    "VIOLATION_MISSING_RETAINED",
    "VIOLATION_RESTART_DROP",
    "VIOLATION_RESTART_MISMATCH",
    "EvidenceError",
    "SimulatedInterrupt",
    "canonical",
    "receipt_digest",
    "seal_receipt",
    "validate_receipt",
    "state_receipt",
    "RetainedEvidenceStore",
    "M01M06RollbackJourney",
    "run_m01_m06_rollback",
    "current_candidate_caller",
    "current_candidate_restart_replay",
    "verify_retained_replay",
]
