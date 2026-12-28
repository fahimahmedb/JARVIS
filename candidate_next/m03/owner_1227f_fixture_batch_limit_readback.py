"""Progress readback for ``FixtureBatch.advance(limit=...)`` — DEV candidate.

The versioned coordinator already owns every effect: ``advance`` validates
the explicit ``limit``, admits, claims, consumes and records fixture orders
and returns one mapping describing the pass.  This module adds only the
*projection* of that mapping — the M03 "fixture batch limit readback" — and
keeps three quantities strictly apart:

* ``requested``: how many fixture consumptions the caller asked for
  (``limit``; ``None`` resolves to the whole order set, exactly like
  ``advance`` does, and the same ``BATCH_INVALID_BUDGET`` gate applies);
* ``observed``: how many operation records the returned mapping actually
  contains (``len(steps)``) — never a declared, assumed or wished count;
* ``remaining``: how many fixture orders are still unattempted after the
  call, with their withheld, skipped and blocked detail.

Nothing executes: ``observe`` only validates a mapping the caller already
holds; no order is admitted, leased, rendered, stored, opened or sent
anywhere.  Every check runs before any counter moves, so a zero limit, a
non-integer counter or a contradictory state raises ``Refusal`` and counts
nothing — an operation that was never executed can never enter a projection,
and a refused readback leaves the component exactly as it was.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

# Refusal is re-exported: callers catch exactly the versioned exception that
# need() raises, so a refused readback is indistinguishable from a refused
# advance() gate.
from jarvis.core import Refusal  # noqa: F401
from jarvis.document_bundle_fixture import need

# BATCH_ORDERS of FixtureBatch.__init__: 1 <= len(orders) <= 200.
MAX_BATCH_ORDERS = 200

# Literal boundaries produced by FixtureBatch._run.
BOUNDARIES = frozenset((
    "STOP",
    "NO_REMAINING_FIXTURE_ORDER",
    "OBSERVATION_LIMIT",
    "NO_REQUIRED_FIXTURE_WORK",
    "DEPENDENCY_NOT_MET",
    "PROJECTS_STOPPED",
    "YIELD",
))

# Keys of the mapping returned by FixtureBatch._run (observation_budget is
# added only when the fixture pass carries an ObservationBudget).
RESULT_FIELDS = (
    "boundary",
    "steps",
    "unattempted",
    "withheld_by_dependency",
    "skipped_by_condition",
    "blocked",
    "consumed",
    "authority_granted",
    "live_mission_finish",
)
OPTIONAL_RESULT_FIELDS = ("observation_budget",)

# The only row states a consumed fixture order can reach in this batch.
FINAL_STATUSES = frozenset(("BLOCK", "DONE_VERIFIED"))

# Document_observation_budget unit and ceiling.
OBSERVATION_UNIT = "LOCAL_M04_OBSERVATION"
MAX_OBSERVATION_BUDGET = 25_600


@dataclass(frozen=True)
class BudgetReadback:
    """Validated projection of the optional ``observation_budget`` report."""

    unit: str
    total: int
    reserved: int
    charged: int
    available: int
    withheld: Tuple[Tuple[str, str], ...]


@dataclass(frozen=True)
class Progress:
    """One validated readback: requested vs observed vs remaining state."""

    requested: int
    observed: int
    observed_ids: Tuple[str, ...]
    remaining: int
    boundary: str
    blocked: Tuple[str, ...]
    consumed: int
    withheld_by_dependency: Tuple[Tuple[str, str], ...]
    skipped_by_condition: Tuple[str, ...]
    authority_granted: bool
    live_mission_finish: str
    observation_budget: Optional[BudgetReadback] = None

    @property
    def exhausted(self) -> bool:
        """True only when the validated readback leaves no fixture order."""
        return self.remaining == 0


class LimitProgress:
    """Controller-owned progress state for explicit-limit ``advance`` readbacks.

    Single owner, in-process, execution-free: this object cannot admit,
    claim, render or store anything.  It remembers validated readbacks only,
    so a stale, replayed or contradictory mapping is refused instead of
    being counted twice.
    """

    def __init__(self, *, total_orders):
        need(type(total_orders) is int and 1 <= total_orders <= MAX_BATCH_ORDERS,
             "BATCH_ORDERS")
        self._total = total_orders
        self._observed_total = 0
        self._remaining = total_orders
        self._consumed = 0
        self._charged = 0
        self._calls = 0
        self._seen = frozenset()      # task ids already reported by a step
        self._done = frozenset()       # task ids reported DONE_VERIFIED
        self._blocked_seen = frozenset()  # task ids ever reported blocked

    @property
    def total_orders(self) -> int:
        return self._total

    @property
    def observed_total(self) -> int:
        """Cumulative operations actually observed across accepted readbacks."""
        return self._observed_total

    @property
    def remaining(self) -> int:
        """Fixture orders still unattempted, per the last accepted readback."""
        return self._remaining

    @property
    def calls(self) -> int:
        return self._calls

    @property
    def observed_ids(self) -> frozenset:
        return self._seen

    @property
    def blocked_ids(self) -> frozenset:
        return self._blocked_seen

    def requested(self, limit=None) -> int:
        """Resolve ``limit`` with the exact gate ``advance`` applies.

        ``None`` means the full order set; anything else must be an integer
        inside ``1..total_orders``.  A zero, negative, out-of-range or
        non-integer counter raises ``BATCH_INVALID_BUDGET`` and resolves to
        no projection at all, so it can never be counted as work.
        """
        need(limit is None or (type(limit) is int and 1 <= limit <= self._total),
             "BATCH_INVALID_BUDGET")
        return self._total if limit is None else limit

    def observe(self, result, *, limit=None) -> Progress:
        """Validate one ``advance(limit=...)`` mapping and project its progress.

        The budget gate runs first: an inadmissible ``limit`` is refused
        before a single count of ``result`` is read.  Everything else is
        validated into locals before any counter moves; a ``Refusal`` here
        means the component state is untouched and no operation was counted.
        """
        requested = self.requested(limit)

        # --- shape: a mapping that is not the versioned one is refused ---
        need(type(result) is dict, "BATCH_PROGRESS_INVALID")
        fields = set(result)
        need(set(RESULT_FIELDS) <= fields
             and fields <= set(RESULT_FIELDS) | set(OPTIONAL_RESULT_FIELDS),
             "BATCH_PROGRESS_INVALID")
        boundary = result["boundary"]
        need(type(boundary) is str and boundary in BOUNDARIES, "BATCH_PROGRESS_INVALID")
        raw_steps = result["steps"]
        need(type(raw_steps) in (list, tuple), "BATCH_PROGRESS_INVALID")
        unattempted = result["unattempted"]
        need(type(unattempted) is int, "BATCH_PROGRESS_INVALID")
        withheld = result["withheld_by_dependency"]
        need(type(withheld) is dict, "BATCH_PROGRESS_INVALID")
        skipped = result["skipped_by_condition"]
        need(type(skipped) in (list, tuple), "BATCH_PROGRESS_INVALID")
        blocked = result["blocked"]
        need(type(blocked) in (list, tuple), "BATCH_PROGRESS_INVALID")
        consumed = result["consumed"]
        need(type(consumed) is int, "BATCH_PROGRESS_INVALID")
        need(result["authority_granted"] is False
             and result["live_mission_finish"] == "NOT_EXECUTED",
             "BATCH_PROGRESS_INVALID")
        need(all(type(k) is str and type(v) is str for k, v in withheld.items()),
             "BATCH_PROGRESS_INVALID")
        need(all(type(i) is str for i in skipped)
             and all(type(i) is str for i in blocked), "BATCH_PROGRESS_INVALID")

        # Observed operations are read from the records themselves, never
        # from a declared count.
        step_ids = []
        done_ids = set()
        block_ids = set()
        for record in raw_steps:
            need(type(record) is dict and type(record.get("task_id")) is str
                 and type(record.get("project")) is str
                 and type(record.get("status")) is str
                 and record["status"] in FINAL_STATUSES
                 and isinstance(record.get("observation"), str),
                 "BATCH_PROGRESS_INVALID")
            step_ids.append(record["task_id"])
            if record["status"] == "DONE_VERIFIED":
                done_ids.add(record["task_id"])
            else:
                block_ids.add(record["task_id"])
        observed = len(step_ids)
        step_set = set(step_ids)
        withheld_set = set(withheld)
        skipped_set = set(skipped)
        blocked_set = set(blocked)

        # --- contradiction: counts that cannot describe this fixture pass ---
        need(len(step_set) == observed, "BATCH_PROGRESS_CONTRADICTION")
        need(len(skipped_set) == len(skipped)
             and len(blocked_set) == len(blocked), "BATCH_PROGRESS_CONTRADICTION")
        # Never credit more operations than the caller asked advance() for.
        need(observed <= requested, "BATCH_PROGRESS_CONTRADICTION")
        # Never count an operation that an earlier accepted readback observed.
        need(not (step_set & self._seen), "BATCH_PROGRESS_CONTRADICTION")
        need(block_ids <= blocked_set, "BATCH_PROGRESS_CONTRADICTION")
        need(not (done_ids & blocked_set), "BATCH_PROGRESS_CONTRADICTION")
        need(not (blocked_set & self._done), "BATCH_PROGRESS_CONTRADICTION")
        need(self._blocked_seen <= blocked_set, "BATCH_PROGRESS_CONTRADICTION")
        # A step belongs to the ledger, withheld/skipped belong to the rest.
        need(not (step_set & (withheld_set | skipped_set)),
             "BATCH_PROGRESS_CONTRADICTION")
        need(not (blocked_set & (withheld_set | skipped_set)),
             "BATCH_PROGRESS_CONTRADICTION")
        need(not (self._seen & (withheld_set | skipped_set)),
             "BATCH_PROGRESS_CONTRADICTION")
        need(not (withheld_set & skipped_set), "BATCH_PROGRESS_CONTRADICTION")
        need(all(v != "DISCOVERY_NOT_REQUIRED" for v in withheld.values()),
             "BATCH_PROGRESS_CONTRADICTION")
        need(unattempted >= 0 and consumed >= 0, "BATCH_PROGRESS_CONTRADICTION")
        # Ledger rows are exactly DONE-with-anchor plus BLOCK, over one fixed
        # order set: consumed + blocked + unattempted must equal the batch.
        need(consumed + len(blocked_set) + unattempted == self._total,
             "BATCH_PROGRESS_CONTRADICTION")
        # The ledger only ever grows through operations this component
        # observed: a gap between two readbacks (a lost return, a foreign
        # writer) is refused rather than silently counted as work.
        need(consumed + len(blocked_set)
             == self._consumed + len(self._blocked_seen) + observed,
             "BATCH_PROGRESS_CONTRADICTION")
        need(len(done_ids) <= consumed, "BATCH_PROGRESS_CONTRADICTION")
        need(consumed >= self._consumed, "BATCH_PROGRESS_CONTRADICTION")
        need(unattempted <= self._remaining, "BATCH_PROGRESS_CONTRADICTION")
        need(len(withheld_set) + len(skipped_set) <= unattempted,
             "BATCH_PROGRESS_CONTRADICTION")
        # Boundary accounting: YIELD is only produced once the limit is hit
        # while orders remain, and an empty remainder ends the pass unless a
        # STOP won the branch.
        if boundary == "YIELD":
            need(observed == requested and unattempted > 0,
                 "BATCH_PROGRESS_CONTRADICTION")
        if boundary == "NO_REMAINING_FIXTURE_ORDER":
            need(unattempted == 0, "BATCH_PROGRESS_CONTRADICTION")
        if unattempted == 0 and boundary != "STOP":
            need(boundary == "NO_REMAINING_FIXTURE_ORDER",
                 "BATCH_PROGRESS_CONTRADICTION")

        # --- optional observation budget, same arithmetic as the fixture ---
        budget = None
        charged = self._charged
        raw_budget = result.get("observation_budget")
        if raw_budget is not None:
            need(type(raw_budget) is dict
                 and set(raw_budget) == {"unit", "total", "reserved", "charged",
                                        "available", "withheld"},
                 "BATCH_PROGRESS_INVALID")
            need(raw_budget["unit"] == OBSERVATION_UNIT, "BATCH_PROGRESS_INVALID")
            budget_total = raw_budget["total"]
            budget_reserved = raw_budget["reserved"]
            budget_charged = raw_budget["charged"]
            budget_available = raw_budget["available"]
            budget_withheld = raw_budget["withheld"]
            need(type(budget_total) is int and type(budget_reserved) is int
                 and type(budget_charged) is int and type(budget_available) is int
                 and type(budget_withheld) is dict
                 and all(type(k) is str and type(v) is str
                         for k, v in budget_withheld.items()),
                 "BATCH_PROGRESS_INVALID")
            need(0 <= budget_reserved <= budget_total <= MAX_OBSERVATION_BUDGET,
                 "BATCH_PROGRESS_CONTRADICTION")
            need(0 <= budget_charged
                 and budget_available == (budget_total - budget_reserved) - budget_charged,
                 "BATCH_PROGRESS_CONTRADICTION")
            # A failure never returns its charged allowance.
            need(budget_charged >= self._charged, "BATCH_PROGRESS_CONTRADICTION")
            budget_keys = set(budget_withheld)
            need(not (budget_keys & (step_set | blocked_set | withheld_set | skipped_set)),
                 "BATCH_PROGRESS_CONTRADICTION")
            need(len(budget_keys) <= unattempted, "BATCH_PROGRESS_CONTRADICTION")
            budget = BudgetReadback(
                unit=raw_budget["unit"], total=budget_total, reserved=budget_reserved,
                charged=budget_charged, available=budget_available,
                withheld=tuple(sorted(budget_withheld.items())))
            charged = budget_charged

        progress = Progress(
            requested=requested,
            observed=observed,
            observed_ids=tuple(step_ids),
            remaining=unattempted,
            boundary=boundary,
            blocked=tuple(blocked),
            consumed=consumed,
            withheld_by_dependency=tuple(sorted(withheld.items())),
            skipped_by_condition=tuple(skipped),
            authority_granted=False,
            live_mission_finish="NOT_EXECUTED",
            observation_budget=budget,
        )

        # --- commit: only validated, actually observed counts move state ---
        self._observed_total += observed
        self._remaining = unattempted
        self._consumed = consumed
        self._charged = charged
        self._calls += 1
        self._seen = self._seen | step_set
        self._done = self._done | done_ids
        self._blocked_seen = self._blocked_seen | block_ids | blocked_set
        return progress
