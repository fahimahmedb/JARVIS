"""B86-R08 generic user-correction classification and transfer-evidence proposal.

DEV_CANDIDATE_ONLY. Pure in-memory decision logic: classify one generic user
correction (source correction, error category, evaluation objective,
provenance, scope, revision) and decide whether a later observed improvement
is comparable, or an independent holdout is required. Real evidence stays
UNKNOWN; no experiment, no promotion, no new intake state, no model call,
no storage, no network.

Dependencies B70-M03-LAB-REQUEST-LINK and B75-R08-LAB-EVIDENCE-READBACK are
reused as pinned scoped receipts (identity only, without replay). Their
sources are absent from this base, so this module ships an independent
B75-shaped view fixture and marks integration UNKNOWN.

Candidate scoring uses this batch's own namespace and is distinct from the
B52 candidate scoring; no B52 identity is claimed, replayed or shadowed.
"""
from __future__ import annotations

from jarvis.core import Refusal, canonical, digest

BATCH = "B86-R08-FEEDBACK-OUTCOME-TRANSFER"
SCHEMA = "JARVIS-R08-B86-FEEDBACK-OUTCOME-TRANSFER/1"
# Distinct scoring namespace; never emit or reuse a B52 scoring identity.
SCORING_SCHEMA = "JARVIS-R08-B86-CANDIDATE-SCORING/1"
DISTINCT_FROM = "B52"
SCOPE = "DEV_CANDIDATE_ONLY"
UNKNOWN = "UNKNOWN"
MAX_FIELD = 256
MAX_RECORD = 65536

# Scoped dependency receipts reused by identity only (no replay, no import).
DEPENDENCY_RECEIPTS = {
    "B70-M03-LAB-REQUEST-LINK": "66ea5d6ec6a5fc5e63c852e3789be2ea8aca8a553f6be9559e33ab852b8dad7d",
    "B75-R08-LAB-EVIDENCE-READBACK": "edebb9572e7844329645cbebb339fa55206cb09fc1d75974b87d72357ed2c6dc",
}
INTEGRATION = "UNKNOWN_SOURCE_ABSENT_INDEPENDENT_FIXTURE"

# Frozen error-category taxonomy for generic corrections; never inferred.
ERROR_CATEGORIES = frozenset({"FACTUAL", "PROCEDURAL", "SCOPE", "PRESENTATION", "AUTHORITY"})
PROVENANCE_KINDS = frozenset({"USER_DIRECT", "OWNER", "FORWARDER"})
ADMITTED_SCOPES = frozenset({"DEV_CANDIDATE_ONLY", "FIXTURE_ONLY"})

VERDICT_COMPARABLE = "COMPARABLE_WITHIN_SCOPE"
VERDICT_HOLDOUT = "INDEPENDENT_HOLDOUT_REQUIRED"
VERDICT_NOT_DECIDABLE = "NOT_DECIDABLE"
EVIDENCE_CLASSES = {VERDICT_COMPARABLE: "COMPARABLE", VERDICT_HOLDOUT: "HOLDOUT",
                    VERDICT_NOT_DECIDABLE: "NOT_DECIDABLE"}


def _known_text(value):
    return value if type(value) is str and 1 <= len(value) <= MAX_FIELD else UNKNOWN


def _known_sha(value):
    ok = (type(value) is str and len(value) == 64
          and all(c in "0123456789abcdef" for c in value))
    return value if ok else UNKNOWN


def _numeric(value):
    return type(value) in (int, float) and type(value) is not bool


def _oversize(record):
    try:
        return len(canonical(record)) > MAX_RECORD
    except (TypeError, ValueError):
        return True


def _guards():
    return {"scope": SCOPE, "real_evidence": UNKNOWN, "experiment": "NOT_STARTED",
            "promotion_allowed": False, "intake_state": "UNCHANGED",
            "native_qualification": "NOT_TESTED", "product_qualified": False,
            "external_effect": False, "cost_usd": 0,
            "dependency_integration": INTEGRATION}


def dependency_receipts():
    """Pinned scoped dependency identities, reused without replay."""
    return {"schema": SCHEMA, "batch": BATCH, "receipts": dict(DEPENDENCY_RECEIPTS),
            "integration": INTEGRATION, "replayed": False}


def classify_correction(feedback):
    """Classify one generic user correction without inferring any field.

    Every axis (source correction, error category, evaluation objective,
    provenance, scope, revision) is either verifiably declared or UNKNOWN.
    Real evidence is always UNKNOWN here: no native test is executed.
    """
    result = {"schema": SCHEMA, "valid": False, "source_correction": UNKNOWN,
              "error_category": UNKNOWN, "evaluation_objective": UNKNOWN,
              "provenance": UNKNOWN, "scope": UNKNOWN, "revision": UNKNOWN,
              "notes": []}
    if type(feedback) is not dict or _oversize(feedback):
        result["notes"].append("INVALID_RECORD")
        return result
    result["source_correction"] = _known_sha(feedback.get("source_correction_sha256"))
    category = feedback.get("error_category")
    if category in ERROR_CATEGORIES:
        result["error_category"] = category
    elif type(category) is str and category:
        result["notes"].append("CATEGORY_NOT_IN_TAXONOMY")
    objective = _known_text(feedback.get("evaluation_objective"))
    result["evaluation_objective"] = objective
    provenance = feedback.get("provenance")
    if (type(provenance) is dict and provenance.get("kind") in PROVENANCE_KINDS
            and _known_text(provenance.get("reference")) != UNKNOWN):
        result["provenance"] = {"kind": provenance["kind"],
                                "reference": provenance["reference"]}
    scope = feedback.get("scope")
    if scope in ADMITTED_SCOPES:
        result["scope"] = scope
    elif scope is not None:
        result["notes"].append("SCOPE_NOT_ADMITTED")
    revision = feedback.get("revision")
    if type(revision) is int and not isinstance(revision, bool) and revision >= 1:
        result["revision"] = revision
    result["valid"] = all(result[k] != UNKNOWN for k in
                          ("source_correction", "error_category", "evaluation_objective",
                           "provenance", "scope", "revision"))
    if not result["valid"]:
        result["notes"].append("AXIS_UNKNOWN")
    return result


def lab_evidence_view(request_id, rights_revision, *, revoked=False, proofs=()):
    """Independent B75-shaped fixture view (source absent, integration UNKNOWN)."""
    if type(request_id) is not str or len(request_id) != 64:
        raise Refusal("LAB_VIEW_REQUEST_ID")
    if type(rights_revision) is not int or isinstance(rights_revision, bool) or rights_revision < 1:
        raise Refusal("LAB_VIEW_REVISION")
    if type(revoked) is not bool:
        raise Refusal("LAB_VIEW_REVOKED")
    view = {"schema": "JARVIS-R08-B75-SHAPED-VIEW-FIXTURE/1", "scope": "FIXTURE_ONLY",
            "request_id": request_id, "rights_revision": rights_revision,
            "revoked": revoked, "proofs": [dict(p) for p in proofs],
            "promotion_allowed": False, "qualification": False}
    return {**view, "view_sha": digest(canonical(view).encode("utf-8"))}


def _valid_run(run):
    return (type(run) is dict
            and _known_text(run.get("task_id")) != UNKNOWN
            and _known_text(run.get("oracle")) != UNKNOWN
            and type(run.get("measure")) is dict)


def _measure_comparable(pre, post, objective):
    for run in (pre, post):
        if not _valid_run(run):
            return "ABSENT_MEASURE"
        measure = run["measure"]
        if not _numeric(measure.get("value")):
            return "ABSENT_MEASURE"
        if _known_text(measure.get("objective")) != objective or objective == UNKNOWN:
            return "ABSENT_MEASURE"
    if pre["measure"].get("measure_id") != post["measure"].get("measure_id"):
        return "MEASURE_ID_MISMATCH"
    if pre["oracle"] != post["oracle"]:
        return "ORACLE_MISMATCH"
    if _known_text(pre.get("scope")) != _known_text(post.get("scope")):
        return "SCOPE_MISMATCH"
    return None


def propose_transfer_evidence(classification, observation):
    """Decide comparability of one later observed improvement.

    Order of checks, each terminating: invalid record, revoked rights,
    unrelated feedback, stale revision, absent measure, unseen task,
    otherwise comparable within the declared scope only. Transfer to unseen
    work always stays UNKNOWN here and needs an independent holdout.
    """
    base = {"schema": SCHEMA, "batch": BATCH, **_guards()}
    if (type(observation) is not dict or _oversize(observation)
            or type(classification) is not dict or "source_correction" not in classification):
        return {**base, "verdict": VERDICT_NOT_DECIDABLE, "reason": "INVALID_RECORD"}
    view = observation.get("evidence_view")
    pre, post = observation.get("pre"), observation.get("post")
    if type(view) is not dict or type(view.get("request_id")) is not str:
        return {**base, "verdict": VERDICT_NOT_DECIDABLE, "reason": "NO_EVIDENCE_VIEW"}
    if view.get("revoked") is True:
        return {**base, "verdict": VERDICT_NOT_DECIDABLE, "reason": "RIGHTS_REVOKED"}
    provenance = classification.get("provenance")
    correction_request = provenance.get("reference") if type(provenance) is dict else None
    if correction_request != observation.get("request_id") or view["request_id"] != observation.get("request_id"):
        return {**base, "verdict": VERDICT_NOT_DECIDABLE, "reason": "UNRELATED_FEEDBACK"}
    revision = classification.get("revision")
    run_revision = observation.get("run_revision")
    if (type(revision) is not int or isinstance(revision, bool) or type(run_revision) is not int
            or isinstance(run_revision, bool) or run_revision < revision
            or view.get("rights_revision") != run_revision):
        return {**base, "verdict": VERDICT_NOT_DECIDABLE, "reason": "STALE_REVISION"}
    objective = classification.get("evaluation_objective", UNKNOWN)
    reason = _measure_comparable(pre, post, objective)
    if reason is not None:
        return {**base, "verdict": VERDICT_NOT_DECIDABLE, "reason": reason}
    result = {**base, "request_id": observation["request_id"],
              "correction_source": classification.get("source_correction", UNKNOWN),
              "evaluation_objective": objective,
              "correction_scope": classification.get("scope", UNKNOWN), "run_revision": run_revision,
              "observed_difference": post["measure"]["value"] - pre["measure"]["value"],
              "model_quality": UNKNOWN, "transfer_to_unseen_task": UNKNOWN}
    if pre["task_id"] != post["task_id"]:
        return {**result, "verdict": VERDICT_HOLDOUT, "reason": "UNSEEN_TASK",
                "comparable": False,
                "note": "improvement on an unseen task is not comparable evidence; an independent holdout is required"}
    return {**result, "verdict": VERDICT_COMPARABLE, "reason": "SAME_TASK_SAME_MEASURE",
            "comparable": True,
            "note": "comparable within the declared scope only; claims beyond it still need an independent holdout"}


def score_candidate(proposal):
    """Bind one proposal to this batch's own scoring identity (distinct from B52)."""
    if type(proposal) is not dict or proposal.get("schema") != SCHEMA:
        raise Refusal("SCORING_SCHEMA")
    verdict = proposal.get("verdict")
    if verdict not in EVIDENCE_CLASSES:
        raise Refusal("SCORING_VERDICT")
    proposal_sha = digest(canonical(proposal).encode("utf-8"))
    record = {"schema": SCORING_SCHEMA, "batch": BATCH, "distinct_from": DISTINCT_FROM,
              "evidence_class": EVIDENCE_CLASSES[verdict], "verdict": verdict,
              "reason": proposal.get("reason"), "proposal_sha256": proposal_sha,
              "transfer_evidence": UNKNOWN, "promotion": "NOT_APPLICABLE",
              "scoring": "ADVISORY_ONLY", "scope": SCOPE}
    return {**record, "scoring_sha256": digest(canonical(record).encode("utf-8"))}


def decide(feedback, observation):
    """Classify, decide comparability and score, deterministically."""
    classification = classify_correction(feedback)
    proposal = propose_transfer_evidence(classification, observation)
    return {"schema": SCHEMA, "batch": BATCH, "classification": classification,
            "proposal": proposal, "scoring": score_candidate(proposal)}
