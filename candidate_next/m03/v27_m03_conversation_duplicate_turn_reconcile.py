"""Duplicate-turn reconciliation and strict schema boundary for conversation turns."""
from collections.abc import Mapping

REQUIRED_FIELDS = frozenset(("turn_id", "role", "content"))
ALLOWED_FIELDS = REQUIRED_FIELDS | frozenset(("created_at",))


class SchemaBoundaryError(ValueError):
    """Raised when a turn does not conform to the conversation schema boundary."""


class DuplicateTurnConflict(ValueError):
    """Raised when a turn_id is replayed with a different payload."""


def validate_turn(turn):
    if not isinstance(turn, Mapping):
        raise SchemaBoundaryError("turn must be a mapping")
    keys = set(turn)
    missing = REQUIRED_FIELDS - keys
    if missing:
        raise SchemaBoundaryError("missing turn fields: " + ",".join(sorted(missing)))
    extra = keys - ALLOWED_FIELDS
    if extra:
        raise SchemaBoundaryError("extra turn fields: " + ",".join(sorted(extra)))
    for field in ("turn_id", "role", "content"):
        value = turn[field]
        if not isinstance(value, str) or not value.strip():
            raise SchemaBoundaryError(field + " must be a non-empty string")
    if "created_at" in turn:
        value = turn["created_at"]
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            raise SchemaBoundaryError("created_at must be a string or number")
    return dict(turn)


def _canonical(turn):
    return tuple(sorted(turn.items()))


def _response(turn):
    return {
        "turn_id": turn["turn_id"],
        "status": "committed",
        "content": turn["content"],
    }


class ConversationReconciler:
    """Reconciles transcript writes and receipt writes after restart."""

    def __init__(self, state=None):
        self.state = state if state is not None else {}
        self.state.setdefault("transcript", [])
        self.state.setdefault("receipts", {})

    def recover(self):
        """Rebuild receipts, deduplicating transcript by turn_id without overwriting first."""
        validated = [validate_turn(entry) for entry in self.state["transcript"]]
        seen = set()
        deduped = []
        for turn in validated:
            turn_id = turn["turn_id"]
            if turn_id not in seen:
                seen.add(turn_id)
                deduped.append(turn)
        self.state["transcript"][:] = deduped
        receipts = {turn["turn_id"]: _response(turn) for turn in deduped}
        self.state["receipts"] = receipts
        return len(receipts)

    def reconcile_turn(self, turn, fault_after_transcript=None):
        """Commit a turn exactly once; replays return the original stable receipt."""
        validated = validate_turn(turn)
        turn_id = validated["turn_id"]
        existing = None
        for entry in self.state["transcript"]:
            if entry.get("turn_id") == turn_id:
                existing = entry
                break
        if existing is not None:
            if _canonical(existing) != _canonical(validated):
                raise DuplicateTurnConflict("turn_id replayed with a different payload")
            receipt = self.state["receipts"].get(turn_id)
            if receipt is None:
                receipt = _response(existing)
                self.state["receipts"][turn_id] = dict(receipt)
            return dict(receipt)
        self.state["transcript"].append(dict(validated))
        if fault_after_transcript is not None:
            fault_after_transcript()
        receipt = _response(validated)
        self.state["receipts"][turn_id] = dict(receipt)
        return dict(receipt)
