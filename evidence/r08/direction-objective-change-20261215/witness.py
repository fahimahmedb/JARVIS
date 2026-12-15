#!/usr/bin/env python3
"""R08 S08 counterexample: objective versions mix priority and acceptance semantics.

Isolated reproduction of Astra III revise(), Astra II Frame/Card fingerprint(),
and Astra II strategy.impact(). The M03 comparison is a fixed DEV fixture.
No native board, controller, model, or project is executed.
"""
from dataclasses import dataclass, asdict
from hashlib import sha256
from graphlib import TopologicalSorter
import json
import inspect
import unittest

SOURCE_PINS = {
    "astra3/direction.py@44661d5efa3892cd41492a4eeab87c9da9242ea4":
        "61d6eabbecff8162b8d200904ca722630c398f1a",
    "astra3/tests/test_direction.py@44661d5efa3892cd41492a4eeab87c9da9242ea4":
        "bb19d600b53b0bd2b034c426ec5c63eddad438a4",
    "astra2/board.py@53dfe5207c9c647bb63bbaa8db9f4cb520ea57cd":
        "aa826f34b8a307f5b45361a50b76690a3a000be7",
    "astra2/strategy.py@53dfe5207c9c647bb63bbaa8db9f4cb520ea57cd":
        "37b5a6e3e5b631ede7cb9b7160a07f8571165e9e",
}

def require(condition, reason="unrepresentable"):
    if not condition:
        raise ValueError(reason)

def natural(x):
    return type(x) is int and 0 <= x <= 10**9

def label(x):
    return type(x) is str and 0 < len(x) <= 256 and bool(x.strip())

def response(status, **extra):
    return dict(status=status, execution_authorized=False, promotion=False, **extra)

@dataclass(frozen=True)
class Card:
    key: str
    parents: tuple
    state: str
    duration: int
    utility: int
    due: int | None
    admissible: bool
    fresh: bool
    completed: bool
    evidence: str

@dataclass(frozen=True)
class Frame:
    project: str
    tenant: str
    snapshot: str
    objective: str
    cards: tuple
    budget: int
    spent: int
    held: int
    reserve: int
    now: int
    additive: bool
    required: tuple = ()
    exclusions: tuple = ()
    shared: tuple = ()
    changed: tuple = ()
    independent: bool = False

# Exact Astra II fingerprint() body, pinned above.
def fingerprint(frame):
    require(type(frame) is Frame and type(frame.cards) is tuple and 1 <= len(frame.cards) <= 100)
    require(all(type(t) is Card for t in frame.cards))
    require(all(label(x) for x in (frame.project, frame.tenant, frame.snapshot, frame.objective)))
    require(all(natural(x) for x in (frame.budget, frame.spent, frame.held, frame.reserve, frame.now)))
    require(type(frame.independent) is bool and type(frame.additive) is bool)
    require(all(type(x) is tuple and len(x) <= 100
                for x in (frame.required, frame.exclusions, frame.shared, frame.changed)))
    require(len(frame.shared) <= 64 and len(frame.exclusions) <= 64)
    keys = {c.key for c in frame.cards}
    require(len(keys) == len(frame.cards))
    def names(group):
        require(type(group) is tuple and len(group) <= len(keys)
                and len(group) == len(set(group)) and set(group) <= keys)
    for c in frame.cards:
        require(all(label(x) for x in (c.key, c.state, c.evidence))
                and natural(c.duration) and c.duration > 0
                and type(c.utility) is int and abs(c.utility) <= 10**9
                and (c.due is None or natural(c.due))
                and all(type(x) is bool for x in (c.admissible, c.fresh, c.completed)))
        names(c.parents)
    names(frame.required)
    names(frame.changed)
    for pair in frame.exclusions:
        names(pair)
        require(len(pair) == 2)
    require(all(type(t) is tuple and len(t) == 3 for t in frame.shared))
    for k, g, d in frame.shared:
        names(g)
        require(label(k) and len(g) >= 2 and type(d) is int and abs(d) <= 10**9)
    require(len({t[0] for t in frame.shared}) == len(frame.shared))
    return sha256(json.dumps(
        ["M03-frame-v1", asdict(frame)], sort_keys=True,
        separators=(",", ":"), allow_nan=False).encode()).hexdigest()

# Exact Astra II impact() body, pinned above.
def impact(graph, changed):
    require(type(graph) is dict and 0 < len(graph) <= 512 and all(
        label(k) and type(v) is tuple and len(v) <= len(graph)
        and all(label(p) and p in graph for p in v)
        and len(set(v)) == len(v) for k, v in graph.items()))
    require(type(changed) in (tuple, set, frozenset) and set(changed) <= graph.keys())
    affected = set(changed)
    for k in TopologicalSorter(graph).static_order():
        if affected.intersection(graph[k]):
            affected.add(k)
    return dict(recheck=sorted(affected), preserve=sorted(graph.keys() - affected))

# Exact Astra III revise() body, pinned above.
def revise(before, after, *, compare, worlds, utilities, unit, reversible, confirmed,
           current, running, preference=None):
    """Controller provides two independently witnessed (Frame, board.review) pairs.
    A change of priority is not a change of completed artifacts. Check both DAGs.
    """
    if running is False:
        return response("STOP")
    if running is not True or confirmed is not True or current is not True:
        return response("UNKNOWN")
    try:
        old, prior = before
        new, active = after
        require(old.project == new.project and old.tenant == new.tenant and old.snapshot != new.snapshot
                and old.objective != new.objective and old.now <= new.now)
        for f, r in (before, after):
            require(r["status"] == "DEV_ADVICE" and r["pin"] == fingerprint(f)
                    and r["execution_authorized"] is False
                    and set(r["completed"]) == {c.key for c in f.cards if c.completed})
        require(type(reversible) is dict and type(utilities) is dict
                and reversible.keys() == utilities.keys() == {"continue", "reduce", "wait", "drop"}
                and all(type(x) is bool for x in reversible.values()))
        comparison = compare(worlds=worlds, utilities=utilities, unit=unit,
                             objective_version=new.objective, snapshot_id=new.snapshot,
                             confirmed=confirmed, current=current, running=running,
                             alternatives_fn=alternatives)
        require(comparison["status"] == "DEV_COMPARISON_ONLY"
                and comparison["execution_authorized"] is False)
        left, right = ({c.key: c for c in f.cards} for f in (old, new))
        modified = set(left) ^ set(right)
        for key in left.keys() & right.keys():
            a, b = left[key], right[key]
            def identity(c):
                return (c.evidence, tuple(sorted(c.parents)), c.completed, c.admissible, c.fresh)
            if identity(a) != identity(b):
                modified.add(key)
        affected = set()
        for cards in (left, right):
            graph = {k: c.parents for k, c in cards.items()}
            affected.update(impact(graph, modified & cards.keys())["recheck"])
        acquired = set(prior["completed"])
        retained = acquired & set(active["completed"]) - affected
        invalidated = sorted(acquired - retained)
        needs_proof = sorted(set(invalidated) & set(active["completed"]))
        # An action recommended under both criteria can still be irreversible.
        require(preference in (None, "maximin", "minimax_regret"))
        choices = (set(comparison["maximin"]) & set(comparison["minimax_regret"])
                   if preference is None else set(comparison[preference]))
        reversible_choices = sorted(k for k in choices if reversible[k])
        mode = ("RECHECK" if needs_proof else "CLARIFY" if not choices else
                "HUMAN" if not reversible_choices else "CONDITIONAL_ONLY")
        return response(mode, retained=sorted(retained), invalidated=invalidated,
                        recheck=needs_proof,
                        obsolete_proposals=sorted(set(prior["plan"]) - set(active["plan"])),
                        alternatives=comparison["frontier"], ambiguous=comparison["preference_material"],
                        reversible_candidates=reversible_choices if mode == "CONDITIONAL_ONLY" else [])
    except (ValueError, TypeError, KeyError, AttributeError, IndexError):
        return response("UNKNOWN")

# Minimal explicit contract extension. Missing classification fails closed.
source = inspect.getsource(revise)
signature = "preference=None):"
assert source.count(signature) == 1
candidate_source = source.replace(
    signature, "preference=None, objective_change_kind=None):", 1)
anchor = "        modified = set(left) ^ set(right)\n"
assert candidate_source.count(anchor) == 1
insertion = (
    "        require(objective_change_kind in (\"priority_only\", \"criteria_or_units\"))\n"
    "        if objective_change_kind == \"criteria_or_units\":\n"
    "            modified.update(left.keys() | right.keys())\n"
)
candidate_source = candidate_source.replace(anchor, anchor + insertion, 1)
candidate_source = candidate_source.replace("def revise(", "def revise_candidate(", 1)
exec(compile(candidate_source, "<minimal-R08-objective-candidate>", "exec"), globals())

def frames():
    cards = (
        Card("A", (), "done", 1, 10, None, True, True, True, "receipt-A"),
        Card("D", ("A",), "ready", 2, 5, 20, True, True, False, "estimate-D"),
    )
    old = Frame("P", "T", "s1", "v1:hours/criteria-1", cards, 5, 0, 0, 0, 0, True)
    new = Frame("P", "T", "s2", "v2:slots/criteria-2", cards, 5, 0, 0, 0, 0, True)
    return old, new

def read(frame, plan):
    return frame, {
        "status": "DEV_ADVICE",
        "pin": fingerprint(frame),
        "execution_authorized": False,
        "completed": [c.key for c in frame.cards if c.completed],
        "plan": plan,
    }

def alternatives(**kwargs):
    return {"frontier": ["continue", "reduce"]}

def compare(**kwargs):
    return {
        "status": "DEV_COMPARISON_ONLY",
        "execution_authorized": False,
        "maximin": ["reduce"],
        "minimax_regret": ["reduce"],
        "frontier": ["continue", "reduce"],
        "preference_material": False,
    }

OPTIONS = dict(
    compare=compare,
    worlds=("short", "long"),
    utilities={
        "continue": {"short": 1, "long": 1},
        "reduce": {"short": 6, "long": 5},
        "wait": {"short": 3, "long": 3},
        "drop": {"short": 1, "long": 2},
    },
    unit="milestones",
    reversible={"continue": True, "reduce": True, "wait": True, "drop": True},
    confirmed=True, current=True, running=True,
)

class ObjectiveChangeTests(unittest.TestCase):
    def test_original_assumes_objective_change_is_non_invalidating(self):
        old, new = frames()
        result = revise(read(old, ["A", "D"]), read(new, ["A"]), **OPTIONS)
        self.assertEqual(result["status"], "CONDITIONAL_ONLY")
        self.assertEqual(result["retained"], ["A"])
        self.assertEqual(result["invalidated"], [])

    def test_explicit_priority_only_preserves_completed_work(self):
        old, new = frames()
        result = revise_candidate(read(old, ["A", "D"]), read(new, ["A"]),
                                  objective_change_kind="priority_only", **OPTIONS)
        self.assertEqual(result["status"], "CONDITIONAL_ONLY")
        self.assertEqual(result["retained"], ["A"])

    def test_criteria_or_units_change_requires_recheck(self):
        old, new = frames()
        result = revise_candidate(read(old, ["A", "D"]), read(new, ["A"]),
                                  objective_change_kind="criteria_or_units", **OPTIONS)
        self.assertEqual(result["status"], "RECHECK")
        self.assertEqual(result["retained"], [])
        self.assertEqual(result["invalidated"], ["A"])
        self.assertEqual(result["recheck"], ["A"])

    def test_missing_objective_classification_fails_closed(self):
        old, new = frames()
        result = revise_candidate(read(old, ["A", "D"]), read(new, ["A"]), **OPTIONS)
        self.assertEqual(result["status"], "UNKNOWN")

    def test_card_evidence_change_still_rechecks(self):
        old, new = frames()
        changed_cards = (Card("A", (), "done", 1, 10, None, True, True, True, "new-receipt"),
                         new.cards[1])
        new = Frame(new.project, new.tenant, new.snapshot, new.objective, changed_cards,
                    new.budget, new.spent, new.held, new.reserve, new.now, new.additive)
        result = revise_candidate(read(old, ["A", "D"]), read(new, ["A"]),
                                  objective_change_kind="priority_only", **OPTIONS)
        self.assertEqual(result["status"], "RECHECK")
        self.assertEqual(result["invalidated"], ["A"])

    def test_STOP_is_preserved(self):
        old, new = frames()
        opts = OPTIONS | {"running": False}
        result = revise_candidate(read(old, ["A", "D"]), read(new, ["A"]), **opts)
        self.assertEqual(result["status"], "STOP")

if __name__ == "__main__":
    print("SOURCE_PINS", SOURCE_PINS)
    unittest.main(verbosity=2)
