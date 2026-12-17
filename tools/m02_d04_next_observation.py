"""M02 DEV: propose the smallest next literal check from one pinned D04 report.

This consumes an offline review/archive export. It does not read a source,
run the proposed check, reauthorize a mission, or turn a match into a claim.
"""
import argparse
import hashlib
import json
import re
import sys

MAX_BYTES = 131072
HEX64 = re.compile(r"[0-9a-f]{64}")
HEX40 = re.compile(r"[0-9a-f]{40}")
PROJECT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
PATH = re.compile(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*")
EVENTS = ("SUBMITTED", "LEASED", "D04_FIXTURE_ATTEMPT", "D04_FIXTURE_BUNDLE_BOUND",
          "D04_FIXTURE_REVIEWED", "D04_FIXTURE_RENDERED", "DONE_VERIFIED")


class Refusal(ValueError):
    """Fixed status only; never forwards an archived note or exception."""


def need(test, reason="INVALID_D04_EXPORT"):
    if not test:
        raise Refusal(reason)


def matches(pattern, value):
    return type(value) is str and pattern.fullmatch(value) is not None


def _unique(items):
    result = {}
    for key, value in items:
        need(key not in result, "DUPLICATE_KEY")
        result[key] = value
    return result


def _nonfinite(_):
    raise Refusal("NONFINITE_VALUE")


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode()


def _hash(raw):
    return hashlib.sha256(raw).hexdigest()


def query_valid(value):
    return (type(value) is str and 1 <= len(value) <= 128 and
            not any(ord(c) < 32 or ord(c) == 127 or 0xD800 <= ord(c) <= 0xDFFF for c in value))


def safe_path(path):
    return (matches(PATH, path) and len(path) <= 256
            and not any(p in (".", "..") for p in path.split("/")))


def _members(values, known):
    need(type(values) is list and len(values) <= len(known)
         and all(type(p) is str and p in known for p in values))
    result = set(values)
    need(len(result) == len(values))
    return result


def _check_envelope(report):
    """Keep local task completion and documentary evidence apart."""
    need(type(report) is dict and report.keys() ==
         {"brief", "events", "local_check", "readback", "service", "source_commit"})
    brief, replay, service = (report[k] for k in ("brief", "readback", "service"))
    need(all(type(v) is dict and v["authority_granted"] is False for v in (brief, replay, service)))
    need(brief["status"] == "LITERAL_SUPPORT_ONLY" and brief["review"] == "DEV_TEXT_REVIEWED"
         and brief["task_finish"] == "NOT_EXECUTED"
         and brief["current_authority"] == "NOT_ESTABLISHED"
         and brief["independence"] == brief["semantic_claim"] == "UNKNOWN"
         and brief["semantics"] == "CASE_SENSITIVE_LITERAL_WITHIN_LF_LINE"
         and service["status"] == "DEV_REVIEWED_PREVIEW_RENDERED"
         and service["live_mission_finish"] == "NOT_EXECUTED"
         and service["compare_all"] is True and service["generation"] == 1
         and replay["status"] == "DEV_ARCHIVE_MATCH_ONLY"
         and replay["resume_allowed"] is replay["replay_allowed"] is False)
    need(report["events"] == list(EVENTS), "MISSING_D04_EVENT_CHAIN")
    need(report["local_check"] == {"reason": "D04_DEV_LOCAL_CHECK_ONLY",
                                  "status": "DONE_VERIFIED", "task_id": brief["task_id"]})
    need(matches(HEX40, brief["commit"]) and brief["commit"] == service["commit"] == report["source_commit"])
    need(type(brief["objective_version"]) is int and brief["objective_version"] > 0
         and type(service["objective_version"]) is int and type(service["generation"]) is int)
    need(matches(PROJECT, brief["project"])
         and all(brief[k] == service[k] for k in ("objective_version", "project"))
         and all(matches(HEX64, brief[k]) and brief[k] == service[k] for k in
                 ("task_id", "request_digest", "attempt_id", "review_sha256", "profiled_fence_sha256"))
         and all(matches(HEX64, replay[k]) and replay[k] == service[k] for k in
                 ("archive_sha256", "attempt_id", "review_sha256", "html_sha256"))
         and _hash(canonical(brief)) == service["brief_sha256"], "D04_SUBJECT_MISMATCH")
    need(type(brief["minimum_distinct_contents"]) is int and type(brief["paths"]) is int
         and type(brief["distinct_contents"]) is int
         and 1 <= brief["distinct_contents"] <= brief["paths"] <= 8
         and 1 <= brief["minimum_distinct_contents"] <= brief["paths"]
         and type(service["minimum_contents"]) is type(service["path_count"]) is int
         and brief["paths"] == service["path_count"]
         and brief["minimum_distinct_contents"] == service["minimum_contents"])
    return brief


def _recover_paths(brief):
    reviews = brief["path_reviews"]
    need(type(reviews) is list and len(reviews) == brief["paths"])
    paths = {}
    for row in reviews:
        path = row["path"]
        need(safe_path(path) and path not in paths
             and row["status"] in ("BOUND_TEXT_ONLY", "NO_LITERAL_MATCH", "NOT_REQUESTED")
             and (matches(HEX64, row["citation_sha256"]) if row["status"] == "BOUND_TEXT_ONLY"
                  else row["citation_sha256"] is None))
        paths[path] = row["status"]
    return paths


def _findings(brief, paths):
    findings, known, sha_by_blob, blob_by_sha = {}, {}, {}, {}
    rows = brief["findings"]
    need(type(rows) is list and 1 <= len(rows) <= 32)
    for row in rows:
        query = row["query"]
        need(query_valid(query) and query not in findings)
        marks = tuple(_members(row[k], paths) for k in
                      ("matching_paths", "absent_paths", "not_requested_paths"))
        need(set.union(*marks) == paths.keys() and sum(map(len, marks)) == len(paths))
        present, absent, unasked = marks
        need(all(paths[p] == "BOUND_TEXT_ONLY" for p in present)
             and all(paths[p] != "NOT_REQUESTED" for p in absent))
        got = {}
        refs = row["references"]
        need(type(refs) is list and len(refs) == len(present))
        for ref in refs:
            path, oid, sha = (ref[k] for k in ("path", "blob", "source_sha256"))
            count = ref["matching_lines"]
            need(type(path) is str and path in present and path not in got
                 and matches(HEX40, oid) and matches(HEX64, sha)
                 and type(count) is int and count > 0)
            identity = (oid, sha)
            need(known.get(path, identity) == identity
                 and sha_by_blob.get(oid, sha) == sha and blob_by_sha.get(sha, oid) == oid,
                 "CONTRADICTORY_CONTENT_IDENTITIES")
            known[path] = identity
            sha_by_blob[oid], blob_by_sha[sha] = sha, oid
            got[path] = count
        findings[query] = (row, got, absent, unasked)
    # A missing identity cannot be guessed from filename, count, or prior status.
    need(len(set(known.values())) <= brief["distinct_contents"], "CONTENT_COUNT_MISMATCH")
    if len(known) < len(paths):
        raise Refusal("DISTINCT_CONTENT_MAPPING_INCOMPLETE")
    need(len(set(known.values())) == brief["distinct_contents"], "CONTENT_COUNT_MISMATCH")
    return findings, known


def _next(row, got, absent, unasked, identity, minimum):
    """One existing content's proof is enough for its exact duplicate paths."""
    observed = {}
    for path, count in {**got, **dict.fromkeys(absent, 0)}.items():
        group = identity[path]
        need(observed.get(group, count) == count, "IDENTICAL_CONTENT_OBSERVATIONS_CONFLICT")
        observed[group] = count
    unresolved = set(identity.values()) - observed.keys()
    lower = sum(n > 0 for n in observed.values())
    upper = lower + len(unresolved)
    verdict = "MET" if lower >= minimum else "BELOW" if upper < minimum else "UNKNOWN"
    need(type(row["lower_bound"]) is type(row["upper_bound"]) is int
         and (row["lower_bound"], row["upper_bound"], row["verdict"]) == (lower, upper, verdict),
         "D04_LITERAL_BOUNDS_MISMATCH")
    item = dict(query=row["query"], matching_contents_min=lower, matching_contents_max=upper,
                threshold=minimum, literal_verdict=verdict, next_check=None,
                not_requested_paths_already_represented=sorted(
                    p for p in unasked if identity[p] in observed))
    if verdict == "MET":
        item["status"] = "NO_EXTRA_COUNT_CHECK"
    elif verdict == "BELOW":
        item["status"] = "THRESHOLD_NOT_REACHABLE_IN_SELECTION"
    else:
        # Exactly one new group now. Recompute after the result, not a bulk
        # scan or a ranking of business value. Never infer match from absence.
        path = min(p for p in unasked if identity[p] in unresolved)
        blob, sha256 = identity[path]
        item["status"] = "ONE_LITERAL_CHECK_PROPOSED"
        item["next_check"] = dict(path=path, query=row["query"], blob=blob, source_sha256=sha256,
                                  always_decisive=(minimum - lower == upper - minimum + 1 == 1))
    return item


def _open_capture(raw, expected):
    """Shared bounded D04 consumer, not a new authority or snapshot storage."""
    need(type(raw) is bytes and 0 < len(raw) <= MAX_BYTES and matches(HEX64, expected),
         "EXPECTED_REPORT_SHA_REQUIRED")
    need(_hash(raw) == expected, "REPORT_BYTES_CHANGED")
    report = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique, parse_constant=_nonfinite)
    brief = _check_envelope(report)
    findings, identity = _findings(brief, _recover_paths(brief))
    return brief, findings, identity


def advise(raw, *, expected_report_sha256, query=None):
    """Consume only the caller's known immutable DEV report."""
    reply = {"status": "UNKNOWN", "advice_scope": "offline_synthetic_d04",
             "execution_authorized": False, "authority_granted": False,
             "task_finish": "NOT_EXECUTED", "semantic_claim": "UNKNOWN"}
    try:
        brief, findings, identity = _open_capture(raw, expected_report_sha256)
        need(query is None or query_valid(query), "INVALID_REQUESTED_QUERY")
        need(query is None or query in findings, "QUERY_NOT_IN_REVIEWED_REPORT")
        checks = [_next(*f, identity, brief["minimum_distinct_contents"])
                  for q, f in findings.items() if query is None or q == query]
        return dict(reply, status="D04_OFFLINE_ADVICE_ONLY",
                    project=brief["project"], source_commit=brief["commit"],
                    objective_version=brief["objective_version"],
                    subject_sha256=expected_report_sha256, literal_checks=checks)
    except Refusal as exc:
        return dict(reply, reason=str(exc))
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
        return dict(reply, reason="INVALID_D04_EXPORT")


def observe_supplied(report, *, expected_report_sha256, query, fixture_bytes):
    """Complete one proposed check with already supplied, exact synthetic bytes.

    Runs the existing pinned-document literal method. No new read, query,
    attestation, real mission, mutation, or change to the original archive.
    """
    advice = advise(report, expected_report_sha256=expected_report_sha256, query=query)
    if query is None:
        return {**advice, "status": "UNKNOWN", "literal_checks": [], "reason": "ONE_QUERY_REQUIRED"}
    if advice["status"] != "D04_OFFLINE_ADVICE_ONLY":
        return advice
    if len(advice["literal_checks"]) != 1 or advice["literal_checks"][0]["next_check"] is None:
        return dict(advice, status="D04_NO_ADDITIONAL_CHECK_NEEDED")
    original, = advice["literal_checks"]
    check = original["next_check"]
    problem = {**advice, "status": "UNKNOWN", "literal_checks": [], "reason": "SUPPLIED_BYTES_MISMATCH"}
    if (type(fixture_bytes) is not bytes or len(fixture_bytes) > 1024 * 1024
            or _hash(fixture_bytes) != check["source_sha256"]):
        return problem
    from jarvis.core import Refusal as FixtureRefusal
    from jarvis.memory import DocumentGrant, document_matches, pinned_document_from_bytes

    try:
        # Receipt identity only. This object cannot open a reader or grant access.
        path, blob = check["path"], check["blob"]
        grant = DocumentGrant(advice["project"], advice["source_commit"], ((path, blob),))
        doc = pinned_document_from_bytes(grant, path, blob, fixture_bytes)
        result = document_matches(doc, query, 1)
        count = result["matching_lines"]
    except (FixtureRefusal, ValueError):
        return problem
    low = original["matching_contents_min"] + int(count > 0)
    high = original["matching_contents_max"] - int(count == 0)
    threshold = original["threshold"]
    verdict = "MET" if low >= threshold else "BELOW" if high < threshold else "UNKNOWN"
    completed = dict(original, status="NOT_REVIEWED_LOCAL_OBSERVATION", next_check=None)
    return dict(advice, status="D04_SYNTHETIC_LITERAL_OBSERVED", literal_checks=[completed],
                local_observation=dict(path=path, blob=blob, source_sha256=doc.sha256,
                                       query=query, matching_lines=count,
                                       previous_min=original["matching_contents_min"],
                                       previous_max=original["matching_contents_max"],
                                       new_min=low, new_max=high, threshold=threshold,
                                       literal_verdict=verdict,
                                       review="NOT_REVIEWED_ADDENDUM"))


def _text(result):
    if result["status"] != "D04_OFFLINE_ADVICE_ONLY":
        return "Conseil indisponible : " + result["reason"]
    lines = []
    for row in result["literal_checks"]:
        q = json.dumps(row["query"], ensure_ascii=True)
        recommendation = row["next_check"]
        if recommendation is not None:
            action = "vérification proposée dans " + recommendation["path"]
            if recommendation["always_decisive"]:
                action += " (une seule suffit à trancher le seuil)"
        else:
            action = ("seuil littéral déjà atteint ; relire le contexte avant d’en tirer une conclusion"
                      if row["literal_verdict"] == "MET"
                      else "seuil irréalisable avec cette sélection ; pas de recherche répétée")
        lines.append(q + " : " + action + ".")
    return "\n".join(lines + ["Avis sur une capture DEV. Rien n’a été lancé."])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-sha256", required=True, help="known SHA-256 from the trusted snapshot")
    parser.add_argument("--query", help="check only one literal from the reviewed report")
    parser.add_argument("--texte", action="store_true", help="human-readable French")
    args = parser.parse_args(argv)
    result = advise(sys.stdin.buffer.read(MAX_BYTES + 1), expected_report_sha256=args.expected_sha256,
                    query=args.query)
    print(_text(result) if args.texte else json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "D04_OFFLINE_ADVICE_ONLY" else 2


if __name__ == "__main__":
    sys.exit(main())
