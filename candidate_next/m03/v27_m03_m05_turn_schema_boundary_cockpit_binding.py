"""Schema-boundary rejection preserving cockpit confirmation binding.

Drives M03 validate_turn (schema boundary + idempotent rollback) into the M05
cockpit confirmation binding gate.  A malformed conversation turn is refused
by M03 BEFORE any M05 binding is computed or committed, so pre-existing
bindings remain intact and replay of a rejected turn stays idempotent.
"""
import copy
import pathlib
import sys
from typing import Any

_HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))
sys.path.insert(0, str(_HERE.parent / "m05"))

from v27_m03_conversation_turn_crash_idempotent_rollback import (  # noqa: E402
    validate_turn,
    TurnRefusal,
    ConversationState,
    TurnStore,
)
from v27_m05_cockpit_confirmation_turn_binding_gate import (  # noqa: E402
    build_action_request,
    build_confirmation,
    require_confirmation,
)


class BindingPreservingGate:
    """M03 schema boundary in front of M05 confirmation binding."""

    def __init__(self) -> None:
        self._store = TurnStore()
        self._state = ConversationState()
        self._bindings: dict[str, dict] = {}
        self._rejected_reasons: list[str] = []

    @property
    def bindings(self) -> dict[str, dict]:
        return copy.deepcopy(self._bindings)

    @property
    def rejection_count(self) -> int:
        return len(self._rejected_reasons)

    def _key(self, conversation_id: str, turn_key: str) -> str:
        return f"{conversation_id}:{turn_key}"

    def process_turn(
        self,
        turn: Any,
        *,
        confirmation_id: str = "",
        action: str = "deploy",
        paraphrase: str = "confirm",
    ) -> dict:
        # 1. M03 schema boundary -- refusal happens before any M05 work.
        try:
            normalized = validate_turn(turn)
        except TurnRefusal as exc:
            self._rejected_reasons.append(exc.reason)
            raise

        key = self._key(normalized["conversation_id"],
                        normalized["idempotency_key"])
        if key in self._bindings:
            return {
                "status": "ALREADY_BOUND",
                "binding": copy.deepcopy(self._bindings[key]),
            }

        # 2. M05 cockpit confirmation binding (pure, no durable write yet).
        request = build_action_request(
            action,
            conversation=normalized["conversation_id"],
            turn=normalized["idempotency_key"],
            action_id=normalized["idempotency_key"],
            paraphrase=paraphrase,
        )
        conf_id = confirmation_id or normalized["idempotency_key"]
        confirmation = build_confirmation(
            conversation=request["conversation"],
            turn=request["turn"],
            action_id=request["action_id"],
            paraphrase_sha256=request["paraphrase_sha256"],
            confirmation_id=conf_id,
        )
        require_confirmation(confirmation)
        binding = {"request": request, "confirmation": confirmation}

        # 3. M03 durable apply with rollback; commit binding only on success.
        snapshot = self._state.snapshot()
        try:
            self._state.apply(
                normalized,
                {"status": "committed", "binding": binding},
            )
        except BaseException:
            self._state = ConversationState.from_snapshot(snapshot)
            raise

        self._bindings[key] = binding
        return {"status": "BOUND", "binding": copy.deepcopy(binding)}

    def replay_count(self) -> int:
        return self._store.replay_count
