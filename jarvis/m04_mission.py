"""D04 DEV: consume one existing profiled M03 binding, never claim or finish.

The trusted controller supplies Authorization, Bound, its separately read event
digest and a pinned local reader. A packet is transport, not proof of authority.
No registry, model, network, durable store or live-project entry here.
"""
from __future__ import annotations

from copy import deepcopy

from .core import Refusal, canonical, digest
from .hermes_document import _checked_projection, _request, document_result
from .memory import (DocumentGrant, HEX64, MAX_DOCUMENT_SEGMENTS, document_matches,
                     pinned_document_from_bytes, verify_document_pages)
from .model import strict_json

PROFILE = {
    "profile": "D04-FIND-MANY-4/1",
    "request_context": "D04-v1 fixture only",
    "m04_projection_blob": "0fb21b03a364f84774ef4c25f3697fefb11547b9",
    "m06_citation_blob": "b378c99e4814f1982f9f681756fd27730f98653a",
    "max_queries_per_source": 4,
    "query_groups_per_source": 1,
    "empty_query_status": "NOT_REQUESTED",
    "mandatory_complete_pages_before_searches": True,
    "max_observations": 128,
    "observation_unit": "one local M04 page or FIND_MANY projection, not HTTP GETs",
}
PROFILE_SHA = "6e726098a3e71ac40bb0a0cc117217aba70b5b34b7675a9142e007915764c415"
_PENDING = "LOCAL_SYNTHETIC_PROJECTION_READY_NOT_CITED_NOT_FINISHED"
_NEEDS_REVIEW = "NEW_REVIEW_OF_THIS_PROFILED_HANDOFF_REQUIRED"
_FIELDS = ("status project task_id commit request_digest objective_version envelope_sha256 "
           "fence_sha256 sources observations effects citation clearance_granted task_finish "
           "profile_sha256 compatibility_sha256 profiled_fence_sha256 observed_read_count")
_DIGESTS = "task_id request_digest envelope_sha256 fence_sha256 compatibility_sha256 profiled_fence_sha256"


def _need(ok, code):
    if not ok:
        raise Refusal(code)


def _keys(row, fields):
    return type(row) is dict and row.keys() == set(fields.split())


def _hash(obj):
    return digest(canonical(obj).encode("utf-8"))


def _check_profile():
    _need(_hash(PROFILE) == PROFILE_SHA, "M04_PROFILE_CHANGED")


def _adapter():
    # The unmodified mono-source controller is not a fallback for this contract.
    try:
        from . import document_bundle_fixture
    except ImportError:
        raise Refusal("M04_PROFILED_CONTROLLER_REQUIRED") from None
    return document_bundle_fixture


def _plan(authorization, project, task_id):
    _check_profile()
    adapter = _adapter()
    _need(type(authorization) is adapter.Authorization, "M04_CONTROLLER_AUTHORIZATION_REQUIRED")
    env, grant, specs = adapter.verify_description(
        authorization, project=project, task_id=task_id)
    sources = []
    for spec in specs:
        queries = list(spec.queries)
        _need(len(queries) <= PROFILE["max_queries_per_source"], "M04_QUERY_PROFILE_UNSUPPORTED")
        if queries:
            _request(grant, dict(path=spec.path, commit=grant.commit, find_many=queries))
        sources.append(dict(path=spec.path, blob_oid=spec.blob_oid, sha256=spec.sha256, queries=queries))
    plan = dict(status="QUERY_PLAN_COMPATIBLE_ONLY", profile_sha256=PROFILE_SHA,
                request_digest=env["request_digest"], envelope_sha256=digest(authorization.envelope),
                project=project, task_id=task_id, commit=grant.commit,
                objective_version=env["objective_version"], sources=sources, authority_granted=False)
    return plan, grant, specs


def query_plan(authorization, *, project, task_id):
    """Check all requested operations before the controller obtains a lease."""
    return _plan(authorization, project, task_id)[0]


def _compatibility(plan, counts):
    rows = []
    total = 0
    for source, pages in zip(plan["sources"], counts, strict=True):
        _need(type(pages) is int and 1 <= pages <= MAX_DOCUMENT_SEGMENTS, "M04_PAGE_COUNT")
        searches = bool(source["queries"])
        total += pages + int(searches)
        rows.append(dict(path=source["path"], blob_oid=source["blob_oid"], pages=pages,
                         search_observations=int(searches),
                         search_status="PLANNED" if searches else "NOT_REQUESTED"))
    _need(total <= PROFILE["max_observations"], "M04_OBSERVATION_PLAN_EXCEEDS_BUDGET")
    return dict(status="FIXTURE_PLAN_WITHIN_M04_BUDGET_NOT_ADMITTED",
                plan_sha256=_hash(plan), profile_sha256=PROFILE_SHA,
                counts_by_path=rows, observations=total, limit=PROFILE["max_observations"],
                authority_granted=False, task_finish="NOT_EXECUTED")


def observation_plan(prior, authorization, *, project, task_id, verified_source_bytes):
    """Count actual UTF-8 page cuts on the controller's already pinned data."""
    plan, grant, specs = _plan(authorization, project, task_id)
    _need(canonical(prior) == canonical(plan), "M04_PRECLAIM_PLAN_CHANGED")
    _need(type(verified_source_bytes) is dict and
          list(verified_source_bytes) == [s.path for s in specs], "M04_PRECLAIM_COVERAGE_MISSING")
    counts = []
    for spec in specs:
        raw = verified_source_bytes[spec.path]
        _need(type(raw) is bytes and digest(raw) == spec.sha256, "M04_PRECLAIM_SOURCE_BYTES")
        doc = pinned_document_from_bytes(grant, spec.path, spec.blob_oid, raw)
        counts.append(max(1, len(doc.segments)))
    return _compatibility(plan, counts)


def _fence(lease_hash, proof_hash):
    return _hash(dict(fence_sha256=lease_hash, compatibility_sha256=proof_hash))


def _binding(bound, authorization, project, task_id, expected):
    _need(type(bound) is _adapter().Bound, "M04_PROFILED_CONTROLLER_REQUIRED")
    state = bound.describe()  # rechecks STOP, lease, request, HEAD, root provenance and event
    plan, grant, specs = _plan(authorization, project, task_id)
    _need(state["sources"] == specs and state["objective_version"] == plan["objective_version"]
          and state["envelope_sha256"] == plan["envelope_sha256"], "M04_AUTHORITY_MISMATCH")
    actual = state.get("compatibility")
    _need(type(actual) is dict and type(actual.get("counts_by_path")) is list
          and len(actual["counts_by_path"]) == len(specs), "M04_PROFILED_HANDOFF_REQUIRED")
    counts = [row.get("pages") if type(row) is dict else None for row in actual["counts_by_path"]]
    proof = dict(_compatibility(plan, counts), envelope_sha256=plan["envelope_sha256"])
    _need(canonical(proof) == canonical(actual), "M04_PROFILED_COMPATIBILITY_INVALID")
    proof_hash = _hash(proof)
    lease_hash = state["fence_sha256"]
    _need(type(expected) is str and
          _fence(lease_hash, proof_hash) == state.get("profiled_fence_sha256") == expected,
          "M04_PROFILED_FENCE_MISMATCH")
    return plan, grant, specs, counts, lease_hash, proof_hash


def _schedule(specs, counts):
    return ([dict(path=s.path, index=i)
             for s, n in zip(specs, counts, strict=True) for i in range(n)]
            + [dict(path=s.path, find_many=list(s.queries)) for s in specs if s.queries])


def consume_profiled(bound, authorization, *, project, task_id, expected_profiled_fence, reader):
    """Read the exact ordered plan once. A failed transfer never triggers a retry."""
    args = (bound, authorization, project, task_id, expected_profiled_fence)
    plan, grant, specs, counts, lease_hash, proof_hash = _binding(*args)
    _need(callable(reader), "M04_READER_REQUIRED")
    from .core import LeaseScope
    actual, (lease, running) = bound.adapter_inputs()  # single use, M03 owns the guard
    scope = getattr(running, "__self__", None)
    _need(actual == grant and type(scope) is LeaseScope
          and getattr(running, "__func__", None) is LeaseScope.is_running
          and scope.task_id == lease["id"] == task_id and scope.project == lease["project"] == project
          and scope._owner == lease["owner"] and scope._generation == lease["generation"]
          and _hash(dict(id=task_id, project=project, owner=lease["owner"],
                         generation=lease["generation"], envelope_sha256=plan["envelope_sha256"]))
          == lease_hash, "M04_LEASE_IDENTITY")
    schedule = _schedule(specs, counts)
    observed = []

    def current():
        bound.assert_current()
        return True

    def observe():
        action = schedule[len(observed)]
        request = dict(commit=grant.commit, **action)
        response = document_result(grant, request, reader, current)
        wire = _checked_projection(grant, request, response)
        bound.assert_current()
        observed.append(action)
        return response, wire

    docs = {}
    for spec, count in zip(specs, counts, strict=True):
        pages = [observe()[0] for _ in range(count)]
        doc = verify_document_pages(grant, spec.path, pages)
        _need(doc.sha256 == spec.sha256, "M04_VERIFIED_SOURCE_DIFFERS")
        docs[spec.path] = doc

    sources, wires = [], {}
    for spec, count in zip(specs, counts, strict=True):
        doc = docs[spec.path]
        row = dict(path=spec.path, blob=spec.blob_oid, text_sha256=doc.sha256, pages=count)
        if spec.queries:
            search, wire = observe()
            _need(search["source_sha256"] == doc.sha256 and
                  canonical(search["searches"]) == canonical(
                      [document_matches(doc, q, 3) for q in spec.queries]),
                  "M04_PROJECTION_NOT_VERIFIED_FROM_PAGES")
            row.update(request_sha256=_hash(dict(path=spec.path, commit=grant.commit,
                                                  find_many=list(spec.queries))),
                       canonical_sha256=_hash(search), wire_sha256=digest(wire.encode("utf-8")))
            wires[spec.path] = wire
        else:
            row["search_status"] = "NOT_REQUESTED"
        sources.append(row)
    _need(len(observed) == len(schedule) and _binding(*args)[-1] == proof_hash,
          "M04_DOCUMENT_HANDOFF_DRIFT")
    return dict(status=_PENDING, project=project, task_id=task_id, commit=grant.commit,
                request_digest=plan["request_digest"], objective_version=plan["objective_version"],
                envelope_sha256=plan["envelope_sha256"], fence_sha256=lease_hash, sources=sources,
                observations=observed, effects="READ_ONLY_FIXTURE", citation=_NEEDS_REVIEW,
                clearance_granted=False, task_finish="NOT_EXECUTED", wires=wires,
                profile_sha256=PROFILE_SHA, compatibility_sha256=proof_hash,
                profiled_fence_sha256=expected_profiled_fence, observed_read_count=len(observed))


def review_inputs(packet):
    """Detach M06 input from the producer; structural checks never replace review.

    The caller must pass M06 the independently held source bytes, attempt and
    fresh authority too. Retain the original compact UTF-8, not canonical JSON.
    """
    _check_profile()
    _need(_keys(packet, _FIELDS + " wires") and packet["status"] == _PENDING
          and packet["profile_sha256"] == PROFILE_SHA and packet["citation"] == _NEEDS_REVIEW
          and packet["effects"] == "READ_ONLY_FIXTURE" and packet["clearance_granted"] is False
          and packet["task_finish"] == "NOT_EXECUTED" and type(packet["objective_version"]) is int
          and 0 < packet["objective_version"] <= 2**31 - 1
          and all(type(packet[k]) is str and HEX64.fullmatch(packet[k]) for k in _DIGESTS.split())
          and _fence(packet["fence_sha256"], packet["compatibility_sha256"])
          == packet["profiled_fence_sha256"], "M04_PACKET_IDENTITY")
    rows, raws = packet["sources"], packet["wires"]
    _need(type(rows) is list and 1 <= len(rows) <= 7 and type(raws) is dict
          and type(packet["observations"]) is list and type(packet["observed_read_count"]) is int
          and 0 < packet["observed_read_count"] == len(packet["observations"]) <= 128,
          "M04_PACKET_RANGE")
    _need(all(type(r) is dict and {"path", "blob", "text_sha256", "pages"} <= r.keys()
              and type(r["text_sha256"]) is str and HEX64.fullmatch(r["text_sha256"])
              and type(r["pages"]) is int and 1 <= r["pages"] <= MAX_DOCUMENT_SEGMENTS for r in rows),
          "M04_PACKET_SOURCES")
    grant = DocumentGrant(packet["project"], packet["commit"], tuple((r["path"], r["blob"]) for r in rows))
    pages, searches, wires = [], [], {}
    for row in rows:
        path = row["path"]
        pages.extend(dict(path=path, index=i) for i in range(row["pages"]))
        if _keys(row, "path blob text_sha256 pages search_status"):
            _need(row["search_status"] == "NOT_REQUESTED" and path not in raws,
                  "M04_UNREQUESTED_PROJECTION")
            continue
        _need(_keys(row, "path blob text_sha256 pages request_sha256 canonical_sha256 wire_sha256"),
              "M04_WIRE_METADATA")
        raw = raws.get(path)
        _need(type(raw) is str and 0 < len(raw) <= 104857, "M04_WIRE_REQUIRED")
        wire = raw.encode("utf-8")
        _need(digest(wire) == row["wire_sha256"], "M04_WIRE_MISMATCH")
        result = strict_json(raw)
        _need(type(result) is dict and type(result.get("searches")) is list
              and all(type(q) is dict and "query" in q for q in result["searches"]),
              "M04_WIRE_SHAPE")
        operation = dict(path=path, find_many=[q["query"] for q in result["searches"]])
        request = dict(commit=grant.commit, **operation)
        _need(_checked_projection(grant, request, result) == raw
              and result["source_sha256"] == row["text_sha256"]
              and max(1, result["segment_count"]) == row["pages"]
              and _hash(result) == row["canonical_sha256"]
              and _hash(request) == row["request_sha256"], "M04_WIRE_CONTEXT")
        searches.append(operation)
        wires[path] = wire
    _need(raws.keys() == wires.keys() and canonical(pages + searches) == canonical(packet["observations"]),
          "M04_OPERATION_ORDER")
    return deepcopy({k: v for k, v in packet.items() if k != "wires"}), wires


def select_current_projection(packet, bound, authorization, *, selection, expected_profiled_fence):
    """Choose one unmodified preview under a still-current binding, not a task status."""
    _need(_keys(selection, "project task_id commit path profiled_fence_sha256")
          and type(selection["path"]) is str and bool(selection["path"])
          and selection["profiled_fence_sha256"] == expected_profiled_fence,
          "M04_EXPLICIT_PROFILED_PATH_REQUIRED")
    plan, _, specs, counts, lease_hash, proof_hash = _binding(
        bound, authorization, selection["project"], selection["task_id"], expected_profiled_fence)
    handoff, wires = review_inputs(packet)
    path = selection["path"]
    _need(selection["commit"] == plan["commit"] and handoff["fence_sha256"] == lease_hash
          and handoff["compatibility_sha256"] == proof_hash
          and handoff["profiled_fence_sha256"] == expected_profiled_fence
          and all(handoff[k] == plan[k] for k in ("project", "task_id", "commit", "request_digest",
                                                  "objective_version", "envelope_sha256"))
          and canonical(handoff["observations"]) == canonical(_schedule(specs, counts))
          and [(r["path"], r["blob"], r["text_sha256"]) for r in handoff["sources"]]
          == [(s.path, s.blob_oid, s.sha256) for s in specs], "M04_PROJECTION_SUBJECT")
    _need(any(s.path == path for s in specs), "M04_SELECTION_OUT_OF_SCOPE")
    raw = wires[path].decode("utf-8") if path in wires else None
    bound.assert_current()
    return dict(status="NOT_REQUESTED" if raw is None else "ONE_LOCAL_FIXTURE_PROJECTION",
                path=path, projection=raw, profiled_fence_sha256=expected_profiled_fence,
                task_finish="NOT_EXECUTED", authority_granted=False)
