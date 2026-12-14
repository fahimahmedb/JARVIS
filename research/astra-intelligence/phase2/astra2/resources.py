"""Offline advisory functions for M01/M03. No dispatch, transport or cache writes."""

from dataclasses import dataclass
from hashlib import sha256
from itertools import product
import json

from .strategy import natural, label, require, frontier, impact
from .reasoning import fits


@dataclass(frozen=True)
class Block:
    key: str
    text: str
    depends: tuple
    required: bool
    relevance: int  # incremental, non-overlapping utility confirmed by caller


def pack(blocks, slot, reserve, count_body):
    """Keep verbatim blocks and their dependency closure. Measure whole rendered
    bodies; tokens need not be additive. Offline small contrasts only."""
    require(
        type(blocks) is tuple
        and 1 <= len(blocks) <= 64
        and natural(slot)
        and natural(reserve)
        and reserve > 0
        and callable(count_body)
    )
    graph = {}
    mandatory, optional = set(), []
    for b in blocks:
        require(
            type(b) is Block
            and label(b.key)
            and b.key not in graph
            and type(b.text) is str
            and 0 < len(b.text.encode()) <= 262144
            and natural(b.relevance)
            and type(b.required) is bool
        )
        graph[b.key] = b.depends
        if b.required:
            mandatory.add(b.key)
        else:
            optional.append(b.key)
    require(mandatory and len(optional) <= 6)
    impact(graph, ())
    best = None
    evaluated = 0
    for use in product((False, True), repeat=len(optional)):
        keys = mandatory.union(k for k, keep in zip(optional, use) if keep)
        if any(not keys.issuperset(graph[k]) for k in keys):
            continue
        selected = tuple(b for b in blocks if b.key in keys)
        body = tuple((b.key, b.text) for b in selected)
        tokens = count_body(body)
        evaluated += 1
        require(natural(tokens) and tokens > 0)
        if tokens + reserve >= slot:
            continue
        score = sum(b.relevance for b in selected)
        candidate = (score, -tokens, body)
        if best is None or candidate[:2] > best[:2]:
            best = candidate
    if best is None:
        return dict(status="BLOCK", evaluated=evaluated)
    score, negative, body = best
    return dict(
        status="DEV_ADVICE",
        tokens=-negative,
        score=score,
        blocks=body,
        evaluated=evaluated,
        omitted=sorted(set(graph) - dict(body).keys()),
    )


def reusable(original, current, *, admitted, now, expires):
    """Only for pure results revalidated externally. No key is a permission."""
    fields = {
        "project",
        "grant",
        "source",
        "query",
        "objective",
        "method",
        "tool",
        "model",
        "template",
        "output",
    }

    def fingerprint(r):
        require(type(r) is dict and r.keys() == fields and all(map(label, r.values())))
        return sha256(json.dumps(r, sort_keys=True, separators=(",", ":")).encode()).digest()

    return (
        admitted is True
        and natural(now)
        and natural(expires)
        and now < expires
        and fingerprint(original) == fingerprint(current)
    )


def eligible(hosts, *, now, ram, storage, inference):
    """No pooling. Available resources must already be net of OS and rollback."""
    require(
        type(hosts) is dict
        and 1 <= len(hosts) <= 8
        and all(natural(x) for x in (now, ram, storage))
        and ram
        and type(inference) is bool
    )
    ok = []
    for name, row in hosts.items():
        require(label(name))
        if row is None:
            continue
        admitted, until, free, disk, idle, arm = row
        require(type(arm) is bool)
        if (
            admitted is True
            and idle is True
            and all(natural(x) for x in (until, free, disk))
            and until > now
            and free >= ram
            and disk >= storage
            and (not inference or arm is True)
        ):
            ok.append(name)
    return sorted(ok)


@dataclass(frozen=True)
class Bid:
    producer: str
    method: str
    quality_floor: int
    cost: tuple  # tokens, calls, serial milliseconds
    qualified: bool


def assign(work, bids, *, envelope, reserve, handoff, capacities, reviewer):
    """Exact Pareto set for a small independent work partition. No scheduling.
    Work maps task to (deliverable identity, dependency tuple). Reviewer is
    (distinct identity, accepted verification method, all-inclusive cost)."""
    require(
        type(work) is dict
        and 1 <= len(work) <= 6
        and type(bids) is dict
        and work.keys() == bids.keys()
        and type(capacities) is dict
        and all(label(k) and natural(v) for k, v in capacities.items())
    )
    keys = sorted(work)
    outputs = [work[k][0] for k in keys]
    require(all(map(label, outputs)) and len(set(outputs)) == len(outputs), "duplicate deliverable")
    graph = {k: work[k][1] for k in keys}
    impact(graph, ())
    person, verification, review_cost = reviewer
    require(label(person) and label(verification))
    fits(envelope, reserve, handoff)
    fits(envelope, reserve, review_cost)
    choices = []
    for k in keys:
        require(type(bids[k]) is tuple and 1 <= len(bids[k]) <= 4)
        pool = []
        for b in bids[k]:
            require(
                type(b) is Bid
                and label(b.method)
                and label(b.producer)
                and natural(b.quality_floor)
                and type(b.qualified) is bool
            )
            if (
                b.qualified
                and b.producer != person
                and b.method != verification
                and fits(envelope, reserve, b.cost)
            ):
                pool.append(b)
        choices.append(pool)
    alternatives = {}
    for team in product(*choices):
        people = tuple(b.producer for b in team)
        if any(people.count(p) > capacities.get(p, 0) for p in set(people)):
            continue
        # Interdependent tasks stay under one producer.
        by_task = dict(zip(keys, people))
        if any(by_task[k] != by_task[d] for k in keys for d in graph[k]):
            continue
        transfers = len(set(people)) - 1
        cost = tuple(
            sum(b.cost[i] for b in team) + transfers * handoff[i] + review_cost[i] for i in range(3)
        )
        if fits(envelope, reserve, cost):
            # Quality is compared for each deliverable, not averaged.
            score = tuple(b.quality_floor for b in team) + tuple(-x for x in cost)
            witness = tuple((k, b.producer, b.method) for k, b in zip(keys, team))
            alternatives.setdefault(score, (witness, cost, transfers))
    if not alternatives:
        return dict(status="BLOCK", execution_authorized=False)
    # Bound quadratic frontier work. Never silently truncate a comparison.
    if len(alternatives) > 256:
        return dict(status="UNKNOWN", execution_authorized=False)
    scores = {str(i): s for i, s in enumerate(alternatives)}
    best = frontier(scores)
    return dict(
        status="DEV_ADVICE",
        execution_authorized=False,
        options=[alternatives[scores[x]] for x in best],
        feasible_vectors=len(scores),
    )


def join_observation(timing, archive):
    """Match M01 by both unit and invocation. Single-cgroup partial observations
    never imply whole-host peak, energy, free resources or mission quality."""
    require(
        timing["scope"] == "archived_phase_and_wire_metrics_only"
        and archive["scope"] == "archived_partial_observations_only"
    )
    keys = ("unit", "invocation_id")
    if not all(label(timing.get(k)) for k in keys):
        return None
    matches = [r for r in archive["runs"] if all(r.get(k) == timing[k] for k in keys)]
    if len(matches) != 1:
        return None
    r = matches[0]
    return {k: r[k] for k in ("observed_peak_bytes", "samples", "status", "observed_interval")} | {
        "scope": archive["scope"],
        "mission_peak_bytes": None,
        "qualified": False,
    }
