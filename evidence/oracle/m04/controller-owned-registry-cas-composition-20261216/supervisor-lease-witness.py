#!/usr/bin/env python3
"""M03 Supervisor claim -> M04 controller -> M06 CAS binder source-slice composition.

Uses the prior verified M04/M06 fragment witness as the native-binder harness,
then composes source-derived M03 LeaseScope/Supervisor methods and an M04 claim
adapter. Store and registry are synthetic fixtures, not the real runtime.
"""
import importlib.util
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from threading import Event
import time
import sys
import types

prior_path = Path(__file__).with_name("witness.py")
spec = importlib.util.spec_from_file_location("m04_m06_fragments", prior_path)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
Refusal = m.Refusal


class DocumentGrant:
    def __init__(self, project, commit="a" * 40, sources=None):
        self.project = project
        self.commit = commit
        self.sources = sources or (("docs/fixture.md", "b" * 40),)


class GitMemory:
    def __init__(self, project):
        self.project = project


@dataclass(frozen=True)
class LeaseScope:
    _store: object
    task_id: str
    project: str
    _owner: str
    _generation: int

    # Exact is_running source body from M03 core.py blob 8d94f837c7c40f39e9478fda6715012883c5c6fe.
    def is_running(self) -> bool:
        try:
            row = self._store._active(
                {"id": self.task_id, "owner": self._owner, "generation": self._generation},
                time.time(),
            )
        except Refusal:
            return False
        return row["project"] == self.project


# Make the pinned relative core.LeaseScope import resolvable in this isolated source-slice harness.
jarvis_package = types.ModuleType("jarvis")
jarvis_package.__path__ = []
jarvis_core = types.ModuleType("jarvis.core")
jarvis_core.Refusal = Refusal
jarvis_core.LeaseScope = LeaseScope
sys.modules["jarvis"] = jarvis_package
sys.modules["jarvis.core"] = jarvis_core


class FakeStore:
    def __init__(self, project="alpha"):
        self.project = project
        self.claim_calls = 0
        self.generation = 0
        self.active = None
        self.stopped = False
        self.poll_raises = False

    def claim(self, owner, seconds=30.0, available=("local",), allowed_projects=()):
        self.claim_calls += 1
        if self.stopped or self.active is not None or self.project not in allowed_projects:
            return None
        self.generation += 1
        self.active = {
            "id": "a" * 64, "project": self.project, "owner": owner,
            "generation": self.generation, "lease_until": time.time() + seconds,
        }
        return dict(self.active)

    def _active(self, key, now):
        if self.poll_raises:
            raise Refusal("STALE_OR_STOPPED_LEASE")
        row = self.active
        if (row is None or row["id"] != key["id"] or row["owner"] != key["owner"]
                or row["generation"] != key["generation"] or row["lease_until"] <= now
                or self.stopped):
            raise Refusal("STALE_OR_STOPPED_LEASE")
        return row

    def scope_for_lease(self, lease, expected_project):
        row = self._active(lease, time.time())
        if row["project"] != lease.get("project") or row["project"] != expected_project:
            raise Refusal("M03_SCOPE_GRANT_MISMATCH")
        return LeaseScope(self, row["id"], row["project"], row["owner"], row["generation"])

    def stop_project(self):
        self.stopped = True
        if self.active is not None:
            self.active["generation"] += 1
            self.active["owner"] = None
            self.active["lease_until"] = None

    def resume_project(self):
        self.stopped = False


class SupervisorSlice:
    def __init__(self, store, memories):
        self.store = store
        self.memories = tuple(memories)

    # Exact claim_document_scope source body from supervisor.py blob 1abc6f00e0433c47b7ce999c20a2a374989b14cb.
    def claim_document_scope(self, grant, *, owner="supervisor-worker", seconds=30.0,
                             available=("local",)):
        if type(grant) is not DocumentGrant:
            raise Refusal("DOCUMENT_CONTROLLER_CONFIG_INVALID")
        if not any(isinstance(memory, GitMemory) and memory.project == grant.project
                   for memory in self.memories):
            raise Refusal("DOCUMENT_PROJECT_NOT_ADMITTED")
        lease = self.store.claim(owner, seconds=seconds, available=available,
                                 allowed_projects=(grant.project,))
        if lease is None:
            return None
        scope = self.store.scope_for_lease(lease, expected_project=grant.project)
        return lease, scope.is_running


read_calls = 0


class GhReadOnlyGetStub:
    def __init__(self, repo, gh, home, token, *, max_calls, wall_seconds, timeout, is_running):
        self.is_running = is_running


class GitHubDocumentReaderStub:
    def __init__(self, repo, project, transport, *, cache_verified_trees):
        self.repo, self.project, self.transport = repo, project, transport

    def read_document(self, args):
        global read_calls
        if not self.transport.is_running():
            raise Refusal("DOCUMENT_REVOKED")
        read_calls += 1
        return {"text": "synthetic-source"}


def document_result(grant, args, reader, allowed):
    if not allowed():
        raise Refusal("DOCUMENT_REVOKED")
    row = reader(args)
    if not allowed():
        raise Refusal("DOCUMENT_REVOKED")
    return {"text": row["text"]}


# Exact guarded_document_controller body from M04 blob be9c32b853a01f267f4903a2d2ca3217d53083fa.
@contextmanager
def guarded_document_controller(*, repo, grant, gh, home, token,
                                max_calls, wall_seconds, is_running, timeout=12.0):
    if type(grant) is not DocumentGrant or not callable(is_running):
        raise Refusal("DOCUMENT_CONTROLLER_CONFIG_INVALID")
    revoked = Event()

    def running():
        if revoked.is_set():
            return False
        try:
            allowed = is_running() is True
        except Exception:
            allowed = False
        if not allowed:
            revoked.set()
        return not revoked.is_set()

    reader = None
    transport = None

    def result_reader(request_grant, args):
        if not running():
            raise Refusal("DOCUMENT_REVOKED")
        if type(request_grant) is not DocumentGrant or request_grant != grant:
            raise Refusal("DOCUMENT_REQUEST_SCOPE")
        active_reader = reader
        if active_reader is None:
            raise Refusal("DOCUMENT_REVOKED")
        try:
            return document_result(grant, args, active_reader.read_document, running)
        except Refusal as exc:
            if str(exc) == "CANONICAL_HEAD_DRIFT":
                revoked.set()
            raise

    try:
        if not running():
            raise Refusal("DOCUMENT_REVOKED")
        transport = GhReadOnlyGetStub(repo, gh, home, token, max_calls=max_calls,
                                      wall_seconds=wall_seconds, timeout=timeout,
                                      is_running=running)
        reader = GitHubDocumentReaderStub(repo, grant.project, transport,
                                          cache_verified_trees=True)
        yield result_reader, running
    finally:
        revoked.set()
        reader = None
        transport = None


# Rebind the prior CAS binder's module globals to this exact grant/controller fixture.
m.DocumentGrant = DocumentGrant
m.document_result = document_result
m.Refusal = Refusal
m.guarded_document_controller = guarded_document_controller


@contextmanager
def guarded_native_document_controller_from_claim(
        supervisor, native, *, repo, grant, claim, gh, home, token,
        max_calls, wall_seconds, timeout=12.0):
    """Validate the exact M03 LeaseScope/lease pair, then consume its callback."""
    if type(grant) is not DocumentGrant:
        raise Refusal("DOCUMENT_CONTROLLER_CONFIG_INVALID")
    if claim is None:
        raise Refusal("DOCUMENT_SCOPE_NOT_CLAIMED")
    if type(claim) is not tuple or len(claim) != 2:
        raise Refusal("DOCUMENT_CONTROLLER_SCOPE_INVALID")
    lease, is_running = claim
    scope = getattr(is_running, "__self__", None)
    store = getattr(supervisor, "store", None)
    if (type(lease) is not dict or store is None or scope is None
            or not callable(is_running)):
        raise Refusal("DOCUMENT_CONTROLLER_SCOPE_INVALID")
    try:
        from jarvis.core import LeaseScope
    except ImportError:
        raise Refusal("DOCUMENT_SCOPE_TYPE_UNAVAILABLE") from None
    if (type(scope) is not LeaseScope
            or getattr(scope, "_store", None) is not store
            or getattr(scope, "project", None) != grant.project
            or getattr(scope, "task_id", None) != lease.get("id")
            or getattr(scope, "_owner", None) != lease.get("owner")
            or getattr(scope, "_generation", None) != lease.get("generation")
            or lease.get("project") != grant.project
            or not isinstance(lease.get("id"), str)
            or not isinstance(lease.get("owner"), str)
            or type(lease.get("generation")) is not int
            or getattr(is_running, "__func__", None) is not LeaseScope.is_running):
        raise Refusal("DOCUMENT_CONTROLLER_SCOPE_INVALID")
    with m.guarded_native_document_controller(
            native, repo=repo, grant=grant, gh=gh, home=home, token=token,
            max_calls=max_calls, wall_seconds=wall_seconds,
            is_running=is_running, timeout=timeout) as (tool_name, running):
        yield tool_name, running


def check(name, condition):
    if not condition:
        raise AssertionError(name)
    print("PASS", name)


def opts(native, supervisor, grant, claim):
    return dict(supervisor=supervisor, native=native, repo=grant.project,
                grant=grant, claim=claim, gh=None, home=None, token="synthetic-only",
                max_calls=1, wall_seconds=30)


def test_nominal_supervisor_to_m04_to_cas_and_sticky_stop():
    global read_calls
    read_calls = 0
    store = FakeStore("alpha")
    supervisor = SupervisorSlice(store, [GitMemory("alpha")])
    grant = DocumentGrant("alpha")
    claim = supervisor.claim_document_scope(grant)
    check("supervisor_returns_project_lease_and_bound_poll", claim is not None and claim[0]["project"] == "alpha" and callable(claim[1]))
    lease = claim[0]
    native = m.FakeNative()
    escaped = None
    captured_scope = None
    with guarded_native_document_controller_from_claim(**opts(native, supervisor, grant, claim)) as (tool_name, running):
        captured_scope = native.current_session_tool_scope()
        entry = native.registry.snapshot_registration(tool_name, scope=captured_scope)
        escaped = entry.handler
        check("m04_binds_only_after_exact_claim_validation", entry is not None and entry.toolset == m.TOOLSET)
        check("m04_projection_succeeds_while_claim_active",
              escaped({"path":"docs/fixture.md","commit":grant.commit}) == {"ok":True,"text":"synthetic-source"})
        check("one_source_read_before_stop", read_calls == 1)
        store.stop_project()
        check("m03_stop_revokes_m04_callback", running() is False)
        check("stopped_handler_fails_closed", escaped({"path":"docs/fixture.md","commit":grant.commit}) == m.ERROR)
        store.resume_project()
        check("resume_does_not_restore_m04_context", running() is False)
        check("no_second_read_after_stop_resume", read_calls == 1)
    check("caller_retains_exact_lease", lease["project"] == "alpha" and lease["id"] == "a"*64)
    check("cas_cleanup_removes_exact_registration", native.registry.snapshot_registration(m.TOOL_NAME, scope=captured_scope) is None)
    check("scope_removed_after_cleanup", not Path(captured_scope).exists())
    check("escaped_handler_closed_after_context", escaped({"path":"docs/fixture.md","commit":grant.commit}) == m.ERROR)


def test_project_mismatch_and_wrong_store_refuse_before_binder():
    alpha_store = FakeStore("alpha")
    alpha_supervisor = SupervisorSlice(alpha_store, [GitMemory("alpha")])
    alpha_grant = DocumentGrant("alpha")
    alpha_claim = alpha_supervisor.claim_document_scope(alpha_grant)
    native = m.FakeNative()
    try:
        with guarded_native_document_controller_from_claim(**opts(native, alpha_supervisor, DocumentGrant("beta"), alpha_claim)):
            raise AssertionError("mismatched grant must refuse")
    except Refusal as exc:
        check("claim_for_alpha_cannot_bind_beta_grant", str(exc) == "DOCUMENT_CONTROLLER_SCOPE_INVALID")
    check("mismatch_refuses_before_registry", native.registry._scoped_tools == {})

    other_store = FakeStore("alpha")
    other_supervisor = SupervisorSlice(other_store, [GitMemory("alpha")])
    try:
        with guarded_native_document_controller_from_claim(**opts(native, other_supervisor, alpha_grant, alpha_claim)):
            raise AssertionError("foreign store claim must refuse")
    except Refusal as exc:
        check("claim_from_different_store_refused", str(exc) == "DOCUMENT_CONTROLLER_SCOPE_INVALID")
    check("foreign_store_refuses_before_registry", native.registry._scoped_tools == {})


def test_arbitrary_callback_and_mutated_lease_refuse():
    store = FakeStore("alpha")
    supervisor = SupervisorSlice(store, [GitMemory("alpha")])
    grant = DocumentGrant("alpha")
    claim = supervisor.claim_document_scope(grant)
    native = m.FakeNative()
    lease, callback = claim
    try:
        with guarded_native_document_controller_from_claim(**opts(native, supervisor, grant, (lease, lambda: True))):
            raise AssertionError("arbitrary callback must refuse")
    except Refusal as exc:
        check("caller_owned_lambda_refused", str(exc) == "DOCUMENT_CONTROLLER_SCOPE_INVALID")
    changed = dict(lease)
    changed["generation"] += 1
    try:
        with guarded_native_document_controller_from_claim(**opts(native, supervisor, grant, (changed, callback))):
            raise AssertionError("mutated lease identity must refuse")
    except Refusal as exc:
        check("mutated_lease_generation_refused", str(exc) == "DOCUMENT_CONTROLLER_SCOPE_INVALID")
    check("invalid_claims_do_not_register", native.registry._scoped_tools == {})


def test_unadmitted_memory_and_none_claim_do_not_create_scope():
    store = FakeStore("alpha")
    supervisor = SupervisorSlice(store, [GitMemory("beta")])
    grant = DocumentGrant("alpha")
    native = m.FakeNative()
    try:
        claim = supervisor.claim_document_scope(grant)
    except Refusal as exc:
        check("unadmitted_project_refused_before_claim", str(exc) == "DOCUMENT_PROJECT_NOT_ADMITTED")
    else:
        raise AssertionError("unadmitted project must refuse")
    check("no_store_claim_for_unadmitted_memory", store.claim_calls == 0)
    try:
        with guarded_native_document_controller_from_claim(**opts(native, supervisor, grant, None)):
            raise AssertionError("none claim must refuse")
    except Refusal as exc:
        check("none_claim_refused_before_scope", str(exc) == "DOCUMENT_SCOPE_NOT_CLAIMED")
    check("no_registry_scope_for_none_claim", native.registry._scoped_tools == {})



def test_missing_m03_lease_scope_type_refuses_before_binder():
    store = FakeStore("alpha")
    supervisor = SupervisorSlice(store, [GitMemory("alpha")])
    grant = DocumentGrant("alpha")
    claim = supervisor.claim_document_scope(grant)
    native = m.FakeNative()
    saved = jarvis_core.LeaseScope
    delattr(jarvis_core, "LeaseScope")
    try:
        try:
            with guarded_native_document_controller_from_claim(**opts(native, supervisor, grant, claim)):
                raise AssertionError("missing M03 LeaseScope type must refuse")
        except Refusal as exc:
            check("missing_M03_LeaseScope_type_refused", str(exc) == "DOCUMENT_SCOPE_TYPE_UNAVAILABLE")
    finally:
        jarvis_core.LeaseScope = saved
    check("missing_type_refuses_before_registry", native.registry._scoped_tools == {})


def main():
    test_nominal_supervisor_to_m04_to_cas_and_sticky_stop()
    test_project_mismatch_and_wrong_store_refuse_before_binder()
    test_arbitrary_callback_and_mutated_lease_refuse()
    test_unadmitted_memory_and_none_claim_do_not_create_scope()
    test_missing_m03_lease_scope_type_refuses_before_binder()
    print("PASS_TOTAL 25/25")


if __name__ == "__main__":
    main()
