import hashlib, re, sys, time, types, textwrap
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

M03_CORE_BLOB = "8d94f837c7c40f39e9478fda6715012883c5c6fe"
M03_SUPERVISOR_BLOB = "1abc6f00e0433c47b7ce999c20a2a374989b14cb"
M04_CONTROLLER_BLOB = "066ddd668232ce908fad63fd4a716c544bed9034"

def git_blob_sha(data: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()

m04_source = '''"""Controller-side M04 wiring, not a new authority or runtime.

Use only within an independently admitted controller process/UID. The caller
owns the actual M03 authority, credential delivery, repo and immutable grant.
Never instantiate this context in AIAgent or expose it to model/tool arguments.
"""
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

from .core import Refusal
from .github_document import GhReadOnlyGet, GitHubDocumentReader
from .hermes_document import bind_document_tool, document_result
from .memory import DocumentGrant

@contextmanager
def guarded_document_controller(*, repo, grant, gh, home, token,
                                max_calls, wall_seconds, is_running, timeout=12.0):
    """Reuse exact GET and projection; share one fail-closed latch for this job.

    A false/unknown/exception from the trusted external guard is terminal for
    these callbacks, including refusal before the first GET. A fresh context
    is not itself a fresh admission: M03 must establish that separately.
    No atomicity with remote effects, credential isolation or OS STOP is
    established by this helper. It does not retrieve or persist credentials.
    """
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
            # Observed canonical drift invalidates this exact grant/context.
            # Restoring the old HEAD cannot silently readmit it.
            if str(exc) == "CANONICAL_HEAD_DRIFT":
                revoked.set()
            raise

    try:
        if not running():
            raise Refusal("DOCUMENT_REVOKED")
        transport = GhReadOnlyGet(repo, gh, home, token, max_calls=max_calls,
                                 wall_seconds=wall_seconds, timeout=timeout,
                                 is_running=running)
        reader = GitHubDocumentReader(repo, grant.project, transport,
                                      cache_verified_trees=True)
        yield result_reader, running
    finally:
        revoked.set()
        # Escaped callbacks cannot read or retain the reader via this closure.
        # In-flight readers observe the same revoked latch; Python memory is
        # not claimed to be securely erased.
        reader = None
        transport = None


@contextmanager
def guarded_native_document_controller(native, *, repo, grant, gh, home,
                                        token, max_calls, wall_seconds,
                                        is_running, timeout=12.0):
    """Bind the document tool under a controller-owned, exclusive scope.

    native is the already-loaded pinned Hermes tools.registry module. The
    caller never supplies or receives the scope. TemporaryDirectory reserves
    a unique private path for this context; the path remains alive until the
    native binder has completed its own cleanup. No admission is created here.
    """
    with guarded_document_controller(
            repo=repo, grant=grant, gh=gh, home=home, token=token,
            max_calls=max_calls, wall_seconds=wall_seconds,
            is_running=is_running, timeout=timeout) as (result_reader, running):
        with TemporaryDirectory(prefix="jarvis-m04-hermes-scope-") as directory:
            scope = str(Path(directory).resolve())
            with bind_document_tool(
                    native, scope=scope, grant=grant,
                    result_reader=result_reader, is_running=running) as tool_name:
                yield tool_name, running



@contextmanager
def guarded_native_document_controller_from_claim(
        supervisor, native, *, repo, grant, claim, gh, home, token,
        max_calls, wall_seconds, timeout=12.0):
    """Consume only a real M03 LeaseScope claim bound to this DocumentGrant.

    The trusted caller obtains claim = supervisor.claim_document_scope(grant)
    and retains the lease for its existing renew/finish lifecycle. This adapter
    verifies the exact LeaseScope type, Store, project, task, owner and generation
    before opening the native M04 reader. The lease is never a model/tool argument.
    """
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
        from .core import LeaseScope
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
    with guarded_native_document_controller(
            native, repo=repo, grant=grant, gh=gh, home=home, token=token,
            max_calls=max_calls, wall_seconds=wall_seconds,
            is_running=is_running, timeout=timeout) as (tool_name, running):
        yield tool_name, running
'''

m03_lease_scope = textwrap.dedent('''\
@dataclass(frozen=True)
class LeaseScope:
    """Typed, in-process project scope backed by one exact active lease."""

    _store: Any
    task_id: str
    project: str
    _owner: str
    _generation: int

    def is_running(self) -> bool:
        try:
            row = self._store._active(
                {"id": self.task_id, "owner": self._owner, "generation": self._generation},
                time.time(),
            )
        except Refusal:
            return False
        return row["project"] == self.project
''')

m03_scope_for_lease = textwrap.dedent('''\
def scope_for_lease(self, lease, expected_project: str) -> LeaseScope:
    """Bind an active claim to a trusted expected project and expose a fail-closed poll."""
    if (
        type(lease) is not dict
        or not isinstance(lease.get("id"), str)
        or not re.fullmatch(r"[a-f0-9]{64}", lease["id"])
        or not isinstance(lease.get("project"), str)
        or not SAFE_NAME.fullmatch(lease["project"])
        or not isinstance(lease.get("owner"), str)
        or not SAFE_NAME.fullmatch(lease["owner"])
        or type(lease.get("generation")) is not int
        or lease["generation"] < 1
        or not isinstance(expected_project, str)
        or not SAFE_NAME.fullmatch(expected_project)
    ):
        raise Refusal("INVALID_LEASE_SCOPE")
    row = self._active(lease, time.time())
    if row["project"] != lease["project"] or row["project"] != expected_project:
        raise Refusal("M03_SCOPE_GRANT_MISMATCH")
    return LeaseScope(self, row["id"], row["project"], row["owner"], row["generation"])
''')

m03_supervisor_method = textwrap.dedent('''\
def claim_document_scope(self, grant, *, owner="supervisor-worker", seconds=30.0,
                         available=("local",)):
    """Claim only within a trusted grant's project and return M04's guard.

    Trusted in-process controller path only. The caller retains the exact
    lease for renew/finish and passes only the callback to M04. Never expose
    the grant, lease, or callback as model/tool arguments.
    """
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
''')

m04_bytes = m04_source.encode("utf-8")
assert git_blob_sha(m04_bytes) == M04_CONTROLLER_BLOB, (git_blob_sha(m04_bytes), M04_CONTROLLER_BLOB)
for name, fragment in (("M03_LEASE_SCOPE", m03_lease_scope), ("M03_SCOPE_FOR_LEASE", m03_scope_for_lease), ("M03_SUPERVISOR_METHOD", m03_supervisor_method)):
    print(name + "_SHA256", hashlib.sha256(fragment.encode("utf-8")).hexdigest())
print("SOURCE_PIN_M03_CORE", M03_CORE_BLOB)
print("SOURCE_PIN_M03_SUPERVISOR", M03_SUPERVISOR_BLOB)
print("SOURCE_PIN_M04_CONTROLLER", git_blob_sha(m04_bytes), "SHA256", hashlib.sha256(m04_bytes).hexdigest())
print("PYTHON", sys.version.split()[0], sys.platform)

class Refusal(Exception):
    pass

@dataclass(frozen=True)
class DocumentGrant:
    project: str
    commit: str = "a" * 40
    sources: tuple = (("README.md", "b" * 40),)

class GitMemory:
    def __init__(self, project):
        self.project = project

SAFE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\Z")

lease_ns = {"dataclass": dataclass, "Any": Any, "time": time, "Refusal": Refusal}
exec(compile(m03_lease_scope, "m03/core.py:LeaseScope", "exec"), lease_ns)
LeaseScope = lease_ns["LeaseScope"]
scope_ns = {"LeaseScope": LeaseScope, "Refusal": Refusal, "re": re, "SAFE_NAME": SAFE_NAME, "time": time}
exec(compile(m03_scope_for_lease, "m03/core.py:Store.scope_for_lease", "exec"), scope_ns)

class FakeStore:
    scope_for_lease = scope_ns["scope_for_lease"]
    def __init__(self, projects=("p1", "p2")):
        self.projects = tuple(projects)
        self.rows = {}
        self.claim_calls = []
        self.next_id = 1
    def claim(self, owner, seconds=30.0, available=("local",), *, allowed_projects=None):
        allowed = tuple(allowed_projects or ())
        self.claim_calls.append((owner, tuple(available), allowed))
        candidates = [p for p in self.projects if p in allowed]
        if not candidates:
            return None
        project = candidates[0]
        ident = f"{self.next_id:064x}"
        self.next_id += 1
        row = {"id": ident, "project": project, "owner": owner,
               "generation": 1, "lease_until": time.time() + seconds, "stopped": False}
        self.rows[ident] = row
        return dict(row)
    def _active(self, lease, now):
        row = self.rows.get(lease.get("id")) if isinstance(lease, dict) else None
        if (row is None or row["owner"] != lease.get("owner")
                or row["generation"] != lease.get("generation")
                or row["lease_until"] <= now or row["stopped"]):
            raise Refusal("LEASE_NOT_ACTIVE")
        return dict(row)
    def stop(self, lease):
        self.rows[lease["id"]]["stopped"] = True

supervisor_ns = {"DocumentGrant": DocumentGrant, "GitMemory": GitMemory, "Refusal": Refusal}
exec(compile(m03_supervisor_method, "m03/supervisor.py:Supervisor.claim_document_scope", "exec"), supervisor_ns)
class Supervisor:
    claim_document_scope = supervisor_ns["claim_document_scope"]
    def __init__(self, store, memories):
        self.store = store
        self.memories = tuple(memories)

# Stub imports needed only to load the full M04 file; the adapter under test is exact.
jarvis_pkg = types.ModuleType("jarvis")
jarvis_pkg.__path__ = []
core_mod = types.ModuleType("jarvis.core")
core_mod.Refusal = Refusal
core_mod.LeaseScope = LeaseScope
github_mod = types.ModuleType("jarvis.github_document")
github_mod.GhReadOnlyGet = object
github_mod.GitHubDocumentReader = object
hermes_mod = types.ModuleType("jarvis.hermes_document")
hermes_mod.bind_document_tool = object
hermes_mod.document_result = object
memory_mod = types.ModuleType("jarvis.memory")
memory_mod.DocumentGrant = DocumentGrant
sys.modules.update({"jarvis": jarvis_pkg, "jarvis.core": core_mod,
                    "jarvis.github_document": github_mod,
                    "jarvis.hermes_document": hermes_mod,
                    "jarvis.memory": memory_mod})
m04_ns = {"__name__": "jarvis.m04_controller", "__package__": "jarvis"}
exec(compile(m04_source, "jarvis/m04_controller.py", "exec"), m04_ns)

binder_calls = []
@contextmanager
def stub_guarded_native_document_controller(native, *, repo, grant, gh, home,
                                               token, max_calls, wall_seconds,
                                               is_running, timeout=12.0):
    binder_calls.append({"native": native, "repo": repo, "grant": grant,
                         "is_running": is_running})
    if is_running() is not True:
        raise Refusal("DOCUMENT_REVOKED")
    yield "synthetic-tool", is_running
m04_ns["guarded_native_document_controller"] = stub_guarded_native_document_controller
adapter = m04_ns["guarded_native_document_controller_from_claim"]

native = object()
def kwargs(supervisor, grant, claim):
    return dict(supervisor=supervisor, native=native, repo="fixture/repo", grant=grant,
                claim=claim, gh="not-used", home="/tmp/private", token="synthetic-only",
                max_calls=1, wall_seconds=1, timeout=1)

def expect_refusal(call, expected):
    before = len(binder_calls)
    try:
        with call:
            raise AssertionError("unexpected adapter admission")
    except Refusal as exc:
        assert str(exc) == expected, (str(exc), expected)
    else:
        raise AssertionError("missing refusal")
    assert len(binder_calls) == before

store = FakeStore()
supervisor = Supervisor(store, [GitMemory("p1"), GitMemory("p2")])
grant_p1 = DocumentGrant("p1")
claim_p1 = supervisor.claim_document_scope(grant_p1)
assert type(claim_p1) is tuple and len(claim_p1) == 2
lease_p1, callback_p1 = claim_p1
scope_p1 = callback_p1.__self__
assert type(scope_p1) is LeaseScope
assert scope_p1._store is store and scope_p1.project == "p1"
assert scope_p1.task_id == lease_p1["id"]
assert scope_p1._owner == lease_p1["owner"]
assert scope_p1._generation == lease_p1["generation"]
assert store.claim_calls[-1][2] == ("p1",)
with adapter(**kwargs(supervisor, grant_p1, claim_p1)) as (tool_name, running):
    assert tool_name == "synthetic-tool"
    assert running is callback_p1
    assert binder_calls[-1]["is_running"] is callback_p1
    assert binder_calls[-1]["grant"] is grant_p1
    assert running() is True
assert len(binder_calls) == 1
print("PASS_EXACT_M03_SUPERVISOR_CLAIM_TO_M04_ADAPTER")
print("PASS_BOUND_LEASESCOPE_STORE_PROJECT_TASK_OWNER_GENERATION_MATCH")
print("PASS_M04_FORWARDS_EXACT_CALLBACK_TO_NATIVE_WRAPPER_STUB")

# Cross-project grant mismatch: P1 lease/callback cannot serve a P2 grant.
expect_refusal(adapter(**kwargs(supervisor, DocumentGrant("p2"), claim_p1)),
               "DOCUMENT_CONTROLLER_SCOPE_INVALID")
print("PASS_CROSS_PROJECT_GRANT_MISMATCH_REFUSED_BEFORE_BINDER")

# Same project, different task lease callback: the callback's __self__ must match the lease.
claim_p1b = supervisor.claim_document_scope(grant_p1)
expect_refusal(adapter(**kwargs(supervisor, grant_p1, (lease_p1, claim_p1b[1]))),
               "DOCUMENT_CONTROLLER_SCOPE_INVALID")
print("PASS_DIFFERENT_LEASE_CALLBACK_REFUSED_BEFORE_BINDER")

# Different Store object cannot borrow a valid scope from another Supervisor.
other_supervisor = Supervisor(FakeStore(), [GitMemory("p1")])
expect_refusal(adapter(**kwargs(other_supervisor, grant_p1, claim_p1)),
               "DOCUMENT_CONTROLLER_SCOPE_INVALID")
print("PASS_CROSS_STORE_SCOPE_REFUSED_BEFORE_BINDER")

# Mutating the lease generation cannot detach it from the frozen LeaseScope snapshot.
stale_lease = dict(lease_p1)
stale_lease["generation"] += 1
expect_refusal(adapter(**kwargs(supervisor, grant_p1, (stale_lease, callback_p1))),
               "DOCUMENT_CONTROLLER_SCOPE_INVALID")
print("PASS_STALE_GENERATION_REFUSED_BEFORE_BINDER")

# Caller-owned boolean callback is not a LeaseScope-bound method.
expect_refusal(adapter(**kwargs(supervisor, grant_p1, (lease_p1, lambda: True))),
               "DOCUMENT_CONTROLLER_SCOPE_INVALID")
print("PASS_CALLER_LAMBDA_REFUSED_BEFORE_BINDER")

# Unadmitted project fails in M03 before Store.claim and before M04.
restricted = Supervisor(FakeStore(), [GitMemory("p1")])
before_claims = len(restricted.store.claim_calls)
before_binders = len(binder_calls)
try:
    restricted.claim_document_scope(DocumentGrant("p2"))
except Refusal as exc:
    assert str(exc) == "DOCUMENT_PROJECT_NOT_ADMITTED"
else:
    raise AssertionError("unadmitted project unexpectedly claimed")
assert len(restricted.store.claim_calls) == before_claims
assert len(binder_calls) == before_binders
print("PASS_UNADMITTED_PROJECT_REFUSED_BEFORE_STORE_CLAIM")
expect_refusal(adapter(**kwargs(restricted, DocumentGrant("p2"), None)),
               "DOCUMENT_SCOPE_NOT_CLAIMED")
print("PASS_M04_EMPTY_CLAIM_REFUSED_BEFORE_BINDER")

# LeaseScope's exact source-backed poll closes after Store STOP.
store.stop(lease_p1)
assert callback_p1() is False
print("PASS_EXACT_LEASESCOPE_POLL_FAILS_CLOSED_AFTER_STOP")

print("SUMMARY 11/11 strict claim adapter assertions PASS; M04 native wrapper and M06 CAS binder are stubs/reused, not executed.")
