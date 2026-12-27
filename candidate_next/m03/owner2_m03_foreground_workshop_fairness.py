"""Isolated DEV candidate for fair foreground/workshop scheduling.

The adapter preserves the two call shapes in deploy/conversation/chat.py:
``process(check_model=True)`` and ``workshop.step(owner)``.  Admission is an
input, not a grant: only an explicitly eligible workshop snapshot can select
the workshop.  The existing callees remain responsible for their own policy,
STOP, revocation, and effect checks.

A single-worker loop should call ``run_one`` instead of evaluating
``process(...) or workshop.step(...)``.  In particular, a false foreground
result offers the workshop the *next* cycle; this adapter never makes a second
work dispatch after an ambiguous foreground outcome.
"""

from dataclasses import dataclass
from typing import Any, Callable, Optional


FOREGROUND = "foreground"
WORKSHOP = "workshop"
IDLE = "idle"

ELIGIBLE = "eligible"
DISABLED = "disabled"
REVOKED = "revoked"
UNCERTAIN = "uncertain"
STOPPED = "stopped"

_STATUSES = frozenset((ELIGIBLE, DISABLED, REVOKED, UNCERTAIN, STOPPED))


@dataclass(frozen=True)
class Decision:
    """One auditable scheduling decision; it does not itself dispatch work."""

    action: str
    reason: str
    workshop_status: str
    foreground_streak: int
    burst_limit: int


@dataclass(frozen=True)
class StepResult:
    """Result of one cycle, with ``progressed=None`` when nothing was called."""

    decision: Decision
    progressed: Optional[bool]

    @property
    def action(self) -> str:
        return self.decision.action

    @property
    def reason(self) -> str:
        return self.decision.reason


def _valid_burst(value: Any) -> bool:
    return type(value) is int and value >= 1


def choose_next_action(
    workshop_status: Any,
    *,
    foreground_streak: int,
    foreground_idle: bool,
    max_foreground_burst: int,
) -> Decision:
    """Choose at most one dispatch, failing closed on unknown workshop state.

    ``STOPPED`` represents the already-observed global STOP and dispatches
    nothing.  Other non-eligible states retain foreground polling, whose own
    admission checks are unchanged.  Unknown values become ``UNCERTAIN`` and
    can never authorize a workshop call.
    """

    if not _valid_burst(max_foreground_burst):
        raise ValueError("max_foreground_burst must be a positive integer")
    if type(foreground_streak) is not int or foreground_streak < 0:
        raise ValueError("foreground_streak must be a non-negative integer")
    if type(foreground_idle) is not bool:
        raise TypeError("foreground_idle must be bool")

    status = (
        workshop_status
        if isinstance(workshop_status, str) and workshop_status in _STATUSES
        else UNCERTAIN
    )
    common = dict(
        workshop_status=status,
        foreground_streak=foreground_streak,
        burst_limit=max_foreground_burst,
    )
    if status == STOPPED:
        return Decision(IDLE, "global_stop", **common)
    if status != ELIGIBLE:
        return Decision(FOREGROUND, "workshop_" + status, **common)
    if foreground_idle:
        return Decision(WORKSHOP, "foreground_not_ready", **common)
    if foreground_streak >= max_foreground_burst:
        return Decision(WORKSHOP, "foreground_burst_reached", **common)
    return Decision(FOREGROUND, "foreground_burst_available", **common)


class FairnessAdapter:
    """Stateful single-worker adapter with bounded successful foreground bursts.

    The status callback is read once per cycle.  It must return ``eligible``
    only while the existing, already-approved deterministic workshop step is
    admissible.  No queue, model grant, retry, threading, or persistence is
    introduced here.
    """

    def __init__(
        self,
        *,
        process: Callable[..., bool],
        workshop: Any,
        owner: Any,
        status: Callable[[], Any],
        max_foreground_burst: int = 3,
    ) -> None:
        if not _valid_burst(max_foreground_burst):
            raise ValueError("max_foreground_burst must be a positive integer")
        if not callable(process) or not callable(status):
            raise TypeError("process and status must be callable")
        if not callable(getattr(workshop, "step", None)):
            raise TypeError("workshop.step must be callable")
        self._process = process
        self._workshop = workshop
        self._owner = owner
        self._status = status
        self._burst_limit = max_foreground_burst
        self._foreground_streak = 0
        self._foreground_idle = False

    @property
    def foreground_streak(self) -> int:
        return self._foreground_streak

    def decide(self) -> Decision:
        return choose_next_action(
            self._status(),
            foreground_streak=self._foreground_streak,
            foreground_idle=self._foreground_idle,
            max_foreground_burst=self._burst_limit,
        )

    @staticmethod
    def _progress(value: Any, callee: str) -> bool:
        # The real call shapes return bool.  Refuse truthy surprises rather
        # than accidentally treating them as permission for more work.
        if type(value) is not bool:
            raise TypeError(callee + " must return bool")
        return value

    def run_one(self) -> StepResult:
        """Make one decision and at most one caller-shaped work dispatch."""

        decision = self.decide()
        if decision.action == IDLE:
            return StepResult(decision, None)

        if decision.action == FOREGROUND:
            progressed = self._progress(
                self._process(check_model=True), "process"
            )
            if progressed:
                self._foreground_streak += 1
                self._foreground_idle = False
            else:
                # False covers no admitted foreground work and model-not-ready.
                # Offer an eligible deterministic workshop one cycle later.
                self._foreground_streak = 0
                self._foreground_idle = True
            return StepResult(decision, progressed)

        # Reset before dispatch: if step raises after an ambiguous effect, the
        # next cycle foregrounds instead of immediately duplicating that step.
        self._foreground_streak = 0
        self._foreground_idle = False
        progressed = self._progress(
            self._workshop.step(self._owner), "workshop.step"
        )
        return StepResult(decision, progressed)
