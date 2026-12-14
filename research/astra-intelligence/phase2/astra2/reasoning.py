"""M02 evaluator-side adapters. Never give the reference, state or scores to an agent."""

from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
import json

from prototypes.feedback import assess, seal
from .strategy import label, natural, portfolio, require


@dataclass(frozen=True)
class Attempt:
    mission: str
    run: str
    attempt: str
    arm: str
    scope: str
    turn: int
    prompt_sha256: str
    response_sha256: str


def digest(raw):
    return sha256(raw).hexdigest()


def well_formed(a):
    return (
        type(a) is Attempt
        and all(map(label, (a.mission, a.run, a.attempt)))
        and a.arm in ("B", "E")
        and type(a.turn) is int
        and a.turn in (0, 1)
        and all(
            type(x) is str and len(x) == 64 and not set(x) - set("0123456789abcdef")
            for x in (a.scope, a.prompt_sha256, a.response_sha256)
        )
    )


def feedback_turn(
    expected,
    delivered,
    response,
    rows,
    budget,
    version,
    reference,
    feedback,
    consume,
    *,
    allowed,
    room,
):
    """Controller supplies authoritative expected record and authenticated transport
    receipt. consume(record, terminal) must atomically match and consume that turn,
    rechecking native guards. No local registry. Returned 'message' alone is public.
    Wire format = exact UTF-8 JSON list of M02 task IDs."""

    def end(status, message=None):
        return dict(status=status, message=message, execution_authorized=False)

    if allowed is False:
        return end("STOP")
    if (
        allowed is not True
        or not well_formed(expected)
        or not well_formed(delivered)
        or expected != delivered
        or type(response) is not bytes
        or len(response) > 4096
        or digest(response) != expected.response_sha256
        or type(room) is not bool
    ):
        return end("UNKNOWN")
    try:
        if type(rows) is not dict:
            return end("UNKNOWN")
        snapshot = rows.copy()
        identity = seal(snapshot, budget, version)
        if expected.scope != identity or type(reference) is not tuple or len(reference) != 2:
            return end("UNKNOWN")
        # Cross-check independent M02 subset oracle with reachable-state DP.
        if (
            reference[0] != identity
            or type(reference[1]) is not int
            or portfolio(snapshot, budget, version)["value"] != reference[1]
        ):
            return end("UNKNOWN")
        try:
            proposal = json.loads(response.decode("utf-8"))
        except (ValueError, RecursionError):
            proposal = None
        verdict = assess(feedback, snapshot, budget, version, reference, proposal)
    except (ValueError, TypeError):
        return end("UNKNOWN")
    status = verdict["status"]
    if status not in ("ACCEPT", "REVISE"):
        return end("UNKNOWN")
    revise = status == "REVISE" and not expected.turn and room
    message = None
    if revise:
        message = {"status": "REVISE"}
        if expected.arm == "E":
            # Strip any IDs absent from the model's proposal and any unrecognized code.
            allowed_codes = {"SHAPE", "DUPLICATE", "UNKNOWN_ID", "BUDGET", "VALUE_BELOW_REFERENCE"}
            if type(proposal) is list:
                allowed_codes.update(
                    prefix + ":" + x
                    for x in proposal
                    if type(x) is str and x in snapshot
                    for prefix in (
                        "NOT_AUTHORIZED",
                        "STALE_PROOF",
                        "ALREADY_DONE",
                        "UNMET_DEPENDENCY",
                    )
                )
            if not verdict["codes"] or not set(verdict["codes"]) <= allowed_codes:
                return end("UNKNOWN")
            message["codes"] = sorted(set(verdict["codes"]))
    if consume(expected, not revise) is not True:
        return end("UNCONFIRMED")
    return end("REVISE" if revise else "ACCEPT" if status == "ACCEPT" else "FAILED", message)


def fits(remaining, reserve, cost):
    """Tokens, calls, wall ms, all inclusive of coordination. No implied conversion."""
    require(
        all(
            type(v) is tuple and len(v) == 3 and all(map(natural, v))
            for v in (remaining, reserve, cost)
        )
    )
    return all(r >= s + c for r, s, c in zip(remaining, reserve, cost))


def route(
    stage,
    costs,
    remaining,
    reserve,
    *,
    running,
    current,
    seen,
    signature,
    benefit_floor=None,
    cost_ceiling=None,
):
    """Single advisory next method, from observed controller signals. 'seen' is
    native history of (goal, evidence, candidate, method) digests. Cost/benefit
    comparison is only for optional extra compute in the same utility unit."""
    if running is False:
        return "STOP"
    if running is not True or current is not True:
        return "UNKNOWN"
    fixed = {
        "verified": "KEEP",
        "ambiguous_material": "CLARIFY",
        "irreversible": "HUMAN",
        "conflict": "VERIFY",
        "missing": "SEARCH",
        "exact": "SOLVE",
        "decomposable": "DECOMPOSE",
        "linguistic": "DIRECT",
        "tool": "TOOL",
        "repairable": "REVISE",
        "rival_predictions": "DISCRIMINATE",
        "exploration": "EXPLORE",
    }
    method = fixed.get(stage)
    if method is None:
        return "UNKNOWN"
    if method in ("KEEP", "CLARIFY", "HUMAN"):
        return method
    if not label(signature) or type(seen) not in (tuple, frozenset):
        return "UNKNOWN"
    if signature in seen:
        return "NO_PROGRESS"
    if method in ("REVISE", "EXPLORE", "DECOMPOSE"):
        if not natural(benefit_floor) or not natural(cost_ceiling) or benefit_floor <= cost_ceiling:
            return "ABSTAIN"
    if method not in costs or not fits(remaining, reserve, costs[method]):
        return "BLOCK"
    return method


def select(candidates):
    """Closed-domain normalized answer, independent check (True/False/None),
    comparable integer score. Report the vote as a control, never as proof."""
    require(type(candidates) is tuple and 1 <= len(candidates) <= 16)
    votes, verified, results = Counter(), {}, {}
    for answer, check, score in candidates:
        require(label(answer) and (type(check) is bool or check is None) and type(score) is int)
        votes[answer] += 1
        if check is not None:
            results.setdefault(answer, set()).add((check, score if check else None))
        if check is True:
            verified[answer] = max(score, verified.get(answer, score))
    contradiction = any(len(s) > 1 for s in results.values())
    top = (
        []
        if contradiction
        else sorted(k for k in verified if verified[k] == max(verified.values()))
    )
    return dict(
        vote=sorted(k for k in votes if votes[k] == max(votes.values())),
        checked=top,
        conflict=contradiction,
        repeats=sum(votes.values()) - len(votes),
    )


def fee(amount, rate, unit):
    """Return exact fraction in the supplied base currency. No rounding policy."""
    from fractions import Fraction

    require(natural(amount) and natural(rate) and unit in ("pb", "%"))
    return Fraction(amount * rate, 10000 if unit == "pb" else 100)


def effort(
    observations,
    *,
    target,
    signature,
    minimum_net,
    alpha,
    independent,
    frozen,
    remaining,
    reserve,
    cap,
):
    """Single prespecified optional escalation, independent parent missions.
    Each row = parent, stratum, reference utility, optional utility, incremental
    cost, critical event. Utilities and cost normalized to [0,1] by an external
    frozen contract. Hoeffding range [-2,1]. No optional stopping or mining."""
    from math import log, sqrt

    def unit(v):
        return type(v) in (float, int) and 0 <= v <= 1

    require(
        type(observations) is tuple
        and len(observations) <= 50000
        and label(target)
        and label(signature)
        and unit(minimum_net)
        and unit(alpha)
        and 0 < alpha < 1
    )
    if independent is not True or frozen is not True:
        return dict(status="UNKNOWN")
    if not fits(remaining, reserve, cap):
        return dict(status="BLOCK")
    seen, changes = set(), []
    for parent, stratum, base, candidate, cost, critical in observations:
        require(
            label(parent)
            and parent not in seen
            and parent != target
            and label(stratum)
            and all(unit(v) for v in (base, candidate, cost))
            and type(critical) is bool
        )
        seen.add(parent)
        if stratum == signature:
            if critical:
                return dict(status="VETO")
            changes.append(candidate - base - cost)
    if not changes:
        return dict(status="UNKNOWN")
    n = len(changes)
    estimate = sum(changes) / n
    lower = max(-2, estimate - 3 * sqrt(-log(alpha) / (2 * n)))
    return dict(
        status="CONSIDER" if lower > minimum_net else "KEEP_BASELINE",
        n=n,
        lower=lower,
        net=estimate,
        execution_authorized=False,
    )
