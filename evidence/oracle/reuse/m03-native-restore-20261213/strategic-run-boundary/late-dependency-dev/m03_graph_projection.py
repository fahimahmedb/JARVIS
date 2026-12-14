"""DEV S01/S02 adapter for an already admitted, read-only native board snapshot.
No database opening, authority, claim, scheduling, persistence or mutation.
The caller attests scope, freshness and snapshot identity independently.
"""
import sqlite3


MAX_TASKS = 100
MAX_LINKS = 10000


def project_graph(conn, *, project_id, tenant, scope_attested, snapshot_current,
                  changed, impact_fn):
    """Use Astra impact on native scoped links; never infer proof from status.

    Cross-scope or missing parents are represented by their in-scope child
    only. No time, value, budget, or completion evidence is synthesized.
    `impact_fn` is the existing Astra strategy.impact, not a dispatcher.
    """
    unknown = {"status": "UNKNOWN", "execution_authorized": False,
               "verified_completion": "UNKNOWN", "quiescence": "UNKNOWN"}
    if (scope_attested is not True or snapshot_current is not True
            or not all(type(x) is str and 0 < len(x) <= 256 and x.strip()
                       for x in (project_id, tenant))
            or type(changed) is not tuple or not callable(impact_fn)
            or not isinstance(conn, sqlite3.Connection)):
        return unknown
    try:
        if not conn.in_transaction or conn.execute("PRAGMA query_only").fetchone()[0] != 1:
            return unknown
        # Reuse the status vocabulary of the admitted native workflow.
        # Do not project malformed or unrecognized status strings.
        from hermes_cli.kanban_workflow import DEFAULT_STATUSES
        rows = conn.execute(
            "SELECT t.id,t.status,t.current_run_id IS NOT NULL OR t.claim_lock IS NOT NULL "
            "OR t.worker_pid IS NOT NULL OR EXISTS (SELECT 1 FROM task_runs r "
            "WHERE r.task_id=t.id AND (r.ended_at IS NULL OR r.status='running')), "
            "EXISTS (SELECT 1 FROM task_runs r WHERE r.task_id=t.id AND "
            "(typeof(r.started_at)!='integer' OR (r.ended_at IS NOT NULL AND "
            "(typeof(r.ended_at)!='integer' OR r.ended_at<r.started_at)))) "
            "FROM tasks t WHERE t.project_id=? AND t.tenant=? "
            "ORDER BY t.id LIMIT ?", (project_id, tenant, MAX_TASKS + 1)).fetchall()
        if not 0 < len(rows) <= MAX_TASKS:
            return unknown
        if any(type(r[0]) is not str or not 0 < len(r[0]) <= 256 or not r[0].strip()
               or type(r[1]) is not str or r[1] not in DEFAULT_STATUSES or r[2] not in (0, 1) or r[3] not in (0, 1)
               for r in rows):
            return unknown
        graph = {r[0]: [] for r in rows}
        if (len(graph) != len(rows) or any(type(x) is not str for x in changed)
                or len(set(changed)) != len(changed) or not set(changed) <= graph.keys()):
            return unknown
        links = conn.execute(
            "SELECT l.child_id,p.id FROM task_links l "
            "JOIN tasks c ON c.id=l.child_id AND c.project_id=? AND c.tenant=? "
            "LEFT JOIN tasks p ON p.id=l.parent_id AND p.project_id=? AND p.tenant=? "
            "ORDER BY l.child_id,p.id LIMIT ?",
            (project_id, tenant, project_id, tenant, MAX_LINKS + 1)).fetchall()
        if len(links) > MAX_LINKS:
            return unknown
        hidden = set()
        for child, parent in links:
            if child not in graph:
                return unknown
            if parent is None:
                hidden.add(child)
            elif parent not in graph or parent in graph[child]:
                return unknown
            else:
                graph[child].append(parent)
        graph = {k: tuple(v) for k, v in graph.items()}
        open_claims = {r[0] for r in rows if r[2] or r[1] == "running"}
        invalid_runs = {r[0] for r in rows if r[3]}
        native_states = {r[0]: r[1] for r in rows}
        # A late edge can survive a lost change notification or restoration.
        # Native link_tasks demotes ready children, not done/review children.
        # Keep raw status; flag only phases that should have satisfied parents.
        dependency_conflicts = {
            child for child, parents in graph.items()
            if native_states[child] in ("ready", "running", "review", "done")
            and any(native_states[parent] not in ("done", "archived") for parent in parents)
        }
        uncertain = hidden | open_claims | invalid_runs | dependency_conflicts
        affected = impact_fn(graph, set(changed) | uncertain)
        complete = not hidden
        return {**unknown, "status": "RECONCILE" if uncertain else "DEV_GRAPH_ONLY",
                "graph": graph, "native_states": native_states,
                "open_claims": sorted(open_claims), "unresolved_parent_children": sorted(hidden),
                "invalid_run_tasks": sorted(invalid_runs),
                "dependency_conflicts": sorted(dependency_conflicts),
                "recheck_lower_bound": affected["recheck"],
                "not_affected_in_visible_graph": affected["preserve"] if complete else [],
                "graph_complete_within_scope": complete,
                "remaining_duration": None, "business_value": None, "remaining_budget": None}
    except (sqlite3.Error, ImportError, ValueError, TypeError, KeyError, IndexError, AttributeError):
        return unknown
