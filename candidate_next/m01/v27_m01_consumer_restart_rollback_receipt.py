"""Consumer restart rollback receipt retention for M06 readback."""
from __future__ import annotations
import hashlib, json, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import consumer_8f73b84c99a6 as consumer

CONSUMER_ID = "consumer_8f73b84c99a6"


class RollbackRefusal(RuntimeError):
    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason


def _digest(payload: str) -> str:
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class RollbackReceipt:
    __slots__ = ("consumer_id", "turn_id", "effect_digest", "payload")

    def __init__(self, consumer_id: str, turn_id: str, effect_digest: str, payload: str) -> None:
        self.consumer_id = consumer_id
        self.turn_id = turn_id
        self.effect_digest = effect_digest
        self.payload = payload

    def to_dict(self) -> dict:
        return {"consumer_id": self.consumer_id, "turn_id": self.turn_id,
                "effect_digest": self.effect_digest, "payload": self.payload}

    @classmethod
    def from_dict(cls, raw: dict) -> "RollbackReceipt":
        for key in ("consumer_id", "turn_id", "effect_digest", "payload"):
            if key not in raw or not isinstance(raw[key], str) or not raw[key]:
                raise RollbackRefusal("INVALID_SCHEMA", f"missing/empty {key!r}")
        return cls(raw["consumer_id"], raw["turn_id"], raw["effect_digest"], raw["payload"])


class ConsumerState:
    """Tracks applied turns and retains rollback receipt across restarts."""

    def __init__(self) -> None:
        self._applied: dict[str, RollbackReceipt] = {}

    def serialize(self) -> str:
        return json.dumps({CONSUMER_ID: {tid: r.to_dict() for tid, r in self._applied.items()}},
                          sort_keys=True)

    @classmethod
    def deserialize(cls, data: str) -> "ConsumerState":
        state = cls()
        if not data:
            return state
        try:
            raw = json.loads(data)
        except (json.JSONDecodeError, TypeError) as exc:
            raise RollbackRefusal("TRUNCATED_STATE", str(exc)) from exc
        if not isinstance(raw, dict) or CONSUMER_ID not in raw:
            raise RollbackRefusal("INVALID_SCHEMA", "serialized state missing consumer key")
        consumer_block = raw[CONSUMER_ID]
        if not isinstance(consumer_block, dict):
            raise RollbackRefusal("INVALID_SCHEMA",
                                  f"expected dict for {CONSUMER_ID!r}, got {type(consumer_block).__name__}")
        for tid, rdict in consumer_block.items():
            state._applied[tid] = RollbackReceipt.from_dict(rdict)
        return state

    @property
    def applied(self) -> dict[str, RollbackReceipt]:
        return dict(self._applied)

    def apply_on_restart(self, turn_id: str, payload: str) -> RollbackReceipt:
        if turn_id in self._applied:
            return self._applied[turn_id]
        src = consumer.ReceiptSource({consumer.CANONICAL_TASK_ID: [payload]})
        try:
            consumer.consume(src, task_id=consumer.CANONICAL_TASK_ID)
        except consumer.Refusal as exc:
            raise RollbackRefusal("CONSUMER_REFUSED", exc.reason) from exc
        digest = _digest(payload)
        receipt = RollbackReceipt(CONSUMER_ID, turn_id, digest, payload)
        self._applied[turn_id] = receipt
        return receipt

    def get_retained(self, turn_id: str) -> RollbackReceipt | None:
        return self._applied.get(turn_id)

    def readback_for_m06(self, consumer_id: str, turn_id: str, candidate_receipt: str) -> dict:
        existing = self._applied.get(turn_id)
        if existing is None:
            raise RollbackRefusal("NO_PRIOR_RECEIPT", f"no retained receipt for turn {turn_id!r}")
        if existing.consumer_id != consumer_id:
            raise RollbackRefusal("CONSUMER_ID_MISMATCH",
                                  f"argument {consumer_id!r} != retained {existing.consumer_id!r}")
        if not isinstance(candidate_receipt, str) or not candidate_receipt.strip():
            raise RollbackRefusal("TRUNCATED_RECEIPT", "empty or whitespace candidate")
        try:
            raw = json.loads(candidate_receipt)
        except (json.JSONDecodeError, TypeError) as exc:
            raise RollbackRefusal("TRUNCATED_RECEIPT", str(exc)) from exc
        if not isinstance(raw, dict):
            raise RollbackRefusal("INVALID_SCHEMA", f"receipt must be dict, got {type(raw).__name__}")
        for key in ("consumer_id", "turn_id", "effect_digest"):
            if key not in raw or not isinstance(raw[key], str) or not raw[key]:
                raise RollbackRefusal("INVALID_SCHEMA", f"missing/empty {key!r}")
        if raw["consumer_id"] != existing.consumer_id:
            raise RollbackRefusal("CONSUMER_ID_MISMATCH",
                                  f"incoming {raw['consumer_id']!r} != retained {existing.consumer_id!r}")
        if raw["turn_id"] != existing.turn_id:
            raise RollbackRefusal("TURN_ID_MISMATCH",
                                  f"incoming {raw['turn_id']!r} != retained {existing.turn_id!r}")
        if raw["effect_digest"] != existing.effect_digest:
            raise RollbackRefusal("DIGEST_MISMATCH",
                                  f"candidate {raw['effect_digest'][:12]}... != retained {existing.effect_digest[:12]}...")
        view = {"status": "VERIFIED", "consumer_id": existing.consumer_id,
                "turn_id": existing.turn_id, "effect_digest": existing.effect_digest}
        consumer.readback(view)
        return view
