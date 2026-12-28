"""Continuity report for a skill undo run through the versioned operator.

Target interface (read from the versioned source): ``deploy/conversation/skill_ops.py``
→ ``operate(home, undo=None)``. Its undo branch opens ``home/control.db`` read-write,
reads ``policy.epoch``, runs ``BEGIN IMMEDIATE`` then
``workshop.decide(db, epoch, {"action": "undo", "id": undo})`` and answers
``{"withdrawn": undo}``.

An undo answer alone does **not** prove a current cancellation: ``workshop.decide``
answers the very same ``{"withdrawn": id}`` for a trial that is already
``rolled_back`` (idempotent branch), and it refuses unknown or non-live
identities. The candidate therefore observes the reference registry on both sides
of the operation and compares the observations:

* ``observe_references(db)`` — read-only snapshot: the active references (the
  same registry ``skill_ops.check()`` reports as ``versions``), the plan identity
  (``skills_runtime.fingerprint`` of the stored plan) and the observed state
  (trial status plus ``changes`` events);
* ``compare_references(before, after)`` — comparator of the references before/after
  an annulation (withdrawn / unchanged / activated / replaced / newly live);
* ``continuity_report(before, after, requested_id, ...)`` — verdict
  ``CURRENT_WITHDRAWAL`` / ``NO_CURRENT_WITHDRAWAL`` / ``UNKNOWN`` carrying the plan
  identity, the observed state, the operator outcome and an activation guard;
* ``run_undo(home, trial_id)`` — executes the versioned ``operate`` and classifies
  its outcome (withdrawn / refused / invalid identifier / error);
* ``Fixture`` — shared in-memory ``control.db`` (``workshop.SCHEMA`` plus the
  ``policy`` table of ``deploy/conversation/chat.py``) that the unmodified
  ``operate`` opens through a ``mode=memory&cache=shared`` URI.

Scope: DEV_CANDIDATE_ONLY (controller negative.json). No production database, no
network, no activation (``publish``/``promote`` are never called), and no
historical receipt or prior state replayed as a current cancellation.
"""

from __future__ import annotations

import json
import secrets
import sqlite3
import sys
import time
from pathlib import Path

_CONVERSATION = Path(__file__).resolve().parents[2] / "deploy" / "conversation"
if not (_CONVERSATION / "skill_ops.py").is_file():
    raise ImportError("Versioned interface missing: " + str(_CONVERSATION / "skill_ops.py"))

# Absolute imports are the contract inside deploy/conversation
# (skill_ops → workshop → learning → p0_missions → p0_core). Bytecode of the
# versioned tree is never written: this candidate modifies nothing there.
sys.dont_write_bytecode = True
if str(_CONVERSATION) not in sys.path:
    sys.path.insert(0, str(_CONVERSATION))

import skill_ops  # noqa: E402  versioned operator under test
import workshop  # noqa: E402  versioned registry contracts
import skills_runtime as runtime  # noqa: E402  versioned plan encoding/fingerprint

__all__ = [
    "VERDICT_CURRENT",
    "VERDICT_NOT_CURRENT",
    "VERDICT_UNKNOWN",
    "Fixture",
    "MemoryHome",
    "compare_references",
    "continuity_report",
    "observe_references",
    "plan_identity",
    "run_undo",
]

VERDICT_CURRENT = "CURRENT_WITHDRAWAL"
VERDICT_NOT_CURRENT = "NO_CURRENT_WITHDRAWAL"
VERDICT_UNKNOWN = "UNKNOWN"

EPOCH = 1
POLICY_DDL = (
    "CREATE TABLE IF NOT EXISTS policy("
    "id INTEGER PRIMARY KEY,epoch INTEGER,enabled INTEGER,until INTEGER)"
)


def plan_identity(plan_text):
    """Identity of a stored skill plan, with the versioned runtime encoding."""
    if plan_text is None:
        return None
    try:
        return runtime.fingerprint(json.loads(plan_text))
    except (TypeError, ValueError):
        return None


class _ControlPath:
    """Only the path contract ``operate`` uses: ``resolve()`` then ``as_uri()``."""

    def __init__(self, uri):
        self._uri = uri

    def resolve(self):
        return self

    def as_uri(self):
        return self._uri


class MemoryHome:
    """A ``home`` whose ``control.db`` is a shared *in-memory* SQLite database.

    ``operate`` builds ``(home / "control.db").resolve().as_uri() + "?mode=" + mode``,
    so ``as_uri()`` returns ``file:<name>?mode=memory&cache=shared&junk=``: the
    appended ``?mode=…`` lands in the ignored ``junk`` parameter while
    ``mode=memory&cache=shared`` selects the named shared in-memory database.
    The database lives exactly as long as the fixture's keeper connection stays
    open, so nothing is ever persisted on disk.
    """

    def __init__(self, name):
        self.name = name
        self._uri = "file:%s?mode=memory&cache=shared&junk=" % name

    @property
    def keeper_uri(self):
        return "file:%s?mode=memory&cache=shared" % self.name

    def __truediv__(self, component):
        if component != "control.db":
            raise KeyError("unexpected operator path component: %r" % (component,))
        return _ControlPath(self._uri)


class Fixture:
    """Shared in-memory ``control.db``, schema-compatible with ``operate``.

    Tables: ``workshop.SCHEMA`` (trials, releases, changes, trial_learning) plus
    the ``policy`` table of ``deploy/conversation/chat.py`` — exactly the tables
    the undo branch of ``operate`` reads. Each fixture owns a distinct database
    name, so fixtures never share state.
    """

    def __init__(self, epoch=EPOCH):
        self.epoch = epoch
        self.home = MemoryHome("m02_undo_" + secrets.token_hex(8))
        self.db = None

    def __enter__(self):
        db = sqlite3.connect(self.home.keeper_uri, uri=True, timeout=5)
        db.row_factory = sqlite3.Row
        db.executescript(workshop.SCHEMA)
        db.execute(POLICY_DDL)
        with db:
            db.execute(
                "INSERT INTO policy(id,epoch,enabled,until) VALUES(1,?,?,?)",
                (self.epoch, 1, int(time.time()) + 30 * 86400),
            )
        self.db = db
        return self

    def __exit__(self, *exc):
        if self.db is not None:
            self.db.close()
            self.db = None
        return False

    def seed_live(self, target, trial_id, plan=None):
        """Register one live reference with the versioned registry contracts.

        ``workshop.request`` validates and creates the trial, then the fixture
        applies the same three registry effects ``promote`` would (stored plan,
        release row, ``live`` event). This is fixture pre-state only: no
        qualification, no archive, no activation of any product.
        """
        plan = dict(plan) if plan else {
            "target": target,
            "blocks": list(runtime.TARGETS[target]),
            "verb": "Vérifier",
        }
        with self.db:
            workshop.request(
                self.db, self.epoch, {"id": trial_id, "target": target, "auto": False}
            )
            self.db.execute(
                "UPDATE trials SET plan=? WHERE id=?", (runtime.encode(plan), trial_id)
            )
            self.db.execute(
                "INSERT INTO releases VALUES(?,?,?)", (self.epoch, target, trial_id)
            )
            workshop.change(self.db, trial_id, "live")
        return runtime.fingerprint(plan)

    def snapshot(self):
        return observe_references(self.db)

    def run_undo(self, trial_id):
        return run_undo(self.home, trial_id)


def observe_references(db):
    """Read-only snapshot: active references, observed states, observed events.

    ``references`` mirrors the reference set ``skill_ops.check()`` reports as
    ``versions`` (one entry per active release) and adds the plan identity and
    the observed status. A release whose trial row is gone yields
    ``status=None``: an indeterminate reference, never a cancelled one.
    """
    references = {}
    for row in db.execute("SELECT epoch, target, trial FROM releases ORDER BY epoch, target"):
        trial = db.execute(
            "SELECT status, plan FROM trials WHERE id=?", (row["trial"],)
        ).fetchone()
        references[row["target"]] = {
            "trial": row["trial"],
            "epoch": row["epoch"],
            "plan_identity": plan_identity(trial["plan"]) if trial else None,
            "status": trial["status"] if trial else None,
        }
    states = {
        row["id"]: {
            "epoch": row["epoch"],
            "target": row["target"],
            "status": row["status"],
            "plan_identity": plan_identity(row["plan"]),
        }
        for row in db.execute(
            "SELECT id, epoch, target, status, plan FROM trials ORDER BY id"
        )
    }
    events = {trial_id: [] for trial_id in states}
    for row in db.execute("SELECT trial, event FROM changes ORDER BY n"):
        events.setdefault(row["trial"], []).append(row["event"])
    return {"references": references, "states": states, "events": events}


def compare_references(before, after):
    """Comparator of the active references before/after an annulation.

    Returns ``None`` when either observation is missing: an unobserved side can
    never be compared. ``activation_detected`` is true as soon as a reference
    appeared, was replaced or a trial became ``live`` — an undo must never do
    that, so the guard disqualifies the current-withdrawal verdict.
    """
    if before is None or after is None:
        return None
    old, new = before["references"], after["references"]
    withdrawn = {t: e["trial"] for t, e in old.items() if t not in new}
    activated = {t: e["trial"] for t, e in new.items() if t not in old}
    replaced = {
        t: {"before": old[t]["trial"], "after": new[t]["trial"]}
        for t in old
        if t in new and old[t]["trial"] != new[t]["trial"]
    }
    unchanged = {
        t: e["trial"] for t, e in old.items() if t in new and old[t]["trial"] == new[t]["trial"]
    }
    newly_live = sorted(
        trial_id
        for trial_id, state in after["states"].items()
        if state["status"] == "live"
        and before["states"].get(trial_id, {}).get("status") != "live"
    )
    return {
        "unchanged": unchanged,
        "withdrawn": withdrawn,
        "activated": activated,
        "replaced": replaced,
        "newly_live": newly_live,
        "activation_detected": bool(activated or replaced or newly_live),
    }


def run_undo(home, trial_id):
    """Execute the versioned ``skill_ops.operate`` undo and classify its outcome.

    A falsy identifier would make ``operate`` take its read-only ``check()``
    branch (git archive, out of scope here), so it is refused before the call.
    """
    if not trial_id:
        return {
            "kind": "invalid_id",
            "requested_id": trial_id,
            "error": "ValueError",
            "message": "Identifiant invalide",
        }
    outcome = {"requested_id": trial_id}
    try:
        result = skill_ops.operate(home, undo=trial_id)
    except workshop.Blocked as exc:
        outcome.update(kind="refused", error=type(exc).__name__, message=str(exc))
        return outcome
    except ValueError as exc:  # operate: "Identifiant invalide" before any connection
        outcome.update(kind="invalid_id", error=type(exc).__name__, message=str(exc))
        return outcome
    except sqlite3.Error as exc:
        outcome.update(kind="error", error=type(exc).__name__, message=str(exc))
        return outcome
    if isinstance(result, dict) and result.get("withdrawn") == trial_id:
        outcome.update(kind="withdrawn", result=result)
    else:
        outcome.update(kind="unexpected", result=result)
    return outcome


def _reference_of(snapshot, trial_id):
    if snapshot is None:
        return None
    for entry in snapshot["references"].values():
        if entry["trial"] == trial_id:
            return entry
    return None


def _plan_identity(reference, state):
    if reference is not None and reference["plan_identity"] is not None:
        return reference["plan_identity"]
    if state is not None:
        return state["plan_identity"]
    return None


def _verdict(before, after, requested_id, claimed, outcome, delta, entry_before, entry_after, state_after):
    """Rule table of the continuity report (first match wins).

    1. claimed identity != identity actually undone   -> NOT_CURRENT / ANOTHER_IDENTITY
    2. an observation is missing                      -> UNKNOWN   / STATE_NOT_OBSERVED
    3. claimed identity not referenced before:
         unknown to the registry                     -> NOT_CURRENT / SUBJECT_NOT_OBSERVED
         already 'rolled_back'                        -> NOT_CURRENT / HISTORICAL_WITHDRAWAL
         'live' without a reference                   -> UNKNOWN   / REGISTER_INDETERMINATE
         any other state (queued, ready, cancelled…) -> NOT_CURRENT / SUBJECT_NOT_ACTIVE
    4. reference state not observable                -> UNKNOWN   / REFERENCE_STATE_INDETERMINATE
    5. still referenced after                        -> NOT_CURRENT / REFUSED | STATE_UNCHANGED
    6. reference gone:
         state missing after                         -> UNKNOWN   / SUBJECT_STATE_MISSING
         plan identity changed                       -> UNKNOWN   / PLAN_IDENTITY_MISMATCH
         status != 'rolled_back'                     -> NOT_CURRENT / STATE_NOT_WITHDRAWN
         activation detected                          -> NOT_CURRENT / ACTIVATION_DETECTED
         outcome refused/unexpected                   -> UNKNOWN   / OUTCOME_STATE_CONTRADICTION
         outcome unobserved                           -> UNKNOWN   / OUTCOME_NOT_OBSERVED
         otherwise                                    -> CURRENT   / WITHDRAWN_OBSERVED
    """
    if claimed != requested_id:
        return VERDICT_NOT_CURRENT, "ANOTHER_IDENTITY"
    if outcome and outcome.get("requested_id") not in (None, requested_id):
        return VERDICT_NOT_CURRENT, "ANOTHER_IDENTITY"
    if before is None or after is None:
        return VERDICT_UNKNOWN, "STATE_NOT_OBSERVED"
    if entry_before is None:
        state_before = (before or {}).get("states", {}).get(claimed)
        if state_before is None:
            return VERDICT_NOT_CURRENT, "SUBJECT_NOT_OBSERVED"
        status = state_before["status"]
        if status == "rolled_back":
            return VERDICT_NOT_CURRENT, "HISTORICAL_WITHDRAWAL"
        if status == "live":
            return VERDICT_UNKNOWN, "REGISTER_INDETERMINATE"
        return VERDICT_NOT_CURRENT, "SUBJECT_NOT_ACTIVE"
    if entry_before["status"] != "live":
        return VERDICT_UNKNOWN, "REFERENCE_STATE_INDETERMINATE"
    if entry_after is not None:
        kind = outcome.get("kind") if outcome else None
        reason = "REFUSED" if kind in ("refused", "invalid_id", "error") else "STATE_UNCHANGED"
        return VERDICT_NOT_CURRENT, reason
    if state_after is None:
        return VERDICT_UNKNOWN, "SUBJECT_STATE_MISSING"
    if (
        entry_before["plan_identity"] is not None
        and state_after["plan_identity"] != entry_before["plan_identity"]
    ):
        return VERDICT_UNKNOWN, "PLAN_IDENTITY_MISMATCH"
    if state_after["status"] != "rolled_back":
        return VERDICT_NOT_CURRENT, "STATE_NOT_WITHDRAWN"
    if delta and delta["activation_detected"]:
        return VERDICT_NOT_CURRENT, "ACTIVATION_DETECTED"
    kind = outcome.get("kind") if outcome else None
    if kind == "withdrawn" and outcome.get("result", {}).get("withdrawn") == claimed:
        return VERDICT_CURRENT, "WITHDRAWN_OBSERVED"
    if kind is None:
        return VERDICT_UNKNOWN, "OUTCOME_NOT_OBSERVED"
    return VERDICT_UNKNOWN, "OUTCOME_STATE_CONTRADICTION"


def continuity_report(before, after, requested_id, claimed_id=None, outcome=None):
    """Continuity verdict for a skill undo, from the observed references only.

    ``requested_id`` is the identity passed to ``operate`` (normally the return of
    ``run_undo``); ``claimed_id`` is the identity whose *current* cancellation this
    report asserts and defaults to ``requested_id``. Undoing another identity never
    proves a cancellation of the claimed one, an unobserved state stays
    ``UNKNOWN`` and a withdrawal already present before the operation is historical
    proof, not a current annulation. The report never activates anything.
    """
    claimed = requested_id if claimed_id is None else claimed_id
    delta = compare_references(before, after)
    entry_before = _reference_of(before, claimed)
    entry_after = _reference_of(after, claimed)
    state_before = before.get("states", {}).get(claimed) if before else None
    state_after = after.get("states", {}).get(claimed) if after else None
    plan_before = _plan_identity(entry_before, state_before)
    plan_after = _plan_identity(entry_after, state_after)
    verdict, reason = _verdict(
        before, after, requested_id, claimed, outcome, delta, entry_before, entry_after, state_after
    )
    return {
        "operation": "undo",
        "requested_id": requested_id,
        "claimed_id": claimed,
        "references": {"before": before, "after": after},
        "plan_identity": {
            "claimed": claimed,
            "before": plan_before,
            "after": plan_after,
            "consistent": None
            if plan_before is None or plan_after is None
            else plan_before == plan_after,
        },
        "observed_state": {
            "claimed": claimed,
            "before": entry_before["status"] if entry_before else (state_before or {}).get("status"),
            "after": entry_after["status"] if entry_after else (state_after or {}).get("status"),
            "events_before": (before or {}).get("events", {}).get(claimed, []) if before else [],
            "events_after": (after or {}).get("events", {}).get(claimed, []) if after else [],
        },
        "activation": {
            "detected": bool(delta and delta["activation_detected"]),
            "delta": delta,
        },
        "outcome": outcome,
        "verdict": verdict,
        "reason": reason,
    }


if __name__ == "__main__":
    with Fixture() as demo:
        key = "d" * 32
        demo.seed_live("bilan", key)
        first_before = demo.snapshot()
        first_outcome = demo.run_undo(key)
        first_after = demo.snapshot()
        current = continuity_report(first_before, first_after, key, outcome=first_outcome)
        # A second undo is answered identically by operate but must not be
        # reported as a current annulation: the state was already rolled_back.
        second_before = demo.snapshot()
        second_outcome = demo.run_undo(key)
        second_after = demo.snapshot()
        historical = continuity_report(second_before, second_after, key, outcome=second_outcome)
        print(json.dumps({
            "current": {"verdict": current["verdict"], "reason": current["reason"]},
            "historical": {"verdict": historical["verdict"], "reason": historical["reason"]},
            "delta_first": current["activation"]["delta"],
            "activation_first": current["activation"]["detected"],
        }, ensure_ascii=False, sort_keys=True, indent=2))
