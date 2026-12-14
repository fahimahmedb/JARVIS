"""M03 S01/02/05/08 dry advice on a caller-owned SQLite read connection.
No board is opened here. Never infer authority, held cost, or completion from
a task status. Trusted callbacks live on the existing controller side only.
"""

from dataclasses import dataclass, asdict
from hashlib import sha256
import json
import sqlite3

from .strategy import impact, label, natural, require, strategic_review, critical_path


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
    evidence: str  # source of the estimate or the independently verified terminal


@dataclass(frozen=True)
class Frame:
    project: str
    tenant: str
    snapshot: str  # independently bound to board, checkpoints, claims and grants
    objective: str  # version including value and time units, criteria and priorities
    cards: tuple
    budget: int
    spent: int  # excludes held and reserve
    held: int
    reserve: int
    now: int  # relative to the origin of the absolute deadlines
    additive: bool
    required: tuple = ()
    exclusions: tuple = ()
    shared: tuple = ()  # (term id, tuple of native ids, signed net utility)
    changed: tuple = ()  # unresolved changes, not already reconciled dependencies
    independent: bool = False  # caller certifies unaffected work, incl. resource separation


def fingerprint(frame):
    """Controller freezes *before* projection. A digest is not a source of facts."""
    require(type(frame) is Frame and type(frame.cards) is tuple and 1 <= len(frame.cards) <= 100)
    require(all(type(t) is Card for t in frame.cards))
    require(all(label(x) for x in (frame.project, frame.tenant, frame.snapshot, frame.objective)))
    require(
        all(natural(x) for x in (frame.budget, frame.spent, frame.held, frame.reserve, frame.now))
    )
    require(type(frame.independent) is bool and type(frame.additive) is bool)
    require(
        all(
            type(x) is tuple and len(x) <= 100
            for x in (frame.required, frame.exclusions, frame.shared, frame.changed)
        )
    )
    require(len(frame.shared) <= 64 and len(frame.exclusions) <= 64)
    keys = {c.key for c in frame.cards}
    require(len(keys) == len(frame.cards))

    def names(group):
        require(
            type(group) is tuple
            and len(group) <= len(keys)
            and len(group) == len(set(group))
            and set(group) <= keys
        )

    for c in frame.cards:
        require(
            all(label(x) for x in (c.key, c.state, c.evidence))
            and natural(c.duration)
            and c.duration > 0
            and type(c.utility) is int
            and abs(c.utility) <= 10**9
            and (c.due is None or natural(c.due))
            and all(type(x) is bool for x in (c.admissible, c.fresh, c.completed))
        )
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
    return sha256(
        json.dumps(
            ["M03-frame-v1", asdict(frame)], sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
    ).hexdigest()


def _end(status, **fields):
    return dict(
        status=status,
        execution_authorized=False,
        quiescence="UNKNOWN",
        verified_completion="UNKNOWN",
        **fields,
    )


def _advise(frame, pin, view, evidence):
    """Match native names, states and complete edges before projecting to M02."""
    require(
        view["execution_authorized"] is False
        and view["verified_completion"] == "UNKNOWN"
        and view["quiescence"] == "UNKNOWN"
        and view["status"] in ("DEV_GRAPH_ONLY", "RECONCILE")
    )
    if view["graph_complete_within_scope"] is not True:
        return _end("RECONCILE", recheck=view["recheck_lower_bound"], preserve=[])
    graph = {c.key: tuple(sorted(c.parents)) for c in frame.cards}
    require(
        view["graph"] == graph and view["native_states"] == {c.key: c.state for c in frame.cards}
    )
    # Never reopen an unproved 'done', a running claim, or a suspended card.
    unknown = set(view["recheck_lower_bound"])
    for c in frame.cards:
        if (
            c.state not in ("ready", "todo", "done")
            or c.completed != (c.state == "done")
            or not c.fresh
        ):
            unknown.add(c.key)
        if c.completed and not c.admissible:
            unknown.add(c.key)
    if view["status"] == "RECONCILE" and not unknown:
        return _end("UNKNOWN")
    affected = impact(graph, unknown)
    blocked = set(affected["recheck"])
    if blocked and not frame.independent:
        return _end("RECONCILE", **affected)
    # Coupling to an unsettled claim defeats an independence assertion.
    groups = frame.exclusions + tuple(g for _, g, _ in frame.shared)
    if blocked and (set(frame.required) & blocked or any(blocked.intersection(g) for g in groups)):
        return _end("RECONCILE", **affected)
    available = frame.budget - frame.spent - frame.held
    if available < frame.reserve:
        return _end("BLOCK", **affected)
    # Only independently proved completed cards have zero remaining duration.
    duration = {
        c.key: None if c.key in blocked else 0 if c.completed else c.duration for c in frame.cards
    }
    margins = {}
    for c in frame.cards:
        if c.due is not None and not c.completed:
            r = critical_path(graph, duration, (c.key,), c.due)[c.key]
            if r["earliest"] is not None:
                r["earliest"] += frame.now
                r["margin"] -= frame.now
                r["critical"] = [k for k in r["critical"] if duration[k]]
            margins[c.key] = r
    if len(graph) > 14:
        return _end("GRAPH_ONLY", margins=margins, **affected)
    ids = {key: f"T{n:02}" for n, key in enumerate(sorted(graph))}
    native = {v: k for k, v in ids.items()}

    def encode(xs):
        return tuple(ids[x] for x in xs)

    rows = {
        ids[c.key]: (
            c.duration,
            c.utility,
            encode(graph[c.key]),
            c.admissible and c.key not in blocked,
            c.fresh and c.key not in blocked,
            c.completed,
        )
        for c in frame.cards
    }
    # M02 hashes these closed constraints. The frame pin commits to all native
    # identities, value units, paid costs and shared terms, even under renaming.
    due = {ids[c.key]: c.due for c in frame.cards if c.due is not None}
    options = dict(
        due=due,
        reserve=frame.reserve,
        start=frame.now,
        required=encode(frame.required),
        exclusions=tuple(encode(g) for g in frame.exclusions),
    )
    from .strategy import portfolio

    scope = portfolio(rows, available, pin, **options)["scope"]
    terms = {name: (encode(group), delta) for name, group, delta in frame.shared}
    require(type(evidence) is dict and evidence.keys() <= terms.keys())
    # Only carry receipts independently bound by the issuer to this full frame.
    bound = {}
    for name, group, delta in frame.shared:
        attested = evidence.get(name)
        if attested is not None:
            require(
                type(attested) is tuple
                and len(attested) == 4
                and type(attested[2]) is int
                and attested[:3] == (pin, group, delta)
                and label(attested[3])
            )
            bound[name] = (scope, encode(group), delta, attested[3])
    report = strategic_review(
        rows,
        available,
        pin,
        **options,
        confirmed_scope=scope,
        shared=terms,
        additive=frame.additive,
        evidence=bound,
        current=True,
        running=True,
    )
    if "advice" not in report:
        return _end(report["status"], margins=margins, **affected)
    result = report["advice"]

    def decode(order):
        return tuple(native[k] for k in order)

    def costs(field):
        return {native[k]: v for k, v in result[field].items()}

    return _end(
        "INDEPENDENT_ONLY" if blocked else report["status"],
        **affected,
        basis=report["status"],
        pin=pin,
        plan=decode(result["plan"]),
        value=result["value"],
        completed=sorted(c.key for c in frame.cards if c.completed and c.key not in blocked),
        elapsed=result["elapsed"],
        remaining=result["remaining"],
        margins=margins,
        omit_cost=costs("omit_cost"),
        force_cost=costs("force_cost"),
        baseline=decode(report.get("baseline", result)["plan"]),
        conditional_difference=report.get("conditional_difference"),
        missing=report.get("missing", []),
        receipts=report.get("receipts", {}),
    )


def review(conn, project_graph, frame, *, expected, attest, evidence):
    """Use only the holder's read-only scoped project_graph. attest(pin) returns
    the current authenticated frame pin, False on STOP, or None if indeterminate.
    Requires a dedicated idle connection already opened read-only by M03.
    A stable data_version never proves freshness. A later change is still possible.
    """

    def version():
        return conn.execute("PRAGMA main.data_version").fetchone()[0]

    try:
        require(callable(project_graph) and callable(attest))
        pin = fingerprint(frame)
        require(expected == pin)
        token = attest(pin)
        if token is False:
            return _end("STOP")
        require(token == pin)
        require(
            isinstance(conn, sqlite3.Connection)
            and not conn.in_transaction
            and conn.execute("PRAGMA query_only").fetchone()[0] == 1
        )
        before = version()
        conn.execute("BEGIN")
        try:
            view = project_graph(
                conn,
                project_id=frame.project,
                tenant=frame.tenant,
                scope_attested=(token == pin),
                snapshot_current=(token == pin),
                changed=frame.changed,
                impact_fn=impact,
            )
            require(conn.in_transaction)
        finally:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
        if before != version():
            return _end("UNKNOWN", reason="OBSERVED_DRIFT")
        provisional = _advise(frame, pin, view, evidence)
        token = attest(pin)
        if token is False:
            return _end("STOP")
        require(token == pin and not conn.in_transaction and before == version())
        return provisional
    except (
        sqlite3.Error,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        IndexError,
        OverflowError,
        OSError,
    ):
        return _end("UNKNOWN")
