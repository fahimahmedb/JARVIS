"""Cockpit edit replay quarantine: rejects stale replays, quarantines target-changing paraphrases, and integrates conversation-to-cockpit flow."""
import hashlib
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Tuple


class ReplayStatus(Enum):
    ACCEPTED = "accepted"
    REJECTED_STALE = "rejected_stale"
    QUARANTINED = "quarantined"


@dataclass
class Proposal:
    proposal_id: str
    turn_index: int
    action_target: str
    target_digest: str
    revision: int = 0
    edited: bool = False
    quarantined: bool = False
    confirmed: bool = False
    created_at: float = field(default_factory=time.time)


def compute_digest(target: str) -> str:
    """Full SHA-256 hex digest — no truncation."""
    return hashlib.sha256(target.encode("utf-8")).hexdigest()


class DuplicateProposalError(ValueError):
    pass


class RegressionGateError(RuntimeError):
    pass


class EditReplayQuarantine:
    def __init__(self, max_stale: int = 0, max_clarification: int = 0):
        self._proposals: Dict[str, Proposal] = {}
        self._edit_history: List[Tuple[str, int, str]] = []
        self._stale_replay_count: int = 0
        self._max_stale = max_stale
        self._max_clarification = max_clarification

    def register_proposal(self, proposal_id: str, turn_index: int, action_target: str) -> Proposal:
        if proposal_id in self._proposals:
            raise DuplicateProposalError(f"proposal_id already registered: {proposal_id}")
        digest = compute_digest(action_target)
        p = Proposal(proposal_id=proposal_id, turn_index=turn_index,
                     action_target=action_target, target_digest=digest)
        self._proposals[proposal_id] = p
        return p

    def apply_cockpit_edit(self, proposal_id: str, new_target: str) -> Proposal:
        p = self._proposals[proposal_id]
        old_rev = p.revision
        p.action_target = new_target
        p.target_digest = compute_digest(new_target)
        p.revision += 1
        p.edited = True
        self._edit_history.append((proposal_id, old_rev, p.target_digest))
        return p

    def replay(self, proposal_id: str, replay_target: str, replay_revision: int) -> ReplayStatus:
        if proposal_id not in self._proposals:
            raise KeyError(f"Unknown proposal: {proposal_id}")
        p = self._proposals[proposal_id]
        if replay_revision != p.revision:
            self._stale_replay_count += 1
            self._check_regression_gate()
            return ReplayStatus.REJECTED_STALE
        incoming_digest = compute_digest(replay_target)
        if incoming_digest != p.target_digest:
            p.quarantined = True
            self._check_regression_gate()
            return ReplayStatus.QUARANTINED
        return ReplayStatus.ACCEPTED

    def confirm(self, proposal_id: str) -> bool:
        p = self._proposals[proposal_id]
        if p.quarantined:
            return False
        p.confirmed = True
        return True

    def is_quarantined(self, proposal_id: str) -> bool:
        return self._proposals[proposal_id].quarantined

    def get_stale_count(self) -> int:
        return self._stale_replay_count

    def get_quarantine_count(self) -> int:
        return sum(1 for p in self._proposals.values() if p.quarantined)

    def get_clarification_count(self) -> int:
        return self.get_quarantine_count()

    def get_edit_history(self, proposal_id: str) -> List[Tuple[int, str]]:
        return [(rev, dig) for (pid, rev, dig) in self._edit_history if pid == proposal_id]

    def _check_regression_gate(self) -> None:
        if self._stale_replay_count > self._max_stale:
            raise RegressionGateError(
                f"stale_count {self._stale_replay_count} exceeds baseline {self._max_stale}")
        if self.get_quarantine_count() > self._max_clarification:
            raise RegressionGateError(
                f"clarification_count {self.get_quarantine_count()} exceeds baseline {self._max_clarification}")


class ConversationToCockpitBridge:
    """Bridge: conversation turn proposals -> cockpit edit/replay/confirm pipeline."""

    def __init__(self, max_stale: int = 0, max_clarification: int = 0):
        self._quarantine = EditReplayQuarantine(max_stale=max_stale, max_clarification=max_clarification)
        self._turn_counter: int = 0

    def submit_conversation_turn(self, proposal_id: str, action_target: str) -> Proposal:
        p = self._quarantine.register_proposal(proposal_id, self._turn_counter, action_target)
        self._turn_counter += 1
        return p

    def cockpit_edit(self, proposal_id: str, new_target: str) -> Proposal:
        return self._quarantine.apply_cockpit_edit(proposal_id, new_target)

    def replay_turn(self, proposal_id: str, replay_target: str, replay_revision: int) -> ReplayStatus:
        return self._quarantine.replay(proposal_id, replay_target, replay_revision)

    def confirm(self, proposal_id: str) -> bool:
        return self._quarantine.confirm(proposal_id)

    def get_stale_count(self) -> int:
        return self._quarantine.get_stale_count()

    def get_clarification_count(self) -> int:
        return self._quarantine.get_clarification_count()
