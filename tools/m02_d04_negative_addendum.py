"""M02 DEV: narrow a literal count using one independently pinned M03 negative."""
from tools import m02_d04_next_observation as d04

ABSENCE_SCHEMA = "JARVIS-M03-D04-LITERAL-ABSENCE/1"
BINDING = {
    "task_id", "project", "source_commit", "attempt_id", "generation",
    "request_digest", "objective_version", "envelope_sha256", "origin_sha256", "queue_contract_sha256",
}
PIN_FIELDS = ("profiled_fence_sha256", "review_sha256", "observations_sha256", "scope_sha256")
REPORT_KEYS = frozenset(BINDING) | frozenset(PIN_FIELDS) | {
    "schema", "status", "paths", "literals_checked", "matched_lines", "authority_granted",
    "citations", "task_finish", "live_mission_finish", "semantic_claim", "no_retry", "report_sha256",
}


def _out(status, **values):
    return dict(status=status, scope="HISTORICAL_DEV_LITERAL_ADDENDUM_ONLY",
                semantic_claim="UNKNOWN", authority_granted=False, execution_authorized=False,
                task_finish="NOT_EXECUTED", live_mission_finish="NOT_EXECUTED",
                automatic_followup=False, **values)


def _negative(raw, expected_sha, binding):
    d04.need(type(raw) is bytes and 0 < len(raw) <= 16_384 and d04.matches(d04.HEX64, expected_sha),
             "NEGATIVE_PIN_REQUIRED")
    import json
    a = json.loads(raw.decode("utf-8"), object_pairs_hook=d04._unique, parse_constant=d04._nonfinite)
    d04.need(type(a) is dict and set(a) == REPORT_KEYS
             and a["schema"] == ABSENCE_SCHEMA and a["status"] == "DEV_REQUESTED_LITERALS_ABSENT"
             and a["report_sha256"] == expected_sha
             and d04._hash(d04.canonical({k: v for k, v in a.items() if k != "report_sha256"})) == expected_sha,
             "NEGATIVE_REPORT_CHANGED")
    d04.need(type(binding) is dict and set(binding) == BINDING
             and d04.canonical(binding) == d04.canonical({k:a[k] for k in BINDING})
             and all(d04.matches(d04.HEX64, binding[k]) for k in
                     ("task_id", "attempt_id", "request_digest", "envelope_sha256", "origin_sha256",
                      "queue_contract_sha256"))
             and type(binding["generation"]) is int and binding["generation"] == 1
             and type(binding["objective_version"]) is int and binding["objective_version"] > 0
             and d04.matches(d04.PROJECT, binding["project"])
             and d04.matches(d04.HEX40, binding["source_commit"])
             and all(d04.matches(d04.HEX64, a[k]) for k in PIN_FIELDS), "NEGATIVE_WRONG_CONTROLLER_ATTEMPT")
    d04.need(all(type(a[k]) is int and a[k] == v
                 for k, v in (("paths",1),("literals_checked",1),("matched_lines",0),("citations",0))),
             "NEGATIVE_NOT_ONE_EXACT_LITERAL")
    d04.need(a["authority_granted"] is False and a["no_retry"] is True
             and a["task_finish"] == a["live_mission_finish"] == "NOT_EXECUTED"
             and a["semantic_claim"] == "UNKNOWN", "NEGATIVE_INCOMPATIBLE_SCOPE")
    return a


def _one_request(raw, expected):
    d04.need(type(raw) is bytes and 0 < len(raw) <= 16_384 and d04._hash(raw) == expected,
             "NEGATIVE_REQUEST_BYTES_CHANGED")
    import json
    req = json.loads(raw.decode("utf-8"), object_pairs_hook=d04._unique, parse_constant=d04._nonfinite)
    d04.need(type(req) is dict and set(req) == {"task", "objective", "manifest"}
             and req["task"] == "D04-v1" and isinstance(req["objective"], str)
             and isinstance(req["manifest"], list) and len(req["manifest"]) == 1,
             "NEGATIVE_NOT_ONE_EXACT_LITERAL")
    row = req["manifest"][0]
    d04.need(type(row) is dict and set(row) == {"path", "blob_oid", "sha256", "queries"}
             and d04.safe_path(row["path"])
             and d04.matches(d04.HEX40, row["blob_oid"]) and d04.matches(d04.HEX64, row["sha256"])
             and type(row["queries"]) is list and len(row["queries"]) == 1 and d04.query_valid(row["queries"][0]),
             "NEGATIVE_NOT_ONE_EXACT_LITERAL")
    return row["path"], row["queries"][0], (row["blob_oid"], row["sha256"])


def narrow_absence(basis, *, expected_basis_sha256, negative, expected_negative_sha256,
                   controller_binding, requested_bytes):
    """Compare only independently pinned artifacts already obtained by the controller.

    Neither the new pin nor the expected attempt context may be derived from an
    untrusted negative report. The verification proves no live authority or
    controller freshness. Return only counts, never request paths/text/excerpts.
    This adapter intentionally declines multi-path or multi-literal results.
    """
    try:
        a = _negative(negative, expected_negative_sha256, controller_binding)
        path, query, group = _one_request(requested_bytes, controller_binding["request_digest"])
        prior, findings, identity = d04._open_capture(basis, expected_basis_sha256)
        d04.need(prior["project"] == a["project"] and prior["commit"] == a["source_commit"]
                 and prior["objective_version"] == a["objective_version"]
                 and prior["task_id"] != a["task_id"] and prior["attempt_id"] != a["attempt_id"],
                 "NEGATIVE_WRONG_BASIS_OR_REUSED_ATTEMPT")
        d04.need(path in identity and identity[path] == group and query in findings,
                 "NEGATIVE_SOURCE_OR_LITERAL_NOT_IN_BASIS")
        row, positive, absent, unasked = findings[query]
        previous = d04._next(row, positive, absent, unasked, identity, prior["minimum_distinct_contents"])
        d04.need(not any(identity[p] == group for p in positive), "NEGATIVE_CONTRADICTS_POSITIVE")
        if any(identity[p] == group for p in absent):
            return _out("NO_NEW_LITERAL_INFORMATION")
        d04.need(path in unasked, "NEGATIVE_SOURCE_ALREADY_OBSERVED")
        lower = previous["matching_contents_min"]
        original_upper = previous["matching_contents_max"]
        upper = original_upper - 1
        threshold = previous["threshold"]
        d04.need(0 <= lower <= upper, "NEGATIVE_BOUNDS_CONTRADICTION")
        return _out("LITERAL_BOUNDS_NARROWED", previous=[lower, original_upper], observed=[lower, upper],
                    threshold=threshold, literal_verdict="MET" if lower >= threshold else "BELOW" if upper < threshold else "UNKNOWN",
                    basis_sha256=expected_basis_sha256, negative_observation_sha256=expected_negative_sha256,
                    added_distinct_absences=1)
    except d04.Refusal as exc:
        return _out("UNKNOWN", reason=str(exc))
    except (UnicodeError, ValueError, TypeError, KeyError, IndexError, RecursionError, OverflowError):
        return _out("UNKNOWN", reason="UNREPRESENTABLE_NEGATIVE_ADDENDUM")
