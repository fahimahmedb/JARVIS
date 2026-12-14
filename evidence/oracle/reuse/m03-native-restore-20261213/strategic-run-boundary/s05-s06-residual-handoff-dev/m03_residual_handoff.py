"""DEV S05/S06 handoff to existing Astra residual, not an execution route."""
import hashlib
import json
from m03_graph_projection import project_graph


def project_residual(conn, *, project_id, tenant, scope_attested, snapshot_current,
                     changed, impact_fn, rows, budget, spent, held, reserve,
                     independent, objective_version, snapshot_id, planning_attested,
                     running, residual_fn):
    """Consume only controller-attested planning facts for this scoped snapshot.

    Rows use native IDs and Astra's (cost, value, deps, admissible, fresh,
    certified_done) shape. All costs share one additive serial budget; spent
    and held are disjoint. No status is proof or permission. Snapshot/version
    assertions come from the caller, not from this advisory adapter.
    """
    unknown = dict(status="UNKNOWN", execution_authorized=False,
                   verified_completion="UNKNOWN", quiescence="UNKNOWN",
                   residual_status="UNKNOWN", residual_advice=None,
                   residual_reconcile=None)
    if running is False:
        return dict(unknown, status="STOP", residual_status="STOP")
    if running is not True:
        return unknown
    report = project_graph(conn, project_id=project_id, tenant=tenant,
                           scope_attested=scope_attested, snapshot_current=snapshot_current,
                           changed=changed, impact_fn=impact_fn)
    report.update(residual_status="UNKNOWN", residual_advice=None, residual_reconcile=None)
    if report["status"] == "UNKNOWN" or planning_attested is not True:
        return report
    try:
        graph = report["graph"]
        if (type(rows) is not dict or rows.keys() != graph.keys()
                or len(rows) > 14 or not callable(residual_fn)
                or not all(type(v) is str and 0 < len(v) <= 256 and v.strip()
                           for v in (objective_version, snapshot_id))):
            return report
        # Local bijection only; no persisted alias table or native ID inference.
        aliases = {k: f"A{i:02d}" for i, k in enumerate(sorted(graph))}
        native = {a: k for k, a in aliases.items()}
        converted = {}
        uncertain = set(report["recheck_lower_bound"])
        for k, row in rows.items():
            if (type(row) is not tuple or len(row) != 6 or type(row[2]) is not tuple
                    or any(type(p) is not str for p in row[2])
                    or tuple(sorted(row[2])) != tuple(sorted(graph[k]))
                    or any(type(flag) is not bool for flag in row[3:])):
                return report
            # A native terminal state without independently certified completion,
            # or a certified completion on a reopened card, needs reconciliation.
            if (report["native_states"][k] in ("done", "archived")) != all(row[3:]):
                uncertain.add(k)
            converted[aliases[k]] = (*row[:2], tuple(aliases[p] for p in graph[k]), *row[3:])
        seed = tuple(sorted(aliases[k] for k in uncertain))
        # Bind the ephemeral aliases and full budget split to the solver version.
        # This is correlation, not an authenticated receipt or grant.
        binding = json.dumps([project_id, tenant, snapshot_id, objective_version,
                              aliases, converted, budget, spent, held, reserve, independent, seed],
                             sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                             allow_nan=False).encode()
        version = "M03-residual-v1:" + hashlib.sha256(binding).hexdigest()
        result = residual_fn(converted, budget=budget, spent=spent, held=held,
                             reserve=reserve, uncertain=seed, independent=independent,
                             version=version)
        if result["status"] == "BLOCK":
            report["residual_status"] = "BLOCK"
            return report
        if result["status"] != "DEV_ADVICE" or result["execution_authorized"] is not False:
            return report
        advice = result["advice"].copy()
        if advice["execution_authorized"] is not False:
            return report
        advice["solver_scope"] = advice.pop("scope")
        advice["plan"] = tuple(native[a] for a in advice["plan"])
        for field in ("force_cost", "omit_cost"):
            advice[field] = {native[a]: v for a, v in advice[field].items()}
        reconcile = sorted(native[a] for a in result["reconcile"])
        report.update(residual_status="DEV_ADVICE", residual_advice=advice,
                      residual_reconcile=reconcile)
    except (ValueError, TypeError, KeyError, IndexError, AttributeError):
        return report
    return report
