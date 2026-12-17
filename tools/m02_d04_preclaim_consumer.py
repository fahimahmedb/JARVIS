"""M02/M03 DEV: bind an information choice to a contemporary preclaim snapshot.

No Store writes, lease, document reads, execution or permission effects. The admission
manifest pin and projection must come from the trusted M03 controller, not the adviser
or an archived result. This never turns an archived report into an admission.
"""
import hashlib

from tools import m02_d04_information as astra
from tools import m02_d04_next_observation as d04

FIELDS = {
    "task_id", "request_digest", "project", "source_commit", "objective_version",
    "generation", "attempts", "phase", "global_stop", "project_stop", "work_budget",
    "verification_reserve", "admission_manifest_sha256", "basis_task_id", "basis_report_sha256",
}


def _out(status, **extra):
    return dict(status=status, scope="synthetic_d04_preclaim_advice",
                execution_authorized=False, authority_granted=False,
                task_finish="NOT_EXECUTED", semantic_claim="UNKNOWN", **extra)


def _sha(data):
    return hashlib.sha256(d04.canonical(data)).hexdigest()


def _snapshot(s, expected_manifest_sha256):
    d04.need(type(s) is dict and set(s) == FIELDS, "UNKNOWN_ADMISSION_PROJECTION")
    d04.need(d04.matches(d04.HEX64, expected_manifest_sha256) and
             s["admission_manifest_sha256"] == expected_manifest_sha256, "ADMISSION_MANIFEST_CHANGED")
    d04.need(type(s["global_stop"]) is type(s["project_stop"]) is bool, "UNKNOWN_STOP_STATE")
    if s["global_stop"] or s["project_stop"]:
        return "STOP"
    d04.need(s["phase"] == "PENDING_PRECLAIM" and type(s["attempts"]) is int and s["attempts"] == 0,
             "NOT_UNSTARTED_DOCUMENT_PRECLAIM")
    d04.need(type(s["generation"]) is int and s["generation"] >= 0
             and type(s["objective_version"]) is int and s["objective_version"] > 0
             and d04.matches(d04.PROJECT, s["project"]) and d04.matches(d04.HEX40, s["source_commit"])
             and all(d04.matches(d04.HEX64, s[k]) for k in ("task_id", "request_digest",
                                                         "basis_task_id", "basis_report_sha256"))
             and s["task_id"] != s["basis_task_id"], "UNKNOWN_OR_REUSED_TASK_IDENTITY")
    b, reserve = s["work_budget"], s["verification_reserve"]
    d04.need(type(b) is type(reserve) is int and 0 <= reserve <= b <= 1000000, "UNKNOWN_ADMISSION_BUDGET")
    return "BOUND_PRECLAIM"


def _classify_same_file_context(options, offers, findings):
    """Report already observed controls in the stated offer, never add a literal.

    A known exact match is not a guarantee of future citation or intake. In particular
    an offer without a control has no evidence here of a successful negative delivery.
    """
    exact = {offer["id"]: offer for offer in offers}
    out = []
    for option in options:
        given = exact[option["offer_id"]]
        controls = [q for q in given["literals"] if
                    q not in option["narrowed_queries"] and option["path"] in findings[q][1]]
        out.append(dict(option, prior_positive_terms_on_same_path=sorted(controls),
                        negative_delivery_guaranteed=False))
    return out


def advise_preclaim(report, *, snapshot, expected_manifest_sha256, controls, astra_source):
    """Preserve M02 ranking evidence but never turn it into a controller order."""
    try:
        if _snapshot(snapshot, expected_manifest_sha256) == "STOP":
            return _out("STOP")
        d = snapshot["basis_report_sha256"]
        prior, findings, _ = d04._open_capture(report, d)
        d04.need(prior["task_id"] == snapshot["basis_task_id"]
                 and prior["project"] == snapshot["project"]
                 and prior["commit"] == snapshot["source_commit"]
                 and prior["objective_version"] == snapshot["objective_version"], "WRONG_DOCUMENT_BASIS")
        # Never stretch the admitted budget by trusting advisory metadata.
        d04.need(type(controls) is dict
                 and type(controls["work_budget"]) is int and type(controls["verification_reserve"]) is int
                 and controls["work_budget"] == snapshot["work_budget"]
                 and controls["verification_reserve"] == snapshot["verification_reserve"], "ADVICE_BUDGET_NOT_ADMITTED")
        result = astra.advise(report, expected_report_sha256=d, controls=controls, astra_source=astra_source)
        if result["status"] != "D04_ASTRA_FRONTIER_ONLY":
            return _out(result["status"], reason=result.get("reason", "NO_NEW_BOUNDED_WORK"))
        return _out(
            "D04_PRECLAIM_OBSERVATION_ADVICE",
            task_id=snapshot["task_id"],
            request_digest=snapshot["request_digest"],
            generation=snapshot["generation"],
            basis_report_sha256=d,
            admission_manifest_sha256=expected_manifest_sha256,
            projection_sha256=_sha(snapshot),
            advice_sha256=result["advice_sha256"],
            # Still a set of options: we never choose a controller action.
            options=_classify_same_file_context(result["options"], controls["offers"], findings),
            no_work_claimed=True,
        )
    except d04.Refusal as exc:
        return _out("UNKNOWN", reason=str(exc))
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
        return _out("UNKNOWN", reason="UNREPRESENTABLE_PRECLAIM_ADVICE")


def still_same_preclaim(advice, *, report, fresh_snapshot, expected_manifest_sha256, controls, astra_source):
    """Recalculate against live read-only context; compare exact representation.
    This is no CAS/lease or identity proof. M03 rechecks admission separately in its transaction.
    """
    try:
        rederived = advise_preclaim(report, snapshot=fresh_snapshot,
                                     expected_manifest_sha256=expected_manifest_sha256,
                                     controls=controls, astra_source=astra_source)
        return (rederived["status"] == "D04_PRECLAIM_OBSERVATION_ADVICE" and type(advice) is dict
                and d04.canonical(rederived) == d04.canonical(advice))
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
        return False
