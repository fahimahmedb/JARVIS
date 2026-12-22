"""DEV-only proposal: prepare and bind a D04-v1 bundle without queue authority.

Only a trusted controller may provide the *separate* current authorization.
This module is not a request authenticator, durable archive, or runtime path.
It records a single synthetic identity event on bind; never claims, renews,
finishes or invokes an observer.
"""
from __future__ import annotations

import hashlib
import threading
import time
from dataclasses import dataclass

from .core import MAX_BYTES, SAFE_NAME, Refusal, _D04_ROW_INTENT, canonical, digest
from .memory import DocumentGrant, GitMemory, HEX40, HEX64, pinned_document_from_bytes, valid_document_query
from .model import strict_json
from .supervisor import origin_for, task_id as git_task_id

BIND_EVENT = "D04_FIXTURE_BUNDLE_BOUND"
POLICY = "require-separate-M06-review-before-finish"
ENVELOPE_KEYS = {"project", "task_id", "request_origin", "request_digest",
                 "objective_version", "commit", "manifest_blob", "sources", "citation_policy"}
SOURCE_KEYS = {"path", "blob_oid", "sha256", "queries"}
REQUEST_KEYS = {"task", "objective", "manifest"}
MAX_ENVELOPE_BYTES = 16_384
MAX_SOURCES = 7
MAX_QUERIES_PER_SOURCE = 6
D04_PROFILE_SHA256 = "6e726098a3e71ac40bb0a0cc117217aba70b5b34b7675a9142e007915764c415"


def encoded(value) -> bytes:
    return canonical(value).encode("utf-8")


def oid(data: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def need(condition, reason):
    if not condition:
        raise Refusal(reason)


def parse(data):
    need(type(data) is bytes and 0 < len(data) <= MAX_ENVELOPE_BYTES, "BUNDLE_ENCODING")
    value = strict_json(data)
    try:
        need(type(value) is dict and encoded(value) == data, "BUNDLE_ENCODING")
    except (ValueError, RecursionError) as exc:
        raise Refusal("BUNDLE_ENCODING") from exc
    return value


def hex_value(pattern, value):
    return type(value) is str and pattern.fullmatch(value) is not None


@dataclass(frozen=True)
class Authorization:
    """Trusted in-process snapshot boundary; caller supplies authentication in production."""

    request: bytes
    envelope: bytes


def current(resolve, project, task_id):
    try:
        value = resolve(project, task_id)
    except Exception as exc:
        raise Refusal("BUNDLE_AUTHORIZATION_UNAVAILABLE") from exc
    need(type(value) is Authorization and type(value.envelope) is bytes
         and type(value.request) is bytes, "BUNDLE_AUTHORIZATION_UNAVAILABLE")
    return value


@dataclass(frozen=True)
class Source:
    path: str
    blob_oid: str
    sha256: str
    queries: tuple[str, ...]


def verify_description(auth, *, project, task_id):
    envelope, request = parse(auth.envelope), parse(auth.request)
    need(set(envelope) == ENVELOPE_KEYS and set(request) == REQUEST_KEYS, "BUNDLE_SCHEMA")
    need(request["task"] == "D04-v1" and isinstance(request["objective"], str)
         and 0 < len(request["objective"]) <= 512 and request["objective"].strip(), "BUNDLE_REQUEST")
    need(envelope["project"] == project and envelope["task_id"] == task_id, "BUNDLE_TASK")
    # 'fixture-only' is deliberately the *only* enrolled origin in this prototype.
    need(envelope["request_origin"] == "fixture-only"
         and type(envelope["objective_version"]) is int
         and 1 <= envelope["objective_version"] <= 2**31-1
         and envelope["citation_policy"] == POLICY, "BUNDLE_POLICY")
    need(envelope["request_digest"] == digest(auth.request), "BUNDLE_REQUEST_DIGEST")
    rows = envelope["sources"]
    need(type(rows) is list and 1 <= len(rows) <= MAX_SOURCES, "BUNDLE_SOURCES")
    # Check order and queries against the independent caller-supplied request.
    need(type(request["manifest"]) is list and request["manifest"] == rows
         and envelope["manifest_blob"] == oid(encoded(rows)), "BUNDLE_DOCUMENT_MANIFEST")
    need(hex_value(HEX40, envelope["commit"]), "BUNDLE_COMMIT")
    descriptors = []
    for row in rows:
        need(type(row) is dict and set(row) == SOURCE_KEYS, "BUNDLE_SOURCE_SCHEMA")
        queries = row["queries"]
        need(type(queries) is list and len(queries) <= MAX_QUERIES_PER_SOURCE
             and all(valid_document_query(q) for q in queries)
             and len(set(queries)) == len(queries), "BUNDLE_QUERIES")
        need(hex_value(HEX64, row["sha256"]), "BUNDLE_SOURCE_HASH")
        descriptors.append(Source(row["path"], row["blob_oid"], row["sha256"], tuple(queries)))
    # Existing immutable path/blob validation refuses ungranted, duplicate or unsafe paths.
    grant = DocumentGrant(project, envelope["commit"], tuple((r.path, r.blob_oid) for r in descriptors))
    return envelope, grant, tuple(descriptors)


@dataclass(frozen=True)
class Admission:
    resolve: object
    authority: Authorization
    grant: DocumentGrant
    sources: tuple[Source, ...]
    origin: tuple
    store: object
    memory: GitMemory
    selected_task: str
    expected_owner: str
    objective_version: int
    owner_thread: int
    profile_gate: object = None
    compatibility: bytes | None = None

    def assert_owner_thread(self):
        need(threading.get_ident() == self.owner_thread, "BUNDLE_THREAD")

    def assert_authority(self):
        self.assert_owner_thread()
        if self.profile_gate is not None:
            self.profile_gate.assert_pinned()
        need(current(self.resolve, self.grant.project, self.selected_task)
             == self.authority, "BUNDLE_AUTHORIZATION_CHANGED")
        need(self.memory.head() == self.grant.commit, "BUNDLE_HEAD_DRIFT")
        origin = self.store.provenance(self.selected_task)
        need(origin is not None and tuple(sorted(origin.items())) == self.origin,
             "BUNDLE_ORIGIN_CHANGED")


class Prepared:
    """Single-use preparation from a previously unattempted, existing PENDING task."""

    def __init__(self, admission):
        self._admission = admission
        self._attempted = False

    def assert_ready(self):
        admission = self._admission
        admission.assert_owner_thread()
        need(not self._attempted, "BUNDLE_ALREADY_USED")
        admission.assert_authority()
        state = admission.store.status()
        project = next((p for p in state["projects"] if p["id"] == admission.grant.project), None)
        need(not state["global_stop"] and project is not None and not project["stopped"], "BUNDLE_STOP")
        row = next((t for t in state["tasks"] if t["id"] == admission.selected_task), None)
        need(row is not None and row["status"] == "PENDING" and row["attempts"] == row["generation"] == 0,
             "BUNDLE_INITIAL_PENDING_ONLY")

    def run_profiled_fixture_probe(self):
        """Try the same fair next-task selector, without substituting a task.

        Evidence-only probe: no observer, service or completion credit.
        """
        admission = self._admission
        self.assert_ready()
        need(admission.profile_gate is not None, "BUNDLE_PROFILE_NOT_SELECTED")
        proof = []

        def hold(lease):
            proof.append(self.bind(lease).describe())
            raise Refusal("D04_FIXTURE_PROBE_NO_FINISH")

        execution = admission.store.run_once(
            owner=admission.expected_owner, available=("local",), _prepare_claim=hold,
            _allowed_projects=(admission.grant.project,), _required_task_id=admission.selected_task)
        return {"execution": execution, "binding": proof[0] if proof else None}

    def bind(self, lease, *, _attempt_id=None, _presentation=None):
        admission = self._admission
        admission.assert_owner_thread()
        need(not self._attempted, "BUNDLE_ALREADY_USED")
        self._attempted = True
        admission.assert_authority()
        need(type(lease) is dict and lease.get("id") == admission.selected_task
             and lease.get("project") == admission.grant.project
             and lease.get("owner") == admission.expected_owner
             and type(lease.get("generation")) is int and lease["generation"] == 1,
             "BUNDLE_LEASE_IDENTITY")
        scope = admission.store.scope_for_lease(lease, expected_project=admission.grant.project)
        need(scope.is_running() is True, "BUNDLE_REVOKED")
        bound = Bound(admission, scope, lease)
        # Reuse the existing event transaction. This is only an identity receipt,
        # not proof of dispatch, effect or completion. One binding per task.
        store = admission.store
        with store.tx():
            active = store._active(lease, time.time())
            need(active["project"] == admission.grant.project
                 and active["attempts"] == 1, "BUNDLE_LEASE_IDENTITY")
            reason = None if _attempt_id is None else _D04_ROW_INTENT
            need(active["reason"] == reason and not binding_rows(store, admission.selected_task),
                 "BUNDLE_DURABLE_HANDOFF_EXISTS")
            if _attempt_id is not None:
                need(type(_presentation) is dict and set(_presentation) == {
                    "selected_path", "minimum_contents", "compare_all"},
                     "BUNDLE_PRESENTATION_REQUIRED")
                bound._event["attempt_id"] = _attempt_id
                bound._event["presentation"] = dict(_presentation)
            store.db.execute("UPDATE tasks SET reason=? WHERE id=?",
                             (_D04_ROW_INTENT, admission.selected_task))
            store.event(BIND_EVENT, admission.selected_task, **bound._event)
        bound.assert_current()
        return bound


def binding_rows(store, task_id):
    return store.db.execute("SELECT detail FROM events WHERE task_id=? AND kind=?",
                            (task_id, BIND_EVENT)).fetchall()


class Bound:
    """Ephemeral proof in the trusted caller. Returning it does not credit a result."""

    def __init__(self, admission, scope, lease):
        self._admission = admission
        self._scope = scope
        self._lease = dict(lease)
        self._revoked = False
        self._handed_off = False
        self._digest = digest(admission.authority.envelope)
        fence = {"project": admission.grant.project, "id": admission.selected_task,
                 "owner": lease["owner"], "generation": lease["generation"],
                 "envelope_sha256": self._digest}
        self._fence_digest = digest(encoded(fence))
        self._event = {**fence, "fence_sha256": self._fence_digest,
                       "objective_version": admission.objective_version}
        if admission.compatibility is not None:
            extra = {"fence_sha256": self._fence_digest,
                     "compatibility_sha256": digest(admission.compatibility)}
            self._event.update({"profiled_fence_sha256": digest(encoded(extra)),
                                "compatibility": strict_json(admission.compatibility),
                                "compatibility_sha256": extra["compatibility_sha256"]})

    def assert_current(self):
        # Do not let a foreign thread touch the SQLite writer or mutate the latch.
        self._admission.assert_owner_thread()
        need(not self._revoked, "BUNDLE_REVOKED")
        try:
            self._admission.assert_authority()
            need(self._scope.is_running() is True, "BUNDLE_REVOKED")
            store = self._admission.store
            active = store._active(self._lease, time.time())
            rows = binding_rows(store, self._admission.selected_task)
            need(active["reason"] == _D04_ROW_INTENT
                 and len(rows) == 1 and rows[0]["detail"] == canonical(self._event),
                 "BUNDLE_DURABLE_HANDOFF_INVALID")
        except Exception:
            self._revoked = True
            raise

    def adapter_inputs(self):
        # The strict M04 adapter requires the existing LeaseScope.is_running
        # bound method. The independent request/HEAD guard is NOT implied by it.
        self.assert_current()
        need(not self._handed_off, "BUNDLE_HANDOFF_ALREADY_EMITTED")
        self._handed_off = True
        return self._admission.grant, (dict(self._lease), self._scope.is_running)

    def describe(self):
        self.assert_current()
        result = {"sources": self._admission.sources,
                  "objective_version": self._admission.objective_version,
                  "envelope_sha256": self._digest, "fence_sha256": self._fence_digest}
        if self._admission.compatibility is not None:
            # Fresh copy: a consumer does not get to rewrite the frozen proof.
            result["compatibility"] = strict_json(self._admission.compatibility)
            result["profiled_fence_sha256"] = self._event["profiled_fence_sha256"]
        return result


@dataclass(frozen=True)
class ProfileGate:
    preflight: object
    raw_profile: bytes

    def assert_pinned(self):
        need(type(self.raw_profile) is bytes and digest(self.raw_profile) == D04_PROFILE_SHA256,
             "BUNDLE_PROFILE_NOT_SELECTED")
        try:
            actual = encoded(self.preflight.PROFILE)
        except (AttributeError, ValueError, RecursionError) as exc:
            raise Refusal("BUNDLE_PROFILE_CHANGED") from exc
        need(actual == self.raw_profile, "BUNDLE_PROFILE_CHANGED")


def prepare_profiled_fixture_document_bundle(store, memory, *, task_id, expected_owner,
                                             resolve, profile_bytes):
    """Selected D04_DEV route. Use the pinned M04 preflight, not a second parser."""
    # The DEV controller materializes the exact pinned M04 files; this is not a
    # dynamic import requested by a user, an authorization or a product hook.
    from . import m04_mission as preflight_m04
    profile_gate = ProfileGate(preflight_m04, profile_bytes)
    profile_gate.assert_pinned()
    return prepare_fixture_document_bundle(store, memory, task_id=task_id,
                                           expected_owner=expected_owner, resolve=resolve,
                                           _profile_gate=profile_gate)


def prepare_fixture_document_bundle(store, memory, *, task_id, expected_owner, resolve, _profile_gate=None):
    """Prepare from a real DEV Store, synthetic Git memory and an enrolled authority.

    Source membership is verified from local Git objects while still PENDING.
    No project catalog, selector, bail lifecycle or privilege is changed.
    """
    need(type(memory) is GitMemory and hex_value(HEX64, task_id)
         and isinstance(expected_owner, str) and SAFE_NAME.fullmatch(expected_owner)
         and callable(resolve), "BUNDLE_CONTROLLER")
    project = memory.project
    state = store.status()
    task = next((t for t in state["tasks"] if t["id"] == task_id), None)
    project_state = next((p for p in state["projects"] if p["id"] == project), None)
    need(not state["global_stop"] and project_state is not None
         and not project_state["stopped"], "BUNDLE_STOP")
    need(task is not None and task["project"] == project and task["capability"] == "local"
         and task["status"] == "PENDING" and task["attempts"] == task["generation"] == 0,
         "BUNDLE_INITIAL_PENDING_ONLY")
    authorization = current(resolve, project, task_id)
    envelope, grant, sources = verify_description(authorization, project=project, task_id=task_id)
    if _profile_gate is not None:
        _profile_gate.assert_pinned()
        plan = _profile_gate.preflight.query_plan(authorization, project=project, task_id=task_id)
    snap = memory.snapshot()
    need(snap.commit == grant.commit, "BUNDLE_HEAD_DRIFT")
    origin = store.provenance(task_id)
    roots = [s for s in snap.tasks if git_task_id(project, s.spec) == task_id]
    need(len(roots) == 1 and origin is not None and origin_for(snap, roots[0]) == origin,
         "BUNDLE_ROOT_ORIGIN")
    root = roots[0]
    need(any(s.path == root.spec["name"] and s.blob_oid == root.blob
             and s.sha256 == root.spec["source_sha"] for s in sources), "BUNDLE_ROOT_SOURCE")
    verified = {}
    for s in sources:
        actual_oid, data = memory._blob(grant.commit, s.path, MAX_BYTES, nested=True)
        pinned = pinned_document_from_bytes(grant, s.path, actual_oid, data)
        need(pinned.sha256 == s.sha256, "BUNDLE_SOURCE_HASH")
        if _profile_gate is not None:
            verified[s.path] = data
    compatibility = None
    if _profile_gate is not None:
        _profile_gate.assert_pinned()
        counted = _profile_gate.preflight.observation_plan(
            plan, authorization, project=project, task_id=task_id, verified_source_bytes=verified)
        need(counted["status"] == "FIXTURE_PLAN_WITHIN_M04_BUDGET_NOT_ADMITTED"
             and counted["authority_granted"] is False
             and counted["profile_sha256"] == D04_PROFILE_SHA256
             and counted["plan_sha256"] == digest(encoded(plan))
             and plan["envelope_sha256"] == digest(authorization.envelope), "BUNDLE_PROFILE_PROOF")
        compatibility = encoded({**counted, "envelope_sha256": plan["envelope_sha256"]})
    admission = Admission(resolve, authorization, grant, sources, tuple(sorted(origin.items())),
                          store, memory, task_id, expected_owner, envelope["objective_version"],
                          threading.get_ident(), _profile_gate, compatibility)
    admission.assert_authority()
    return Prepared(admission)
