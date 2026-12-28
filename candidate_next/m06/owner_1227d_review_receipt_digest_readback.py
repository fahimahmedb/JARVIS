"""DEV candidate (M06 · OWNER-20261227-D): review-receipt digest readback.

Reading the review status bound to a receipt fingerprint. This candidate
builds one purely local, deterministic, synthetic representation that the
versioned ``jarvis.m06_review.check_review`` accepts, and a readback that
restitutes the exact identity of that receipt (``review_sha256``) together
with its separately retained expected reference.

Reuse, not reinvention: the fixture binding digests are computed with the
versioned binding function, the constructed (anchor, handoff) pair is
self-validated through the versioned ``_plan``, and the receipt is produced
by the versioned ``_receipt``. The readback calls the versioned
``check_review`` unchanged. If the versioned contract drifts, this candidate
fails loudly instead of silently diverging.

This is not a review and never claims one: no source is fetched, no wire is
reread, no citation is verified, no lease or STOP is checked, no authority is
granted, and every per-path status stays honest (``NO_LITERAL_MATCH`` /
``NOT_REQUESTED``, never ``BOUND_TEXT_ONLY``). A positive readback means only
"the retained reference matches this integrity-checkable local DEV
representation". Currency, authority and any real-review claims remain out of
scope, exactly as the versioned docstring requires.

Scope: isolated DEV candidate component (candidate_next/m06). Consumer: M06
controller digest bookkeeping. No production, no network, no user data, no
qualification, no deployment.
"""
from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

# Reuse the actual versioned contracts; bootstrap only when run from a
# discovery root that does not already expose the package.
for _parent in Path(__file__).resolve().parents:
    if (_parent / "jarvis" / "m06_review.py").is_file():
        if str(_parent) not in sys.path:
            sys.path.insert(0, str(_parent))
        break

from jarvis import m06_review
from jarvis.core import canonical, digest

check_review = m06_review.check_review
ReviewError = m06_review.ReviewError

# Same binding the versioned module uses for every plan/receipt digest.
_sha = m06_review._sha

# Contract literals mirrored from jarvis/m06_review.py::_plan; the builder
# self-validates through _plan, so any drift fails at construction.
_PLAN_STATUS = "QUERY_PLAN_COMPATIBLE_ONLY"
_COMPAT_STATUS = "FIXTURE_PLAN_WITHIN_M04_BUDGET_NOT_ADMITTED"
_HANDOFF_STATUS = "LOCAL_SYNTHETIC_PROJECTION_READY_NOT_CITED_NOT_FINISHED"
_EFFECTS = "READ_ONLY_FIXTURE"
_CITATION = "NEW_REVIEW_OF_THIS_PROFILED_HANDOFF_REQUIRED"
_NOT_EXECUTED = "NOT_EXECUTED"
_OBSERVATION_LIMIT = 128
_READBACK_SCOPE = "DEV_LOCAL_READBACK_NOT_A_REVIEW"
_SHA64 = re.compile(r"[0-9a-f]{64}")

_PROJECT = "m06-readback-fixture"
_OWNER = "m06-dev-owner"


def _lit(label: str) -> str:
    """Deterministic synthetic 64-hex identity, clearly labelled as local."""
    return digest(b"OWNER-20261227-D/M06/DEV-LOCAL/" + label.encode("utf-8"))


def _blob_oid(data: bytes) -> str:
    """Git blob identity of the synthetic bytes, as memory.pinned_document expects."""
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\x00" + data).hexdigest()


def build_local_projection():
    """Return (anchor, handoff): a two-source DEV projection satisfying _plan.

    Row 1 requests a search plan; row 2 is NOT_REQUESTED. Wire and canonical
    digests are bound to explicitly labelled placeholder bytes: this fixture
    never pretends a wire was captured.
    """
    task_id, attempt_id = _lit("task"), _lit("attempt")
    request_digest, envelope = _lit("request"), _lit("envelope")
    generation, objective_version = 1, 1
    commit = _lit("commit")[:40]

    planned_text = b"readback anchor line\nsecond planned line\n"
    quiet_text = b"quiet source line\n"
    search_entry = dict(path="src/alpha.txt", find_many=["readback anchor"])
    planned = dict(
        path="src/alpha.txt", blob=_blob_oid(planned_text),
        text_sha256=digest(planned_text), pages=1,
        request_sha256=_sha(dict(commit=commit, **search_entry)),
        canonical_sha256=_sha(dict(placeholder="DEV_LOCAL_CANONICAL_NOT_A_CAPTURE",
                                   path="src/alpha.txt")),
        wire_sha256=_sha(dict(placeholder="DEV_LOCAL_WIRE_NOT_A_CAPTURE",
                              path="src/alpha.txt")),
    )
    quiet = dict(
        path="src/beta.txt", blob=_blob_oid(quiet_text),
        text_sha256=digest(quiet_text), pages=1, search_status="NOT_REQUESTED",
    )
    observations = [dict(path=row["path"], index=0) for row in (planned, quiet)]
    observations.append(search_entry)

    fence = _sha(dict(id=task_id, project=_PROJECT, owner=_OWNER,
                      generation=generation, envelope_sha256=envelope))
    manifest = [
        dict(path=planned["path"], blob_oid=planned["blob"],
             sha256=planned["text_sha256"], queries=search_entry["find_many"]),
        dict(path=quiet["path"], blob_oid=quiet["blob"],
             sha256=quiet["text_sha256"], queries=[]),
    ]
    counts = [
        dict(path=planned["path"], blob_oid=planned["blob"], pages=planned["pages"],
             search_observations=1, search_status="PLANNED"),
        dict(path=quiet["path"], blob_oid=quiet["blob"], pages=quiet["pages"],
             search_observations=0, search_status="NOT_REQUESTED"),
    ]
    plan = dict(status=_PLAN_STATUS, profile_sha256=m06_review.PROFILE,
                request_digest=request_digest, envelope_sha256=envelope,
                project=_PROJECT, task_id=task_id, commit=commit,
                objective_version=objective_version, sources=manifest,
                authority_granted=False)
    compatibility = _sha(dict(status=_COMPAT_STATUS, profile_sha256=m06_review.PROFILE,
                              plan_sha256=_sha(plan), counts_by_path=counts,
                              observations=len(observations), limit=_OBSERVATION_LIMIT,
                              authority_granted=False, task_finish=_NOT_EXECUTED,
                              envelope_sha256=envelope))
    profiled_fence = _sha(dict(fence_sha256=fence, compatibility_sha256=compatibility))

    handoff = dict(
        status=_HANDOFF_STATUS, project=_PROJECT, task_id=task_id, commit=commit,
        request_digest=request_digest, objective_version=objective_version,
        envelope_sha256=envelope, fence_sha256=fence, sources=[planned, quiet],
        observations=observations, effects=_EFFECTS, citation=_CITATION,
        clearance_granted=False, task_finish=_NOT_EXECUTED,
        profile_sha256=m06_review.PROFILE, compatibility_sha256=compatibility,
        profiled_fence_sha256=profiled_fence,
        observed_read_count=len(observations),
    )
    # owner and generation live only in the anchor: the versioned HANDOFF
    # schema (jarvis/m06_review.py) excludes both from the handoff itself.
    anchor = dict(project=_PROJECT, task_id=task_id, request_digest=request_digest,
                  objective_version=objective_version, owner=_OWNER,
                  generation=generation, profiled_fence_sha256=profiled_fence,
                  attempt_id=attempt_id)
    # Self-check against the versioned reconstruction before anything ships.
    m06_review._plan(handoff, anchor)
    return anchor, handoff


def build_local_receipt():
    """One deterministic check_review-compatible receipt for the DEV fixture.

    Decisions stay honest for a projection with no reread bytes: the planned
    path reports NO_LITERAL_MATCH (no citation is asserted) and the
    unrequested path reports NOT_REQUESTED. The receipt is produced by the
    versioned _receipt, so check_review's rebuild matches it exactly.
    """
    anchor, handoff = build_local_projection()
    receipt = m06_review._receipt(handoff, anchor,
                                  [("NO_LITERAL_MATCH", None), ("NOT_REQUESTED", None)])
    return dict(anchor=anchor, handoff=handoff, receipt=receipt,
                expected_sha256=receipt["review_sha256"])


def _observed_digest(receipt):
    if type(receipt) is dict:
        value = receipt.get("review_sha256")
        if type(value) is str and _SHA64.fullmatch(value):
            return value
    return None


def read_review_identity(receipt, handoff, expected_sha256):
    """Read back the receipt identity against a separately retained reference.

    Positive only when the versioned check_review accepts this exact receipt
    and handoff under this exact 64-hex reference. A missing, malformed or
    different reference, or any integrity drift, never yields a positive
    status, and no outcome ever asserts currency, authority or a real review.
    """
    base = dict(scope=_READBACK_SCOPE, positive=False, real_review_claimed=False,
                authority_granted=False, check_code=None)
    if expected_sha256 is None or expected_sha256 == "":
        return dict(base, reason="EXPECTED_REFERENCE_MISSING",
                    review_sha256=_observed_digest(receipt), expected_sha256=None)
    if type(expected_sha256) is not str or not _SHA64.fullmatch(expected_sha256):
        return dict(base, reason="EXPECTED_REFERENCE_INVALID",
                    review_sha256=_observed_digest(receipt), expected_sha256=None)
    try:
        check_review(receipt, handoff=handoff, expected_sha256=expected_sha256)
    except ReviewError as exc:
        code = str(exc)
        if code == "M06_REVIEW_ANCHOR" and _observed_digest(receipt) is not None:
            reason = "EXPECTED_REFERENCE_DIFFERENT"
        else:
            reason = "CHECK_REFUSED"
        return dict(base, reason=reason, check_code=code,
                    review_sha256=_observed_digest(receipt),
                    expected_sha256=expected_sha256)
    return dict(
        base, positive=True, reason=None, check_code="PASSED",
        review_sha256=receipt["review_sha256"], expected_sha256=expected_sha256,
        identity_match=receipt["review_sha256"] == expected_sha256,
        schema=receipt["schema"], schema_status=receipt["status"],
        review_status=receipt["status"], all_cited=receipt["all_cited"],
        claim=receipt["claim"], task_finish=receipt["task_finish"],
        identity=dict(project=receipt["project"], task_id=receipt["task_id"],
                      attempt_id=receipt["attempt_id"], generation=receipt["generation"],
                      envelope_sha256=receipt["envelope_sha256"],
                      compatibility_sha256=receipt["compatibility_sha256"],
                      profiled_fence_sha256=receipt["profiled_fence_sha256"],
                      profiled_handoff_sha256=receipt["profiled_handoff_sha256"],
                      subject_commit=receipt["subject_commit"]),
        paths=[dict(path=p["path"], review_status=p["review_status"],
                    citation_sha256=p["citation_sha256"]) for p in receipt["paths"]],
    )
