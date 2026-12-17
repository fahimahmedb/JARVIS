"""Literal support on existing, bounded M04 observations. No additional read.

Units are distinct contents at one Git commit, not independent sources, votes,
truth, task status, or an instruction to act on the strings being inspected.
"""
from __future__ import annotations

from .core import Refusal
from .memory import DocumentGrant, HEX64, valid_document_query
from .model import strict_json


def _need(condition):
    if not condition:
        raise Refusal("M04_LITERAL_BRIEF_INVALID")


def _finding(query, sources, minimum):
    """Keep unknown paths unknown. Equal bytes constrain the count, not the trace."""
    seen, groups = {}, set()
    positives, negatives, missing, references = [], [], [], []
    for path, blob, sha, observations in sources:
        key = (blob, sha)
        groups.add(key)
        if query not in observations:
            missing.append(path)
            continue
        item = observations[query]
        count = item["matching_lines"]
        _need(type(count) is int and count >= 0 and
              type(item["omitted"]) is int and item["omitted"] >= 0
              and count == len(item["matches"]) + item["omitted"])
        if key in seen and seen[key] != count:
            raise Refusal("M04_IDENTICAL_CONTENT_CONFLICT")
        seen[key] = count
        if not count:
            negatives.append(path)
            continue
        positives.append(path)
        references.append(dict(path=path, blob=blob, source_sha256=sha, matching_lines=count,
                               lines_shown=[m["line"] for m in item["matches"]],
                               lines_omitted=item["omitted"]))
    low = sum(n > 0 for n in seen.values())
    high = low + len(groups - seen.keys())
    if low >= minimum:
        verdict, action = "MET", "READ_CONTEXT_BEFORE_SEMANTIC_USE"
        note = f"Seuil atteint. Contenus distincts observés : {low}. Relire les passages avant de conclure."
    elif high < minimum:
        verdict, action = "BELOW", "DO_NOT_TREAT_AS_SUFFICIENT_SUPPORT"
        if high == 0:
            note = "Aucune correspondance exacte. Une autre formulation reste possible."
        elif len(positives) > low:
            note = (f"Seuil non atteint malgré les {len(positives)} chemins correspondants. "
                    f"Contenus distincts observés : {low}. Maximum possible : {high}.")
        else:
            note = f"Seuil non atteint. Nombre maximal de contenus distincts : {high}. Seuil : {minimum}."
    else:
        verdict, action = "UNKNOWN", "MISSING_DISTINCT_CONTENT_CHECKS"
        note = f"Indéterminé : entre {low} et {high} contenus. Une partie de la sélection reste à vérifier."
    return dict(query=query, verdict=verdict, summary_fr=note, lower_bound=low, upper_bound=high,
                matching_paths=positives, absent_paths=negatives, not_requested_paths=missing,
                references=references, next_check=action)


def _brief(project, commit, rows, minimum):
    _need(type(minimum) is int and 1 <= minimum <= len(rows) <= 8)
    DocumentGrant(project, commit, tuple((path, blob) for path, blob, _, _ in rows))
    sources, queries, seen_blobs, seen_hashes = [], {}, {}, {}
    for path, blob, sha, searches in rows:
        _need(type(sha) is str and HEX64.fullmatch(sha) and type(searches) is list
              and len(searches) <= 4 and seen_blobs.get(blob, sha) == sha
              and seen_hashes.get(sha, blob) == blob)
        seen_blobs[blob], seen_hashes[sha] = sha, blob
        observed = {}
        for item in searches:
            q = item["query"]
            _need(valid_document_query(q) and q not in observed)
            queries[q] = None  # preserve the first occurrence in request order
            observed[q] = item
        sources.append((path, blob, sha, observed))
    findings = [_finding(q, sources, minimum) for q in queries]
    return dict(status="LITERAL_SUPPORT_ONLY" if findings else "NOT_REQUESTED",
                project=project, commit=commit, minimum_distinct_contents=minimum,
                paths=len(rows), distinct_contents=len(seen_blobs), findings=findings,
                semantics="CASE_SENSITIVE_LITERAL_WITHIN_LF_LINE",
                independence="UNKNOWN", semantic_claim="UNKNOWN", current_authority="NOT_ESTABLISHED",
                task_finish="NOT_EXECUTED", authority_granted=False)


def owner_brief(inspection, *, minimum_contents):
    """For the in-process offline OWNER inspection, not caller-submitted review evidence."""
    _need(inspection["status"] == "OWNER_DOCUMENT_INSPECTION_ONLY"
          and inspection["mode"] in ("LOCAL_MAIN_ONLY", "HISTORICAL_CAPTURE_ONLY")
          and inspection["model_used"] is False and inspection["mission_qualified"] is False
          and inspection["search_semantics"] == "CASE_SENSITIVE_LITERAL_WITHIN_LINE"
          and all(r["coverage"] == "COMPLETE_VERIFIED" for r in inspection["sources"]))
    rows = [(r["path"], r["blob"], r["sha256"], r["search"]) for r in inspection["sources"]]
    result = _brief(inspection["project"], inspection["commit"], rows, minimum_contents)
    _need(result["status"] != "NOT_REQUESTED")
    return dict(result, review="NO_INDEPENDENT_REVIEW", mode=inspection["mode"])


def reviewed_brief(packet, receipt, *, expected_review_sha256, expected_profiled_fence,
                   expected_attempt_id, minimum_contents):
    """Describe reviewed DEV evidence, not live status or clearance.

    All three expected values come separately from the trusted controller.
    The controller must recheck STOP and currency before any use. A path review
    can cover one quote; it is deliberately not attached to individual literals.
    """
    from .m04_mission import review_inputs
    try:
        from .m06_review import check_review
    except ImportError:
        raise Refusal("M04_INDEPENDENT_REVIEW_REQUIRED") from None
    h, wires = review_inputs(packet)
    _need(type(receipt) is dict and type(expected_profiled_fence) is str
          and type(expected_attempt_id) is str and receipt.get("attempt_id") == expected_attempt_id
          and h["profiled_fence_sha256"] == expected_profiled_fence)
    try:
        _need(check_review(receipt, handoff=h, expected_sha256=expected_review_sha256) is True)
    except ValueError:
        raise Refusal("M04_INDEPENDENT_REVIEW_MISMATCH") from None
    rows, reviewed = [], []
    for source, proof in zip(h["sources"], receipt["paths"], strict=True):
        path = source["path"]
        searches = strict_json(wires[path])["searches"] if path in wires else []
        if not searches:
            status = "NOT_REQUESTED"
        elif any(item["matching_lines"] for item in searches):
            status = "BOUND_TEXT_ONLY"
        else:
            status = "NO_LITERAL_MATCH"
        _need(proof["path"] == path and proof["review_status"] == status)
        rows.append((path, source["blob"], source["text_sha256"], searches))
        reviewed.append(dict(path=path, status=status, citation_sha256=proof["citation_sha256"]))
    result = _brief(h["project"], h["commit"], rows, minimum_contents)
    return dict(result, review="DEV_TEXT_REVIEWED", path_reviews=reviewed,
                task_id=h["task_id"], request_digest=h["request_digest"],
                objective_version=h["objective_version"], attempt_id=expected_attempt_id,
                profiled_fence_sha256=expected_profiled_fence, review_sha256=expected_review_sha256)
