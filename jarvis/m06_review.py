"""M06 · DEV: quote review for a single profiled D04 attempt.

Inputs are bounded synthetic data, not permissions. The trusted controller
owns the original plan, fresh attempt identity and current() checks. Nothing
here obtains a source, claims a lease, clears a STOP or finishes a task.
"""
from __future__ import annotations

import re

from .core import canonical, digest
from .memory import (DocumentGrant, MAX_DOCUMENT_SEGMENTS, document_page,
                     pinned_document_from_bytes, valid_document_query)
from .model import strict_json


PROFILE = "6e726098a3e71ac40bb0a0cc117217aba70b5b34b7675a9142e007915764c415"
ANCHOR = ("project", "task_id", "request_digest", "objective_version", "owner",
          "generation", "profiled_fence_sha256", "attempt_id")
HANDOFF = set("""status project task_id commit request_digest objective_version
                envelope_sha256 fence_sha256 sources observations effects
                citation clearance_granted task_finish profile_sha256
                compatibility_sha256 profiled_fence_sha256 observed_read_count""".split())
SOURCE = {"path", "blob", "text_sha256", "pages"}
SEARCH = {"request_sha256", "canonical_sha256", "wire_sha256"}


class ReviewError(ValueError):
    """Stable refusals: never export document text or callback errors."""


def _need(ok, code):
    if not ok:
        raise ReviewError(code)


def _sha(value):
    return digest(canonical(value).encode("utf-8"))


def _hex(value):
    return type(value) is str and re.fullmatch("[0-9a-f]{64}", value) is not None


def _same(x, y):
    # No True == 1 or 1.0 == 1 shortcuts.
    return canonical(x) == canonical(y)


def _plan(h, a):
    """Reconstruct M04's plan; the independent M03 fence commits to it.

    A digest copied from the packet alone is not an anchor. Recompute the
    ordered queries, coverage, request ids and both layers of binding.
    """
    _need(type(a) is dict and a.keys() == set(ANCHOR)
          and all(_hex(a[k]) for k in ("task_id", "attempt_id", "request_digest",
                                        "profiled_fence_sha256"))
          and all(type(a[k]) is int and a[k] > 0 for k in ("generation", "objective_version"))
          and a["objective_version"] <= 2**31 - 1
          and type(a["owner"]) is str and 0 < len(a["owner"]) <= 128,
          "M06_ATTEMPT")
    _need(type(h) is dict and h.keys() == HANDOFF
          and h["status"] == "LOCAL_SYNTHETIC_PROJECTION_READY_NOT_CITED_NOT_FINISHED"
          and h["effects"] == "READ_ONLY_FIXTURE"
          and h["citation"] == "NEW_REVIEW_OF_THIS_PROFILED_HANDOFF_REQUIRED"
          and h["clearance_granted"] is False and h["task_finish"] == "NOT_EXECUTED"
          and h["profile_sha256"] == PROFILE and _hex(h["envelope_sha256"])
          and all(_same(a[k], h[k]) for k in ANCHOR if k in h),
          "M06_HANDOFF")
    fence = _sha(dict(id=a["task_id"], project=a["project"], owner=a["owner"],
                      generation=a["generation"], envelope_sha256=h["envelope_sha256"]))
    _need(fence == h["fence_sha256"], "M06_LEASE")
    rows, obs = h["sources"], h["observations"]
    _need(type(rows) is list and 1 <= len(rows) <= 7
          and type(obs) is list and 1 <= len(obs) <= 128
          and type(h["observed_read_count"]) is int and h["observed_read_count"] == len(obs),
          "M06_PLAN_SIZE")
    grant = DocumentGrant(a["project"], h["commit"], tuple((r["path"], r["blob"]) for r in rows))
    pages, manifest, counts = [], [], []
    for row in rows:
        path, n = row["path"], row["pages"]
        _need(type(n) is int and 1 <= n <= MAX_DOCUMENT_SEGMENTS and _hex(row["text_sha256"]),
              "M06_SOURCE")
        pages.extend(dict(path=path, index=i) for i in range(n))
    _need(_same(obs[:len(pages)], pages), "M06_PAGES")
    tail = iter(obs[len(pages):])
    for row in rows:
        path = row["path"]
        if row.get("search_status") == "NOT_REQUESTED":
            _need(row.keys() == SOURCE | {"search_status"}, "M06_UNREQUESTED_WIRE")
            queries = []
        else:
            entry = next(tail, None)
            _need(type(entry) is dict and entry.keys() == {"path", "find_many"}
                  and entry["path"] == path and row.keys() == SOURCE | SEARCH
                  and all(_hex(row[k]) for k in SEARCH), "M06_SEARCH_PLAN")
            queries = entry["find_many"]
            _need(type(queries) is list and 1 <= len(queries) <= 4
                  and all(valid_document_query(q) for q in queries)
                  and len(set(queries)) == len(queries)
                  and _sha(dict(commit=h["commit"], **entry)) == row["request_sha256"],
                  "M06_QUERY")
        manifest.append(dict(path=path, blob_oid=row["blob"], sha256=row["text_sha256"],
                             queries=queries))
        counts.append(dict(path=path, blob_oid=row["blob"], pages=row["pages"],
                           search_observations=int(bool(queries)),
                           search_status="PLANNED" if queries else "NOT_REQUESTED"))
    _need(not list(tail), "M06_EXTRA_OBSERVATIONS")
    plan = dict(status="QUERY_PLAN_COMPATIBLE_ONLY", profile_sha256=PROFILE,
                request_digest=a["request_digest"], envelope_sha256=h["envelope_sha256"],
                project=a["project"], task_id=a["task_id"], commit=grant.commit,
                objective_version=a["objective_version"], sources=manifest,
                authority_granted=False)
    compatibility = _sha(dict(status="FIXTURE_PLAN_WITHIN_M04_BUDGET_NOT_ADMITTED",
                              profile_sha256=PROFILE, plan_sha256=_sha(plan),
                              counts_by_path=counts, observations=len(obs), limit=128,
                              authority_granted=False, task_finish="NOT_EXECUTED",
                              envelope_sha256=h["envelope_sha256"]))
    _need(compatibility == h["compatibility_sha256"]
          and _sha(dict(fence_sha256=fence, compatibility_sha256=compatibility))
          == a["profiled_fence_sha256"], "M06_PROFILED_BINDING")
    return grant, manifest


def _citation(doc, grant, queries, raw, row, guard):
    """Reread independent source bytes; never trust a returned match count."""
    from .hermes_document import document_result, _checked_projection

    path = doc.path
    args = dict(commit=grant.commit, path=path, find_many=queries)
    _need(type(raw) is bytes and len(raw) <= 104857 and digest(raw) == row["wire_sha256"],
          "M06_WIRE")
    result = document_result(grant, args, lambda g, p: doc, guard)
    _need(_checked_projection(grant, args, result).encode("utf-8") == raw
          and _sha(result) == row["canonical_sha256"], "M06_CONTENT")
    if all(not item["matches"] for item in result["searches"]):
        return "NO_LITERAL_MATCH", None

    from tools.m06_l10_native_find_dev import verify_find_many_receipt
    from tools.m06_l10_receipt_dev import quote_context

    pages = [document_page(doc, i) for i in range(max(1, len(doc.segments)))]
    text = "".join(seg.text for seg in doc.segments)
    for item in result["searches"]:
        for match in item["matches"]:
            quote = match["excerpt"].removesuffix("\r")
            if len(quote.split()) < 3 or item["query"] not in quote:
                continue
            try:
                line, _ = quote_context(text, quote)
            except ValueError:
                continue
            if line != match["line"]:
                continue
            citation = verify_find_many_receipt(
                grant, path, queries, item["query"], quote, pages, result,
                lambda g, p: g == grant and p == path and guard())
            _need(citation["scope"] == "BOUND_TEXT_ONLY" and citation["claim_status"] == "UNKNOWN"
                  and citation["authority_granted"] is False
                  and citation["quote_visible_in_verified_excerpt"] is True,
                  "M06_CITATION")
            return "BOUND_TEXT_ONLY", _sha(citation)
    raise ReviewError("M06_NO_UNAMBIGUOUS_QUOTE")


def _receipt(h, a, decisions):
    paths = []
    for row, (status, citation) in zip(h["sources"], decisions, strict=True):
        if row.get("search_status") == "NOT_REQUESTED":
            _need(status == "NOT_REQUESTED" and citation is None, "M06_UNREQUESTED_CITATION")
        else:
            _need((status == "BOUND_TEXT_ONLY" and _hex(citation))
                  or (status == "NO_LITERAL_MATCH" and citation is None), "M06_CITATION_STATE")
        entry = dict(path=row["path"], blob=row["blob"], source_sha256=row["text_sha256"],
                     path_request_sha256=row.get("request_sha256"),
                     raw_wire_sha256=row.get("wire_sha256"), wire_sha256=row.get("canonical_sha256"),
                     citation_sha256=citation, review_status=status)
        entry["profiled_text_sha256"] = _sha(dict(
            attempt_id=a["attempt_id"], profiled_fence_sha256=a["profiled_fence_sha256"],
            compatibility_sha256=h["compatibility_sha256"], **entry))
        paths.append(entry)
    body = dict(a, schema="D04-M06-SERVICE-REVIEW/1", status="DEV_TEXT_REVIEWED",
                subject_commit=h["commit"], envelope_sha256=h["envelope_sha256"],
                profile_sha256=PROFILE, compatibility_sha256=h["compatibility_sha256"],
                fence_sha256=h["fence_sha256"], observations_sha256=_sha(h["observations"]),
                profiled_handoff_sha256=_sha(h), paths=paths,
                all_cited=all(p["review_status"] == "BOUND_TEXT_ONLY" for p in paths),
                authority_granted=False, claim="UNKNOWN", task_finish="NOT_EXECUTED")
    return dict(body, review_sha256=_sha(body))


def review(*, handoff, wires, sources, current, expected):
    """Review M04 metadata, raw wire bytes and pinned source bytes by path.

    current() must recheck the controller's original authorization, source
    revision, lease, attempt and STOP, not simply echo the expected fields.
    The controller must recheck and pin the digest atomically before use.
    """
    try:
        # Keep the original values even if a callback mutates its own inputs.
        a = strict_json(canonical(expected))
        h = strict_json(canonical(handoff))
        grant, manifest = _plan(h, a)
        _need(type(sources) is dict and type(wires) is dict
              and sources.keys() == {r["path"] for r in manifest}
              and wires.keys() == {r["path"] for r in manifest if r["queries"]},
              "M06_PATH_SET")
        sources, wires = sources.copy(), wires.copy()

        def guard():
            try:
                state = current()
            except Exception:
                raise ReviewError("M06_NOT_CURRENT") from None
            _need(type(state) is dict and _same(state, dict(a, active=True, stop=False)),
                  "M06_NOT_CURRENT")
            return True

        decisions = []
        for plan, row in zip(manifest, h["sources"], strict=True):
            guard()
            path = plan["path"]
            doc = pinned_document_from_bytes(grant, path, plan["blob_oid"], sources[path])
            _need(doc.sha256 == plan["sha256"] and max(1, len(doc.segments)) == row["pages"],
                  "M06_PINNED_DOCUMENT")
            if plan["queries"]:
                decisions.append(_citation(doc, grant, plan["queries"], wires[path], row, guard))
            else:
                decisions.append(("NOT_REQUESTED", None))
        result = _receipt(h, a, decisions)
        guard()
        return result
    except ReviewError:
        raise
    except Exception:
        raise ReviewError("M06_REVIEW_UNAVAILABLE") from None


def check_review(receipt, *, handoff, expected_sha256):
    """Check integrity only, using a separately retained controller digest.

    No proof of currency or new authority follows: validate the live attempt
    or reconcile a quarantined copy separately. Never trust a self-sent pin.
    """
    try:
        _need(type(receipt) is dict and _hex(expected_sha256)
              and receipt["review_sha256"] == expected_sha256, "M06_REVIEW_ANCHOR")
        a = {k: receipt[k] for k in ANCHOR}
        _plan(handoff, a)
        paths = receipt["paths"]
        _need(type(paths) is list and len(paths) == len(handoff["sources"]), "M06_REVIEW_PATHS")
        rebuilt = _receipt(handoff, a, [(p["review_status"], p["citation_sha256"]) for p in paths])
        _need(_same(receipt, rebuilt), "M06_RECEIPT_DRIFT")
        return True
    except ReviewError:
        raise
    except Exception:
        raise ReviewError("M06_INVALID_RECEIPT") from None


def check_restored_review(receipt, *, handoff, current):
    """Only compare a quarantined copy with an independent, current anchor.

    current() must resolve the original lineage outside the snapshot, retain
    the strictest applicable STOP, and attest current authority, invalidation
    of the old lease and reconciliation of later effects. This reader cannot
    establish any of those facts itself. In particular it cannot resume work.
    """
    def fresh():
        try:
            row = strict_json(canonical(current()))
        except Exception:
            raise ReviewError("M06_NO_RESTORE_ANCHOR") from None
        _need(type(row) is dict and row.keys() == set(ANCHOR) | {
            "review_sha256", "stop", "authority_current", "lease_invalidated",
            "post_snapshot_effects"}, "M06_NO_RESTORE_ANCHOR")
        _need(row["stop"] is False, "M06_STOP")
        _need(row["authority_current"] is True, "M06_NO_CURRENT_AUTHORITY")
        _need(row["lease_invalidated"] is True, "M06_UNRECONCILED_LEASE")
        _need(row["post_snapshot_effects"] == "RECONCILED", "M06_UNRECONCILED_EFFECTS")
        return row

    before = fresh()
    check_review(receipt, handoff=handoff, expected_sha256=before["review_sha256"])
    _need(all(_same(receipt[k], before[k]) for k in ANCHOR), "M06_RESTORE_LINEAGE")
    _need(_same(fresh(), before), "M06_RESTORE_DRIFT")
    return dict(status="DEV_ARCHIVE_MATCH_ONLY", resume_allowed=False,
                replay_allowed=False, authority_granted=False)
