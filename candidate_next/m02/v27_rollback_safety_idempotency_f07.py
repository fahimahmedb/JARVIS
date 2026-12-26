"""Fail-closed, idempotent rollback for F07/F08 partial mutation recovery.

This is a deterministic local decision adapter, not a production registry.  It
uses immutable snapshots and an append-only transition journal to detect state
that changed without a corresponding record.  Rollback is split into preparation
and completion: caller-supplied step observations must prove every precondition
and postcondition before a recovered state is returned.  A failed or partial
attempt therefore never exposes a partially restored state.

The module performs no I/O, starts no process, and mutates no caller-owned value.
``apply_recorded_mutation`` and successful rollback return new local value objects;
they do not claim that an external or production mutation occurred.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
import hashlib
from itertools import islice
import json
from types import MappingProxyType
from typing import Any, Optional

SCHEMA_VERSION = "jarvis.rollback-safety.v27.f07-f08"
MUTATION = "MUTATION"
ROLLBACK = "ROLLBACK"
READY = "READY"
RESTORED = "RESTORED"
ALREADY_SAFE = "ALREADY_SAFE"
REJECTED = "REJECTED"

MAX_IDENTIFIER_LENGTH = 128
MAX_REASON_LENGTH = 256
MAX_ENTRIES = 256
MAX_VALUE_LENGTH = 100_000
MAX_SNAPSHOTS = 64
MAX_TRANSITIONS = 1024
MAX_STEP_RESULTS = MAX_ENTRIES

_DIGEST_HEX = frozenset("0123456789abcdef")


def _require_identifier(name: str, value: object) -> None:
    if (
        type(value) is not str
        or not value
        or len(value) > MAX_IDENTIFIER_LENGTH
        or value != value.strip()
    ):
        raise ValueError(f"{name} must be a non-empty trimmed bounded string")


def _require_digest(name: str, value: object) -> None:
    if (
        type(value) is not str
        or len(value) != 64
        or any(character not in _DIGEST_HEX for character in value)
    ):
        raise ValueError(f"{name} must be a lowercase SHA-256 hexadecimal digest")


def _optional_digest(name: str, value: object) -> None:
    if value is not None:
        _require_digest(name, value)


def _require_value(name: str, value: object, *, optional: bool) -> None:
    if optional and value is None:
        return
    if type(value) is not str or len(value) > MAX_VALUE_LENGTH:
        raise ValueError(f"{name} must be bounded text" + (" or None" if optional else ""))


def _bounded_tuple(name: str, values: object, limit: int) -> tuple:
    if isinstance(values, (str, bytes, bytearray)) or not isinstance(values, Iterable):
        raise TypeError(f"{name} must be an iterable")
    result = tuple(islice(iter(values), limit + 1))
    if len(result) > limit:
        raise ValueError(f"{name} has too many entries")
    return result


def _freeze_entries(name: str, value: object) -> Mapping[str, str]:
    if not isinstance(value, Mapping):
        raise TypeError(f"{name} must be a mapping")
    if len(value) > MAX_ENTRIES:
        raise ValueError(f"{name} has too many entries")
    copied = {}
    for key, item in value.items():
        _require_identifier(f"{name} key", key)
        _require_value(f"{name}[{key!r}]", item, optional=False)
        copied[key] = item
    return MappingProxyType(copied)


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _hash_json(value: Any) -> str:
    return hashlib.sha256(_canonical_json(value).encode("utf-8")).hexdigest()


def _state_digest(target_id: str, entries: Mapping[str, str]) -> str:
    return _hash_json(
        {
            "schema": SCHEMA_VERSION,
            "target_id": target_id,
            "entries": dict(entries),
        }
    )


def state_digest(target_id: str, entries: Mapping[str, str]) -> str:
    """Commit to both target identity and the exact logical state bytes."""

    _require_identifier("target_id", target_id)
    copied = _freeze_entries("entries", entries)
    return _state_digest(target_id, copied)


@dataclass(frozen=True)
class ValidationIssue:
    code: str
    path: str
    message: str

    def as_dict(self) -> dict[str, str]:
        return {"code": self.code, "path": self.path, "message": self.message}


@dataclass(frozen=True)
class StateSnapshot:
    """Immutable, content-addressed state for exactly one target identity."""

    target_id: str
    entries: Mapping[str, str]

    def __post_init__(self) -> None:
        _require_identifier("target_id", self.target_id)
        object.__setattr__(self, "entries", _freeze_entries("entries", self.entries))

    @property
    def digest(self) -> str:
        return _state_digest(self.target_id, self.entries)

    @property
    def snapshot_id(self) -> str:
        return self.digest


@dataclass(frozen=True)
class ValueChange:
    """One exact replacement; ``None`` denotes an absent key, never text."""

    path: str
    before: Optional[str]
    after: Optional[str]

    def __post_init__(self) -> None:
        _require_identifier("path", self.path)
        _require_value("before", self.before, optional=True)
        _require_value("after", self.after, optional=True)
        if self.before == self.after:
            raise ValueError("a recorded change must alter the value")

    def as_dict(self) -> dict[str, Optional[str]]:
        return {"path": self.path, "before": self.before, "after": self.after}


@dataclass(frozen=True)
class StateTransition:
    """Hash-linked record of a complete logical mutation or rollback."""

    sequence: int
    request_id: str
    operation: str
    target_id: str
    before_state_digest: str
    after_state_digest: str
    changes: tuple[ValueChange, ...]
    previous_digest: Optional[str]

    def __post_init__(self) -> None:
        if type(self.sequence) is not int or self.sequence < 0:
            raise ValueError("sequence must be a non-negative integer")
        _require_identifier("request_id", self.request_id)
        if self.operation not in (MUTATION, ROLLBACK):
            raise ValueError("operation must be MUTATION or ROLLBACK")
        _require_identifier("target_id", self.target_id)
        _require_digest("before_state_digest", self.before_state_digest)
        _require_digest("after_state_digest", self.after_state_digest)
        changes = _bounded_tuple("changes", self.changes, MAX_STEP_RESULTS)
        if not changes or any(not isinstance(item, ValueChange) for item in changes):
            raise ValueError("a transition requires ValueChange entries")
        paths = [item.path for item in changes]
        if paths != sorted(set(paths)):
            raise ValueError("transition changes must have unique sorted paths")
        _optional_digest("previous_digest", self.previous_digest)
        object.__setattr__(self, "changes", changes)

    def body(self) -> dict[str, Any]:
        return {
            "schema": SCHEMA_VERSION,
            "sequence": self.sequence,
            "request_id": self.request_id,
            "operation": self.operation,
            "target_id": self.target_id,
            "before_state_digest": self.before_state_digest,
            "after_state_digest": self.after_state_digest,
            "changes": [item.as_dict() for item in self.changes],
            "previous_digest": self.previous_digest,
        }

    @property
    def digest(self) -> str:
        return _hash_json(self.body())


@dataclass(frozen=True)
class RecoveryState:
    """Snapshots, replayable journal, and separately observed current entries.

    Construction intentionally permits digest and journal inconsistencies so the
    rollback boundary can reject corrupted or silently mutated states closed.
    """

    target_id: str
    snapshots: tuple[StateSnapshot, ...]
    origin_snapshot_digest: str
    transitions: tuple[StateTransition, ...]
    entries: Mapping[str, str]

    def __post_init__(self) -> None:
        _require_identifier("target_id", self.target_id)
        snapshots = _bounded_tuple("snapshots", self.snapshots, MAX_SNAPSHOTS)
        if any(not isinstance(item, StateSnapshot) for item in snapshots):
            raise TypeError("snapshots must contain StateSnapshot values")
        transitions = _bounded_tuple("transitions", self.transitions, MAX_TRANSITIONS)
        if any(not isinstance(item, StateTransition) for item in transitions):
            raise TypeError("transitions must contain StateTransition values")
        _require_digest("origin_snapshot_digest", self.origin_snapshot_digest)
        object.__setattr__(self, "snapshots", snapshots)
        object.__setattr__(self, "transitions", transitions)
        object.__setattr__(self, "entries", _freeze_entries("entries", self.entries))

    @property
    def current_digest(self) -> str:
        return _state_digest(self.target_id, self.entries)

    @property
    def head_digest(self) -> Optional[str]:
        return self.transitions[-1].digest if self.transitions else None


@dataclass(frozen=True)
class RollbackRequest:
    """Idempotency key, exact snapshot, target, and optimistic source precondition."""

    request_id: str
    target_id: str
    snapshot_digest: str
    expected_state_digest: str
    reason: str = "restore verified snapshot"

    def __post_init__(self) -> None:
        _require_identifier("request_id", self.request_id)
        _require_identifier("target_id", self.target_id)
        _require_digest("snapshot_digest", self.snapshot_digest)
        _require_digest("expected_state_digest", self.expected_state_digest)
        if (
            type(self.reason) is not str
            or not self.reason
            or len(self.reason) > MAX_REASON_LENGTH
            or self.reason != self.reason.strip()
        ):
            raise ValueError("reason must be non-empty, trimmed, and bounded")


@dataclass(frozen=True)
class RollbackStepResult:
    """Observed result for one staged step, supplied by an admitted integration."""

    path: str
    applied: bool
    observed_before: Optional[str]
    observed_after: Optional[str]
    error: str = ""

    def __post_init__(self) -> None:
        _require_identifier("path", self.path)
        if type(self.applied) is not bool:
            raise TypeError("applied must be a bool")
        _require_value("observed_before", self.observed_before, optional=True)
        _require_value("observed_after", self.observed_after, optional=True)
        if type(self.error) is not str or len(self.error) > MAX_REASON_LENGTH:
            raise ValueError("error must be bounded text")

    def as_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "applied": self.applied,
            "observed_before": self.observed_before,
            "observed_after": self.observed_after,
            "error": self.error,
        }


@dataclass(frozen=True)
class RollbackEvidence:
    """Immutable divergence evidence retained on both success and refusal."""

    request_id: str
    target_id: str
    snapshot_digest: str
    expected_state_digest: str
    observed_state_digest: str
    recorded_state_digest: Optional[str]
    journal_digest: str
    divergent_paths: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "request_id": self.request_id,
            "target_id": self.target_id,
            "snapshot_digest": self.snapshot_digest,
            "expected_state_digest": self.expected_state_digest,
            "observed_state_digest": self.observed_state_digest,
            "recorded_state_digest": self.recorded_state_digest,
            "journal_digest": self.journal_digest,
            "divergent_paths": list(self.divergent_paths),
        }


@dataclass(frozen=True)
class RollbackPlan:
    request: RollbackRequest
    source_state: RecoveryState
    snapshot: StateSnapshot
    changes: tuple[ValueChange, ...]

    @property
    def digest(self) -> str:
        return _hash_json(
            {
                "schema": SCHEMA_VERSION,
                "request_id": self.request.request_id,
                "source_state_digest": self.source_state.current_digest,
                "source_head_digest": self.source_state.head_digest,
                "snapshot_digest": self.snapshot.digest,
                "changes": [item.as_dict() for item in self.changes],
            }
        )


@dataclass(frozen=True)
class RollbackPreparation:
    status: str
    state: RecoveryState
    request: RollbackRequest
    plan: Optional[RollbackPlan]
    issues: tuple[ValidationIssue, ...]
    evidence: RollbackEvidence

    @property
    def ready(self) -> bool:
        return self.status == READY and self.plan is not None and not self.issues

    @property
    def error_codes(self) -> tuple[str, ...]:
        return tuple(issue.code for issue in self.issues)


@dataclass(frozen=True)
class RollbackDecision:
    """Terminal local decision; rejected attempts retain only the source state."""

    status: str
    request_id: str
    target_id: str
    snapshot_digest: str
    preserved_state: RecoveryState
    recovered_state: Optional[RecoveryState]
    plan_digest: Optional[str]
    issues: tuple[ValidationIssue, ...]
    evidence: RollbackEvidence
    step_results: tuple[RollbackStepResult, ...] = ()

    @property
    def accepted(self) -> bool:
        return self.status in (RESTORED, ALREADY_SAFE) and self.recovered_state is not None

    @property
    def rollback_performed(self) -> bool:
        return self.status == RESTORED and self.accepted

    @property
    def mutation_count(self) -> int:
        return 1 if self.rollback_performed else 0

    @property
    def safe_state(self) -> RecoveryState:
        return self.recovered_state if self.accepted else self.preserved_state

    @property
    def production_mutated(self) -> bool:
        return False

    @property
    def error_codes(self) -> tuple[str, ...]:
        return tuple(issue.code for issue in self.issues)

    @property
    def receipt_digest(self) -> str:
        return _hash_json(self.as_dict())

    def as_dict(self) -> dict[str, Any]:
        return {
            "schema": SCHEMA_VERSION,
            "status": self.status,
            "accepted": self.accepted,
            "request_id": self.request_id,
            "target_id": self.target_id,
            "snapshot_digest": self.snapshot_digest,
            "preserved_state_digest": self.preserved_state.current_digest,
            "recovered_state_digest": (
                self.recovered_state.current_digest if self.recovered_state is not None else None
            ),
            "recovered_head_digest": (
                self.recovered_state.head_digest if self.recovered_state is not None else None
            ),
            "plan_digest": self.plan_digest,
            "rollback_performed": self.rollback_performed,
            "mutation_count": self.mutation_count,
            "production_mutated": False,
            "issues": [issue.as_dict() for issue in self.issues],
            "evidence": self.evidence.as_dict(),
            "step_results": [item.as_dict() for item in self.step_results],
        }


def _issue(code: str, path: str, message: str) -> ValidationIssue:
    return ValidationIssue(code, path, message)


def _ordered(issues: Iterable[ValidationIssue]) -> tuple[ValidationIssue, ...]:
    return tuple(sorted(issues, key=lambda item: (item.code, item.path, item.message)))


def _apply_changes(entries: Mapping[str, str], changes: Iterable[ValueChange]) -> dict[str, str]:
    staged = dict(entries)
    for change in changes:
        if change.after is None:
            staged.pop(change.path, None)
        else:
            staged[change.path] = change.after
    return staged


def _state_integrity(
    state: RecoveryState,
) -> tuple[list[ValidationIssue], Optional[dict[str, str]], tuple[str, ...]]:
    issues = []
    snapshots = {}
    for index, snapshot in enumerate(state.snapshots):
        path = f"snapshots[{index}]"
        if snapshot.target_id != state.target_id:
            issues.append(
                _issue(
                    "SNAPSHOT_TARGET_MISMATCH",
                    path,
                    "A retained snapshot belongs to another target identity.",
                )
            )
        if snapshot.digest in snapshots:
            issues.append(
                _issue("STATE_INTEGRITY_FAILURE", path, "Duplicate snapshot digest.")
            )
        else:
            snapshots[snapshot.digest] = snapshot

    origin = snapshots.get(state.origin_snapshot_digest)
    if origin is None or origin.target_id != state.target_id:
        issues.append(
            _issue(
                "ORIGIN_SNAPSHOT_MISSING",
                "origin_snapshot_digest",
                "The exact trusted origin snapshot is unavailable.",
            )
        )
        return issues, None, ()

    replayed = dict(origin.entries)
    previous = None
    for index, transition in enumerate(state.transitions):
        path = f"transitions[{index}]"
        expected_previous = previous.digest if previous is not None else None
        if transition.sequence != index or transition.previous_digest != expected_previous:
            issues.append(
                _issue(
                    "STATE_INTEGRITY_FAILURE",
                    path,
                    "Transition sequence or parent digest is invalid.",
                )
            )
        if transition.target_id != state.target_id:
            issues.append(
                _issue(
                    "STATE_INTEGRITY_FAILURE",
                    path,
                    "Transition target differs from the recovery target.",
                )
            )
        if transition.before_state_digest != _state_digest(state.target_id, replayed):
            issues.append(
                _issue(
                    "STATE_INTEGRITY_FAILURE",
                    path,
                    "Transition source is not the replayed journal state.",
                )
            )
        for change in transition.changes:
            if replayed.get(change.path) != change.before:
                issues.append(
                    _issue(
                        "STATE_INTEGRITY_FAILURE",
                        f"{path}.changes.{change.path}",
                        "A recorded before-value does not match replayed evidence.",
                    )
                )
        replayed = _apply_changes(replayed, transition.changes)
        if transition.after_state_digest != _state_digest(state.target_id, replayed):
            issues.append(
                _issue(
                    "STATE_INTEGRITY_FAILURE",
                    path,
                    "Transition destination does not match its complete changes.",
                )
            )
        if transition.operation == ROLLBACK:
            destination = snapshots.get(transition.after_state_digest)
            if destination is None or destination.entries != replayed:
                issues.append(
                    _issue(
                        "STATE_INTEGRITY_FAILURE",
                        path,
                        "A rollback destination is not an exact retained snapshot.",
                    )
                )
        previous = transition

    recorded = dict(replayed)
    divergent = tuple(
        sorted(
            path
            for path in set(recorded) | set(state.entries)
            if recorded.get(path) != state.entries.get(path)
        )
    )
    if divergent:
        issues.append(
            _issue(
                "UNRECORDED_MUTATION",
                "entries",
                "Observed entries diverge from the complete recorded journal state.",
            )
        )
    return issues, recorded, divergent


def _journal_digest(state: RecoveryState) -> str:
    return _hash_json(
        {
            "schema": SCHEMA_VERSION,
            "transition_digests": [item.digest for item in state.transitions],
        }
    )


def _evidence(
    state: RecoveryState,
    request: RollbackRequest,
    recorded: Optional[Mapping[str, str]],
    divergent: tuple[str, ...],
) -> RollbackEvidence:
    return RollbackEvidence(
        request_id=request.request_id,
        target_id=state.target_id,
        snapshot_digest=request.snapshot_digest,
        expected_state_digest=request.expected_state_digest,
        observed_state_digest=state.current_digest,
        recorded_state_digest=(
            _state_digest(state.target_id, recorded) if recorded is not None else None
        ),
        journal_digest=_journal_digest(state),
        divergent_paths=divergent,
    )


def _preparation(
    state: RecoveryState,
    request: RollbackRequest,
    status: str,
    plan: Optional[RollbackPlan],
    issues: Iterable[ValidationIssue],
    recorded: Optional[Mapping[str, str]],
    divergent: tuple[str, ...],
) -> RollbackPreparation:
    return RollbackPreparation(
        status=status,
        state=state,
        request=request,
        plan=plan,
        issues=_ordered(issues),
        evidence=_evidence(state, request, recorded, divergent),
    )


def prepare_rollback(state: RecoveryState, request: RollbackRequest) -> RollbackPreparation:
    """Validate all evidence and return a plan without changing any state."""

    if not isinstance(state, RecoveryState):
        raise TypeError("state must be a RecoveryState")
    if not isinstance(request, RollbackRequest):
        raise TypeError("request must be a RollbackRequest")

    integrity_issues, recorded, divergent = _state_integrity(state)
    issues = list(integrity_issues)
    if request.target_id != state.target_id:
        issues.append(
            _issue(
                "TARGET_IDENTITY_MISMATCH",
                "request.target_id",
                "The request and recovery state name different targets.",
            )
        )
    snapshot = next(
        (
            item
            for item in state.snapshots
            if item.digest == request.snapshot_digest
            and item.target_id == request.target_id == state.target_id
        ),
        None,
    )
    if snapshot is None:
        issues.append(
            _issue(
                "TARGET_SNAPSHOT_MISSING",
                "request.snapshot_digest",
                "No exact retained snapshot matches both digest and target identity.",
            )
        )

    if issues or snapshot is None:
        return _preparation(
            state, request, REJECTED, None, issues, recorded, divergent
        )

    matching_rollbacks = [
        item
        for item in state.transitions
        if item.operation == ROLLBACK and item.request_id == request.request_id
    ]
    if matching_rollbacks:
        completed = matching_rollbacks[-1]
        if completed.after_state_digest != snapshot.digest:
            return _preparation(
                state,
                request,
                REJECTED,
                None,
                [
                    _issue(
                        "REQUEST_ID_CONFLICT",
                        "request.request_id",
                        "The idempotency key was consumed for another snapshot.",
                    )
                ],
                recorded,
                divergent,
            )
        if state.transitions[-1] is completed and state.entries == snapshot.entries:
            return _preparation(
                state, request, ALREADY_SAFE, None, (), recorded, divergent
            )
        return _preparation(
            state,
            request,
            REJECTED,
            None,
            [
                _issue(
                    "REQUEST_ID_ALREADY_CONSUMED",
                    "request.request_id",
                    "A later transition requires a new explicitly reviewed request key.",
                )
            ],
            recorded,
            divergent,
        )

    # A source precondition applies before a new transition, not to the exact
    # terminal retry whose successful rollback necessarily changed that source.
    if request.expected_state_digest != state.current_digest:
        return _preparation(
            state,
            request,
            REJECTED,
            None,
            [
                _issue(
                    "STALE_SOURCE_STATE",
                    "request.expected_state_digest",
                    "The observed source changed after this request was prepared.",
                )
            ],
            recorded,
            divergent,
        )

    if state.entries == snapshot.entries:
        return _preparation(state, request, ALREADY_SAFE, None, (), recorded, divergent)

    changes = tuple(
        ValueChange(path, state.entries.get(path), snapshot.entries.get(path))
        for path in sorted(set(state.entries) | set(snapshot.entries))
        if state.entries.get(path) != snapshot.entries.get(path)
    )
    plan = RollbackPlan(request, state, snapshot, changes)
    return _preparation(state, request, READY, plan, (), recorded, divergent)


def _decision(
    preparation: RollbackPreparation,
    status: str,
    issues: Iterable[ValidationIssue],
    recovered: Optional[RecoveryState],
    step_results: tuple[RollbackStepResult, ...] = (),
) -> RollbackDecision:
    return RollbackDecision(
        status=status,
        request_id=preparation.request.request_id,
        target_id=preparation.state.target_id,
        snapshot_digest=preparation.request.snapshot_digest,
        preserved_state=preparation.state,
        recovered_state=recovered,
        plan_digest=preparation.plan.digest if preparation.plan is not None else None,
        issues=_ordered(issues),
        evidence=preparation.evidence,
        step_results=step_results,
    )


def complete_rollback(
    preparation: RollbackPreparation,
    step_results: Iterable[RollbackStepResult] = (),
) -> RollbackDecision:
    """Return a recovered value only after every staged observation is exact.

    Successful earlier steps do not waive a later failure.  Their observations are
    retained in the rejected receipt, while ``recovered_state`` remains ``None``.
    """

    if not isinstance(preparation, RollbackPreparation):
        raise TypeError("preparation must be a RollbackPreparation")
    if not preparation.ready:
        return _decision(preparation, preparation.status, preparation.issues, (
            preparation.state if preparation.status == ALREADY_SAFE else None
        ))
    try:
        results = _bounded_tuple("step_results", step_results, MAX_STEP_RESULTS)
    except (TypeError, ValueError) as exc:
        return _decision(
            preparation,
            REJECTED,
            [_issue("PARTIAL_ROLLBACK_BLOCKED", "step_results", str(exc))],
            None,
        )
    if any(not isinstance(item, RollbackStepResult) for item in results):
        return _decision(
            preparation,
            REJECTED,
            [
                _issue(
                    "PARTIAL_ROLLBACK_BLOCKED",
                    "step_results",
                    "Every step observation must be a RollbackStepResult.",
                )
            ],
            None,
        )

    plan = preparation.plan
    assert plan is not None  # established by RollbackPreparation.ready
    expected = {change.path: change for change in plan.changes}
    observed = {}
    issues = []
    for index, result in enumerate(results):
        path = f"step_results[{index}]"
        if result.path not in expected:
            issues.append(
                _issue("PARTIAL_ROLLBACK_BLOCKED", path, "Unexpected rollback step.")
            )
            continue
        if result.path in observed:
            issues.append(
                _issue("PARTIAL_ROLLBACK_BLOCKED", path, "Duplicate rollback step.")
            )
            continue
        observed[result.path] = result

    for path, change in expected.items():
        result = observed.get(path)
        if result is None:
            issues.append(
                _issue(
                    "PARTIAL_ROLLBACK_BLOCKED",
                    f"step_results.{path}",
                    "A planned rollback step has no completion evidence.",
                )
            )
            continue
        if not result.applied or result.error:
            issues.append(
                _issue(
                    "PARTIAL_ROLLBACK_BLOCKED",
                    f"step_results.{path}",
                    "A rollback step failed or reported an error.",
                )
            )
        if result.observed_before != change.before:
            issues.append(
                _issue(
                    "PARTIAL_ROLLBACK_BLOCKED",
                    f"step_results.{path}.observed_before",
                    "The staged source value differs from the approved plan.",
                )
            )
        if result.observed_after != change.after:
            issues.append(
                _issue(
                    "PARTIAL_ROLLBACK_BLOCKED",
                    f"step_results.{path}.observed_after",
                    "The staged result does not prove the exact target value.",
                )
            )

    if issues:
        return _decision(preparation, REJECTED, issues, None, results)

    staged = _apply_changes(plan.source_state.entries, plan.changes)
    if staged != plan.snapshot.entries:
        return _decision(
            preparation,
            REJECTED,
            [
                _issue(
                    "PARTIAL_ROLLBACK_BLOCKED",
                    "plan.changes",
                    "The complete staged state differs from the approved snapshot.",
                )
            ],
            None,
            results,
        )

    transition = StateTransition(
        sequence=len(plan.source_state.transitions),
        request_id=plan.request.request_id,
        operation=ROLLBACK,
        target_id=plan.source_state.target_id,
        before_state_digest=plan.source_state.current_digest,
        after_state_digest=plan.snapshot.digest,
        changes=plan.changes,
        previous_digest=plan.source_state.head_digest,
    )
    recovered = RecoveryState(
        target_id=plan.source_state.target_id,
        snapshots=plan.source_state.snapshots,
        origin_snapshot_digest=plan.source_state.origin_snapshot_digest,
        transitions=plan.source_state.transitions + (transition,),
        entries=plan.snapshot.entries,
    )
    recovered_issues, _, _ = _state_integrity(recovered)
    if recovered_issues or recovered.entries != plan.snapshot.entries:
        return _decision(
            preparation,
            REJECTED,
            [
                _issue(
                    "PARTIAL_ROLLBACK_BLOCKED",
                    "recovered_state",
                    "Postcondition validation failed; no recovered state is exposed.",
                )
            ],
            None,
            results,
        )
    return _decision(preparation, RESTORED, (), recovered, results)


def safe_idempotent_rollback(
    state: RecoveryState,
    request: RollbackRequest,
    step_results: Optional[Iterable[RollbackStepResult]] = None,
) -> RollbackDecision:
    """Prepare and complete a rollback, or return an effect-free safe no-op.

    Omitting ``step_results`` is appropriate only for this pure local adapter: it
    synthesizes exact observations for the staged values.  Integrations performing
    real writes must pass their independent observations explicitly.
    """

    preparation = prepare_rollback(state, request)
    if not preparation.ready or step_results is not None:
        return complete_rollback(preparation, () if step_results is None else step_results)
    plan = preparation.plan
    assert plan is not None
    observations = tuple(
        RollbackStepResult(change.path, True, change.before, change.after)
        for change in plan.changes
    )
    return complete_rollback(preparation, observations)


def apply_recorded_mutation(
    state: RecoveryState,
    mutation_id: str,
    changes: Mapping[str, Optional[str]],
) -> RecoveryState:
    """Return a new journaled state for local fixtures and admitted integration.

    ``changes`` maps paths to their desired after-values; ``None`` deletes a path.
    Existing state must first pass the same replay and unrecorded-drift checks.
    """

    if not isinstance(state, RecoveryState):
        raise TypeError("state must be a RecoveryState")
    _require_identifier("mutation_id", mutation_id)
    if not isinstance(changes, Mapping):
        raise TypeError("changes must be a mapping")
    if len(changes) > MAX_ENTRIES:
        raise ValueError("changes has too many entries")
    issues, _, _ = _state_integrity(state)
    if issues:
        raise ValueError("cannot mutate an invalid or unrecorded-drift state")

    desired = {}
    for path, after in changes.items():
        _require_identifier("change path", path)
        _require_value("change after", after, optional=True)
        desired[path] = after
    effective = tuple(
        ValueChange(path, state.entries.get(path), desired[path])
        for path in sorted(desired)
        if state.entries.get(path) != desired[path]
    )
    if not effective:
        raise ValueError("a recorded mutation requires at least one effective change")
    staged = _apply_changes(state.entries, effective)
    transition = StateTransition(
        sequence=len(state.transitions),
        request_id=mutation_id,
        operation=MUTATION,
        target_id=state.target_id,
        before_state_digest=state.current_digest,
        after_state_digest=_state_digest(state.target_id, staged),
        changes=effective,
        previous_digest=state.head_digest,
    )
    return RecoveryState(
        target_id=state.target_id,
        snapshots=state.snapshots,
        origin_snapshot_digest=state.origin_snapshot_digest,
        transitions=state.transitions + (transition,),
        entries=staged,
    )


# Descriptive integration aliases; all preserve the same two-phase fail-closed path.
idempotent_rollback = safe_idempotent_rollback
rollback_with_recovery = safe_idempotent_rollback
execute_rollback = safe_idempotent_rollback


__all__ = [
    "ALREADY_SAFE",
    "MAX_ENTRIES",
    "MUTATION",
    "READY",
    "REJECTED",
    "RESTORED",
    "ROLLBACK",
    "RecoveryState",
    "RollbackDecision",
    "RollbackEvidence",
    "RollbackPlan",
    "RollbackPreparation",
    "RollbackRequest",
    "RollbackStepResult",
    "SCHEMA_VERSION",
    "StateSnapshot",
    "StateTransition",
    "ValidationIssue",
    "ValueChange",
    "apply_recorded_mutation",
    "complete_rollback",
    "execute_rollback",
    "idempotent_rollback",
    "prepare_rollback",
    "rollback_with_recovery",
    "safe_idempotent_rollback",
    "state_digest",
]
