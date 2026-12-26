"""Paired recall attrition audit: optional semantic arm vs lexical baseline.

Deterministic, pure, stdlib-only audit over caller-supplied evaluation data
(F17: measured gain versus the lexical baseline, project isolation,
revocation). It compares two recall arms -- the optional semantic arm and the
lexical baseline -- on the *same* expected query set and reports:

  * attrition: queries present on only one arm and hits present on only one
    arm (both directions kept, never collapsed);
  * a matched latency envelope between the arms;
  * the eligible corpus before/after a permission revocation, which must be
    unchanged apart from the revocation itself;
  * neutralised hits: a reported hit on a revoked, cross-project or unknown
    document never counts as a hit (misleading recall is downgraded to a
    miss while its reference is kept).

Gain is only ever derived from the complete paired set of in-scope expected
queries: if any expected query is missing, if the corpus revision changed,
if there are no eligible pairs or if the latency envelope is exceeded, the
verdict is NOT_ESTABLISHED -- never a gain inferred from a smaller
favourable subset.

No I/O, no clock, no randomness, no model, no storage: every input is data.

Stable AuditError codes:
  PROJECT_INVALID, QUERY_INVALID, RESULT_INVALID, SCORE_INVALID,
  LATENCY_INVALID, CORPUS_INVALID, ENVELOPE_INVALID

Stable verdicts: GAIN_ESTABLISHED, NO_GAIN, NOT_ESTABLISHED

Stable gate reasons: CORPUS_REVISION_CHANGED, CORPUS_DRIFT,
  MISSING_QUERIES, ZERO_ELIGIBLE_PAIRS, LATENCY_ENVELOPE_EXCEEDED,
  SEMANTIC_ARM_ABSENT
"""
from __future__ import annotations

import math

DEFAULT_ENVELOPE_RATIO = 1.5

GAIN_ESTABLISHED = "GAIN_ESTABLISHED"
NO_GAIN = "NO_GAIN"
NOT_ESTABLISHED = "NOT_ESTABLISHED"

REASON_CORPUS_REVISION_CHANGED = "CORPUS_REVISION_CHANGED"
REASON_CORPUS_DRIFT = "CORPUS_DRIFT"
REASON_MISSING_QUERIES = "MISSING_QUERIES"
REASON_ZERO_ELIGIBLE_PAIRS = "ZERO_ELIGIBLE_PAIRS"
REASON_LATENCY_ENVELOPE_EXCEEDED = "LATENCY_ENVELOPE_EXCEEDED"
REASON_SEMANTIC_ARM_ABSENT = "SEMANTIC_ARM_ABSENT"

CROSS_PROJECT = "CROSS_PROJECT"

GRANTED = "granted"
REVOKED = "revoked"

MISSING_BASELINE = "MISSING_BASELINE"
MISSING_SEMANTIC = "MISSING_SEMANTIC"
MISSING_BOTH = "MISSING_BOTH"

HIT_PERMISSION_REVOKED = "HIT_PERMISSION_REVOKED"
HIT_CROSS_PROJECT_DOC = "HIT_CROSS_PROJECT_DOC"
HIT_UNKNOWN_DOC = "HIT_UNKNOWN_DOC"

ARM_BASELINE = "baseline"
ARM_SEMANTIC = "semantic"


class AuditError(Exception):
    """Raised with a stable code when an input is structurally invalid."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _fail(code):
    raise AuditError(code)


def _number(value, code, *, minimum=None, maximum=None):
    """Return value as a finite float, or fail with the stable code."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        _fail(code)
    number = float(value)
    if not math.isfinite(number):
        _fail(code)
    if minimum is not None and number < minimum:
        _fail(code)
    if maximum is not None and number > maximum:
        _fail(code)
    return number


def _corpus(snapshot):
    """Validate a corpus snapshot and normalize its documents by doc_id."""
    if not isinstance(snapshot, dict):
        _fail("CORPUS_INVALID")
    revision = snapshot.get("revision")
    documents = snapshot.get("documents")
    if not isinstance(revision, str) or not revision:
        _fail("CORPUS_INVALID")
    if not isinstance(documents, (list, tuple)):
        _fail("CORPUS_INVALID")
    normalized = {}
    for document in documents:
        if not isinstance(document, dict):
            _fail("CORPUS_INVALID")
        doc_id = document.get("doc_id")
        project = document.get("project")
        permission = document.get("permission")
        if not isinstance(doc_id, str) or not doc_id:
            _fail("CORPUS_INVALID")
        if doc_id in normalized:
            _fail("CORPUS_INVALID")
        if not isinstance(project, str) or not project:
            _fail("CORPUS_INVALID")
        if permission not in (GRANTED, REVOKED):
            _fail("CORPUS_INVALID")
        normalized[doc_id] = (project, permission)
    return {"revision": revision, "documents": normalized}


def _corpus_gates(before, after):
    """Stable reasons: revision change, then any mutation besides revocation."""
    reasons = []
    if before["revision"] != after["revision"]:
        reasons.append(REASON_CORPUS_REVISION_CHANGED)
    drift = False
    if set(before["documents"]) != set(after["documents"]):
        drift = True
    else:
        for doc_id, (project, permission) in before["documents"].items():
            other_project, other_permission = after["documents"][doc_id]
            if project != other_project:
                drift = True
                break
            if permission != other_permission and not (
                permission == GRANTED and other_permission == REVOKED
            ):
                drift = True
                break
    if drift:
        reasons.append(REASON_CORPUS_DRIFT)
    return reasons


def _eligible(corpus, project):
    """Sorted doc_ids an arm may truthfully retrieve for this project."""
    return tuple(sorted(
        doc_id
        for doc_id, (doc_project, permission) in corpus["documents"].items()
        if permission == GRANTED and doc_project == project
    ))


def _queries(queries, project):
    """Split expected queries into in-scope pairs and cross-project exclusions."""
    if not isinstance(queries, (list, tuple)):
        _fail("QUERY_INVALID")
    in_scope = []
    excluded = []
    seen = set()
    for query in queries:
        if not isinstance(query, dict):
            _fail("QUERY_INVALID")
        query_id = query.get("query_id")
        query_project = query.get("project")
        hard = query.get("hard", False)
        if not isinstance(query_id, str) or not query_id:
            _fail("QUERY_INVALID")
        if not isinstance(query_project, str) or not query_project:
            _fail("QUERY_INVALID")
        if not isinstance(hard, bool):
            _fail("QUERY_INVALID")
        if query_id in seen:
            _fail("QUERY_INVALID")
        seen.add(query_id)
        if query_project != project:
            excluded.append({
                "query_id": query_id,
                "project": query_project,
                "reason": CROSS_PROJECT,
            })
        else:
            in_scope.append({"query_id": query_id, "hard": hard})
    return in_scope, excluded


def _results(mapping):
    if not isinstance(mapping, dict):
        _fail("RESULT_INVALID")
    for key in mapping:
        if not isinstance(key, str) or not key:
            _fail("RESULT_INVALID")
    return mapping


def _record(results, query_id):
    """Validate one arm record for a query; None when the arm has no record."""
    if query_id not in results:
        return None
    record = results[query_id]
    if not isinstance(record, dict):
        _fail("RESULT_INVALID")
    hit = record.get("hit")
    if not isinstance(hit, bool):
        _fail("RESULT_INVALID")
    if "score" not in record or "latency_ms" not in record:
        _fail("RESULT_INVALID")
    score = _number(record.get("score"), "SCORE_INVALID",
                    minimum=0.0, maximum=1.0)
    latency_ms = _number(record.get("latency_ms"), "LATENCY_INVALID",
                         minimum=0.0)
    doc_id = record.get("doc_id")
    if hit and (not isinstance(doc_id, str) or not doc_id):
        _fail("RESULT_INVALID")
    return {"hit": hit, "score": score, "latency_ms": latency_ms,
            "doc_id": doc_id}


def _effective(record, corpus, project):
    """Return (counts_as_hit, invalidation_reason) against the post snapshot."""
    if not record["hit"]:
        return False, None
    doc_id = record["doc_id"]
    entry = corpus["documents"].get(doc_id)
    if entry is None:
        return False, HIT_UNKNOWN_DOC
    doc_project, permission = entry
    if doc_project != project:
        return False, HIT_CROSS_PROJECT_DOC
    if permission != GRANTED:
        return False, HIT_PERMISSION_REVOKED
    return True, None


def _mean(values):
    if not values:
        return None
    return float(sum(values)) / len(values)


def audit_paired_recall(*, project, queries, corpus_before, corpus_after,
                        baseline_results, semantic_results=None,
                        envelope_ratio=DEFAULT_ENVELOPE_RATIO):
    """Audit a paired semantic-vs-baseline recall evaluation.

    Returns a full reference report: verdict, gate reasons, one-sided
    attrition, neutralised hits, the matched-latency envelope and the
    eligible corpus before/after revocation. Gain is only ever derived from
    the complete paired set of in-scope expected queries.
    """
    if not isinstance(project, str) or not project:
        _fail("PROJECT_INVALID")
    ratio = _number(envelope_ratio, "ENVELOPE_INVALID", minimum=1.0)
    before = _corpus(corpus_before)
    after = _corpus(corpus_after)
    in_scope, excluded = _queries(queries, project)
    baseline_results = _results(baseline_results)
    semantic_absent = semantic_results is None
    if semantic_absent:
        semantic_results = {}
    else:
        semantic_results = _results(semantic_results)

    reasons = list(_corpus_gates(before, after))

    eligible_before = _eligible(before, project)
    eligible_after = _eligible(after, project)
    revoked_after = tuple(sorted(
        doc_id for doc_id in eligible_before
        if doc_id in after["documents"]
        and after["documents"][doc_id][1] == REVOKED
    ))
    unchanged_eligible = (
        set(eligible_after)
        == set(eligible_before) - set(revoked_after)
    )

    expected_ids = {entry["query_id"] for entry in in_scope}
    ignored_results = {
        ARM_BASELINE: sorted(set(baseline_results) - expected_ids),
        ARM_SEMANTIC: sorted(set(semantic_results) - expected_ids),
    }

    missing = []
    eligible_pairs = []
    both_hit = []
    semantic_only = []
    baseline_only = []
    both_miss = []
    invalidated = []
    baseline_records = 0
    baseline_hits_seen = 0
    semantic_records = 0
    semantic_hits_seen = 0
    baseline_reference_latencies = []
    semantic_reference_latencies = []
    baseline_pair_latencies = []
    semantic_pair_latencies = []
    baseline_pair_hits = []
    semantic_pair_hits = []

    for entry in in_scope:
        query_id = entry["query_id"]
        hard = entry["hard"]
        base = _record(baseline_results, query_id)
        sem = None if semantic_absent else _record(semantic_results, query_id)

        if base is not None:
            base_hit, base_reason = _effective(base, after, project)
            baseline_records += 1
            baseline_reference_latencies.append(base["latency_ms"])
            if base_hit:
                baseline_hits_seen += 1
            elif base_reason is not None:
                invalidated.append({
                    "query_id": query_id,
                    "arm": ARM_BASELINE,
                    "doc_id": base["doc_id"],
                    "reason": base_reason,
                })
        if sem is not None:
            sem_hit, sem_reason = _effective(sem, after, project)
            semantic_records += 1
            semantic_reference_latencies.append(sem["latency_ms"])
            if sem_hit:
                semantic_hits_seen += 1
            elif sem_reason is not None:
                invalidated.append({
                    "query_id": query_id,
                    "arm": ARM_SEMANTIC,
                    "doc_id": sem["doc_id"],
                    "reason": sem_reason,
                })

        if semantic_absent:
            continue
        if base is None and sem is None:
            missing.append({"query_id": query_id,
                            "arms": [ARM_BASELINE, ARM_SEMANTIC],
                            "hard": hard, "reason": MISSING_BOTH})
            continue
        if base is None:
            missing.append({"query_id": query_id, "arms": [ARM_BASELINE],
                            "hard": hard, "reason": MISSING_BASELINE})
            continue
        if sem is None:
            missing.append({"query_id": query_id, "arms": [ARM_SEMANTIC],
                            "hard": hard, "reason": MISSING_SEMANTIC})
            continue
        eligible_pairs.append(query_id)
        baseline_pair_latencies.append(base["latency_ms"])
        semantic_pair_latencies.append(sem["latency_ms"])
        baseline_pair_hits.append(base_hit)
        semantic_pair_hits.append(sem_hit)
        if base_hit and sem_hit:
            both_hit.append(query_id)
        elif sem_hit and not base_hit:
            semantic_only.append(query_id)
        elif base_hit and not sem_hit:
            baseline_only.append(query_id)
        else:
            both_miss.append(query_id)

    baseline_mean = _mean(baseline_pair_latencies)
    semantic_mean = _mean(semantic_pair_latencies)
    within_envelope = None
    if baseline_mean is not None and semantic_mean is not None:
        within_envelope = semantic_mean <= baseline_mean * ratio

    if not semantic_absent:
        if missing:
            reasons.append(REASON_MISSING_QUERIES)
        if not eligible_pairs:
            reasons.append(REASON_ZERO_ELIGIBLE_PAIRS)
        if within_envelope is False:
            reasons.append(REASON_LATENCY_ENVELOPE_EXCEEDED)
    else:
        reasons.append(REASON_SEMANTIC_ARM_ABSENT)

    pairs = len(eligible_pairs)
    if pairs:
        baseline_hits = sum(baseline_pair_hits)
        semantic_hits = sum(semantic_pair_hits)
        baseline_rate = baseline_hits / pairs
        semantic_rate = semantic_hits / pairs
        delta = semantic_rate - baseline_rate
    else:
        baseline_hits = 0
        semantic_hits = 0
        baseline_rate = None
        semantic_rate = None
        delta = None

    if reasons:
        verdict = NOT_ESTABLISHED
    elif delta is not None and delta > 0:
        verdict = GAIN_ESTABLISHED
    else:
        verdict = NO_GAIN

    baseline_reference = {
        "queries": baseline_records,
        "hits": baseline_hits_seen,
        "hit_rate": (baseline_hits_seen / baseline_records
                     if baseline_records else None),
        "mean_latency_ms": _mean(baseline_reference_latencies),
    }
    if semantic_absent:
        semantic_reference = None
    else:
        semantic_reference = {
            "queries": semantic_records,
            "hits": semantic_hits_seen,
            "hit_rate": (semantic_hits_seen / semantic_records
                         if semantic_records else None),
            "mean_latency_ms": _mean(semantic_reference_latencies),
        }

    return {
        "verdict": verdict,
        "reasons": reasons,
        "project": project,
        "envelope_ratio": ratio,
        "expected_in_scope": [entry["query_id"] for entry in in_scope],
        "excluded_queries": excluded,
        "missing_queries": missing,
        "missing_hard_queries": [item["query_id"]
                                 for item in missing if item["hard"]],
        "pairing": {
            "eligible_pairs": eligible_pairs,
            "both_hit": both_hit,
            "semantic_only_hit": semantic_only,
            "baseline_only_hit": baseline_only,
            "both_miss": both_miss,
        },
        "invalidated_hits": invalidated,
        "ignored_results": ignored_results,
        "scores": {
            "pairs": pairs,
            "baseline_hits": baseline_hits,
            "semantic_hits": semantic_hits,
            "baseline_rate": baseline_rate,
            "semantic_rate": semantic_rate,
            "delta": delta,
        },
        "latency": {
            "baseline_mean_ms": baseline_mean,
            "semantic_mean_ms": semantic_mean,
            "envelope_ratio": ratio,
            "within_envelope": within_envelope,
        },
        "baseline_reference": baseline_reference,
        "semantic_reference": semantic_reference,
        "corpus": {
            "revision_before": before["revision"],
            "revision_after": after["revision"],
            "eligible_before": list(eligible_before),
            "eligible_after": list(eligible_after),
            "revoked_doc_ids": list(revoked_after),
            "unchanged_eligible_after_revocation": unchanged_eligible,
        },
    }
