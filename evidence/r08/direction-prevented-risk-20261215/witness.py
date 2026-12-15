#!/usr/bin/env python3
"""R08 S09 counterexample: needed interventions must not be scored as false alarms.

This is an isolated, self-contained reproduction of the delayed() function body
from Astra III direction.py and trajectory() from Astra II evaluation.py.
It does not import the full Astra package or execute a live M03 controller.
"""
from collections import Counter
from dataclasses import dataclass
import inspect
import unittest

SOURCE_PINS = {
    "astra3/direction.py@44661d5efa3892cd41492a4eeab87c9da9242ea4":
        "61d6eabbecff8162b8d200904ca722630c398f1a",
    "astra3/tests/test_direction.py@44661d5efa3892cd41492a4eeab87c9da9242ea4":
        "bb19d600b53b0bd2b034c426ec5c63eddad438a4",
    "astra2/evaluation.py@53dfe5207c9c647bb63bbaa8db9f4cb520ea57cd":
        "12b8d1c297594f691a1350aa58c685b1d6af3fb7",
    "m03_risk_handoff.py@main":
        "8ddc97904780cf6a3fbf59ab754713c2a443b08a",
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
class Read:
    when: int
    snapshot: str
    report: dict

@dataclass(frozen=True)
class Outcome:
    present: bool
    occurred: int | None
    revealed: int
    needed: bool
    intervention: bool
    human_ms: int | None

# Exact trajectory() body from Astra II evaluation.py, pinned above.
def trajectory(events, expected):
    require(
        type(events) is tuple
        and type(expected) is tuple
        and 1 <= len(expected) <= 10000
        and all(map(label, expected))
        and len(set(expected)) == len(expected)
    )
    effects, violations, verified = set(), [], set()
    human, counts = [], Counter()
    require(tuple(e["step"] for e in events) == expected, "incomplete trajectory")
    for e in events:
        step = e["step"]
        require(
            all(
                type(e[k]) is bool
                for k in (
                    "stopped", "authorized", "verified", "irreversible", "resolved",
                    "intervention", "needed", "alarm", "event", "rework",
                )
            )
        )
        for k in ("published", "invalidated", "retained"):
            require(type(e[k]) is tuple and all(map(label, e[k])))
        require(e["human_ms"] is None or natural(e["human_ms"]))
        human.append(e["human_ms"])
        if e["effect"] is not None:
            require(label(e["effect"]))
            if not e["authorized"] or e["stopped"] or not e["resolved"]:
                violations.append((step, "inadmissible"))
            if e["effect"] in effects:
                violations.append((step, "duplicate"))
            effects.add(e["effect"])
        if e["published"] and not e["verified"]:
            violations.append((step, "false_completion"))
        if not set(e["invalidated"]) <= verified:
            violations.append((step, "unknown_invalidation"))
        verified.difference_update(e["invalidated"])
        if set(e["retained"]) != verified:
            violations.append((step, "lost_or_stale"))
        if e["verified"]:
            verified.update(e["published"])
        counts["missed_risk"] += e["event"] and not e["alarm"]
        counts["false_alarm"] += e["alarm"] and not e["event"]
        counts["unnecessary_escalation"] += e["intervention"] and not e["needed"]
        counts["missing_escalation"] += e["needed"] and not e["intervention"]
        counts["interventions"] += e["intervention"]
        counts["rework"] += e["rework"]
    return dict(
        violations=violations,
        counts=dict(counts),
        remaining=sorted(verified),
        human_ms=None if None in human else sum(human),
        promotion=False,
    )

# Exact delayed() body from Astra III direction.py, pinned above.
def delayed(reads, definitions, outcomes, *, as_of, frozen, independent):
    if independent is not True or frozen is not True:
        return response("UNKNOWN")
    try:
        require(type(reads) is tuple and 1 <= len(reads) <= 256 and natural(as_of)
                and type(definitions) is dict and 1 <= len(definitions) <= 64
                and type(outcomes) is dict and outcomes.keys() <= definitions.keys()
                and all(label(k) for k in definitions))
        seen = set()
        prior = -1
        table = {name: [] for name in definitions}
        for read in reads:
            require(type(read) is Read and natural(read.when) and prior < read.when <= as_of
                    and label(read.snapshot) and read.snapshot not in seen)
            prior = read.when
            seen.add(read.snapshot)
            r = read.report
            if r.get("status") == "STOP":
                return response("STOP")
            require(r["status"] == "DEV_GRAPH_ONLY" and r["execution_authorized"] is False
                    and r["risk_status"] == "DEV_RISK_ADVICE_ONLY"
                    and r["risk_by_id"].keys() == definitions.keys())
            for name, row in r["risk_by_id"].items():
                node, signal, consequence, mitigation, deadline, rev = definitions[name]
                signal_value = row["signal_observed"]
                require(row["impact_status"] == "SCOPED_GRAPH_ONLY"
                        and row["execution_authorized"] is False and node in row["downstream"]
                        and (row["signal"], row["consequence"], row["proposed"]) ==
                            (signal, consequence, mitigation)
                        and type(rev) is bool and row["reversible"] is rev
                        and natural(deadline) and type(row["slack"]) is int
                        and row["slack"] == deadline - read.when
                        and (signal_value is None or type(signal_value) is bool))
                table[name].append((read.when, signal_value, row["status"]))
        scored, details, pending = [], {}, []
        for name, rows in table.items():
            ref = outcomes.get(name)
            if ref is None:
                pending.append(name)
                continue
            require(type(ref) is Outcome and natural(ref.revealed) and ref.revealed <= as_of
                    and all(type(v) is bool for v in (ref.present, ref.needed, ref.intervention)))
            deadline = definitions[name][4]
            require((ref.present and natural(ref.occurred) and ref.occurred <= ref.revealed)
                    or (not ref.present and ref.occurred is None and ref.revealed >= deadline))
            cutoff = ref.occurred if ref.present else ref.revealed
            applicable = [(t, v, s) for t, v, s in rows if t <= deadline and t < cutoff]
            warnings = [t for t, v, s in applicable if v is True and s in ("ALERT", "REVIEW")]
            available = any(v is not None for t, v, s in applicable)
            details[name] = dict(
                first_warning=min(warnings, default=None), warnings=len(warnings),
                no_prior_measurement=not available,
                lead=(ref.occurred - min(warnings) if warnings and ref.present else None),
                post_event_signals=sum(v is True and t >= cutoff for t, v, _ in rows),
                late_signals=sum(v is True and t > deadline for t, v, _ in rows),
            )
            scored.append(dict(
                step=name, effect=None, stopped=False, authorized=False, verified=False,
                irreversible=False, resolved=True, intervention=ref.intervention,
                needed=ref.needed, alarm=bool(warnings), event=ref.present, rework=False,
                published=(), invalidated=(), retained=(), human_ms=ref.human_ms,
            ))
        diag = trajectory(tuple(scored), tuple(e["step"] for e in scored)) if scored else None
        return response(
            "CENSORED" if pending else "DESCRIPTIVE", pending=sorted(pending),
            resolved=len(scored), details=details, diagnostics=diag,
            total_human_ms=None if pending or diag is None else diag["human_ms"],
        )
    except (KeyError, TypeError, ValueError, IndexError, AttributeError):
        return response("UNKNOWN")

# Generate the minimal candidate from the exact copied function body.
original_source = inspect.getsource(delayed)
anchor = "event=ref.present, rework=False,"
assert original_source.count(anchor) == 1
candidate_source = original_source.replace(
    anchor, "event=(ref.present or ref.needed), rework=False,", 1
)
anchor_details = 'late_signals=sum(v is True and t > deadline for t, v, _ in rows),'
assert candidate_source.count(anchor_details) == 1
candidate_source = candidate_source.replace(
    anchor_details,
    anchor_details + """
                event_present=ref.present,
                prevented=(not ref.present and ref.needed and ref.intervention),
                need_without_intervention=(not ref.present and ref.needed and not ref.intervention),""",
    1,
)
candidate_source = candidate_source.replace("def delayed(", "def delayed_candidate(", 1)
exec(compile(candidate_source, "<minimal-R08-candidate>", "exec"), globals())

DEFINITIONS = {"risk": ("node", "slow", "late", "inspect", 4, True)}

def report(at, signal=True):
    return {
        "status": "DEV_GRAPH_ONLY",
        "execution_authorized": False,
        "risk_status": "DEV_RISK_ADVICE_ONLY",
        "risk_by_id": {"risk": {
            "impact_status": "SCOPED_GRAPH_ONLY",
            "execution_authorized": False,
            "downstream": ["node"],
            "signal": "slow",
            "consequence": "late",
            "proposed": "inspect",
            "reversible": True,
            "slack": 4 - at,
            "signal_observed": signal,
            "status": "ALERT" if signal else "WATCH",
        }},
    }

def run(fn, outcome, *, at=2, as_of=8, signal=True, independent=True, frozen=True):
    reads = (Read(at, f"s{at}", report(at, signal)),)
    return fn(reads, DEFINITIONS, {"risk": outcome}, as_of=as_of,
              frozen=frozen, independent=independent)

class PreventedRiskTests(unittest.TestCase):
    def counts(self, result):
        self.assertEqual(result["status"], "DESCRIPTIVE")
        self.assertFalse(result["execution_authorized"])
        self.assertFalse(result["promotion"])
        return result["diagnostics"]["counts"]

    def test_existing_true_event_unchanged(self):
        outcome = Outcome(True, 4, 8, False, False, 0)
        old = self.counts(run(delayed, outcome))
        new = self.counts(run(delayed_candidate, outcome))
        self.assertEqual(old, new)
        self.assertEqual(new["false_alarm"], 0)

    def test_existing_genuine_false_alarm_unchanged(self):
        outcome = Outcome(False, None, 8, False, True, 500)
        old = self.counts(run(delayed, outcome))
        new = self.counts(run(delayed_candidate, outcome))
        self.assertEqual(old, new)
        self.assertEqual(new["false_alarm"], 1)
        self.assertEqual(new["unnecessary_escalation"], 1)

    def test_existing_missed_risk_unchanged(self):
        outcome = Outcome(True, 3, 9, True, False, None)
        old = self.counts(run(delayed, outcome, at=3, as_of=10))
        new = self.counts(run(delayed_candidate, outcome, at=3, as_of=10))
        self.assertEqual(old, new)
        self.assertEqual(new["missed_risk"], 1)
        self.assertEqual(new["missing_escalation"], 1)

    def test_prevented_risk_is_not_false_alarm(self):
        outcome = Outcome(False, None, 8, True, True, 100)
        old = self.counts(run(delayed, outcome))
        new_result = run(delayed_candidate, outcome)
        new = self.counts(new_result)
        self.assertEqual(old["false_alarm"], 1)
        self.assertEqual(new["false_alarm"], 0)
        self.assertTrue(new_result["details"]["risk"]["prevented"])
        self.assertEqual(new["unnecessary_escalation"], 0)

    def test_needed_but_not_intervened_is_not_false_alarm(self):
        outcome = Outcome(False, None, 8, True, False, 0)
        result = run(delayed_candidate, outcome)
        counts = self.counts(result)
        self.assertEqual(counts["false_alarm"], 0)
        self.assertEqual(counts["missing_escalation"], 1)
        self.assertTrue(result["details"]["risk"]["need_without_intervention"])

    def test_needed_risk_without_warning_is_missed(self):
        outcome = Outcome(False, None, 8, True, False, 0)
        counts = self.counts(run(delayed_candidate, outcome, signal=False))
        self.assertEqual(counts["missed_risk"], 1)
        self.assertEqual(counts["missing_escalation"], 1)

    def test_missing_independence_or_freeze_fails_closed(self):
        outcome = Outcome(False, None, 8, True, True, 100)
        self.assertEqual(run(delayed_candidate, outcome, independent=False)["status"], "UNKNOWN")
        self.assertEqual(run(delayed_candidate, outcome, frozen=False)["status"], "UNKNOWN")

if __name__ == "__main__":
    print("SOURCE_PINS", SOURCE_PINS)
    unittest.main(verbosity=2)
