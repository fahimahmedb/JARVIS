"""M03 abstention cockpit replay idempotency gate.

Wired to consumer_8f73b84c99a6 ReceiptSource/consume and the
context_health_abstention verdict contract. Guarantees one recovery
receipt per epoch; rejects duplicate cockpit replay after restart.
"""
from __future__ import annotations
import hashlib, json, sys, pathlib
from dataclasses import dataclass
from typing import Any

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "m01"))
from consumer_8f73b84c99a6 import ReceiptSource, consume as consumer_consume, Refusal as ConsumerRefusal

PRODUCT_REFS = ("PRODUCT:F01", "PRODUCT:F02")
REASON_EPOCH_MISMATCH = "EPOCH_MISMATCH"
REASON_DUPLICATE_REPLAY = "DUPLICATE_REPLAY"
REASON_UNCONSUMED_OVERWRITE = "UNCONSUMED_OVERWRITE"
REASON_CONSUMER_REFUSAL = "CONSUMER_REFUSAL"


class GateRefusal(RuntimeError):
    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


@dataclass
class EpochState:
    epoch: int
    consumed: bool = False
    receipt: dict | None = None

    def serialize(self) -> str:
        return canonical({"epoch": self.epoch, "consumed": self.consumed, "receipt": self.receipt})

    @classmethod
    def deserialize(cls, blob: str) -> "EpochState":
        d = json.loads(blob)
        return cls(epoch=d["epoch"], consumed=d["consumed"], receipt=d["receipt"])


class AbstentionCockpitGate:
    def __init__(self, *, product_refs: tuple[str, ...] = PRODUCT_REFS) -> None:
        self._product_refs = product_refs
        self._state: EpochState | None = None

    @property
    def product_refs(self) -> tuple[str, ...]:
        return self._product_refs

    @property
    def state(self) -> EpochState | None:
        return self._state

    def begin_epoch(self, epoch: int) -> EpochState:
        if self._state is not None:
            if self._state.consumed:
                raise GateRefusal(REASON_EPOCH_MISMATCH, f"epoch {self._state.epoch} already consumed, cannot begin {epoch}")
            raise GateRefusal(REASON_UNCONSUMED_OVERWRITE, f"epoch {self._state.epoch} unconsumed; refusing overwrite")
        self._state = EpochState(epoch=epoch)
        return self._state

    def consume_via_adapter(self, epoch: int, source: ReceiptSource, task_id: str) -> dict:
        """Consume through the real consumer adapter; one receipt per epoch."""
        if self._state is None:
            raise GateRefusal(REASON_EPOCH_MISMATCH, "no epoch begun")
        if self._state.epoch != epoch:
            raise GateRefusal(REASON_EPOCH_MISMATCH, f"expected {self._state.epoch}, got {epoch}")
        if self._state.consumed:
            raise GateRefusal(REASON_DUPLICATE_REPLAY, f"epoch {epoch} already consumed")
        try:
            evidence_view = consumer_consume(source, task_id)
        except ConsumerRefusal as exc:
            raise GateRefusal(REASON_CONSUMER_REFUSAL, str(exc)) from exc
        receipt = self._build_receipt(epoch, evidence_view)
        self._state.consumed = True
        self._state.receipt = receipt
        return receipt

    def replay(self, epoch: int) -> dict:
        if self._state is None:
            raise GateRefusal(REASON_EPOCH_MISMATCH, "no epoch begun")
        if self._state.epoch != epoch:
            raise GateRefusal(REASON_EPOCH_MISMATCH, f"expected {self._state.epoch}, got {epoch}")
        if not self._state.consumed:
            raise GateRefusal(REASON_DUPLICATE_REPLAY, f"epoch {epoch} not consumed, nothing to replay")
        return self._state.receipt

    def _build_receipt(self, epoch: int, evidence: dict) -> dict:
        body = {"epoch": epoch, "evidence_sha256": sha256_text(canonical(evidence)), "product_refs": list(self._product_refs)}
        return {**body, "receipt_sha256": sha256_text(canonical(body))}

    def serialize(self) -> str | None:
        return self._state.serialize() if self._state else None

    def load_state(self, blob: str) -> None:
        self._state = EpochState.deserialize(blob)


def cockpit_consume_epoch(epoch: int, source: ReceiptSource, task_id: str, *, prior_blob: str | None = None) -> tuple[dict, str]:
    gate = AbstentionCockpitGate()
    if prior_blob is not None:
        gate.load_state(prior_blob)
        if gate.state and gate.state.consumed:
            raise GateRefusal(REASON_DUPLICATE_REPLAY, f"epoch {gate.state.epoch} consumed prior session; restart rejected")
        if gate.state and gate.state.epoch == epoch:
            raise GateRefusal(REASON_EPOCH_MISMATCH, f"epoch {epoch} begun unconsumed prior session")
    gate.begin_epoch(epoch)
    receipt = gate.consume_via_adapter(epoch, source, task_id)
    return receipt, gate.serialize()


def cockpit_replay_epoch(epoch: int, *, persisted_blob: str) -> dict:
    gate = AbstentionCockpitGate()
    gate.load_state(persisted_blob)
    return gate.replay(epoch)
