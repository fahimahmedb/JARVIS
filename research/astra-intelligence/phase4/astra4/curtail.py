"""Nonbinding early rejection for the fixed, single-look Astra III DEV contrast."""
from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache

from astra2.evidence import transfer, validate_episode
from astra2.strategy import label, require
from astra3.learning import CONTRACT, VOCAB, digest, learn, tail, validate

TOLERANCE = Fraction(1, 20)
ALPHA = Fraction(1, 20)


@dataclass(frozen=True)
class Slot:
    origin: str
    family: str
    features: frozenset  # fixed prior to outcomes, even for the unobserved suffix


@lru_cache(maxsize=512)
def last_acceptable(n):
    """-1 if even zero errors cannot establish the single-look statement."""
    require(type(n) is int and 0 <= n <= 512)
    lo, hi = -1, n
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if tail(n, mid, TOLERANCE) <= ALPHA:
            lo = mid
        else:
            hi = mid
    return lo


def design(train, rule, slots):
    """Plan a fresh, independent DEV exercise. Return a locator, not a credential."""
    require(type(rule) is dict and rule.get("status") == "HYPOTHESIS_ONLY"
            and rule == learn(train) and type(slots) is tuple and 1 <= len(slots) <= 512)
    people = set(rule["discovery"]["parents"])
    families = set(rule["discovery"]["families"])
    schedule = []
    avoided = 0
    for s in slots:
        require(type(s) is Slot and label(s.origin) and label(s.family)
                and s.origin not in people and s.family not in families
                and type(s.features) is frozenset and s.features <= VOCAB)
        people.add(s.origin)
        schedule.append((s.origin, s.family, sorted(s.features)))
        avoided += not s.features.issuperset(rule["when"])
    return digest(["single-look-negative-only-v1", CONTRACT, rule["pin"], schedule]), avoided


def review(train, rule, slots, prefix, *, expected, independent, frozen, current,
           prefix_attested, running):
    """The controller holds plan and prefix history. No state or positive interim test.
    Futility excludes final success. It cannot certify absence of later harm.
    """
    base = dict(execution_authorized=False, promotion=False, complete=False)
    if running is False:
        return dict(base, status="STOP")
    if not all(x is True for x in (running, independent, frozen, current, prefix_attested)):
        return dict(base, status="UNKNOWN")
    try:
        key, n = design(train, rule, slots)
        require(type(expected) is str and expected == key and type(prefix) is tuple
                and len(prefix) <= len(slots))
        for s, e in zip(slots, prefix):
            validate_episode(e)
            require((s.origin, s.family, s.features) == (e.origin, e.family, e.features))
        if len(prefix) == len(slots):
            final = validate(train, rule, prefix, independent=True, frozen=True)
            return dict(base, complete=True, status=final["status"], final=final)
        if prefix:
            counts = transfer(rule["discovery"], rule["index"], prefix)
            if counts["losses"] or counts["critical"]:
                return dict(base, status="VETO_OBSERVED", losses=counts["losses"],
                            critical=counts["critical"])
        bad = sum(not e.baseline and not e.features.issuperset(rule["when"]) for e in prefix)
        budget = last_acceptable(n)
        return dict(base, status="FUTILE" if bad > budget else "CONTINUE",
                    observed_errors=bad, planned_avoided=n, final_error_limit=budget,
                    unseen_slots=len(slots)-len(prefix))
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, OverflowError):
        return dict(base, status="UNKNOWN")
