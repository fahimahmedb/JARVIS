"""F02 user journey — real wiring: intent-schema validation to non-AI runner.

PRODUCT:F02 — "user intent through local automation, reject malformed or
duplicate orders."

This module owns no policy of its own.  The validation verdict comes only
from ``structured_intent_schema.validate_structured_intent`` and the dispatch
semantics only from ``v27_non_ai_automation_runner.AutomationRunner``; the
adapter between them is minimal and explicit.  Repair contract (answers to the
previous rejection):

* If the intent schema refuses a proposal (``accepted`` is False), execution
  is never attempted: no dry-run, no real run, no task reaches the runner.
  There is no fallback path that re-validates tasks to salvage a refusal.
* Every adapted task is additionally checked against the runner's own public
  ``validate_task`` and against its handler allowlist before the first
  handler call, so a batch containing one malformed or unauthorized order is
  refused whole, with zero partial success.
* Duplicate orders are decided by the runner's idempotency ledger: a replay
  of the same intent is ``skipped_duplicate`` (executed stays 0), and reusing
  a completed key for a different payload is refused (KEY_CONFLICT) and never
  executed.  Schema-level duplicate intents inside one proposal are refused
  earlier by the validator (DUPLICATE_INTENT).

Payloads are intentionally not carried inside the schema proposal: the
validator is concept-only (its ``execution_admitted`` is always False).  The
trusted local automation context binds per-intent payloads through the
explicit ``payloads`` mapping keyed by ``intent_id``; an intent bound to no
payload dispatches with the default empty payload.

Stdlib only; no network, filesystem, subprocess, clock or model access.
"""

import pathlib
import sys

_HERE = pathlib.Path(__file__).resolve().parent
for _entry in (str(_HERE.parent / "m02"), str(_HERE)):
    if _entry not in sys.path:
        sys.path.insert(0, _entry)

from structured_intent_schema import validate_structured_intent
from v27_non_ai_automation_runner import (
    AutomationRunner,
    RunnerError,
    STATUS_BLOCKED,
    STATUS_EXECUTED,
    STATUS_FAILED,
    STATUS_REJECTED,
    STATUS_SKIPPED,
    validate_task,
)

OUTCOME_REFUSED_VALIDATION = "refused_validation"
OUTCOME_REFUSED_TASK = "refused_task"
OUTCOME_PLANNED = "planned"
OUTCOME_RAN = "ran"
OUTCOME_RUNNER_ERROR = "runner_error"


def intent_to_task(intent, payloads=None):
    """Minimal explicit adapter: validated intent -> runner task descriptor.

    ``handler`` comes from the intent's ``intent`` field, the idempotency key
    from ``intent_id``, and the payload from the trusted ``payloads`` mapping
    (absent intent_id means the default empty payload).  Shape mistakes raise
    ValueError with a stable code; runner-level syntax stays owned by
    ``validate_task``.
    """
    if not isinstance(intent, dict):
        raise ValueError("MALFORMED_INTENT")
    intent_id = intent.get("intent_id")
    if not isinstance(intent_id, str) or not intent_id:
        raise ValueError("MISSING_INTENT_ID")
    handler = intent.get("intent")
    if not isinstance(handler, str) or not handler:
        raise ValueError("MISSING_HANDLER")
    if payloads is None:
        payload = {}
    else:
        if not isinstance(payloads, dict):
            raise ValueError("PAYLOADS_INVALID")
        payload = payloads.get(intent_id, {})
    if not isinstance(payload, dict):
        raise ValueError("PAYLOAD_INVALID")
    return {
        "handler": handler,
        "idempotency_key": intent_id,
        "payload": payload,
    }


def plan_tasks(proposal, envelope, payloads=None):
    """Validate then adapt.  Returns ``(result, tasks, refusal)``.

    The runner is never consulted here.  When the schema validator refuses,
    ``tasks`` stays empty and the refusal is reported as is: nothing downstream
    may reinterpret the verdict.
    """
    result = validate_structured_intent(proposal, envelope)
    if not result.accepted:
        return result, [], "VALIDATION_REFUSED"
    if payloads is not None and not isinstance(payloads, dict):
        return result, [], "PAYLOADS_INVALID"
    if payloads:
        # An accepted proposal guarantees text intent ids; a payload bound to
        # no ordered intent is a wiring mistake and refuses the whole batch.
        ordered_ids = {intent["intent_id"] for intent in proposal["intents"]}
        if set(payloads) - ordered_ids:
            return result, [], "PAYLOADS_UNBOUND_KEY"
    tasks = []
    for intent in proposal["intents"]:
        try:
            task = intent_to_task(intent, payloads)
        except ValueError as exc:
            return result, [], str(exc)
        validated, code = validate_task(task)
        if code:
            return result, [], code
        tasks.append(validated)
    return result, tasks, None


class F02Journey:
    """One user journey over one persistent runner (idempotent replay)."""

    def __init__(self, extra_handlers=None, runner=None):
        if runner is not None and not isinstance(runner, AutomationRunner):
            raise RunnerError("RUNNER_INVALID")
        self._runner = (runner if runner is not None
                        else AutomationRunner(extra_handlers=extra_handlers))

    @property
    def runner(self):
        return self._runner

    def _dispatch(self, proposal, envelope, payloads, dry_run):
        result, tasks, refusal = plan_tasks(proposal, envelope, payloads)
        if refusal is None:
            for task in tasks:
                if task["handler"] not in self._runner.allowed_handlers:
                    refusal = "HANDLER_UNKNOWN"
                    break
        outcome = {
            "validation": result,
            "accepted": result.accepted,
            "tasks": tasks,
            "report": None,
            "refusal": refusal,
            "outcome": None,
            "succeeded": False,
        }
        if refusal is not None:
            # Hard gate: a refused journey never touches the runner, so no
            # handler can run, in dry-run or for real.
            outcome["outcome"] = (OUTCOME_REFUSED_VALIDATION
                                  if not result.accepted
                                  else OUTCOME_REFUSED_TASK)
            return outcome
        try:
            report = self._runner.run(tasks, dry_run=dry_run)
        except RunnerError as exc:
            outcome["outcome"] = OUTCOME_RUNNER_ERROR
            outcome["refusal"] = exc.code
            return outcome
        counts = report["counts"]
        outcome["report"] = report
        if dry_run:
            outcome["outcome"] = OUTCOME_PLANNED
            outcome["succeeded"] = (counts[STATUS_REJECTED] == 0
                                    and counts[STATUS_FAILED] == 0
                                    and counts[STATUS_BLOCKED] == 0)
        else:
            outcome["outcome"] = OUTCOME_RAN
            dispatched_ok = counts[STATUS_EXECUTED] + counts[STATUS_SKIPPED]
            outcome["succeeded"] = dispatched_ok == len(report["results"])
        return outcome

    def dry_run(self, proposal, envelope, payloads=None):
        """Plan the journey through the runner without executing anything."""
        return self._dispatch(proposal, envelope, payloads, dry_run=True)

    def submit(self, proposal, envelope, payloads=None):
        """Execute the journey for real, honoring validation and idempotency."""
        return self._dispatch(proposal, envelope, payloads, dry_run=False)


def _journey(journey, extra_handlers):
    if journey is not None:
        if not isinstance(journey, F02Journey):
            raise RunnerError("JOURNEY_INVALID")
        return journey
    return F02Journey(extra_handlers=extra_handlers)


def run_journey(proposal, envelope, payloads=None, extra_handlers=None,
                journey=None):
    """Dry-run the full journey: validator -> adapter -> runner planning."""
    return _journey(journey, extra_handlers).dry_run(proposal, envelope,
                                                     payloads)


def run_journey_real(proposal, envelope, payloads=None, extra_handlers=None,
                     journey=None):
    """Execute the full journey; the validation verdict gates every attempt."""
    return _journey(journey, extra_handlers).submit(proposal, envelope,
                                                    payloads)


__all__ = [
    "F02Journey",
    "OUTCOME_PLANNED",
    "OUTCOME_RAN",
    "OUTCOME_REFUSED_TASK",
    "OUTCOME_REFUSED_VALIDATION",
    "OUTCOME_RUNNER_ERROR",
    "intent_to_task",
    "plan_tasks",
    "run_journey",
    "run_journey_real",
]
