import hashlib, sys, textwrap, types
from dataclasses import dataclass

M03_SUPERVISOR_BLOB = "1abc6f00e0433c47b7ce999c20a2a374989b14cb"
M04_CONTROLLER_BLOB = "77450c3f3bdbb204b610fe25c7c974a6814b2a56"

def git_blob_sha(data: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()

m04_source = '''"""Controller-side M04 wiring, not a new authority or runtime.

Use only within an independently admitted controller process/UID. The caller
owns the actual M03 authority, credential delivery, repo and immutable grant.
Never instantiate this context in AIAgent or expose it to model/tool arguments.
"""
from contextlib import contextmanager
from threading import Event

from .core import Refusal
from .github_document import GhReadOnlyGet, GitHubDocumentReader
from .hermes_document import document_result
from .memory import DocumentGrant

@contextmanager
def guarded_document_controller(*, repo, grant, m03_scope, gh, home, token,
                                max_calls, wall_seconds, is_running, timeout=12.0):
    """Reuse exact GET and projection; share one fail-closed latch for this job.

    m03_scope must be the exact scope value from the trusted M03 status;
    element 1 is its project identifier. The caller must not derive it from
    the M04 grant, model or mobile client. This check binds project identity
    only; it does not prove status freshness, STOP/quiescence, credential
    isolation or admission.

    A false/unknown/exception from the trusted external guard is terminal for
    these callbacks, including refusal before the first GET. A fresh context
    is not itself a fresh admission: M03 must establish that separately.
    No atomicity with remote effects, credential isolation or OS STOP is
    established by this helper. It does not retrieve or persist credentials.
    """
    if type(grant) is not DocumentGrant or not callable(is_running):
        raise Refusal("DOCUMENT_CONTROLLER_CONFIG_INVALID")
    if (type(m03_scope) not in (tuple, list) or len(m03_scope) < 2
            or type(m03_scope[1]) is not str or m03_scope[1] != grant.project):
        raise Refusal("DOCUMENT_CONTROLLER_PROJECT_SCOPE")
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
'''

m03_method = textwrap.dedent('''\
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
method_sha256 = hashlib.sha256(m03_method.encode("utf-8")).hexdigest()
print("SOURCE_PIN_M03_SUPERVISOR", M03_SUPERVISOR_BLOB, "lines=56-74")
print("SOURCE_PIN_M04_CONTROLLER", git_blob_sha(m04_bytes), "sha256=" + hashlib.sha256(m04_bytes).hexdigest())
print("M03_METHOD_SLICE_SHA256", method_sha256)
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

counters = {"transport_ctor": 0, "reader_ctor": 0, "reads": 0}

class GhReadOnlyGet:
    def __init__(self, *args, **kwargs):
        counters["transport_ctor"] += 1
        self.is_running = kwargs["is_running"]

class GitHubDocumentReader:
    def __init__(self, repo, project, transport, cache_verified_trees=True):
        counters["reader_ctor"] += 1
        self.project = project
        self.transport = transport
    def read_document(self, grant, args):
        if not self.transport.is_running():
            raise Refusal("DOCUMENT_REVOKED")
        counters["reads"] += 1
        return {"project": grant.project, "path": args["path"], "synthetic": True}

def document_result(grant, args, read_document, running):
    if running() is not True:
        raise Refusal("DOCUMENT_REVOKED")
    result = read_document(grant, args)
    if running() is not True:
        raise Refusal("DOCUMENT_REVOKED")
    return result

jarvis_pkg = types.ModuleType("jarvis")
jarvis_pkg.__path__ = []
core_mod = types.ModuleType("jarvis.core")
core_mod.Refusal = Refusal
github_mod = types.ModuleType("jarvis.github_document")
github_mod.GhReadOnlyGet = GhReadOnlyGet
github_mod.GitHubDocumentReader = GitHubDocumentReader
hermes_mod = types.ModuleType("jarvis.hermes_document")
hermes_mod.document_result = document_result
memory_mod = types.ModuleType("jarvis.memory")
memory_mod.DocumentGrant = DocumentGrant
sys.modules.update({"jarvis": jarvis_pkg, "jarvis.core": core_mod,
                    "jarvis.github_document": github_mod,
                    "jarvis.hermes_document": hermes_mod,
                    "jarvis.memory": memory_mod})
m04_ns = {"__name__": "jarvis.m04_controller", "__package__": "jarvis"}
exec(compile(m04_source, "jarvis/m04_controller.py", "exec"), m04_ns)
guarded_document_controller = m04_ns["guarded_document_controller"]

class LeaseScope:
    def __init__(self, store, lease):
        self.store, self.lease = store, lease
    def is_running(self):
        return self.store.live.get(self.lease["id"], False)

class FakeStore:
    def __init__(self):
        self.candidates = [{"id": "1" * 64, "project": "p1", "priority": 1},
                           {"id": "2" * 64, "project": "p2", "priority": 99}]
        self.live = {}
        self.claim_calls = []
    def claim(self, owner, seconds=30.0, available=("local",), *, allowed_projects=None):
        self.claim_calls.append((owner, seconds, tuple(available), tuple(allowed_projects or ())))
        eligible = [x for x in self.candidates if x["project"] in tuple(allowed_projects or ())]
        if not eligible:
            return None
        chosen = max(eligible, key=lambda x: x["priority"])
        lease = {"id": chosen["id"], "project": chosen["project"],
                 "owner": owner, "generation": 1, "status": "LEASED"}
        self.live[lease["id"]] = True
        return lease
    def scope_for_lease(self, lease, expected_project):
        assert lease["project"] == expected_project
        return LeaseScope(self, lease)

method_ns = {"DocumentGrant": DocumentGrant, "GitMemory": GitMemory, "Refusal": Refusal}
exec(compile(m03_method, "m03/Supervisor.claim_document_scope.pyfrag", "exec"), method_ns)
class DeterministicBackend:
    pass

class Supervisor:
    def __init__(self,store:FakeStore,memories:list[GitMemory],backend=None):
        if not 1<=len(memories)<=10 or len({m.project for m in memories})!=len(memories):
            raise Refusal("INVALID_PROJECT_CATALOG")
        self.store=store
        self.memories=tuple(memories)
        self.backend=backend if backend is not None else DeterministicBackend()
    claim_document_scope = method_ns["claim_document_scope"]

def controller_kwargs(grant, scope, callback):
    return dict(repo="fixture/repo", grant=grant, m03_scope=scope,
                gh="synthetic-gh-not-executed", home="/tmp/r07-private-home",
                token="synthetic-only", max_calls=5, wall_seconds=5,
                is_running=callback, timeout=1)

store = FakeStore()
supervisor = Supervisor(store, [GitMemory("p1"), GitMemory("p2")])
grant_p1 = DocumentGrant("p1")
lease, callback = supervisor.claim_document_scope(grant_p1)
assert lease["project"] == "p1"
assert store.claim_calls[-1][3] == ("p1",)
scope_p1 = (lease["id"], lease["project"])
with guarded_document_controller(**controller_kwargs(grant_p1, scope_p1, callback)) as (read, running):
    result = read(grant_p1, {"path": "README.md"})
    assert result == {"project": "p1", "path": "README.md", "synthetic": True}
    assert running() is True
    store.live[lease["id"]] = False
    assert running() is False
    store.live[lease["id"]] = True
    assert running() is False
    try:
        read(grant_p1, {"path": "README.md"})
    except Refusal as exc:
        assert str(exc) == "DOCUMENT_REVOKED"
    else:
        raise AssertionError("revoked controller accepted another read")
assert counters == {"transport_ctor": 1, "reader_ctor": 1, "reads": 1}
print("PASS_M03_SUPERVISOR_LEASE_TO_M04_PROJECT_BOUND_CONTROLLER")
print("PASS_PROJECT_SCOPE_FROM_EXACT_LEASE_P1_ONLY")
print("PASS_STOP_REVOCATION_STICKY_NO_SECOND_READ")

grant_p2 = DocumentGrant("p2")
before = dict(counters)
try:
    with guarded_document_controller(**controller_kwargs(grant_p2, scope_p1, callback)):
        raise AssertionError("mismatched project scope unexpectedly admitted")
except Refusal as exc:
    assert str(exc) == "DOCUMENT_CONTROLLER_PROJECT_SCOPE"
else:
    raise AssertionError("missing refusal")
assert counters == before
print("PASS_CROSS_PROJECT_GRANT_MISMATCH_REFUSED_BEFORE_TRANSPORT")

for bad_scope in (None, "p1", ("lease-only",), ("lease-id", None), ("lease-id", "p2")):
    before = dict(counters)
    try:
        with guarded_document_controller(**controller_kwargs(grant_p1, bad_scope, callback)):
            raise AssertionError("malformed scope unexpectedly admitted")
    except Refusal as exc:
        assert str(exc) == "DOCUMENT_CONTROLLER_PROJECT_SCOPE"
    else:
        raise AssertionError("missing refusal")
    assert counters == before
print("PASS_MALFORMED_OR_WRONG_PROJECT_SCOPE_REFUSED_BEFORE_TRANSPORT")

store.live[lease["id"]] = False
before = dict(counters)
try:
    with guarded_document_controller(**controller_kwargs(grant_p1, scope_p1, callback)):
        raise AssertionError("stopped lease unexpectedly admitted")
except Refusal as exc:
    assert str(exc) == "DOCUMENT_REVOKED"
else:
    raise AssertionError("missing refusal")
assert counters == before
print("PASS_PRESTOP_REFUSED_BEFORE_TRANSPORT")
print("SUMMARY 6/6 composition assertions PASS; M03 Store and M04 GH/reader/result are fixtures/stubs.")
