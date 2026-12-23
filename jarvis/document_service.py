"""Controller-owned, fresh-Store-only D04 service for synthetic Git fixtures.

This is NOT a credential verifier or a dispatch route for live data. The caller
must supply a separately pinned order and a trusted, local resolver. M04 reads
the selected bytes, M06 checks them and M05 materializes one preview. Only
the Store's pre-existing sha256/line_count fixture can reach DONE_VERIFIED.
"""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import time

from . import dashboard, m04_findings, m04_mission as m04, m06_review as m06
from .core import (
    _D04_ATTEMPT, _D04_BOUND, _D04_LOCAL, _D04_QUEUED, _D04_RENDER, _D04_REVIEW, Refusal,
    _D04_ROW_INTENT, canonical, digest,
)
from .document_bundle_fixture import (
    D04_PROFILE_SHA256, current, encoded, hex_value, need, oid,
    prepare_profiled_fixture_document_bundle, verify_description,
)
from .document_observation_budget import ObservationAllowance
from .memory import HEX64
from .model import strict_json


@dataclass(frozen=True)
class FixtureMission:
    """Control-plane input only. Never accept this object from agent arguments."""
    project: str
    task_id: str
    selected_path: str
    objective_version: int
    request_digest: str
    envelope_sha256: str
    resolve: object
    minimum_contents: int | None = None
    compare_all: bool = False
    observation_allowance: ObservationAllowance | None = None
    require_queued: bool = False


def _check_profile():
    root = Path(__file__).resolve().parents[1]
    need(digest(encoded(m04.PROFILE)) == D04_PROFILE_SHA256, "D04_PROFILE_CHANGED")
    from . import hermes_document
    from tools import m06_l10_native_find_dev as native
    need(m04.document_result is hermes_document.document_result
         and m04._checked_projection is hermes_document._checked_projection,
         "D04_PROFILE_PROJECTION_CHANGED")
    for path, key, module, functions in (
        ("jarvis/hermes_document.py", "m04_projection_blob", hermes_document,
         (m04.document_result, m04._checked_projection)),
        ("tools/m06_l10_native_find_dev.py", "m06_citation_blob", native,
         (native.verify_find_many_receipt,)),
    ):
        file = root / path
        need(not file.is_symlink() and file.is_file() and Path(module.__file__).resolve() == file
             and all(getattr(f, "__code__", None) and Path(f.__code__.co_filename).resolve() == file
                     for f in functions)
             and oid(file.read_bytes()) == m04.PROFILE[key], "D04_PROFILE_DEPENDENCY_CHANGED")


def _hash(value):
    return digest(encoded(value))


def _queue_sha(project, task_id, objective_version, request_digest, envelope_sha256,
               selected_path, minimum_contents, compare_all):
    # This digest binds the preclaim task to one controller order. It grants no
    # authority and never substitutes for the subsequent live resolver.
    return _hash(["D04-DEV-QUEUE/1", project, task_id, objective_version, request_digest,
                  envelope_sha256, selected_path, minimum_contents, compare_all])


def fixture_order_queue_sha(mission):
    need(type(mission) is FixtureMission, "D04_QUEUE_ROUTE_INVALID")
    return _queue_sha(mission.project, mission.task_id, mission.objective_version,
                      mission.request_digest, mission.envelope_sha256, mission.selected_path,
                      mission.minimum_contents, mission.compare_all)


def _event(store, task, kind):
    records = store.db.execute("SELECT seq,detail FROM events WHERE task_id=? AND kind=?",
                               (task, kind)).fetchall()
    need(len(records) == 1, "D04_EVENT_CARDINALITY")
    raw = records[0]["detail"]
    value = strict_json(raw)
    need(type(value) is dict and canonical(value) == raw, "D04_EVENT_ENCODING")
    return records[0]["seq"], value


def _anchored_review(row):
    receipt = row["review"]
    expected = row["expected"]
    need(receipt["status"] == "DEV_TEXT_REVIEWED"
         and receipt["authority_granted"] is False and receipt["claim"] == "UNKNOWN"
         and receipt["task_finish"] == "NOT_EXECUTED", "D04_REVIEW_NOT_COMPLETE")
    need(m06.check_review(receipt, handoff=row["handoff"],
                          expected_sha256=row["review_sha256"]) is True, "D04_REVIEW_INVALID")
    need(_hash({k: v for k, v in receipt.items() if k != "review_sha256"}) == row["review_sha256"],
         "D04_REVIEW_DIGEST")
    need(canonical({k: receipt[k] for k in m06.ANCHOR}) == canonical(expected), "D04_REVIEW_WRONG_ATTEMPT")


def _review_matches(row):
    _anchored_review(row)
    need(row["review"]["all_cited"] is True, "D04_REVIEW_NOT_COMPLETE")


_NEGATIVE_EVENT = "D04_LITERAL_ABSENCE_REVIEWED"
_NEGATIVE_REASON = "D04_LITERAL_ABSENCE_REVIEWED_NO_FINISH"
_NEGATIVE_SCHEMA = "JARVIS-M03-D04-LITERAL-ABSENCE/1"


def _negative_report(reviewed, wires, *, origin, queue_contract):
    """Distinguish a covered negative from missing or unquoted evidence."""
    _anchored_review(reviewed)
    r, h = reviewed["review"], reviewed["handoff"]
    paths = r["paths"]
    need(r["all_cited"] is False and type(paths) is list and paths
         and {p["path"] for p in paths} == wires.keys(), "D04_NEGATIVE_COVERAGE")
    scopes, terms = [], 0
    for p in paths:
        raw = wires[p["path"]]
        need(p["review_status"] == "NO_LITERAL_MATCH" and p["citation_sha256"] is None
             and digest(raw) == p["raw_wire_sha256"], "D04_NEGATIVE_WIRE")
        w = strict_json(raw.decode("utf-8"))
        searches = w["searches"]
        need(w["commit"] == h["commit"] and w["path"] == p["path"]
             and w["source_blob"] == p["blob"] and w["source_sha256"] == p["source_sha256"]
             and w["controller_coverage"] == "COMPLETE_VERIFIED"
             and _hash(w) == p["wire_sha256"] and type(searches) is list and searches
             and all(v["matches"] == [] and type(v["matching_lines"]) is int and v["matching_lines"] == 0
                     and v["omitted"] == v["shown"] == 0 for v in searches), "D04_NEGATIVE_NOT_EMPTY")
        terms += len(searches)
        # Keep the exact covered request/source/wire identity without revealing
        # names, literal terms, excerpts, or implementation arguments.
        scopes.append({k: p[k] for k in ("blob", "source_sha256", "path_request_sha256",
                                         "raw_wire_sha256", "profiled_text_sha256")})
    body = dict(schema=_NEGATIVE_SCHEMA, status="DEV_REQUESTED_LITERALS_ABSENT",
                task_id=r["task_id"], project=r["project"], source_commit=h["commit"], attempt_id=r["attempt_id"],
                generation=r["generation"], request_digest=r["request_digest"],
                objective_version=r["objective_version"], envelope_sha256=r["envelope_sha256"],
                profiled_fence_sha256=r["profiled_fence_sha256"], review_sha256=r["review_sha256"],
                observations_sha256=r["observations_sha256"], scope_sha256=_hash(scopes),
                origin_sha256=_hash(origin), queue_contract_sha256=queue_contract,
                paths=len(paths), literals_checked=terms, matched_lines=0,
                authority_granted=False, citations=0, task_finish="NOT_EXECUTED", live_mission_finish="NOT_EXECUTED",
                semantic_claim="UNKNOWN", no_retry=True)
    return dict(body, report_sha256=_hash(body))


def read_negative_observation(store, task_id, *, expected_report_sha256):
    """Read an expurgated historical result with an independent controller pin.

    It is not a successful Store receipt, authority, freshness, or release of
    the current attempt. The caller does the ordinary live release checks.
    """
    need(hex_value(HEX64, expected_report_sha256), "D04_NEGATIVE_EXTERNAL_PIN_REQUIRED")
    store._scope_file_guard()
    store.db.execute("BEGIN")
    try:
        row = store.db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        need(row is not None and row["status"] == "BLOCK" and row["reason"] == _NEGATIVE_REASON
             and row["generation"] == row["attempts"] == 1
             and row["owner"] is None and row["lease_until"] is None
             and store.db.execute("SELECT 1 FROM receipts WHERE task_id=?", (task_id,)).fetchone() is None,
             "D04_NEGATIVE_NOT_TERMINAL")
        order = [_event(store,task_id,kind) for kind in (_D04_ATTEMPT,_D04_BOUND,_NEGATIVE_EVENT,"BLOCK")]
        need([seq for seq,_ in order] == sorted(seq for seq,_ in order), "D04_NEGATIVE_EVENT_ORDER")
        intent,binding,wrapped,terminal = (v for _,v in order)
        need(type(wrapped) is dict and wrapped.keys()=={"result"}, "D04_NEGATIVE_EVENT_ENCODING")
        result = wrapped["result"]
        origin = store.provenance(task_id)
        queued = store._fixture_queue_contract(row)
        need(type(origin) is dict and origin.get("commit") == result["source_commit"]
             and origin.get("source_sha") == row["source_sha"] and _hash(origin) == result["origin_sha256"]
             and queued == result["queue_contract_sha256"], "D04_NEGATIVE_ORIGIN_MISMATCH")
        need(result["schema"] == _NEGATIVE_SCHEMA and result["status"] == "DEV_REQUESTED_LITERALS_ABSENT"
             and result["task_id"] == task_id == binding["id"]
             and result["project"] == row["project"] == intent["project"]
             and result["attempt_id"] == intent["attempt_id"] == binding["attempt_id"]
             and result["profiled_fence_sha256"] == binding["profiled_fence_sha256"]
             and result["envelope_sha256"] == binding["envelope_sha256"]
             and result["objective_version"] == binding["objective_version"]
             and result["matched_lines"] == result["citations"] == 0
             and result["authority_granted"] is False and result["semantic_claim"] == "UNKNOWN"
             and result["task_finish"] == result["live_mission_finish"] == "NOT_EXECUTED"
             and result["no_retry"] is True and result["generation"] == intent["generation"] == 1
             and terminal == {"reason":_NEGATIVE_REASON,"generation":1}
             and result["report_sha256"] == expected_report_sha256
             and _hash({k:v for k,v in result.items() if k != "report_sha256"}) == expected_report_sha256,
             "D04_NEGATIVE_READBACK_MISMATCH")
        store._scope_file_guard()
        return result
    except (ValueError,TypeError,KeyError,AttributeError) as exc:
        raise Refusal("D04_NEGATIVE_READBACK_INVALID") from exc
    finally:
        store.db.execute("ROLLBACK")


def _anchor(intent, binding, reviewed, rendered, origin, evidence, *, queue_contract=None, catalog=()):
    vals = [intent, binding, reviewed, rendered, origin, evidence]
    if queue_contract is not None:
        vals.insert(0, {"queue_contract_sha256": queue_contract, "fixture_projects": tuple(catalog)})
    return _hash(vals)


def verify_local_archive(store, task_id):
    """Check durable in-DB consistency, never authenticate a restored lineage."""
    try:
        row = store.db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        need(row is not None and row["status"] == "DONE_VERIFIED" and row["reason"] == _D04_LOCAL
             and row["attempts"] == row["generation"] == 1 and row["owner"] is None
             and row["lease_until"] is None, "D04_LOCAL_TERMINAL")
        kinds = ("SUBMITTED", "LEASED", _D04_ATTEMPT, _D04_BOUND, _D04_REVIEW, _D04_RENDER,
                 "DONE_VERIFIED")
        events = [_event(store, task_id, kind) for kind in kinds]
        need([s for s, _ in events] == sorted(s for s, _ in events), "D04_EVENT_ORDER")
        _, lease, intent, binding, reviewed, rendered, done = (entry for _, entry in events)
        origin = store.provenance(task_id)
        receipt = store.db.execute("SELECT generation,evidence FROM receipts WHERE task_id=?",
                                   (task_id,)).fetchone()
        need(receipt is not None and receipt["generation"] == 1 and
             done == {"reason": _D04_LOCAL, "generation": 1}, "D04_LOCAL_RECEIPT")
        evidence = strict_json(receipt["evidence"])
        handoff = reviewed["handoff"]
        subject = dict(project=row["project"], task_id=task_id, owner=lease["owner"], generation=1,
                       attempt_id=intent["attempt_id"], objective_version=binding["objective_version"],
                       profiled_fence_sha256=binding["profiled_fence_sha256"],
                       request_digest=handoff["request_digest"])
        need(canonical(subject) == canonical(reviewed["expected"]) and
             canonical(intent) == canonical(dict(project=row["project"], owner=subject["owner"],
                                                 generation=1, attempt_id=subject["attempt_id"]))
             and lease["generation"] == 1 and binding["id"] == task_id
             and all(binding[k] == subject[k] for k in ("project", "owner", "generation", "attempt_id"))
             and origin["commit"] == handoff["commit"] and origin["source_sha"] == row["source_sha"]
             and binding["envelope_sha256"] == handoff["envelope_sha256"]
             and _hash(binding["compatibility"]) == handoff["compatibility_sha256"]
             == binding["compatibility_sha256"], "D04_LOCAL_SUBJECT")
        _review_matches(reviewed)
        selected = [s for s in handoff["sources"] if s["path"] == rendered["selected_path"]]
        need(canonical(binding["presentation"]) == canonical({
                 k: rendered[k] for k in ("selected_path", "minimum_contents", "compare_all")})
             and len(selected) == 1 and selected[0]["wire_sha256"] == rendered["wire_sha256"]
             and rendered["review_sha256"] == reviewed["review_sha256"]
             and rendered["attempt_id"] == subject["attempt_id"] and rendered["html_bytes"] > 0
             and hex_value(HEX64, rendered["html_sha256"])
             and ((rendered["compare_all"] is True and hex_value(HEX64, rendered["brief_sha256"])
                   and hex_value(HEX64, rendered["brief_html_sha256"]))
                  or (rendered["compare_all"] is False and rendered["brief_sha256"] is None
                      and rendered["brief_html_sha256"] is None)),
             "D04_LOCAL_CONSUMPTION")
        body = {k: v for k, v in rendered.items() if k != "archive_sha256"}
        queued = store._fixture_queue_contract(row)
        if queued is not None:
            pos, _ = _event(store, task_id, _D04_QUEUED)
            need(events[0][0] < pos < events[1][0]
                 and queued == _queue_sha(
                     subject["project"], task_id, subject["objective_version"], subject["request_digest"],
                     binding["envelope_sha256"], rendered["selected_path"], rendered["minimum_contents"],
                     rendered["compare_all"]), "D04_LOCAL_QUEUE_CONTRACT")
        anchor = _anchor(intent, binding, reviewed, body, origin, evidence, queue_contract=queued,
                         catalog=store._fixture_catalog() if queued is not None else ())
        need(anchor == rendered["archive_sha256"], "D04_LOCAL_ARCHIVE_CHANGED")
        return {"status": "DEV_ARCHIVE_MATCH_ONLY", "archive_sha256": anchor,
                "attempt_id": intent["attempt_id"], "review_sha256": reviewed["review_sha256"],
                "html_sha256": body["html_sha256"], "authority_granted": False,
                "resume_allowed": False, "replay_allowed": False}
    except (ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        raise Refusal("D04_ARCHIVE_INVALID") from exc


def read_fixture_receipt(store, task_id, *, expected_anchor):
    """Compare with the caller's separate anchor. Return no document or action."""
    need(hex_value(HEX64, expected_anchor), "D04_EXTERNAL_ANCHOR_REQUIRED")
    store._scope_file_guard()
    store.db.execute("BEGIN")
    try:
        receipt = verify_local_archive(store, task_id)
        need(receipt["archive_sha256"] == expected_anchor, "D04_ARCHIVE_WRONG_ATTEMPT")
        store._scope_file_guard()
        return receipt
    finally:
        store.db.execute("ROLLBACK")


def run_fixture_cycle(supervisor, mission):
    """Execute one explicit, already admitted local task or decline without fallback."""
    need(type(mission) is FixtureMission and callable(mission.resolve)
         and type(mission.objective_version) is int and type(mission.selected_path) is str
         and type(mission.require_queued) is bool,
         "INVALID_FIXTURE_MISSION")
    store = supervisor.store
    need(store._created_here, "D04_NO_FRESH_LINEAGE")
    store._scope_file_guard()
    memories = {m.project: m for m in supervisor.memories}
    need(mission.project in memories, "D04_PROJECT_NOT_ADMITTED")
    _check_profile()
    auth = current(mission.resolve, mission.project, mission.task_id)
    env, _, specs = verify_description(auth, project=mission.project, task_id=mission.task_id)
    need(digest(auth.request) == mission.request_digest and digest(auth.envelope) == mission.envelope_sha256
         and env["objective_version"] == mission.objective_version, "D04_STALE_ORDER")
    need(any(s.path == mission.selected_path for s in specs) and all(s.queries for s in specs),
         "D04_CITATION_PLAN_REQUIRED")
    need((mission.compare_all is False and mission.minimum_contents is None)
         or (mission.compare_all is True and type(mission.minimum_contents) is int
             and 1 <= mission.minimum_contents <= len(specs)),
         "D04_INVALID_COMPARISON")
    prepared = prepare_profiled_fixture_document_bundle(
        store, memories[mission.project], task_id=mission.task_id, expected_owner="supervisor-worker",
        resolve=mission.resolve, profile_bytes=encoded(m04.PROFILE))
    need(prepared._admission.authority == auth, "D04_STALE_ORDER")
    allowance = mission.observation_allowance
    if allowance is not None:
        compatibility = prepared._admission.compatibility
        need(type(allowance) is ObservationAllowance and type(compatibility) is bytes
             and allowance.planned == strict_json(compatibility)["observations"]
             and allowance.compatibility_sha256 == digest(compatibility), "D04_ALLOWANCE_CHANGED")
    attempt = _Attempt(prepared, mission)
    execution = store.run_once(owner="supervisor-worker", available=("local",),
                               _allowed_projects=tuple(memories), _required_task_id=mission.task_id,
                               _service=attempt)
    result = {"admission": {"status": "EXISTING_WORK", "task_id": mission.task_id},
              "execution": execution, "document_observation": attempt.detail}
    if execution["status"] == "BLOCK" and execution.get("reason") == _NEGATIVE_REASON:
        try:
            negative = read_negative_observation(store, mission.task_id,
                                                 expected_report_sha256=attempt.negative["report_sha256"])
            attempt.check_release(terminal_event="BLOCK")
        except (Refusal, ValueError, OSError, TypeError, KeyError):
            result["document_observation"] = {
                "status": "DEV_NEGATIVE_WITHHELD", "stage": "READBACK",
                "authority_granted": False, "live_mission_finish": "NOT_EXECUTED"}
            return result
        result["document_observation"] = negative
    if execution["status"] == "DONE_VERIFIED":
        # No raw view in the result until the original transaction has committed
        # and a separate read has matched the controller's retained anchor.
        try:
            read_fixture_receipt(store, mission.task_id, expected_anchor=attempt.archive)
            attempt.check_release()
        except (Refusal, ValueError, OSError, TypeError, KeyError):
            result["document_observation"] = {
                "status": "DEV_PREVIEW_WITHHELD", "stage": "READBACK",
                "authority_granted": False, "live_mission_finish": "NOT_EXECUTED"}
            return result
        result["document_observation"] = attempt.report()
        result["consultation"] = attempt.markup
        if attempt.brief is not None:
            result["brief"] = attempt.brief
            result["brief_html"] = attempt.brief_markup
    return result


class _Attempt:
    """One-use controller state. No external reader, writer or finish callback."""

    def __init__(self, prepared, mission):
        self.prepared, self.mission = prepared, mission
        self.admission = prepared._admission
        self.store = self.admission.store
        self.queue_contract = fixture_order_queue_sha(mission)
        self.attempt_id = os.urandom(32).hex()
        self.intent = dict(project=mission.project, owner=self.admission.expected_owner,
                           generation=1, attempt_id=self.attempt_id)
        self.detail = {"status": "NOT_EXECUTED", "stage": "PLAN"}
        self.sources = {}
        self.reads = []
        self.observation_attempts = 0
        self.reviewed = None
        self.rendered = None
        self.markup = None
        self.brief = None
        self.brief_markup = None
        self.archive = None
        self.negative = None

    def ready(self, store, owner, task):
        need(store is self.store and self.admission.expected_owner == owner
             and self.mission.task_id == task, "D04_WRONG_CONTROLLER")
        self.prepared.assert_ready()

    def _intent(self):
        _, intent = _event(self.store, self.mission.task_id, _D04_ATTEMPT)
        need(canonical(intent) == canonical(self.intent), "D04_ATTEMPT_DRIFT")

    def current(self):
        self.bound.assert_current()
        self._intent()
        return dict(self.expected, active=True, stop=False)

    def _reader(self, grant, path):
        self.current()
        need(grant == self.admission.grant, "D04_SCOPE_CHANGED")
        allowance = self.mission.observation_allowance
        need(allowance is None or self.observation_attempts < allowance.planned, "D04_ALLOWANCE_SPENT")
        self.observation_attempts += 1
        doc = self.admission.memory.read_document(grant, path)
        raw = "".join(s.text for s in doc.segments).encode("utf-8")
        need(self.sources.setdefault(path, raw) == raw and doc.sha256 == digest(raw),
             "D04_SOURCE_DRIFT")
        self.reads.append(path)
        self.current()
        return doc

    def _observe(self, lease):
        self.detail["stage"] = "BIND"
        self._intent()
        # Record both the chosen document and the comparison criterion before
        # any M04 observation. A matching profile alone cannot identify either.
        self.bound = self.prepared.bind(
            lease, _attempt_id=self.attempt_id,
            _presentation=dict(selected_path=self.mission.selected_path,
                               minimum_contents=self.mission.minimum_contents,
                               compare_all=self.mission.compare_all))
        _, self.binding = _event(self.store, lease["id"], _D04_BOUND)
        fence = self.binding["profiled_fence_sha256"]
        self.expected = dict(self.intent, task_id=lease["id"], profiled_fence_sha256=fence,
                             request_digest=self.mission.request_digest,
                             objective_version=self.mission.objective_version)
        self.current()
        self.detail["stage"] = "M04"
        auth = self.admission.authority
        packet = m04.consume_profiled(
            self.bound, auth, project=self.mission.project, task_id=lease["id"],
            expected_profiled_fence=fence, reader=self._reader)
        handoff, wires = m04.review_inputs(packet)
        need(self.observation_attempts == len(self.reads)
             and self.reads == [o["path"] for o in handoff["observations"]]
             and handoff["observed_read_count"] == len(self.reads)
             and handoff["envelope_sha256"] == self.mission.envelope_sha256,
             "D04_OBSERVATIONS_MISSING")
        self.detail["stage"] = "M06"
        self.current()
        review = m06.review(handoff=handoff, wires=wires, sources=self.sources.copy(),
                            current=self.current, expected=self.expected.copy())
        pin = _hash({k: v for k, v in review.items() if k != "review_sha256"})
        self.reviewed = dict(expected=self.expected, handoff=handoff, review=review, review_sha256=pin)
        decisions = review.get("paths")
        if type(decisions) is list and decisions and all(p["review_status"] == "NO_LITERAL_MATCH"
                                                          for p in decisions):
            self.negative = _negative_report(self.reviewed, wires, origin=dict(self.admission.origin),
                                             queue_contract=self.queue_contract if self.mission.require_queued else None)
            self.current()
            return None
        _review_matches(self.reviewed)
        self.current()
        # Persist the independent decision before allowing the M05 preview.
        with self.store.tx():
            self.assert_locked(self.store, lease, before_review=True)
            self.store.event(_D04_REVIEW, lease["id"], **self.reviewed)
            self.store._active(lease, time.time())
        self.current()
        self._check_review_event()
        if self.mission.compare_all:
            self.detail["stage"] = "BRIEF"
            self.brief = m04_findings.reviewed_brief(
                packet, review, expected_review_sha256=pin, expected_profiled_fence=fence,
                expected_attempt_id=self.attempt_id, minimum_contents=self.mission.minimum_contents)
            self.current()
            self._check_review_event()
            need(self.brief["attempt_id"] == self.attempt_id and self.brief["review_sha256"] == pin
                 and self.brief["minimum_distinct_contents"] == self.mission.minimum_contents
                 and self.brief["authority_granted"] is False, "D04_BRIEF_SUBJECT")
            from dev.m05.render_brief import render_brief
            self.brief_markup = render_brief(
                packet, review, bound=self.bound, expected_profiled_fence=fence,
                expected_attempt_id=self.attempt_id, expected_review_sha256=pin,
                minimum_contents=self.mission.minimum_contents)
            self.current()
            self._check_review_event()
            need(type(self.brief_markup) is str and bool(self.brief_markup.strip()), "D04_EMPTY_COMPARISON")
        self.detail["stage"] = "M05"
        selection = dict(project=self.mission.project, task_id=lease["id"],
                         commit=self.admission.grant.commit, path=self.mission.selected_path,
                         profiled_fence_sha256=fence)
        selected = m04.select_current_projection(
            packet, self.bound, auth, selection=selection, expected_profiled_fence=fence)
        path = self.mission.selected_path
        need(selected["path"] == path and selected["status"] == "ONE_LOCAL_FIXTURE_PROJECTION"
             and selected["projection"].encode() == wires[path], "D04_UNSELECTED_PROJECTION")
        self.current()
        markup = dashboard.render_consultation(
            selected, selection=selection, handoff=handoff, review=review,
            expected_profiled_fence=fence, expected_review_sha256=pin, bound=self.bound)
        self.current()
        self._check_review_event()
        need(type(markup) is str and bool(markup.strip()), "D04_EMPTY_PREVIEW")
        self.rendered = dict(attempt_id=self.attempt_id, review_sha256=pin, selected_path=path,
                             minimum_contents=self.mission.minimum_contents, compare_all=self.mission.compare_all,
                             brief_html_sha256=digest(self.brief_markup.encode()) if self.brief_markup else None,
                             wire_sha256=digest(wires[path]), html_sha256=digest(markup.encode()),
                             html_bytes=len(markup.encode()),
                             brief_sha256=_hash(self.brief) if self.brief is not None else None)
        self.markup = markup
        root = self.sources[dict(self.admission.origin)["source_name"]]
        result = digest(root) if lease["op"] == "sha256" else len(root.splitlines())
        self.detail["stage"] = "LOCAL_CHECK"
        self.current()
        return dict(result=result, source_sha256=digest(root), source_bytes=len(root))

    def _check_review_event(self):
        _, previous = _event(self.store, self.mission.task_id, _D04_REVIEW)
        need(canonical(previous) == canonical(self.reviewed), "D04_REVIEW_CHANGED")
        _review_matches(previous)

    def assert_locked(self, store, lease, *, before_review=False):
        # The read-only scope connection must NOT poll during a writer transaction.
        # Re-read the same lease and events via the writer under BEGIN IMMEDIATE.
        need(store is self.store and store.db.in_transaction and store._created_here
             and self.bound._lease == lease and not self.bound._revoked, "D04_WRONG_FINALIZER")
        store._scope_file_guard()
        self.admission.assert_authority()
        self._intent()
        _, binding = _event(store, lease["id"], _D04_BOUND)
        need(canonical(binding) == canonical(self.binding), "D04_BINDING_CHANGED")
        if not before_review:
            self._check_review_event()
            need(self.rendered is not None and self.markup is not None
                 and digest(self.markup.encode()) == self.rendered["html_sha256"]
                 and (not self.mission.compare_all or (
                     _hash(self.brief) == self.rendered["brief_sha256"]
                     and digest(self.brief_markup.encode()) == self.rendered["brief_html_sha256"])),
                 "D04_NO_CONSUMPTION")
        row = store._active(lease, time.time())
        need(row["reason"] == _D04_ROW_INTENT and row["project"] == self.mission.project
             and all(row[k] == lease[k] for k in
                     ("id", "owner", "op", "input", "source_sha", "expected", "generation", "attempts")),
             "D04_LEASE_DRIFT")

    def archive_locked(self, store, lease, evidence):
        self.assert_locked(store, lease)
        current = store._active(lease, time.time())
        queued = store._fixture_queue_contract(current)
        need(queued == self.queue_contract if self.mission.require_queued else queued is None,
             "D04_LOCAL_QUEUE_CONTRACT")
        self.archive = _anchor(self.intent, self.binding, self.reviewed, self.rendered,
                               dict(self.admission.origin), evidence, queue_contract=queued,
                               catalog=store._fixture_catalog() if queued is not None else ())
        store.event(_D04_RENDER, lease["id"], **self.rendered, archive_sha256=self.archive)

    def consume(self, lease):
        try:
            proposal = self._observe(lease)
            if self.negative is not None:
                # A covered negative is not a success or a second executable
                # route: preserve it in a separate event and block automatic
                # retry before the original scope/lease can be lost.
                with self.store.tx():
                    self.assert_locked(self.store, lease, before_review=True)
                    row = self.store._active(lease, time.time())
                    need(self.store._fixture_queue_contract(row) == self.negative["queue_contract_sha256"],
                         "D04_NEGATIVE_QUEUE_CONTRACT_CHANGED")
                    self.store.event(_NEGATIVE_EVENT, lease["id"], result=self.negative)
                    return self.store._terminal(row,"BLOCK",_NEGATIVE_REASON)
            completed = self.store.finish(lease, proposal, _reviewed=self)
            if completed["status"] != "DONE_VERIFIED":
                self.detail["status"] = "LOCAL_CHECK_FAILED"
            return completed
        except (Refusal, ValueError, OSError, TypeError, KeyError, IndexError, AttributeError, ImportError):
            # Neither a lost acknowledgement nor a failed preview permits a new
            # attempt. Never expose a partial document or echo callback data.
            pre = self.detail["stage"] == "BIND"
            self.detail["status"] = "PRE_EFFECT_REFUSED" if pre else "UNKNOWN"
            reason = ("DOCUMENT_REVIEW_PRE_EFFECT_REFUSED" if pre
                      else "DOCUMENT_REVIEW_OR_CONSUMPTION_UNKNOWN")
            with self.store.tx():
                row = self.store.db.execute("SELECT * FROM tasks WHERE id=?", (lease["id"],)).fetchone()
                if (row is not None and row["status"] == "LEASED" and row["owner"] == lease["owner"]
                        and row["generation"] == lease["generation"] and row["lease_until"] <= time.time()):
                    self.store._quarantine_d04_fixture(row)
                    return {"status": "BLOCK", "task_id": lease["id"],
                            "reason": "DOCUMENT_BUNDLE_EFFECT_OUTCOME_UNKNOWN"}
                row = self.store._active(lease, time.time())
                return self.store._terminal(row, "BLOCK", reason)

    def check_release(self, *, terminal_event="DONE_VERIFIED"):
        # The lease is over. Only release the frozen preview to this caller if
        # its authorization and HEAD are still current, with no intervening STOP.
        # This is not a distributed/OS fence and never authorizes fresh reads.
        self.admission.assert_authority()
        db = self.store.db
        need(terminal_event in {"DONE_VERIFIED","BLOCK"}, "D04_RELEASE_EVENT")
        seq, _ = _event(self.store, self.mission.task_id, terminal_event)
        row = db.execute("SELECT c.stopped,p.stopped FROM control c CROSS JOIN projects p "
                         "WHERE c.id=1 AND p.id=?", (self.mission.project,)).fetchone()
        need(row is not None and tuple(row) == (0, 0), "D04_RELEASE_STOPPED")
        for record in db.execute("SELECT detail FROM events WHERE kind='STOP' AND seq>?", (seq,)):
            need(strict_json(record[0])["project"] not in (None, self.mission.project),
                 "D04_RELEASE_REVOKED")

    def report(self):
        return dict(status="DEV_REVIEWED_PREVIEW_RENDERED", **self.expected,
                    commit=self.admission.grant.commit, archive_sha256=self.archive,
                    path_count=len(self.sources), observations=len(self.reads),
                    cited_paths=len(self.reviewed["review"]["paths"]), **{
                        k: v for k, v in self.rendered.items() if k != "attempt_id"
                    }, authority_granted=False, live_mission_finish="NOT_EXECUTED")
