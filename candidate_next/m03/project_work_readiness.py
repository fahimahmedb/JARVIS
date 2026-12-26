"""Project work readiness report over a supplied product task graph (M03 candidate).

REPORT ONLY. From a supplied product task graph this module reports, per project,
independent actionable work and blocked work, together with dependencies, rights,
STOP, unresolved prior effects and declared preference. It deliberately exposes no
Director scheduler and no start/dispatch/submit path: no work is scheduled, claimed,
started or notified by this code (distinct from R08 B51 decision priority and R08 B54
notifications, which are out of scope here).

Source SFD: PRODUCT:F02 (file/dependencies/recovery/idempotence), PRODUCT:F03
(delegation/stop/escalation), PRODUCT:F25 (observability and recovery, honest state),
PRODUCT:F28 (real project integration behind rights), INT:INT04 (portfolio arbitration:
dependencies, resources, priorities - preference is reported as declared data only, it
is never ranked into a decision).

Scope: LOCAL_CANDIDATE_READINESS_REPORT_ONLY. Pure in-memory evaluation on supplied
fixtures: no runtime, no production, no nested provider, no private data, no external
effect and no new permission. Evaluation is deterministic and idempotent: reading twice
yields the identical report and mutates neither the supplied graph nor module state.

Semantics
---------
History is supplied as prior effect records. An effect outcome is one of:

- ``INTEGRATED``: the work of that task was already integrated. The task is reported
  ``ALREADY_INTEGRATED`` and is never resubmitted (no double integration).
- ``NO_EFFECT``: a prior attempt finished without external effect; the task may be
  worked again.
- ``OUTCOME_UNKNOWN``: a prior attempt left an unresolved effect. The task is blocked
  (``PRIOR_EFFECT_OUTCOME_UNKNOWN``) and is never resubmitted; the effect is listed in
  ``unresolved_prior_effects`` until reconciled upstream.

A dependency counts as satisfied only when that dependency task is ``ALREADY_INTEGRATED``.
Dependencies between still-unresolved tasks are reported as edges; a cycle among those
edges blocks exactly its members (``DEPENDENCY_CYCLE``).

Rights are ordered per ``(project, right)`` records; the last record wins, so a
``REVOKED`` record supersedes any earlier ``GRANTED`` one and a later ``GRANTED``
restores the right. A right recorded for one project never satisfies another project.
Effective states are ``GRANTED``, ``REVOKED`` or ``ABSENT``.

STOP: ``global`` blocks every project, a per-project stop blocks only that project.

Every applicable reason is reported in ``reasons`` (precedence order), with ``reason``
holding the first one:
STOP_GLOBAL > STOP_PROJECT > PRIOR_EFFECT_OUTCOME_UNKNOWN > DEPENDENCY_CYCLE >
DEPENDENCY_UNRESOLVED > RIGHT_REVOKED > RIGHT_MISSING > ALREADY_INTEGRATED.
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Sequence, Tuple

SCOPE = "LOCAL_CANDIDATE_READINESS_REPORT_ONLY"
MODE = "REPORT_ONLY_NO_SCHEDULE_NO_START"
BASE_SHA = "61ce3728c34bafa7499c798ceb2b5c31b3e5e39d"
SOURCE_REFS: Tuple[str, ...] = (
    "PRODUCT:F02",
    "PRODUCT:F03",
    "PRODUCT:F25",
    "PRODUCT:F28",
    "INT:INT04",
)
# Scoped dependency receipts B14-R08-BA / B25-M03-EVENT-PROJECTION / B33-R08-CIVIL-TRAINING
# are recorded but their sources are absent at BASE_SHA; no replay is attempted and this
# candidate therefore runs on its own independent fixture. Integration stays UNKNOWN.
INTEGRATION = "UNKNOWN"

OUTCOMES: Tuple[str, ...] = ("INTEGRATED", "NO_EFFECT", "OUTCOME_UNKNOWN")
RIGHT_STATES: Tuple[str, ...] = ("GRANTED", "REVOKED")
EFFECTIVE_RIGHT_STATES: Tuple[str, ...] = ("GRANTED", "REVOKED", "ABSENT")

REASON_STOP_GLOBAL = "STOP_GLOBAL"
REASON_STOP_PROJECT = "STOP_PROJECT"
REASON_PRIOR_EFFECT_OUTCOME_UNKNOWN = "PRIOR_EFFECT_OUTCOME_UNKNOWN"
REASON_DEPENDENCY_CYCLE = "DEPENDENCY_CYCLE"
REASON_DEPENDENCY_UNRESOLVED = "DEPENDENCY_UNRESOLVED"
REASON_RIGHT_REVOKED = "RIGHT_REVOKED"
REASON_RIGHT_MISSING = "RIGHT_MISSING"
REASON_ALREADY_INTEGRATED = "ALREADY_INTEGRATED"

STATUS_ACTIONABLE = "ACTIONABLE"
STATUS_BLOCKED = "BLOCKED"
STATUS_ALREADY_INTEGRATED = "ALREADY_INTEGRATED"

DEPENDENCY_RESOLVED = "RESOLVED"
DEPENDENCY_UNRESOLVED = "UNRESOLVED"
DEPENDENCY_CYCLE = "CYCLE"

REASON_PRECEDENCE: Tuple[str, ...] = (
    REASON_STOP_GLOBAL,
    REASON_STOP_PROJECT,
    REASON_PRIOR_EFFECT_OUTCOME_UNKNOWN,
    REASON_DEPENDENCY_CYCLE,
    REASON_DEPENDENCY_UNRESOLVED,
    REASON_RIGHT_REVOKED,
    REASON_RIGHT_MISSING,
    REASON_ALREADY_INTEGRATED,
)

REPORT_KEYS: Tuple[str, ...] = (
    "scope",
    "mode",
    "base_sha",
    "source_refs",
    "integration",
    "counts",
    "projects",
    "work",
    "dependencies",
    "cross_project_dependencies",
    "rights",
    "stop",
    "unresolved_prior_effects",
    "preference",
)


class GraphRefusal(ValueError):
    """A supplied product task graph entry is malformed or self-contradictory."""


def _fail(code: str, detail: str = "") -> GraphRefusal:
    return GraphRefusal(f"{code}: {detail}" if detail else code)


def _mapping(value: Any, code: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise _fail(code, f"expected mapping, got {type(value).__name__}")
    return value


def _sequence(value: Any, code: str) -> Sequence[Any]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise _fail(code, f"expected sequence, got {type(value).__name__}")
    return value


def _text(value: Any, code: str) -> str:
    if not isinstance(value, str) or not value:
        raise _fail(code, f"expected non-empty string, got {value!r}")
    return value


class ProductTaskGraph:
    """Validated, read-only view of the supplied product task graph."""

    __slots__ = ("tasks", "effects", "rights", "global_stop", "project_stop")

    def __init__(
        self,
        tasks: Tuple[Mapping[str, Any], ...],
        effects: Tuple[Mapping[str, Any], ...],
        rights: Tuple[Mapping[str, Any], ...],
        global_stop: bool,
        project_stop: Mapping[str, bool],
    ) -> None:
        self.tasks = tasks
        self.effects = effects
        self.rights = rights
        self.global_stop = global_stop
        self.project_stop = project_stop


def load_product_task_graph(payload: Mapping[str, Any]) -> ProductTaskGraph:
    """Validate a supplied graph payload without mutating it (idempotent read)."""
    data = _mapping(payload, "BAD_GRAPH")
    tasks_in = _sequence(data.get("tasks", ()), "BAD_TASKS")

    tasks: List[Mapping[str, Any]] = []
    seen: Dict[str, None] = {}
    for raw in tasks_in:
        task = _mapping(raw, "BAD_TASK")
        task_id = _text(task.get("task_id"), "BAD_TASK")
        project = _text(task.get("project"), "BAD_TASK")
        if task_id in seen:
            raise _fail("DUPLICATE_TASK_ID", task_id)
        seen[task_id] = None
        depends_on = tuple(_text(dep, "BAD_DEPENDENCY") for dep in _sequence(task.get("depends_on", ()), "BAD_DEPENDENCY"))
        requires_rights = tuple(_text(right, "BAD_RIGHT") for right in _sequence(task.get("requires_rights", ()), "BAD_RIGHT"))
        if len(set(depends_on)) != len(depends_on):
            raise _fail("DUPLICATE_DEPENDENCY", task_id)
        tasks.append(
            {
                "task_id": task_id,
                "project": project,
                "depends_on": depends_on,
                "requires_rights": requires_rights,
                "preference": task.get("preference"),
            }
        )
    known = set(seen)
    for task in tasks:
        for dep in task["depends_on"]:
            if dep not in known:
                raise _fail("UNKNOWN_DEPENDENCY", f"{task['task_id']} -> {dep}")

    effects: List[Mapping[str, Any]] = []
    seen_effects: Dict[str, None] = {}
    for raw in _sequence(data.get("effects", ()), "BAD_EFFECTS"):
        effect = _mapping(raw, "BAD_EFFECT")
        effect_id = _text(effect.get("effect_id"), "BAD_EFFECT")
        task_id = _text(effect.get("task_id"), "BAD_EFFECT")
        outcome = effect.get("outcome")
        if outcome not in OUTCOMES:
            raise _fail("BAD_OUTCOME", repr(outcome))
        if effect_id in seen_effects:
            raise _fail("DUPLICATE_EFFECT_ID", effect_id)
        if task_id not in known:
            raise _fail("UNKNOWN_EFFECT_TASK", task_id)
        seen_effects[effect_id] = None
        effects.append({"effect_id": effect_id, "task_id": task_id, "outcome": outcome})

    rights: List[Mapping[str, Any]] = []
    for raw in _sequence(data.get("rights", ()), "BAD_RIGHTS"):
        record = _mapping(raw, "BAD_RIGHT")
        right = _text(record.get("right"), "BAD_RIGHT")
        project = _text(record.get("project"), "BAD_RIGHT")
        state = record.get("state")
        if state not in RIGHT_STATES:
            raise _fail("BAD_RIGHT_STATE", repr(state))
        rights.append({"right": right, "project": project, "state": state})

    stop = _mapping(data.get("stop", {}), "BAD_STOP")
    global_stop = stop.get("global", False)
    if not isinstance(global_stop, bool):
        raise _fail("BAD_STOP", f"global must be bool, got {global_stop!r}")
    project_stop: Dict[str, bool] = {}
    for key, value in _mapping(stop.get("projects", {}), "BAD_STOP").items():
        project = _text(key, "BAD_STOP")
        if not isinstance(value, bool):
            raise _fail("BAD_STOP", f"{project} must be bool, got {value!r}")
        project_stop[project] = value

    return ProductTaskGraph(
        tasks=tuple(tasks),
        effects=tuple(effects),
        rights=tuple(rights),
        global_stop=global_stop,
        project_stop=project_stop,
    )


def readiness_report(graph: ProductTaskGraph) -> Dict[str, Any]:
    """Build the deterministic readiness report (pure, idempotent, no side effect)."""
    tasks = list(graph.tasks)
    by_id = {task["task_id"]: task for task in tasks}

    effects_by_task: Dict[str, List[Mapping[str, Any]]] = {task_id: [] for task_id in by_id}
    for effect in graph.effects:
        effects_by_task[effect["task_id"]].append(effect)

    has_unknown = {
        task_id: any(effect["outcome"] == "OUTCOME_UNKNOWN" for effect in effects)
        for task_id, effects in effects_by_task.items()
    }
    has_integrated = {
        task_id: any(effect["outcome"] == "INTEGRATED" for effect in effects)
        for task_id, effects in effects_by_task.items()
    }
    resolved = {
        task_id: has_integrated[task_id] and not has_unknown[task_id] for task_id in by_id
    }

    # A satisfied dependency cuts its edge: cycles are looked for among still-open work.
    open_edges = {
        task_id: tuple(dep for dep in task["depends_on"] if not resolved[dep])
        for task_id, task in ((t["task_id"], t) for t in tasks)
    }
    cycle_nodes: Dict[str, None] = {}
    for origin in by_id:
        frontier = list(open_edges[origin])
        reached: Dict[str, None] = {}
        while frontier:
            node = frontier.pop()
            if node == origin:
                cycle_nodes[origin] = None
                break
            if node in reached:
                continue
            reached[node] = None
            frontier.extend(open_edges[node])

    effective_right: Dict[Tuple[str, str], str] = {}
    referenced_rights: Dict[str, Dict[str, None]] = {}
    for task in tasks:
        bucket = referenced_rights.setdefault(task["project"], {})
        for right in task["requires_rights"]:
            bucket.setdefault(right, None)
    for record in graph.rights:
        referenced_rights.setdefault(record["project"], {}).setdefault(record["right"], None)
        effective_right[(record["project"], record["right"])] = record["state"]

    work: List[Dict[str, Any]] = []
    for task in sorted(tasks, key=lambda t: (t["project"], t["task_id"])):
        task_id = task["task_id"]
        project = task["project"]
        granted: List[str] = []
        revoked: List[str] = []
        missing: List[str] = []
        for right in sorted(task["requires_rights"]):
            state = effective_right.get((project, right), "ABSENT")
            if state == "GRANTED":
                granted.append(right)
            elif state == "REVOKED":
                revoked.append(right)
            else:
                missing.append(right)

        dependency_states: Dict[str, str] = {}
        for dep in sorted(task["depends_on"]):
            if resolved[dep]:
                dependency_states[dep] = DEPENDENCY_RESOLVED
            elif dep in cycle_nodes:
                dependency_states[dep] = DEPENDENCY_CYCLE
            else:
                dependency_states[dep] = DEPENDENCY_UNRESOLVED

        reasons: List[str] = []
        if resolved[task_id]:
            reasons.append(REASON_ALREADY_INTEGRATED)
        else:
            if graph.global_stop:
                reasons.append(REASON_STOP_GLOBAL)
            if graph.project_stop.get(project, False):
                reasons.append(REASON_STOP_PROJECT)
            if has_unknown[task_id]:
                reasons.append(REASON_PRIOR_EFFECT_OUTCOME_UNKNOWN)
            if task_id in cycle_nodes:
                reasons.append(REASON_DEPENDENCY_CYCLE)
            if any(state != DEPENDENCY_RESOLVED for state in dependency_states.values()):
                reasons.append(REASON_DEPENDENCY_UNRESOLVED)
            if revoked:
                reasons.append(REASON_RIGHT_REVOKED)
            if missing:
                reasons.append(REASON_RIGHT_MISSING)
            if has_integrated[task_id]:
                reasons.append(REASON_ALREADY_INTEGRATED)
        reasons.sort(key=REASON_PRECEDENCE.index)

        if reasons == [REASON_ALREADY_INTEGRATED]:
            status = STATUS_ALREADY_INTEGRATED
        elif reasons:
            status = STATUS_BLOCKED
        else:
            status = STATUS_ACTIONABLE

        work.append(
            {
                "task_id": task_id,
                "project": project,
                "status": status,
                "reason": reasons[0] if reasons else None,
                "reasons": reasons,
                "depends_on": sorted(task["depends_on"]),
                "dependency_states": dependency_states,
                "requires_rights": sorted(task["requires_rights"]),
                "rights": {"granted": granted, "revoked": revoked, "missing": missing},
                "prior_effects": [effect["effect_id"] for effect in effects_by_task[task_id]],
                "preference": task["preference"],
            }
        )

    dependencies: List[Dict[str, Any]] = []
    cross_project: List[Dict[str, Any]] = []
    for task in sorted(tasks, key=lambda t: (t["project"], t["task_id"])):
        depends_on = sorted(task["depends_on"])
        if not depends_on:
            continue
        depends_on_projects = sorted({by_id[dep]["project"] for dep in depends_on})
        dependencies.append(
            {
                "task_id": task["task_id"],
                "project": task["project"],
                "depends_on": depends_on,
                "depends_on_projects": depends_on_projects,
            }
        )
        for dep in depends_on:
            dep_project = by_id[dep]["project"]
            if dep_project != task["project"]:
                cross_project.append(
                    {
                        "task_id": task["task_id"],
                        "project": task["project"],
                        "depends_on": dep,
                        "depends_on_project": dep_project,
                    }
                )
    cross_project.sort(key=lambda edge: (edge["project"], edge["task_id"], edge["depends_on"]))

    unresolved: List[Dict[str, Any]] = []
    for effect in sorted(graph.effects, key=lambda e: e["effect_id"]):
        if effect["outcome"] == "OUTCOME_UNKNOWN":
            unresolved.append(
                {
                    "effect_id": effect["effect_id"],
                    "task_id": effect["task_id"],
                    "project": by_id[effect["task_id"]]["project"],
                    "outcome": effect["outcome"],
                }
            )

    rights_view: Dict[str, Dict[str, str]] = {}
    for project in sorted(referenced_rights):
        rights_view[project] = {
            right: effective_right.get((project, right), "ABSENT")
            for right in sorted(referenced_rights[project])
        }

    projects: Dict[str, Dict[str, Any]] = {}
    for project in sorted({task["project"] for task in tasks}):
        entries = [entry for entry in work if entry["project"] == project]
        buckets = {
            "independent_actionable": [
                entry["task_id"] for entry in entries if entry["status"] == STATUS_ACTIONABLE
            ],
            "blocked": [
                {"task_id": entry["task_id"], "reason": entry["reason"]}
                for entry in entries
                if entry["status"] == STATUS_BLOCKED
            ],
            "already_integrated": [
                entry["task_id"]
                for entry in entries
                if entry["status"] == STATUS_ALREADY_INTEGRATED
            ],
        }
        buckets["counts"] = {
            "tasks": len(entries),
            "independent_actionable": len(buckets["independent_actionable"]),
            "blocked": len(buckets["blocked"]),
            "already_integrated": len(buckets["already_integrated"]),
        }
        projects[project] = buckets

    counts = {
        "projects": len(projects),
        "tasks": len(work),
        "independent_actionable": sum(
            1 for entry in work if entry["status"] == STATUS_ACTIONABLE
        ),
        "blocked": sum(1 for entry in work if entry["status"] == STATUS_BLOCKED),
        "already_integrated": sum(
            1 for entry in work if entry["status"] == STATUS_ALREADY_INTEGRATED
        ),
        "unresolved_prior_effects": len(unresolved),
        "cross_project_dependencies": len(cross_project),
    }

    return {
        "scope": SCOPE,
        "mode": MODE,
        "base_sha": BASE_SHA,
        "source_refs": list(SOURCE_REFS),
        "integration": INTEGRATION,
        "counts": counts,
        "projects": projects,
        "work": work,
        "dependencies": dependencies,
        "cross_project_dependencies": cross_project,
        "rights": rights_view,
        "stop": {
            "global": graph.global_stop,
            "projects": {
                project: graph.project_stop.get(project, False) for project in sorted(projects)
            },
        },
        "unresolved_prior_effects": unresolved,
        "preference": {
            task["task_id"]: task["preference"]
            for task in sorted(tasks, key=lambda t: t["task_id"])
        },
    }


def report(payload: Mapping[str, Any]) -> Dict[str, Any]:
    """Validate the supplied graph and return its readiness report (no start, no schedule)."""
    return readiness_report(load_product_task_graph(payload))
