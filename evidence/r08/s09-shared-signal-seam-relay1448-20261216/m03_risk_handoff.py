"""DEV S09 handoff to existing Astra premortem, not a monitor or action route."""
from m03_graph_projection import project_graph


def project_risks(conn, *, project_id, tenant, scope_attested, snapshot_current,
                  changed, impact_fn, risks, observed, now, risk_attested,
                  running, premortem_fn):
    """Use controller-attested same-snapshot risk definitions and observations.

    Now and deadlines must share one caller-attested clock/unit. Missing signal
    means UNKNOWN, not False. Signal state is distinct from validity of the
    scoped consequence graph; downstream is never a global impact assertion.
    No probability, polling, effect, completion or execution grant.
    """
    unknown = dict(status="UNKNOWN", execution_authorized=False,
                   verified_completion="UNKNOWN", quiescence="UNKNOWN",
                   risk_status="UNKNOWN", risk_by_id=None)
    if running is False:
        return dict(unknown, status="STOP", risk_status="STOP")
    if running is not True:
        return unknown
    report = project_graph(conn, project_id=project_id, tenant=tenant,
                           scope_attested=scope_attested, snapshot_current=snapshot_current,
                           changed=changed, impact_fn=impact_fn)
    report.update(risk_status="UNKNOWN", risk_by_id=None)
    if report["status"] == "UNKNOWN" or risk_attested is not True:
        return report
    try:
        graph = report["graph"]
        if (type(risks) is not dict or type(observed) is not dict
                or len(risks) > 64 or not callable(premortem_fn)):
            return report
        signals = set()
        for row in risks.values():
            if (type(row) is not tuple or len(row) != 6
                    or type(row[0]) is not str or row[0] not in graph
                    or type(row[1]) is not str):
                return report
            signals.add(row[1])
        if not observed.keys() <= signals:
            return report
        # All classifications and dependency traversal remain Astra's.
        advice = premortem_fn(graph, risks, observed, now)
        recheck = set(report["recheck_lower_bound"])
        scoped = report["graph_complete_within_scope"] is True
        result = {}
        for key, row in advice.items():
            overlap = sorted(set(row["downstream"]) & recheck)
            if row["execution_authorized"] is not False:
                return report
            result[key] = dict(row, signal_observed=observed.get(row["signal"]),
                               impact_status=("RECONCILE" if overlap else
                                              "SCOPED_GRAPH_ONLY" if scoped else
                                              "VISIBLE_LOWER_BOUND"),
                               recheck_intersection=overlap)
        report.update(risk_status="DEV_RISK_ADVICE_ONLY", risk_by_id=result)
    except (ValueError, TypeError, KeyError, IndexError, AttributeError):
        return report
    return report
