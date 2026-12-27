"""Pure chain: paraphrase scope transfer -> schema boundary -> rollback safety.

This local DEV component wires three already available M02 building blocks
without adding a new runtime, registry, or authority:

* ``v27_paraphrase_scope_transfer`` decides whether a paraphrase preserves
  canonical semantics.  Any scope, negation, content, provenance or direct
  control defect refuses the request *before* the schema boundary is reached,
  so paraphrase transfer can never widen scope;
* ``v27_schema_boundary_idempotency_f12`` enforces strict transport, size,
  schema and freshness boundaries and records a single acceptance per replay
  identifier.  A duplicate replay is ignored and never double-applied;
* ``v27_skill_evolution_rollback`` supplies deterministic, fail-closed rollback
  for an optional tentative skill-registry transition.  If a schema boundary
  is duplicate or invalid after a tentative transition, the prior active pin
  and chain state are restored.  Any rollback refusal or exception is surfaced
  as a blocking error and poisons the chain instead of being silently ignored.

No I/O, no network, no wall clock, no secrets, no production mutation.  Every
outcome keeps ``execution_status == "NOT_EXECUTED"`` and
``execution_admitted is False``.  Scope: local DEV candidate for M02; not a
product qualification.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Optional, Tuple

# Import the sibling modules through the same layout the caller used, so a
# package import and a flat discovery import never create two class copies.
if __package__:  # package layout (candidate_next.m02.*)
    from .v27_paraphrase_scope_transfer import (
        CONTENT,
        NEGATION,
        PAIR_PASS,
        SCOPE,
        ParaphrasePair,
        evaluate_pair,
    )
    from .v27_schema_boundary_idempotency_f12 import (
        BoundaryResult,
        IntentReplayGate,
    )
    from .v27_skill_evolution_rollback import (
        NOT_EXECUTED,
        RegistryState,
        RollbackDecision,
        deterministic_rollback,
    )
else:  # sibling layout (test discovery inserts this directory)
    from v27_paraphrase_scope_transfer import (
        CONTENT,
        NEGATION,
        PAIR_PASS,
        SCOPE,
        ParaphrasePair,
        evaluate_pair,
    )
    from v27_schema_boundary_idempotency_f12 import (
        BoundaryResult,
        IntentReplayGate,
    )
    from v27_skill_evolution_rollback import (
        NOT_EXECUTED,
        RegistryState,
        RollbackDecision,
        deterministic_rollback,
    )

SCHEMA_VERSION = "jarvis.m02.paraphrase-boundary-rollback-chain.v1"

APPLIED = "APPLIED"
DUPLICATE = "DUPLICATE"
REJECTED = "REJECTED"

TRANSFER_REJECTED = "PARAPHRASE_TRANSFER_REJECTED"
SCOPE_WIDENED = "SCOPE_WIDENED"
SCOPE_CHANGED = "SCOPE_CHANGED"
NEGATION_CHANGED = "NEGATION_CHANGED"
CONTENT_CHANGED = "CONTENT_CHANGED"

DUPLICATE_BOUNDARY_REQUEST = "DUPLICATE_BOUNDARY_REQUEST"
SCHEMA_BOUNDARY_REJECTED = "SCHEMA_BOUNDARY_REJECTED"

ROLLBACK_BLOCKED = "ROLLBACK_BLOCKED"
CHAIN_BLOCKED = "CHAIN_BLOCKED"
ROLLBACK_RESTORED = "RESTORED"
ROLLBACK_NOT_NEEDED = "NOT_NEEDED"

DEFAULT_ROLLBACK_REASON = "restore prior state after duplicate or invalid schema boundary"


class ChainBlockingError(RuntimeError):
    """Blocking chain error that callers must not ignore."""

    code = CHAIN_BLOCKED
    blocking = True

    def __init__(self, message: str, *, detail: str = "") -> None:
        full = f"{self.code}: {detail}" if detail else f"{self.code}: {message}"
        super().__init__(full)
        self.message = message
        self.detail = detail

    def as_dict(self) -> Dict[str, Any]:
        return {
            "schema": SCHEMA_VERSION,
            "code": self.code,
            "blocking": True,
            "message": self.message,
            "detail": self.detail,
            "execution_status": NOT_EXECUTED,
            "execution_admitted": False,
        }


class RollbackBlockedError(ChainBlockingError):
    """Rollback failed or returned an unusable verdict; blocks the chain."""

    code = ROLLBACK_BLOCKED


def _scope_issues(
    source_scope: Tuple[str, ...], paraphrase_scope: Tuple[str, ...]
) -> Tuple[str, ...]:
    if source_scope == paraphrase_scope:
        return ()
    issues = [SCOPE_CHANGED]
    if len(paraphrase_scope) > len(source_scope) or (
        set(source_scope) < set(paraphrase_scope)
    ):
        issues.append(SCOPE_WIDENED)
    return tuple(issues)


def _preserves_prior_records(prior: RegistryState, restored: RegistryState) -> bool:
    """The restored snapshot must keep every prior exact attestation and line."""

    restored_attestations = {
        item.revision.digest: item for item in restored.attestations
    }
    for attestation in prior.attestations:
        if restored_attestations.get(attestation.revision.digest) != attestation:
            return False
    if restored.lineage[: len(prior.lineage)] != prior.lineage:
        return False
    return True


def evaluate_scope_transfer(pair: ParaphrasePair) -> Dict[str, Any]:
    """Evaluate a paraphrase pair as a permission for schema-boundary intake.

    Admission requires a defect-free pair with exact canonical semantic
    equivalence (including ordered quantifier and negation scopes).  The
    result is detached data and never mutates the pair.
    """

    if not isinstance(pair, ParaphrasePair):
        raise TypeError("pair must be a ParaphrasePair instance")
    report = evaluate_pair(pair)
    differences = tuple(report["semantic_differences"])
    error_codes = []
    if report["status"] != PAIR_PASS:
        error_codes.append(TRANSFER_REJECTED)
    if SCOPE in differences:
        error_codes.extend(
            _scope_issues(
                pair.source.semantics.quantifier_scope,
                pair.paraphrase.semantics.quantifier_scope,
            )
        )
    if NEGATION in differences:
        error_codes.append(NEGATION_CHANGED)
    if CONTENT in differences:
        error_codes.append(CONTENT_CHANGED)
    for defect in report["defects"]:
        error_codes.append(str(defect["code"]))
    if not report["gold_equivalent"]:
        error_codes.append(TRANSFER_REJECTED)
    ordered = tuple(sorted(set(error_codes)))
    admitted = report["status"] == PAIR_PASS and report["gold_equivalent"] and not ordered
    return {
        "admitted": admitted,
        "pair_id": pair.pair_id,
        "status": report["status"],
        "gold_equivalent": bool(report["gold_equivalent"]),
        "semantic_differences": list(differences),
        "source_quantifier_scope": list(pair.source.semantics.quantifier_scope),
        "paraphrase_quantifier_scope": list(
            pair.paraphrase.semantics.quantifier_scope
        ),
        "source_negation_scope": list(pair.source.semantics.negation_scope),
        "paraphrase_negation_scope": list(pair.paraphrase.semantics.negation_scope),
        "independent_provenance": bool(report["independent_provenance"]),
        "error_codes": list(ordered),
        "report": deepcopy(report),
    }


@dataclass(frozen=True)
class ChainOutcome:
    """Detached result of one chain submission."""

    status: str
    replay_id: Optional[str]
    accepted: bool
    duplicate: bool
    applied: bool
    error_codes: Tuple[str, ...]
    paraphrase_pair_id: Optional[str]
    paraphrase_status: Optional[str]
    boundary: Optional[BoundaryResult]
    rollback_performed: bool
    rollback_status: str
    execution_status: str = NOT_EXECUTED
    execution_admitted: bool = False
    production_mutated: bool = False
    blocking: bool = False

    def as_dict(self) -> Dict[str, Any]:
        return {
            "schema": SCHEMA_VERSION,
            "status": self.status,
            "replay_id": self.replay_id,
            "accepted": self.accepted,
            "duplicate": self.duplicate,
            "applied": self.applied,
            "error_codes": list(self.error_codes),
            "paraphrase_pair_id": self.paraphrase_pair_id,
            "paraphrase_status": self.paraphrase_status,
            "boundary": None if self.boundary is None else self.boundary.as_dict(),
            "rollback_performed": self.rollback_performed,
            "rollback_status": self.rollback_status,
            "execution_status": self.execution_status,
            "execution_admitted": self.execution_admitted,
            "production_mutated": self.production_mutated,
            "blocking": self.blocking,
        }


@dataclass
class _Snapshot:
    registry_state: Optional[RegistryState]
    transfers: Dict[str, Dict[str, Any]]
    journal_length: int


@dataclass
class ParaphraseSchemaRollbackChain:
    """Stateful, deterministic transaction over the three M02 components.

    The only internal state is the ``IntentReplayGate`` acceptance ledger, the
    committed paraphrase-transfer records, and an optional ``RegistryState``.
    A submission snapshots that state, tentatively applies the transfer and
    optional registry transition, and then asks the replay gate.  On duplicate
    or rejected boundary input the snapshot is restored; rollback failure is a
    blocking error.
    """

    gate: IntentReplayGate
    registry_state: Optional[RegistryState] = None
    rollback_fn: Callable[[RegistryState, str, str], RollbackDecision] = (
        deterministic_rollback
    )
    _transfers: Dict[str, Dict[str, Any]] = field(default_factory=dict, init=False)
    _journal: list = field(default_factory=list, init=False)
    _blocked: bool = field(default=False, init=False)
    _rollback_failures: int = field(default=0, init=False)
    _last_blocking_error: Optional[str] = field(default=None, init=False)

    def __post_init__(self) -> None:
        if not isinstance(self.gate, IntentReplayGate):
            raise TypeError("gate must be an IntentReplayGate instance")
        if self.registry_state is not None and not isinstance(
            self.registry_state, RegistryState
        ):
            raise TypeError("registry_state must be a RegistryState instance or None")
        if not callable(self.rollback_fn):
            raise TypeError("rollback_fn must be callable")

    # --- read-only views -------------------------------------------------

    @property
    def blocked(self) -> bool:
        return self._blocked

    @property
    def rollback_failure_count(self) -> int:
        return self._rollback_failures

    @property
    def last_blocking_error(self) -> Optional[str]:
        return self._last_blocking_error

    @property
    def transfers(self) -> Dict[str, Dict[str, Any]]:
        return deepcopy(self._transfers)

    @property
    def applied_replay_ids(self) -> Tuple[str, ...]:
        return tuple(sorted(self._transfers))

    @property
    def outcome_count(self) -> int:
        return len(self._journal)

    def snapshot_digest_view(self) -> Dict[str, Any]:
        """Detached deterministic summary of current chain state."""

        return {
            "schema": SCHEMA_VERSION,
            "blocked": self._blocked,
            "applied_replay_ids": list(self.applied_replay_ids),
            "gate_accepted_replay_ids": list(self.gate.accepted_replay_ids),
            "gate_accepted_count": self.gate.accepted_count,
            "gate_evaluation_count": self.gate.evaluation_count,
            "active_digest": (
                None if self.registry_state is None else self.registry_state.active_digest
            ),
            "lineage_length": (
                0 if self.registry_state is None else len(self.registry_state.lineage)
            ),
        }

    # --- internal state management --------------------------------------

    def _snapshot(self) -> _Snapshot:
        return _Snapshot(
            registry_state=self.registry_state,
            transfers=deepcopy(self._transfers),
            journal_length=len(self._journal),
        )

    def _block(self, error: RollbackBlockedError) -> None:
        self._blocked = True
        self._rollback_failures += 1
        self._last_blocking_error = str(error)

    def _rollback(self, snapshot: _Snapshot, reason: str) -> None:
        prior = snapshot.registry_state
        current = self.registry_state
        restored_registry = prior
        if prior is not None and current is not None and (
            current.active_digest != prior.active_digest
        ):
            try:
                decision = self.rollback_fn(
                    current, prior.active_digest, reason
                )
            except Exception as exc:  # rollback failure must surface, never vanish
                error = RollbackBlockedError(
                    "rollback invocation failed",
                    detail=f"{type(exc).__name__}: {exc}",
                )
                self._block(error)
                raise error from exc
            if not isinstance(decision, RollbackDecision):
                error = RollbackBlockedError(
                    "rollback returned no RollbackDecision",
                    detail=f"got {type(decision).__name__}",
                )
                self._block(error)
                raise error
            if not decision.accepted or decision.restored_state is None:
                error = RollbackBlockedError(
                    "rollback was refused",
                    detail=",".join(decision.error_codes) or decision.status,
                )
                self._block(error)
                raise error
            restored = decision.restored_state
            if (
                decision.restored_digest != prior.active_digest
                or restored.active_digest != prior.active_digest
                or not _preserves_prior_records(prior, restored)
            ):
                error = RollbackBlockedError(
                    "rollback did not restore the prior active pin",
                    detail=(
                        f"expected={prior.active_digest} "
                        f"observed={restored.active_digest}"
                    ),
                )
                self._block(error)
                raise error
            restored_registry = restored
        self.registry_state = restored_registry
        self._transfers = deepcopy(snapshot.transfers)

    def _record(self, outcome: ChainOutcome) -> ChainOutcome:
        self._journal.append(outcome)
        return outcome

    # --- submission ------------------------------------------------------

    def submit(
        self,
        replay_id: Any,
        pair: ParaphrasePair,
        raw_payload: Any,
        *,
        next_registry_state: Optional[RegistryState] = None,
        rollback_reason: str = DEFAULT_ROLLBACK_REASON,
    ) -> ChainOutcome:
        """Run one paraphrase-gated, schema-idempotent transaction.

        Duplicate or invalid schema-boundary submissions restore the state
        captured before this call.  A rollback failure raises
        :class:`RollbackBlockedError` and blocks all later submissions.
        """

        if self._blocked:
            raise ChainBlockingError(
                "chain is blocked after a rollback failure",
                detail=self._last_blocking_error or "rollback failure",
            )
        if next_registry_state is not None and not isinstance(
            next_registry_state, RegistryState
        ):
            raise TypeError("next_registry_state must be a RegistryState instance or None")

        snapshot = self._snapshot()
        transfer = evaluate_scope_transfer(pair)
        if not transfer["admitted"]:
            codes = (TRANSFER_REJECTED,) + tuple(transfer["error_codes"])
            return self._record(
                ChainOutcome(
                    status=REJECTED,
                    replay_id=replay_id if type(replay_id) is str else None,
                    accepted=False,
                    duplicate=False,
                    applied=False,
                    error_codes=tuple(dict.fromkeys(codes)),
                    paraphrase_pair_id=pair.pair_id,
                    paraphrase_status=transfer["status"],
                    boundary=None,
                    rollback_performed=False,
                    rollback_status=ROLLBACK_NOT_NEEDED,
                )
            )

        # Tentative local transaction: never committed until the gate accepts.
        if next_registry_state is not None:
            self.registry_state = next_registry_state
        if type(replay_id) is str:
            self._transfers[replay_id] = transfer

        boundary = self.gate.submit(replay_id, raw_payload)

        if boundary.duplicate:
            self._rollback(snapshot, rollback_reason)
            return self._record(
                ChainOutcome(
                    status=DUPLICATE,
                    replay_id=replay_id,
                    accepted=False,
                    duplicate=True,
                    applied=False,
                    error_codes=(DUPLICATE_BOUNDARY_REQUEST,),
                    paraphrase_pair_id=pair.pair_id,
                    paraphrase_status=transfer["status"],
                    boundary=boundary,
                    rollback_performed=True,
                    rollback_status=ROLLBACK_RESTORED,
                )
            )

        if boundary.accepted:
            return self._record(
                ChainOutcome(
                    status=APPLIED,
                    replay_id=replay_id,
                    accepted=True,
                    duplicate=False,
                    applied=True,
                    error_codes=(),
                    paraphrase_pair_id=pair.pair_id,
                    paraphrase_status=transfer["status"],
                    boundary=boundary,
                    rollback_performed=False,
                    rollback_status=ROLLBACK_NOT_NEEDED,
                )
            )

        # Invalid schema boundary: restore the snapshot before reporting.
        self._rollback(snapshot, rollback_reason)
        codes = tuple(boundary.error_codes) or (SCHEMA_BOUNDARY_REJECTED,)
        return self._record(
            ChainOutcome(
                status=REJECTED,
                replay_id=replay_id if type(replay_id) is str else None,
                accepted=False,
                duplicate=False,
                applied=False,
                error_codes=codes,
                paraphrase_pair_id=pair.pair_id,
                paraphrase_status=transfer["status"],
                boundary=boundary,
                rollback_performed=True,
                rollback_status=ROLLBACK_RESTORED,
            )
        )


# Descriptive alias; the same single implementation handles every submission.
RollbackSchemaParaphraseChain = ParaphraseSchemaRollbackChain


__all__ = [
    "APPLIED",
    "CHAIN_BLOCKED",
    "CONTENT_CHANGED",
    "ChainBlockingError",
    "ChainOutcome",
    "DEFAULT_ROLLBACK_REASON",
    "DUPLICATE",
    "DUPLICATE_BOUNDARY_REQUEST",
    "NEGATION_CHANGED",
    "ParaphraseSchemaRollbackChain",
    "REJECTED",
    "ROLLBACK_BLOCKED",
    "ROLLBACK_NOT_NEEDED",
    "ROLLBACK_RESTORED",
    "RollbackBlockedError",
    "RollbackSchemaParaphraseChain",
    "SCHEMA_BOUNDARY_REJECTED",
    "SCHEMA_VERSION",
    "SCOPE_CHANGED",
    "SCOPE_WIDENED",
    "TRANSFER_REJECTED",
    "evaluate_scope_transfer",
]
