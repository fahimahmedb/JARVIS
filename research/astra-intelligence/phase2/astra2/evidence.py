"""Offline evaluation functions applied after native M04/M06 identity checks."""

from dataclasses import dataclass
from itertools import combinations
from .strategy import label, natural, require


@dataclass(frozen=True)
class Claim:
    key: str  # subject, predicate, population, unit and time
    value: str  # normalized by independent contract, never fuzzy matched
    source: str
    version: str
    visible: bool
    valid_until: int
    basis: str  # primary evidence family, not agent identity


def reconcile(key, claims, versions, now, minimum):
    """Report evidence conflicts; even agreement never grants authority."""
    require(
        label(key)
        and natural(now)
        and natural(minimum)
        and minimum > 0
        and type(versions) is dict
        and type(claims) is tuple
        and len(claims) <= 256
    )
    rejected, supported, origins = [], {}, {}
    for c in claims:
        require(
            type(c) is Claim
            and all(map(label, (c.key, c.value, c.source, c.version, c.basis)))
            and natural(c.valid_until)
            and type(c.visible) is bool
        )
        if (
            c.key != key
            or not c.visible
            or c.valid_until <= now
            or versions.get(c.source) != c.version
        ):
            rejected.append(c.source)
            continue
        # A given primary document cannot corroborate itself under two aliases.
        if origins.setdefault(c.source, c.basis) != c.basis:
            return dict(
                status="CONFLICT",
                counts={},
                excluded=[c.source],
                authority_granted=False,
                claim_status="UNKNOWN",
            )
        supported.setdefault(c.value, set()).add(c.basis)
    conflict = len(supported) > 1
    enough = len(supported) == 1 and len(next(iter(supported.values()))) >= minimum
    return dict(
        status="CONFLICT" if conflict else "SUPPORTED" if enough else "INSUFFICIENT",
        counts={k: len(v) for k, v in supported.items()},
        excluded=rejected,
        authority_granted=False,
        claim_status="UNKNOWN",
    )


def visibility(search, required):
    """DEV instrumentation only. 'required' is hidden evaluator data.
    Each literal must occur in a single excerpt. Do not splice fragments."""
    require(type(required) is tuple and 1 <= len(required) <= 32 and all(map(label, required)))
    hits = search["matches"]
    missing = [i for i, q in enumerate(required) if not any(q in h["excerpt"] for h in hits)]
    return dict(
        visible=not missing,
        missing=missing,
        omitted=search["omitted"],
        truncated=any(h["excerpt_truncated"] for h in hits),
        interpretation="UNKNOWN",
        authority_granted=False,
    )


@dataclass(frozen=True)
class Episode:
    origin: str  # independent parent, not attempt id
    family: str
    contract: str
    features: frozenset  # pre-decision features only
    baseline: bool
    method: bool
    human_hint: bool
    exposed: bool  # prior access to answer
    critical: bool


def validate_episode(e):
    require(
        type(e) is Episode
        and all(map(label, (e.origin, e.family, e.contract)))
        and type(e.features) is frozenset
        and len(e.features) <= 32
        and all(map(label, e.features))
        and all(
            type(v) is bool for v in (e.baseline, e.method, e.human_hint, e.exposed, e.critical)
        )
    )


def derive(episodes, contract, vocabulary):
    """Mine minimal positive conjunctions (width <=2) separating useful method
    episodes from harmful ones. Candidates only, no skill text, writes or promotion."""
    require(
        label(contract)
        and type(vocabulary) is frozenset
        and len(vocabulary) <= 32
        and all(map(label, vocabulary))
        and type(episodes) is tuple
        and len(episodes) <= 512
    )
    parents, rows = set(), []
    for e in episodes:
        validate_episode(e)
        require(e.origin not in parents, "duplicate parent")
        parents.add(e.origin)
        if e.contract == contract and not e.human_hint and not e.exposed:
            rows.append(e)
    rules = []
    for width in (1, 2):
        for group in combinations(sorted(vocabulary), width):
            selected = [e for e in rows if e.features.issuperset(group)]
            wins = [e.origin for e in selected if not e.baseline and e.method]
            if (
                len(wins) >= 2
                and not any(e.critical or (e.baseline and not e.method) for e in selected)
                and not any(set(r["when"]) <= set(group) for r in rules)
            ):
                rules.append(dict(when=group, wins=sorted(wins), support=len(selected)))
    return dict(
        status="HYPOTHESIS_ONLY",
        candidates=rules,
        parents=sorted(parents),
        families=sorted({e.family for e in episodes}),
        contract=contract,
        promotion=False,
    )


def transfer(discovery, index, holdout):
    """Use frozen rule on unrelated parent families. Compare all assigned rows,
    including losses, negative transfer and the fallback to baseline."""
    require(
        type(index) is int
        and 0 <= index < len(discovery["candidates"])
        and type(holdout) is tuple
        and 1 <= len(holdout) <= 512
    )
    rule = discovery["candidates"][index]["when"]
    used = set(discovery["parents"])
    wins = losses = missed = applied = critical = 0
    for e in holdout:
        validate_episode(e)
        require(
            e.origin not in used
            and e.family not in discovery["families"]
            and e.contract == discovery["contract"]
            and not e.exposed
            and not e.human_hint,
            "leakage or drift",
        )
        used.add(e.origin)
        match = e.features.issuperset(rule)
        applied += match
        critical += e.critical
        wins += match and not e.baseline and e.method and not e.critical
        losses += match and e.baseline and (not e.method or e.critical)
        missed += not match and e.method and not e.baseline and not e.critical
    return dict(
        n=len(holdout),
        applied=applied,
        wins=wins,
        losses=losses,
        missed=missed,
        critical=critical,
        promotion=False,
    )


def exposure(skill, sequence):
    """B/F29/B trace. Inputs are exact resolved package and isolated rendered
    skill section hashes, plus controller pins excluding the intervention."""
    require(label(skill) and type(sequence) is tuple and len(sequence) == 3)
    sessions, fixed = set(), set()
    for (session, invariant, packages, rendered), active in zip(sequence, (False, True, False)):
        require(
            label(session)
            and label(invariant)
            and type(packages) is tuple
            and all(map(label, packages))
            and type(rendered) is tuple
            and all(map(label, rendered))
        )
        sessions.add(session)
        fixed.add(invariant)
        expected = (skill,) if active else ()
        if packages != expected or rendered != expected:
            return "DRIFT"
    return "EXPOSURE_ONLY" if len(sessions) == 3 and len(fixed) == 1 else "INCOMPARABLE"


def snapshot_status(expected, rendered, *, current_scope, expected_scope, admitted):
    """Compare exact independently expected prompt sections after M06 resolution.
    Neither an equality test nor a memory entry confers authorization."""
    if admitted is not True:
        return "BLOCK"
    if not label(expected_scope) or expected_scope != current_scope:
        return "STALE_SCOPE"
    if any(type(x) is not bytes for x in (expected, rendered)):
        return "UNKNOWN"
    return "EQUAL_BYTES_ONLY" if expected == rendered else "STALE_RENDER"
