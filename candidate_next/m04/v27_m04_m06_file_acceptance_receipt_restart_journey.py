"""M04 to M06 file acceptance receipt restart journey."""
import hashlib
import time
from dataclasses import dataclass, field
from typing import Dict, Optional, List


@dataclass
class FileAcceptance:
    file_id: str
    content_hash: str
    accepted_at: float = field(default_factory=time.time)

    def receipt_id(self) -> str:
        return hashlib.sha256(f"M04:{self.file_id}:{self.accepted_at}".encode()).hexdigest()[:16]


@dataclass
class JourneyReceipt:
    acceptance: FileAcceptance
    confirmed: bool = False
    receipt_emitted: bool = False
    restart_count: int = 0

    def to_dict(self) -> dict:
        return {
            "file_id": self.acceptance.file_id,
            "content_hash": self.acceptance.content_hash,
            "acceptance_receipt": self.acceptance.receipt_id(),
            "confirmed": self.confirmed,
            "receipt_emitted": self.receipt_emitted,
            "restart_count": self.restart_count,
        }


class JourneyState:
    def __init__(self):
        self._journeys: Dict[str, JourneyReceipt] = {}
        self._emitted: List[str] = []

    def accept_file(self, file_id: str, content_hash: str) -> Optional[JourneyReceipt]:
        if file_id in self._journeys:
            return self._journeys[file_id]
        acceptance = FileAcceptance(file_id=file_id, content_hash=content_hash)
        journey = JourneyReceipt(acceptance=acceptance)
        self._journeys[file_id] = journey
        return journey

    def confirm(self, file_id: str, content_hash: str) -> Optional[dict]:
        journey = self._journeys.get(file_id)
        if journey is None:
            return None
        if journey.acceptance.content_hash != content_hash:
            return None
        if journey.receipt_emitted:
            return None
        journey.confirmed = True
        journey.receipt_emitted = True
        receipt = journey.to_dict()
        self._emitted.append(receipt["acceptance_receipt"])
        return receipt

    def restart(self, file_id: str) -> Optional[JourneyReceipt]:
        journey = self._journeys.get(file_id)
        if journey is None:
            return None
        journey.restart_count += 1
        return journey

    def get_journey(self, file_id: str) -> Optional[JourneyReceipt]:
        return self._journeys.get(file_id)

    @property
    def emitted_receipts(self) -> List[str]:
        return list(self._emitted)


def drive_journey(state: JourneyState, file_id: str, content_hash: str) -> Optional[dict]:
    state.accept_file(file_id, content_hash)
    journey = state.get_journey(file_id)
    if journey is None:
        return None
    state.restart(file_id)
    return state.confirm(file_id, content_hash)


def drive_with_interrupt(state: JourneyState, file_id: str, content_hash: str) -> Optional[dict]:
    state.accept_file(file_id, content_hash)
    state.restart(file_id)
    if file_id in state._journeys and not state._journeys[file_id].receipt_emitted:
        state.restart(file_id)
    return state.confirm(file_id, content_hash)
