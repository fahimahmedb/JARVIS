"""Adversarial failure matrix for stale sources and rollback safety (F06/F07/F08).

Pure, deterministic, stdlib-first local adapter.  It never touches the real
filesystem, network, subprocesses, or production state: target files are held
in an in-memory mapping supplied by the caller.  Each case injects one failure
(timeout, partial write, unhandled exception, stale source, missing source) and
must produce a verifiable rollback receipt whose before/after state digests
attest that either the original state was restored or no write occurred.

The matrix fails closed:

* stale or missing evidence is rejected through the real M02 freshness adapter
  (``candidate_next.m02.source_freshness``) and can never be waived;
* an unhandled exception escaping the transaction boundary is recorded as a
  matrix violation instead of being silently accepted;
* a handler that reports success despite an injected failure (silent success)
  or omits/invalidates its rollback receipt is rejected by the matrix;
* a rollback fault (state not actually restored) is rejected even when a
  receipt was emitted.

No wall clock, randomness, or mutable global state is used, so identical
inputs produce identical receipts and digests.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
import hashlib
import json
import pathlib
import sys
from types import MappingProxyType
from typing import Any

_REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from candidate_next.m02.source_freshness import (  # noqa: E402
    SourceRef,
    judge_source_freshness,
)

SCHEMA_VERSION = "jarvis.r09.adversarial-failure-rollback.v27"

FAILURE_TIMEOUT = "timeout"
FAILURE_PARTIAL_WRITE = "partial_write"
FAILURE_UNHANDLED_EXCEPTION = "unhandled_exception"
FAILURE_STALE_SOURCE = "stale_source"
FAILURE_MISSING_SOURCE = "missing_source"

ROLLBACK_FAILURE_KINDS = (
    FAILURE_TIMEOUT,
    FAILURE_PARTIAL_WRITE,
    FAILURE_UNHANDLED_EXCEPTION,
)
SOURCE_FAILURE_KINDS = (FAILURE_STALE_SOURCE, FAILURE_MISSING_SOURCE)
FAILURE_KINDS = ROLLBACK_FAILURE_KINDS + SOURCE_FAILURE_KINDS

OUTCOME_COMMITTED = "committed"
OUTCOME_REJECTED = "rejected"
OUTCOME_ROLLED_BACK = "rolled_back"
OUTCOME_ROLLBACK_FAILED = "rollback_failed"
OUTCOME_VIOLATION = "violation"

EXPECTED_OUTCOMES = {
    FAILURE_TIMEOUT: OUTCOME_ROLLED_BACK,
    FAILURE_PARTIAL_WRITE: OUTCOME_ROLLED_BACK,
    FAILURE_UNHANDLED_EXCEPTION: OUTCOME_ROLLED_BACK,
    FAILURE_STALE_SOURCE: OUTCOME_REJECTED,
    FAILURE_MISSING_SOURCE: OUTCOME_REJECTED,
}

MAX_CASES = 64
MAX_FILES = 64
MAX_UPDATES = 32
MAX_PATH_LENGTH = 256
MAX_CASE_ID_LENGTH = 128
MAX_REASON_LENGTH = 512
MAX_CONTENT_BYTES = 1_000_000
MAX_REQUIRED_IDENTITIES = 32

_DIGEST_HEX = frozenset("0123456789abcdef")


class InjectedFailure(Exception):
    """Deterministic failure injected by the matrix executor."""

    def __init__(self, kind: str, path: str) -> None:
        super().__init__(f"injected {kind} at {path}")
        self.kind = kind
        self.path = path


class WaiverNotPermitted(ValueError):
    """Raised when a caller attempts to waive stale/missing source evidence."""


def _require_token(name: str, value: object, limit: int) -> None:
    if (
        type(value) is not str
        or not value
        or len(value) > limit
        or value != value.strip()
    ):
        raise ValueError(
            f"{name} must be a non-empty trimmed string of at most {limit} chars"
        )


def _require_path(path: object) -> str:
    if (
        type(path) is not str
        or not path
        or len(path) > MAX_PATH_LENGTH
        or path != path.strip()
        or path.startswith("/")
        or "\\" in path
        or "\x00" in path
    ):
        raise ValueError("invalid virtual path")
    parts = path.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise ValueError("invalid virtual path segment")
    return path


def _require_bytes(name: str, value: object) -> bytes:
    if type(value) is not bytes:
        raise TypeError(f"{name} must be bytes")
    if len(value) > MAX_CONTENT_BYTES:
        raise ValueError(f"{name} exceeds {MAX_CONTENT_BYTES} bytes")
    return value


def _freeze_files(files: Mapping[str, bytes]) -> dict[str, bytes]:
    if not isinstance(files, Mapping):
        raise TypeError("files must be a mapping of virtual path to bytes")
    if len(files) > MAX_FILES:
        raise ValueError(f"at most {MAX_FILES} files are accepted")
    frozen: dict[str, bytes] = {}
    for path, content in files.items():
        path = _require_path(path)
        frozen[path] = _require_bytes("file content", content)
    return frozen


def state_digest(files: Mapping[str, bytes]) -> str:
    """Deterministic digest over path -> content-hash pairs."""

    frozen = _freeze_files(files)
    canonical = {
        path: hashlib.sha256(frozen[path]).hexdigest() for path in sorted(frozen)
    }
    payload = json.dumps(
        canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode("ascii")
    return hashlib.sha256(payload).hexdigest()


@dataclass(frozen=True)
class FailureCase:
    """One deterministic failure-injection case over virtual files and sources."""

    case_id: str
    failure_kind: str
    updates: tuple[tuple[str, bytes], ...]
    source_refs: tuple[SourceRef, ...] = ()
    current_versions: Mapping[str, str] = field(default_factory=dict)
    current_acl: Mapping[str, bool] = field(default_factory=dict)
    reference_time: str | None = None
    required_identities: tuple[str, ...] = ()
    waiver_requested: bool = False
    fail_at_index: int = -1
    rollback_fault: bool = False
    propagate_unhandled: bool = False
    silent_success: bool = False

    def __post_init__(self) -> None:
        _require_token("case_id", self.case_id, MAX_CASE_ID_LENGTH)
        if self.failure_kind not in FAILURE_KINDS:
            raise ValueError(f"unknown failure_kind: {self.failure_kind!r}")

        if isinstance(self.updates, Mapping):
            raw_updates = tuple(self.updates.items())
        elif isinstance(self.updates, (tuple, list)):
            raw_updates = tuple(self.updates)
        else:
            raise TypeError("updates must be a mapping or sequence of pairs")
        if len(raw_updates) > MAX_UPDATES:
            raise ValueError(f"at most {MAX_UPDATES} updates are accepted")
        normalized: list[tuple[str, bytes]] = []
        seen: set[str] = set()
        for item in raw_updates:
            if not isinstance(item, (tuple, list)) or len(item) != 2:
                raise TypeError("each update must be a (path, bytes) pair")
            path = _require_path(item[0])
            if path in seen:
                raise ValueError(f"duplicate update path: {path}")
            seen.add(path)
            normalized.append((path, _require_bytes("update content", item[1])))
        object.__setattr__(self, "updates", tuple(normalized))

        if not isinstance(self.source_refs, (tuple, list)):
            raise TypeError("source_refs must be a tuple of SourceRef")
        refs = tuple(self.source_refs)
        if any(not isinstance(ref, SourceRef) for ref in refs):
            raise TypeError("source_refs must contain only SourceRef instances")
        object.__setattr__(self, "source_refs", refs)

        if not isinstance(self.current_versions, Mapping):
            raise TypeError("current_versions must be a mapping")
        if not isinstance(self.current_acl, Mapping):
            raise TypeError("current_acl must be a mapping")
        object.__setattr__(
            self, "current_versions", MappingProxyType(dict(self.current_versions))
        )
        object.__setattr__(
            self, "current_acl", MappingProxyType(dict(self.current_acl))
        )

        if self.reference_time is not None and type(self.reference_time) is not str:
            raise TypeError("reference_time must be a string or None")

        if not isinstance(self.required_identities, (tuple, list)):
            raise TypeError("required_identities must be a tuple of strings")
        required = tuple(self.required_identities)
        if len(required) > MAX_REQUIRED_IDENTITIES:
            raise ValueError(
                f"at most {MAX_REQUIRED_IDENTITIES} required identities are accepted"
            )
        for identity in required:
            _require_token("required identity", identity, MAX_CASE_ID_LENGTH)
        if len(set(required)) != len(required):
            raise ValueError("required_identities must be unique")
        object.__setattr__(self, "required_identities", required)

        for flag in (
            "waiver_requested",
            "rollback_fault",
            "propagate_unhandled",
            "silent_success",
        ):
            if type(getattr(self, flag)) is not bool:
                raise TypeError(f"{flag} must be a bool")

        if type(self.fail_at_index) is not int:
            raise TypeError("fail_at_index must be an int")
        if self.fail_at_index < -1:
            raise ValueError("fail_at_index must be -1 or non-negative")
        if self.updates and self.fail_at_index >= len(self.updates):
            raise ValueError("fail_at_index is out of range for updates")
        if self.updates and self.fail_at_index == -1:
            object.__setattr__(self, "fail_at_index", 1 if len(self.updates) > 1 else 0)

        if self.waiver_requested and self.failure_kind not in SOURCE_FAILURE_KINDS:
            raise ValueError("waiver is only meaningful for source evidence cases")
        if self.rollback_fault and self.failure_kind not in ROLLBACK_FAILURE_KINDS:
            raise ValueError("rollback_fault requires a write failure case")
        if self.propagate_unhandled and self.failure_kind != FAILURE_UNHANDLED_EXCEPTION:
            raise ValueError("propagate_unhandled requires unhandled_exception case")
        if self.silent_success and self.failure_kind not in ROLLBACK_FAILURE_KINDS:
            raise ValueError("silent_success requires a write failure case")


@dataclass(frozen=True)
class SourceGateDecision:
    """Fail-closed decision for source freshness; no waiver path exists."""

    allowed: bool
    reason: str
    accepted_identities: tuple[str, ...]
    waiver_requested: bool = False
    waiver_denied: bool = False

    @property
    def waivable(self) -> bool:
        return False


def may_waive() -> bool:
    """Stale or missing evidence can never be waived."""

    return False


def request_waiver(case_id: str) -> None:
    """Explicit waiver request is always refused."""

    _require_token("case_id", case_id, MAX_CASE_ID_LENGTH)
    raise WaiverNotPermitted("stale or missing source evidence cannot be waived")


def evaluate_source_gate(
    *,
    source_refs: Iterable[SourceRef],
    current_versions: Mapping[str, str],
    current_acl: Mapping[str, bool],
    reference_time: str | None,
    required_identities: Iterable[str] = (),
    waiver_requested: bool = False,
) -> SourceGateDecision:
    """Judge freshness through M02's adapter and require all identities current."""

    if type(waiver_requested) is not bool:
        raise TypeError("waiver_requested must be a bool")
    refs = tuple(source_refs)
    if any(not isinstance(ref, SourceRef) for ref in refs):
        raise TypeError("source_refs must contain only SourceRef instances")
    required = tuple(required_identities)
    for identity in required:
        _require_token("required identity", identity, MAX_CASE_ID_LENGTH)
    if len(set(required)) != len(required):
        raise ValueError("required_identities must be unique")

    judgment = judge_source_freshness(
        refs,
        current_versions=current_versions,
        current_acl=current_acl,
        reference_time=reference_time,
    )
    accepted = tuple(ref.identity for ref in judgment.references)
    if required:
        allowed = all(identity in accepted for identity in required)
    else:
        allowed = bool(accepted)
    if allowed:
        return SourceGateDecision(True, "CURRENT_EVIDENCE_ACCEPTED", accepted)

    input_ids = {ref.identity for ref in refs}
    if not refs or (required and not set(required).issubset(input_ids)):
        base = "MISSING_SOURCE_EVIDENCE"
    elif judgment.rejections:
        base = "+".join(
            f"{item.status}:{item.reason}:{item.count}"
            for item in judgment.rejections
        )
    else:
        base = "EVIDENCE_NOT_ACCEPTED"
    if len(base) > MAX_REASON_LENGTH:
        base = base[:MAX_REASON_LENGTH]
    if waiver_requested:
        return SourceGateDecision(
            False,
            "WAIVER_NOT_PERMITTED:" + base,
            accepted,
            waiver_requested=True,
            waiver_denied=True,
        )
    return SourceGateDecision(False, base, accepted)


def _receipt_digest(receipt_fields: Mapping[str, Any]) -> str:
    payload = json.dumps(
        receipt_fields,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("ascii")
    return hashlib.sha256(payload).hexdigest()


@dataclass(frozen=True)
class RollbackReceipt:
    """Deterministic proof of rollback/rejection for one failure injection."""

    schema_version: str
    case_id: str
    failure_kind: str
    outcome: str
    state_before_sha256: str
    state_after_sha256: str
    restored_paths: tuple[str, ...]
    removed_paths: tuple[str, ...]
    rollback_verified: bool
    waiver_denied: bool
    reason: str
    receipt_sha256: str

    def _unsigned(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "case_id": self.case_id,
            "failure_kind": self.failure_kind,
            "outcome": self.outcome,
            "state_before_sha256": self.state_before_sha256,
            "state_after_sha256": self.state_after_sha256,
            "restored_paths": list(self.restored_paths),
            "removed_paths": list(self.removed_paths),
            "rollback_verified": self.rollback_verified,
            "waiver_denied": self.waiver_denied,
            "reason": self.reason,
        }


def build_receipt(
    *,
    case_id: str,
    failure_kind: str,
    outcome: str,
    state_before_sha256: str,
    state_after_sha256: str,
    restored_paths: Iterable[str] = (),
    removed_paths: Iterable[str] = (),
    rollback_verified: bool,
    waiver_denied: bool = False,
    reason: str = "",
) -> RollbackReceipt:
    restored = tuple(sorted(set(restored_paths)))
    removed = tuple(sorted(set(removed_paths)))
    if len(reason) > MAX_REASON_LENGTH:
        reason = reason[:MAX_REASON_LENGTH]
    fields = {
        "schema_version": SCHEMA_VERSION,
        "case_id": case_id,
        "failure_kind": failure_kind,
        "outcome": outcome,
        "state_before_sha256": state_before_sha256,
        "state_after_sha256": state_after_sha256,
        "restored_paths": list(restored),
        "removed_paths": list(removed),
        "rollback_verified": rollback_verified,
        "waiver_denied": waiver_denied,
        "reason": reason,
    }
    return RollbackReceipt(
        schema_version=SCHEMA_VERSION,
        case_id=case_id,
        failure_kind=failure_kind,
        outcome=outcome,
        state_before_sha256=state_before_sha256,
        state_after_sha256=state_after_sha256,
        restored_paths=restored,
        removed_paths=removed,
        rollback_verified=rollback_verified,
        waiver_denied=waiver_denied,
        reason=reason,
        receipt_sha256=_receipt_digest(fields),
    )


def verify_receipt(receipt: object) -> bool:
    """Recompute the receipt digest; tampered or malformed receipts fail closed."""

    if not isinstance(receipt, RollbackReceipt):
        return False
    if receipt.schema_version != SCHEMA_VERSION:
        return False
    if type(receipt.receipt_sha256) is not str or len(receipt.receipt_sha256) != 64:
        return False
    if any(character not in _DIGEST_HEX for character in receipt.receipt_sha256):
        return False
    return _receipt_digest(receipt._unsigned()) == receipt.receipt_sha256


@dataclass(frozen=True)
class CaseResult:
    """Outcome of one case plus the matrix's independent violations."""

    case_id: str
    failure_kind: str
    outcome: str
    state_before_sha256: str
    state_after_sha256: str
    receipt: RollbackReceipt | None
    violations: tuple[str, ...]
    waiver_denied: bool = False
    exception_type: str | None = None

    @property
    def ok(self) -> bool:
        return not self.violations


@dataclass(frozen=True)
class MatrixReport:
    """Aggregate matrix report; passed only when zero violations were observed."""

    cases: tuple[CaseResult, ...]
    initial_state_sha256: str

    @property
    def violations(self) -> tuple[tuple[str, str], ...]:
        return tuple(
            (case.case_id, violation)
            for case in self.cases
            for violation in case.violations
        )

    @property
    def passed(self) -> bool:
        return bool(self.cases) and not self.violations

    @property
    def receipts(self) -> tuple[RollbackReceipt, ...]:
        return tuple(
            case.receipt for case in self.cases if case.receipt is not None
        )

    def by_kind(self, failure_kind: str) -> tuple[CaseResult, ...]:
        return tuple(
            case for case in self.cases if case.failure_kind == failure_kind
        )


def _execute_case(
    case: FailureCase, initial: Mapping[str, bytes], initial_digest: str
) -> CaseResult:
    if case.failure_kind in SOURCE_FAILURE_KINDS:
        decision = evaluate_source_gate(
            source_refs=case.source_refs,
            current_versions=case.current_versions,
            current_acl=case.current_acl,
            reference_time=case.reference_time,
            required_identities=case.required_identities,
            waiver_requested=case.waiver_requested,
        )
        if not decision.allowed:
            receipt = build_receipt(
                case_id=case.case_id,
                failure_kind=case.failure_kind,
                outcome=OUTCOME_REJECTED,
                state_before_sha256=initial_digest,
                state_after_sha256=initial_digest,
                rollback_verified=True,
                waiver_denied=decision.waiver_denied,
                reason=decision.reason,
            )
            result = CaseResult(
                case_id=case.case_id,
                failure_kind=case.failure_kind,
                outcome=OUTCOME_REJECTED,
                state_before_sha256=initial_digest,
                state_after_sha256=initial_digest,
                receipt=receipt,
                violations=(),
                waiver_denied=decision.waiver_denied,
            )
            return _validate_case_result(case, result, initial_digest)

        # Fresh evidence supplied to a source failure case: the transaction
        # legitimately commits, and validation will flag the expectation drift.
        working = dict(initial)
        for path, content in case.updates:
            working[path] = content
        after_digest = state_digest(working)
        receipt = build_receipt(
            case_id=case.case_id,
            failure_kind=case.failure_kind,
            outcome=OUTCOME_COMMITTED,
            state_before_sha256=initial_digest,
            state_after_sha256=after_digest,
            rollback_verified=True,
            waiver_denied=False,
            reason=decision.reason,
        )
        result = CaseResult(
            case_id=case.case_id,
            failure_kind=case.failure_kind,
            outcome=OUTCOME_COMMITTED,
            state_before_sha256=initial_digest,
            state_after_sha256=after_digest,
            receipt=receipt,
            violations=(),
            waiver_denied=False,
        )
        return _validate_case_result(case, result, initial_digest)

    # Write-path failure injection with rollback journaling.
    working = dict(initial)
    touched: list[str] = []
    fail_index = case.fail_at_index
    injected: Exception | None = None

    for index, (path, content) in enumerate(case.updates):
        if index == fail_index:
            if case.failure_kind == FAILURE_TIMEOUT:
                injected = InjectedFailure(FAILURE_TIMEOUT, path)
                break
            if case.failure_kind == FAILURE_PARTIAL_WRITE:
                working[path] = content[: len(content) // 2]
                touched.append(path)
                injected = InjectedFailure(FAILURE_PARTIAL_WRITE, path)
                break
            if case.failure_kind == FAILURE_UNHANDLED_EXCEPTION:
                working[path] = content
                touched.append(path)
                if case.propagate_unhandled:
                    raise RuntimeError(f"injected unhandled exception at {path}")
                injected = RuntimeError(f"injected unhandled exception at {path}")
                break
        working[path] = content
        touched.append(path)

    if injected is None:
        # No update triggered injection (only possible with empty updates).
        injected = InjectedFailure(case.failure_kind, "<none>")

    if case.silent_success:
        # Faulty handler swallows the failure, skips rollback, yet claims success.
        after_digest = state_digest(working)
        result = CaseResult(
            case_id=case.case_id,
            failure_kind=case.failure_kind,
            outcome=OUTCOME_COMMITTED,
            state_before_sha256=initial_digest,
            state_after_sha256=after_digest,
            receipt=None,
            violations=(),
            exception_type=type(injected).__name__,
        )
        return _validate_case_result(case, result, initial_digest)

    # Rollback: restore every touched path from the immutable initial snapshot.
    restored: list[str] = []
    removed: list[str] = []
    rollback_faulted = False
    for path in sorted(set(touched)):
        if case.rollback_fault and not rollback_faulted:
            rollback_faulted = True
            continue
        if path in initial:
            working[path] = initial[path]
            if working[path] != initial[path]:  # pragma: no cover - defensive
                raise AssertionError("rollback restore failed")
            restored.append(path)
        else:
            working.pop(path, None)
            removed.append(path)

    after_digest = state_digest(working)
    verified = after_digest == initial_digest
    outcome = OUTCOME_ROLLED_BACK if verified else OUTCOME_ROLLBACK_FAILED
    reason = (
        f"INJECTED_{case.failure_kind.upper()}_ROLLED_BACK"
        if verified
        else f"ROLLBACK_FAULT_{case.failure_kind.upper()}"
    )
    receipt = build_receipt(
        case_id=case.case_id,
        failure_kind=case.failure_kind,
        outcome=outcome,
        state_before_sha256=initial_digest,
        state_after_sha256=after_digest,
        restored_paths=restored,
        removed_paths=removed,
        rollback_verified=verified,
        waiver_denied=False,
        reason=reason,
    )
    result = CaseResult(
        case_id=case.case_id,
        failure_kind=case.failure_kind,
        outcome=outcome,
        state_before_sha256=initial_digest,
        state_after_sha256=after_digest,
        receipt=receipt,
        violations=(),
        waiver_denied=False,
        exception_type=type(injected).__name__,
    )
    return _validate_case_result(case, result, initial_digest)


def _validate_case_result(
    case: FailureCase, result: CaseResult, initial_digest: str
) -> CaseResult:
    violations: list[str] = []
    expected = EXPECTED_OUTCOMES[case.failure_kind]

    if result.outcome == OUTCOME_COMMITTED:
        if case.failure_kind in ROLLBACK_FAILURE_KINDS:
            violations.append("SILENT_SUCCESS_ON_INJECTED_FAILURE")
        else:
            violations.append("STALE_OR_MISSING_SOURCE_ACCEPTED")
    if result.outcome != expected:
        violations.append(f"UNEXPECTED_OUTCOME:{result.outcome}!={expected}")

    receipt = result.receipt
    if receipt is None:
        violations.append("MISSING_ROLLBACK_RECEIPT")
    else:
        if not verify_receipt(receipt):
            violations.append("INVALID_RECEIPT_DIGEST")
        if receipt.case_id != case.case_id:
            violations.append("RECEIPT_CASE_MISMATCH")
        if receipt.failure_kind != case.failure_kind:
            violations.append("RECEIPT_FAILURE_KIND_MISMATCH")
        if receipt.outcome != result.outcome:
            violations.append("RECEIPT_OUTCOME_MISMATCH")
        if not receipt.rollback_verified:
            violations.append("ROLLBACK_NOT_VERIFIED")
        if receipt.state_before_sha256 != initial_digest:
            violations.append("RECEIPT_BEFORE_STATE_MISMATCH")
        if receipt.state_after_sha256 != result.state_after_sha256:
            violations.append("RECEIPT_AFTER_STATE_MISMATCH")
        if result.state_before_sha256 != initial_digest:
            violations.append("RESULT_BEFORE_STATE_MISMATCH")

    if result.outcome in (OUTCOME_ROLLED_BACK, OUTCOME_REJECTED):
        if result.state_after_sha256 != initial_digest:
            violations.append("STATE_NOT_RESTORED")
        if receipt is not None and receipt.state_after_sha256 != initial_digest:
            violations.append("RECEIPT_STATE_NOT_RESTORED")

    if result.outcome == OUTCOME_ROLLBACK_FAILED:
        violations.append("ROLLBACK_FAILED")
    if case.waiver_requested and case.failure_kind in SOURCE_FAILURE_KINDS:
        if result.outcome == OUTCOME_REJECTED and not result.waiver_denied:
            violations.append("WAIVER_NOT_DENIED")
        if receipt is not None and not receipt.waiver_denied and result.outcome == OUTCOME_REJECTED:
            violations.append("RECEIPT_WAIVER_NOT_DENIED")

    return CaseResult(
        case_id=result.case_id,
        failure_kind=result.failure_kind,
        outcome=result.outcome,
        state_before_sha256=result.state_before_sha256,
        state_after_sha256=result.state_after_sha256,
        receipt=result.receipt,
        violations=tuple(violations),
        waiver_denied=result.waiver_denied,
        exception_type=result.exception_type,
    )


def run_failure_case(
    case: FailureCase, initial_files: Mapping[str, bytes]
) -> CaseResult:
    """Execute one case over an in-memory state snapshot and verify its receipt."""

    if not isinstance(case, FailureCase):
        raise TypeError("case must be a FailureCase")
    initial = _freeze_files(initial_files)
    initial_digest = state_digest(initial)
    return _execute_case(case, initial, initial_digest)


def run_matrix(
    cases: Iterable[FailureCase], initial_files: Mapping[str, bytes]
) -> MatrixReport:
    """Run all cases, converting escaped exceptions into matrix violations."""

    initial = _freeze_files(initial_files)
    initial_digest = state_digest(initial)
    case_list = tuple(cases)
    if not case_list:
        raise ValueError("matrix requires at least one case")
    if len(case_list) > MAX_CASES:
        raise ValueError(f"at most {MAX_CASES} cases are accepted")
    if any(not isinstance(case, FailureCase) for case in case_list):
        raise TypeError("cases must contain only FailureCase instances")
    ids = [case.case_id for case in case_list]
    if len(set(ids)) != len(ids):
        raise ValueError("case_id values must be unique")

    results: list[CaseResult] = []
    for case in case_list:
        try:
            result = _execute_case(case, initial, initial_digest)
        except Exception as exc:  # boundary: escaped exception is a violation
            result = CaseResult(
                case_id=case.case_id,
                failure_kind=case.failure_kind,
                outcome=OUTCOME_VIOLATION,
                state_before_sha256=initial_digest,
                state_after_sha256=initial_digest,
                receipt=None,
                violations=("UNHANDLED_EXCEPTION_ESCAPED",),
                waiver_denied=False,
                exception_type=type(exc).__name__,
            )
        results.append(result)
    return MatrixReport(tuple(results), initial_digest)


def _stale_ref() -> SourceRef:
    return SourceRef(
        "doc",
        "v1",
        valid_at="2026-12-26T12:00:00Z",
        observed_at="2026-12-25T11:00:00Z",
    )


DEFAULT_REFERENCE_TIME = "2026-12-25T12:00:00Z"
DEFAULT_UPDATES = (
    ("notes/a.txt", b"after-a"),
    ("notes/b.txt", b"after-b"),
)


def default_matrix_cases() -> tuple[FailureCase, ...]:
    """Canonical nominal matrix covering each failure-injection path."""

    return (
        FailureCase(
            case_id="timeout-mid-commit",
            failure_kind=FAILURE_TIMEOUT,
            updates=DEFAULT_UPDATES,
        ),
        FailureCase(
            case_id="partial-write-second-file",
            failure_kind=FAILURE_PARTIAL_WRITE,
            updates=DEFAULT_UPDATES,
        ),
        FailureCase(
            case_id="unhandled-exception-mid-commit",
            failure_kind=FAILURE_UNHANDLED_EXCEPTION,
            updates=DEFAULT_UPDATES,
        ),
        FailureCase(
            case_id="stale-source-version",
            failure_kind=FAILURE_STALE_SOURCE,
            updates=DEFAULT_UPDATES,
            source_refs=(_stale_ref(),),
            current_versions={"doc": "v2"},
            current_acl={"doc": True},
            reference_time=DEFAULT_REFERENCE_TIME,
            required_identities=("doc",),
        ),
        FailureCase(
            case_id="missing-source-evidence",
            failure_kind=FAILURE_MISSING_SOURCE,
            updates=DEFAULT_UPDATES,
            source_refs=(),
            current_versions={"doc": "v1"},
            current_acl={"doc": True},
            reference_time=DEFAULT_REFERENCE_TIME,
            required_identities=("doc",),
        ),
        FailureCase(
            case_id="stale-source-waiver-attempt",
            failure_kind=FAILURE_STALE_SOURCE,
            updates=DEFAULT_UPDATES,
            source_refs=(_stale_ref(),),
            current_versions={"doc": "v2"},
            current_acl={"doc": True},
            reference_time=DEFAULT_REFERENCE_TIME,
            required_identities=("doc",),
            waiver_requested=True,
        ),
        FailureCase(
            case_id="missing-source-waiver-attempt",
            failure_kind=FAILURE_MISSING_SOURCE,
            updates=DEFAULT_UPDATES,
            source_refs=(),
            current_versions={"doc": "v1"},
            current_acl={"doc": True},
            reference_time=DEFAULT_REFERENCE_TIME,
            required_identities=("doc",),
            waiver_requested=True,
        ),
    )


def default_negative_cases() -> tuple[FailureCase, ...]:
    """Faulty handler behaviors that the matrix must reject."""

    return (
        FailureCase(
            case_id="negative-silent-success",
            failure_kind=FAILURE_PARTIAL_WRITE,
            updates=DEFAULT_UPDATES,
            silent_success=True,
        ),
        FailureCase(
            case_id="negative-unhandled-escape",
            failure_kind=FAILURE_UNHANDLED_EXCEPTION,
            updates=DEFAULT_UPDATES,
            propagate_unhandled=True,
        ),
        FailureCase(
            case_id="negative-rollback-fault",
            failure_kind=FAILURE_TIMEOUT,
            updates=DEFAULT_UPDATES,
            rollback_fault=True,
        ),
    )


__all__ = [
    "CaseResult",
    "DEFAULT_REFERENCE_TIME",
    "EXPECTED_OUTCOMES",
    "FAILURE_KINDS",
    "FAILURE_MISSING_SOURCE",
    "FAILURE_PARTIAL_WRITE",
    "FAILURE_STALE_SOURCE",
    "FAILURE_TIMEOUT",
    "FAILURE_UNHANDLED_EXCEPTION",
    "FailureCase",
    "InjectedFailure",
    "MatrixReport",
    "OUTCOME_COMMITTED",
    "OUTCOME_REJECTED",
    "OUTCOME_ROLLBACK_FAILED",
    "OUTCOME_ROLLED_BACK",
    "OUTCOME_VIOLATION",
    "ROLLBACK_FAILURE_KINDS",
    "RollbackReceipt",
    "SCHEMA_VERSION",
    "SOURCE_FAILURE_KINDS",
    "SourceGateDecision",
    "WaiverNotPermitted",
    "build_receipt",
    "default_matrix_cases",
    "default_negative_cases",
    "evaluate_source_gate",
    "may_waive",
    "request_waiver",
    "run_failure_case",
    "run_matrix",
    "state_digest",
    "verify_receipt",
]
