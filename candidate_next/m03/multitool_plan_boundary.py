"""B94-M03-MULTITOOL-PLAN-BOUNDARY: admission boundary for a product tool plan.

Scope DEV_CANDIDATE_ONLY. Pure decision code: it keeps no store, triggers no
effect, calls no API and launches no task. The input is a product tool plan
supplied as a typed dependency DAG together with the current boundary (scope,
permission, capacities, exact terminal evidence, completed steps and STOP).
The output is either the ready proposed steps or UNKNOWN / blocked references.

Fail-closed rejections refuse the whole plan: cycle, duplicate identifiers,
revoked capacity, unknown terminal and missing prerequisites. The boundary is
deliberately narrower than B77 (per-attempt logic) and B84 (project work
graph): one plan, one node per step, no attempt state and no project graph.
Declared consumer of the proposals: R07 (functional integration).

Node types: ``tool`` (a proposed step) and ``terminal`` (an evidence
grounding).  Edge types: ``requires`` (any prerequisite node) and ``evidence``
(a terminal node grounding its step).

Status precedence, most restrictive first: REJECTED (structural violation),
STOP (global or scoped hold), READY (at least one admissible proposal),
UNKNOWN, BLOCK, PARK, NO_CHANGE_REQUIRED (nothing left to propose, in
particular when every step already carries exact verified evidence: an
already observed step is never re-proposed).
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass

SCHEMA = "B94-M03-MULTITOOL-PLAN-BOUNDARY/1"
CONSUMER = "R07"
SCOPE = "DEV_CANDIDATE_ONLY"

NODE_TOOL = "tool"
NODE_TERMINAL = "terminal"
NODE_TYPES = (NODE_TOOL, NODE_TERMINAL)

EDGE_REQUIRES = "requires"
EDGE_EVIDENCE = "evidence"
EDGE_TYPES = (EDGE_REQUIRES, EDGE_EVIDENCE)

STATUS_REJECTED = "REJECTED"
STATUS_STOP = "STOP"
STATUS_READY = "READY"
STATUS_UNKNOWN = "UNKNOWN"
STATUS_BLOCK = "BLOCK"
STATUS_PARK = "PARK"
STATUS_NO_CHANGE_REQUIRED = "NO_CHANGE_REQUIRED"

CATEGORY_CYCLE = "CYCLE"
CATEGORY_DUPLICATE_ID = "DUPLICATE_ID"
CATEGORY_REVOKED_CAPACITY = "REVOKED_CAPACITY"
CATEGORY_UNKNOWN_TERMINAL = "UNKNOWN_TERMINAL"
CATEGORY_MISSING_PREREQUISITE = "MISSING_PREREQUISITE"
CATEGORY_SCHEMA = "SCHEMA"
CATEGORY_BOUNDARY = "BOUNDARY"

_STATE_DISCHARGED = "DISCHARGED"
_STATE_READY = "READY"
_STATE_BLOCKED = "BLOCKED"
_STATE_UNKNOWN = "UNKNOWN"
_STATE_PARKED = "PARKED"

REASON_PLAN_REJECTED = "PLAN_REJECTED"
REASON_STOP_ACTIVE = "STOP_ACTIVE"
REASON_STOP_SCOPE_ACTIVE = "STOP_SCOPE_ACTIVE"
REASON_OUT_OF_SCOPE = "OUT_OF_SCOPE"
REASON_PERMISSION_DENIED = "PERMISSION_DENIED"
REASON_CAPACITY_UNAVAILABLE = "CAPACITY_UNAVAILABLE"
REASON_CAPACITY_REVOKED = "CAPACITY_REVOKED"
REASON_CAPACITY_UNKNOWN = "CAPACITY_UNKNOWN"
REASON_COMPLETED_EVIDENCE_MISMATCH = "COMPLETED_EVIDENCE_MISMATCH"
REASON_COMPLETED_EVIDENCE_UNVERIFIED = "COMPLETED_EVIDENCE_UNVERIFIED"
REASON_TERMINAL_EVIDENCE_UNKNOWN = "TERMINAL_EVIDENCE_UNKNOWN"
REASON_TERMINAL_EVIDENCE_MISMATCH = "TERMINAL_EVIDENCE_MISMATCH"
REASON_TERMINAL_EVIDENCE_UNVERIFIED = "TERMINAL_EVIDENCE_UNVERIFIED"
REASON_PRECONDITION_BLOCKED = "PRECONDITION_BLOCKED"
REASON_PRECONDITION_UNKNOWN = "PRECONDITION_UNKNOWN"
REASON_PREREQUISITE_NOT_READY = "PREREQUISITE_NOT_READY"

STOP_REASONS = (REASON_STOP_ACTIVE, REASON_STOP_SCOPE_ACTIVE)

# B77 owns the per-attempt logic and B84 the project work graph.
BOUNDARY_PLAN_KEYS = ("projects", "work_graph", "project_graph")
BOUNDARY_STEP_KEYS = ("attempt", "attempts", "attempt_id")
TOOL_REQUIRED = ("tool", "capability", "permission", "scope")
TERMINAL_REQUIRED = ("terminal_id", "evidence_sha256")


@dataclass(frozen=True)
class Violation:
    """One fail-closed reason why the plan itself is refused."""

    category: str
    code: str
    ref: str
    detail: str = ""


@dataclass(frozen=True)
class Reference:
    """One node that is not a proposal, with the exact blocking reference."""

    ref: str
    reason: str
    refs: tuple = ()


@dataclass(frozen=True)
class ProposedStep:
    """One ready step proposed to the consumer; proposing launches nothing."""

    ref: str
    tool: str
    scope: str
    permission: str
    capability: str
    requires: tuple = ()
    evidence: tuple = ()


@dataclass(frozen=True)
class PlanVerdict:
    """Boundary verdict: ready proposed steps or UNKNOWN / blocked references."""

    schema: str
    plan_ref: str
    status: str
    stop_active: bool
    proposed_steps: tuple = ()
    ready_refs: tuple = ()
    blocked: tuple = ()
    unknown: tuple = ()
    parked: tuple = ()
    violations: tuple = ()

    def to_mapping(self):
        """Plain data view of the verdict for the consumer."""
        return asdict(self)


def validate_plan(plan, context):
    """Validate ``plan`` under ``context`` and return a :class:`PlanVerdict`.

    Pure function: the inputs are read only, nothing is stored, executed,
    requested or launched. Structural violations reject the whole plan; an
    already evidenced step is discharged instead of being proposed again.
    """
    ctx = context if isinstance(context, Mapping) else {}
    terminals = ctx.get("terminals") if isinstance(ctx.get("terminals"), Mapping) else {}
    completed = ctx.get("completed") if isinstance(ctx.get("completed"), Mapping) else {}
    capacities = ctx.get("capacities") if isinstance(ctx.get("capacities"), Mapping) else {}
    scopes = _as_set(ctx.get("scopes"))
    permissions = _as_set(ctx.get("permissions"))
    global_stop, stopped_scopes = _stop_state(ctx)

    if not isinstance(plan, Mapping):
        violations = (Violation(CATEGORY_SCHEMA, "PLAN_SCHEMA", "plan", "plan must be a mapping"),)
        return _rejected_verdict("plan", bool(global_stop or stopped_scopes), violations, ())

    plan_ref = "plan"
    plan_id = plan.get("plan_id")
    if isinstance(plan_id, str) and plan_id:
        plan_ref = "plan:" + plan_id
    else:
        plan_id = None

    violations = []
    for key in BOUNDARY_PLAN_KEYS:
        if key in plan:
            violations.append(Violation(CATEGORY_BOUNDARY, "WORK_GRAPH_BOUNDARY", plan_ref, key))

    order = []
    ids = {}
    edges = {}
    if plan_id is None:
        violations.append(Violation(CATEGORY_MISSING_PREREQUISITE, "MISSING_PLAN_ID", "plan", "plan_id"))
    raw_steps = plan.get("steps")
    if raw_steps is None:
        raw_steps = []
    if not isinstance(raw_steps, (list, tuple)):
        violations.append(Violation(CATEGORY_SCHEMA, "STEP_LIST", plan_ref, "steps must be a list"))
        raw_steps = []

    for index, step in enumerate(raw_steps):
        where = "step#" + str(index)
        if not isinstance(step, Mapping):
            violations.append(Violation(CATEGORY_SCHEMA, "STEP_SCHEMA", where, "step must be a mapping"))
            continue
        step_id = step.get("id")
        if not isinstance(step_id, str) or not step_id:
            violations.append(Violation(CATEGORY_MISSING_PREREQUISITE, "MISSING_STEP_ID", where, "id"))
            continue
        ref = "step:" + step_id
        if step_id in ids:
            violations.append(Violation(CATEGORY_DUPLICATE_ID, "DUPLICATE_ID", ref, step_id))
            continue
        ids[step_id] = step
        order.append(step_id)
        for key in BOUNDARY_STEP_KEYS:
            if key in step:
                violations.append(Violation(CATEGORY_BOUNDARY, "PER_ATTEMPT_BOUNDARY", ref, key))
        step_type = step.get("type")
        if step_type not in NODE_TYPES:
            violations.append(Violation(CATEGORY_SCHEMA, "UNKNOWN_NODE_TYPE", ref, repr(step_type)))
        else:
            required = TOOL_REQUIRED if step_type == NODE_TOOL else TERMINAL_REQUIRED
            for key in required:
                value = step.get(key)
                if not isinstance(value, str) or not value:
                    violations.append(
                        Violation(CATEGORY_MISSING_PREREQUISITE, "MISSING_REQUIRED_FIELD", ref, key))

    for step_id in order:
        step = ids[step_id]
        ref = "step:" + step_id
        seen = {}
        raw_deps = step.get("deps")
        if raw_deps is None:
            raw_deps = []
        if not isinstance(raw_deps, (list, tuple)):
            violations.append(Violation(CATEGORY_SCHEMA, "EDGE_LIST", ref, "deps must be a list"))
            raw_deps = []
        for dep in raw_deps:
            if not isinstance(dep, Mapping):
                violations.append(Violation(CATEGORY_SCHEMA, "EDGE_SCHEMA", ref, "edge must be a mapping"))
                continue
            dep_id = dep.get("id")
            dep_type = dep.get("type")
            if not isinstance(dep_id, str) or not dep_id:
                violations.append(Violation(CATEGORY_SCHEMA, "EDGE_SCHEMA", ref, "edge id"))
                continue
            if dep_type not in EDGE_TYPES:
                violations.append(Violation(CATEGORY_SCHEMA, "UNKNOWN_EDGE_TYPE", ref, repr(dep_type)))
                continue
            seen[(dep_id, dep_type)] = None
        normalized = tuple(sorted(seen))
        edges[step_id] = normalized
        for dep_id, dep_type in normalized:
            target = ids.get(dep_id)
            if target is None:
                violations.append(
                    Violation(CATEGORY_MISSING_PREREQUISITE, "MISSING_PREREQUISITE", ref, "step:" + dep_id))
            elif dep_type == EDGE_EVIDENCE and target.get("type") != NODE_TERMINAL:
                violations.append(
                    Violation(CATEGORY_MISSING_PREREQUISITE, "EVIDENCE_EDGE_TARGET", ref, "step:" + dep_id))
        if step.get("type") == NODE_TERMINAL and isinstance(step.get("terminal_id"), str):
            terminal_id = step["terminal_id"]
            if terminal_id not in terminals:
                violations.append(Violation(CATEGORY_UNKNOWN_TERMINAL, "UNKNOWN_TERMINAL",
                                           "terminal:" + terminal_id, ref))
        if step.get("type") == NODE_TOOL and isinstance(step.get("capability"), str):
            if capacities.get(step["capability"]) == "revoked":
                violations.append(Violation(CATEGORY_REVOKED_CAPACITY, "REVOKED_CAPACITY",
                                           ref, step["capability"]))

    _placed, cyclic = _topo(order, edges)
    if cyclic:
        violations.append(Violation(CATEGORY_CYCLE, "CYCLE", plan_ref,
                                   ",".join("step:" + s for s in sorted(cyclic))))

    if violations:
        return _rejected_verdict(plan_ref, bool(global_stop or stopped_scopes),
                                 tuple(violations), tuple("step:" + s for s in order))

    plan_scope_ok = True
    plan_scope = plan.get("scope")
    if isinstance(plan_scope, str) and plan_scope and scopes and plan_scope not in scopes:
        plan_scope_ok = False

    states = {}

    def evaluate(step_id):
        cached = states.get(step_id)
        if cached is not None:
            return cached
        step = ids[step_id]
        if step.get("type") == NODE_TERMINAL:
            outcome = _evaluate_terminal(step, terminals)
        else:
            outcome = _evaluate_tool(step_id, step, edges, evaluate, terminals, completed,
                                     capacities, scopes, permissions, plan_scope_ok,
                                     stopped_scopes, bool(global_stop))
        states[step_id] = outcome
        return outcome

    for step_id in order:
        evaluate(step_id)

    blocked = []
    unknown = []
    parked = []
    for step_id in sorted(order):
        state, reason, refs = states[step_id]
        if state == _STATE_BLOCKED:
            blocked.append(Reference("step:" + step_id, reason, tuple(sorted(set(refs)))))
        elif state == _STATE_UNKNOWN:
            unknown.append(Reference("step:" + step_id, reason, tuple(sorted(set(refs)))))
        elif state == _STATE_PARKED:
            parked.append(Reference("step:" + step_id, reason, tuple(sorted(set(refs)))))

    proposed = []
    placed, _cyclic = _topo(order, edges)
    for step_id in placed:
        if states[step_id][0] != _STATE_READY:
            continue
        step = ids[step_id]
        normalized = edges[step_id]
        requires = tuple(sorted("step:" + d for d, t in normalized if t == EDGE_REQUIRES))
        evidence = tuple(sorted("terminal:" + ids[d]["terminal_id"]
                                for d, t in normalized
                                if t == EDGE_EVIDENCE and ids[d].get("terminal_id")))
        proposed.append(ProposedStep("step:" + step_id, step["tool"], step["scope"],
                                    step["permission"], step["capability"], requires, evidence))

    stop_active = bool(global_stop) or any(reason in STOP_REASONS
                                           for state, reason, _refs in states.values()
                                           if state == _STATE_BLOCKED)
    if stop_active:
        status = STATUS_STOP
    elif proposed:
        status = STATUS_READY
    elif unknown:
        status = STATUS_UNKNOWN
    elif blocked:
        status = STATUS_BLOCK
    elif parked:
        status = STATUS_PARK
    else:
        status = STATUS_NO_CHANGE_REQUIRED

    return PlanVerdict(
        schema=SCHEMA,
        plan_ref=plan_ref,
        status=status,
        stop_active=stop_active,
        proposed_steps=tuple(proposed),
        ready_refs=tuple(p.ref for p in proposed),
        blocked=tuple(blocked),
        unknown=tuple(unknown),
        parked=tuple(parked),
        violations=(),
    )


def _evaluate_terminal(step, terminals):
    """Ground one terminal node on exact verified evidence."""
    terminal_id = step.get("terminal_id")
    record = terminals.get(terminal_id) if isinstance(terminal_id, str) else None
    ref = "terminal:" + str(terminal_id)
    actual = record.get("evidence_sha256") if isinstance(record, Mapping) else None
    if not isinstance(actual, str) or not actual:
        return _STATE_UNKNOWN, REASON_TERMINAL_EVIDENCE_UNKNOWN, (ref,)
    if actual != step.get("evidence_sha256"):
        return _STATE_BLOCKED, REASON_TERMINAL_EVIDENCE_MISMATCH, (ref,)
    if record.get("verified") is not True:
        return _STATE_UNKNOWN, REASON_TERMINAL_EVIDENCE_UNVERIFIED, (ref,)
    return _STATE_DISCHARGED, "", ()


def _evaluate_tool(step_id, step, edges, evaluate, terminals, completed, capacities,
                   scopes, permissions, plan_scope_ok, stopped_scopes, global_stop):
    """Classify one tool step: boundary first, then evidence, then prerequisites."""
    ref = "step:" + step_id
    scope = step.get("scope")
    if global_stop:
        return _STATE_BLOCKED, REASON_STOP_ACTIVE, ("stop:global",)
    if scope in stopped_scopes:
        return _STATE_BLOCKED, REASON_STOP_SCOPE_ACTIVE, ("stop:" + str(scope),)
    if not plan_scope_ok or (scopes and scope not in scopes):
        return _STATE_BLOCKED, REASON_OUT_OF_SCOPE, (ref,)
    if permissions and step.get("permission") not in permissions:
        return _STATE_BLOCKED, REASON_PERMISSION_DENIED, (ref,)
    capability = step.get("capability")
    capacity = capacities.get(capability)
    if capacity == "revoked":
        return _STATE_BLOCKED, REASON_CAPACITY_REVOKED, ("capacity:" + str(capability),)
    if capacity == "unavailable":
        return _STATE_PARKED, REASON_CAPACITY_UNAVAILABLE, ("capacity:" + str(capability),)
    if capacity != "active":
        return _STATE_UNKNOWN, REASON_CAPACITY_UNKNOWN, ("capacity:" + str(capability),)

    record = completed.get(step_id)
    if isinstance(record, Mapping):
        # Exact completion evidence only: never propose an observed step again.
        actual = record.get("evidence_sha256")
        if not isinstance(actual, str) or not actual or actual != step.get("evidence_sha256"):
            return _STATE_BLOCKED, REASON_COMPLETED_EVIDENCE_MISMATCH, (ref,)
        if record.get("verified") is not True:
            return _STATE_UNKNOWN, REASON_COMPLETED_EVIDENCE_UNVERIFIED, (ref,)
        return _STATE_DISCHARGED, "", ()

    blocked_refs = []
    unknown_refs = []
    pending_refs = []
    for dep_id, _dep_type in edges.get(step_id, ()):
        dep_state, _dep_reason, dep_refs = evaluate(dep_id)
        entry = ("step:" + dep_id,) + tuple(dep_refs)
        if dep_state == _STATE_BLOCKED:
            blocked_refs.extend(entry)
        elif dep_state == _STATE_UNKNOWN:
            unknown_refs.extend(entry)
        elif dep_state != _STATE_DISCHARGED:
            pending_refs.append("step:" + dep_id)
    if blocked_refs:
        return _STATE_BLOCKED, REASON_PRECONDITION_BLOCKED, tuple(sorted(set(blocked_refs)))
    if unknown_refs:
        return _STATE_UNKNOWN, REASON_PRECONDITION_UNKNOWN, tuple(sorted(set(unknown_refs)))
    if pending_refs:
        return _STATE_BLOCKED, REASON_PREREQUISITE_NOT_READY, tuple(sorted(set(pending_refs)))
    return _STATE_READY, "", ()


def _topo(order, edges):
    """Deterministic topological order and the nodes left by a cycle."""
    remaining = {step_id: 0 for step_id in order}
    dependents = {step_id: [] for step_id in order}
    for step_id in order:
        for dep_id, _dep_type in edges.get(step_id, ()):
            if dep_id in remaining:
                remaining[step_id] += 1
                dependents[dep_id].append(step_id)
    queue = sorted(step_id for step_id in order if remaining[step_id] == 0)
    placed = []
    while queue:
        step_id = queue.pop(0)
        placed.append(step_id)
        touched = []
        for target in dependents[step_id]:
            remaining[target] -= 1
            if remaining[target] == 0:
                touched.append(target)
        queue = sorted(queue + touched)
    return placed, set(order) - set(placed)


def _as_set(value):
    if isinstance(value, str):
        return frozenset((value,))
    if isinstance(value, Mapping):
        return frozenset(k for k in value if isinstance(k, str))
    if isinstance(value, (set, frozenset, list, tuple)):
        return frozenset(v for v in value if isinstance(v, str))
    return frozenset()


def _stop_state(context):
    stop = context.get("stop", False)
    if isinstance(stop, Mapping):
        return bool(stop.get("global")), _as_set(stop.get("scopes"))
    return bool(stop), frozenset()


def _rejected_verdict(plan_ref, stop_active, violations, step_refs):
    blocked = tuple(Reference(ref, REASON_PLAN_REJECTED, (plan_ref,)) for ref in sorted(step_refs))
    return PlanVerdict(
        schema=SCHEMA,
        plan_ref=plan_ref,
        status=STATUS_REJECTED,
        stop_active=stop_active,
        proposed_steps=(),
        ready_refs=(),
        blocked=blocked,
        unknown=(),
        parked=(),
        violations=tuple(violations),
    )
