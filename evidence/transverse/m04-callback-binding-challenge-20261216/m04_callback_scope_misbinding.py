"""Source-derived harness for M04 project-binding candidate blob 77450c3f..."""
from contextlib import contextmanager
from dataclasses import dataclass
from threading import Event

class Refusal(RuntimeError):
    pass

@dataclass(frozen=True)
class DocumentGrant:
    project: str

counts = {"transport": 0, "reader": 0, "read": 0}

class GhReadOnlyGet:
    def __init__(self, *args, **kwargs):
        counts["transport"] += 1

class GitHubDocumentReader:
    def __init__(self, repo, project, transport, cache_verified_trees=True):
        self.project = project
        counts["reader"] += 1
    def read_document(self, args):
        counts["read"] += 1
        return {"project_read": self.project}

def document_result(grant, args, read_document, running):
    if not running():
        raise Refusal("DOCUMENT_REVOKED")
    return {"grant_project": grant.project, **read_document(args)}

# Logic copied from guarded_document_controller in exact candidate blob.
@contextmanager
def guarded_document_controller(*, repo, grant, m03_scope, gh, home, token,
                                max_calls, wall_seconds, is_running, timeout=12.0):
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
        reader = None
        transport = None

class LeaseScopeFixture:
    def __init__(self, project):
        self.project = project
    def is_running(self):
        return True

p1_scope = LeaseScopeFixture("p1")
p2_grant = DocumentGrant("p2")
base = dict(repo="fixture/repo", grant=p2_grant, gh="fake-gh", home="/tmp/fake-home",
            token="synthetic-only", max_calls=1, wall_seconds=1)

# Negative control: scope tuple p1 vs grant p2 is rejected before transport.
counts.update(transport=0, reader=0, read=0)
try:
    with guarded_document_controller(**base, m03_scope=("task-p1", "p1"),
                                     is_running=p1_scope.is_running):
        raise AssertionError("mismatched scope tuple unexpectedly admitted")
except Refusal as exc:
    assert str(exc) == "DOCUMENT_CONTROLLER_PROJECT_SCOPE"
    assert counts == {"transport": 0, "reader": 0, "read": 0}
    print("PASS_SCOPE_TUPLE_MISMATCH_REJECTED_BEFORE_TRANSPORT", counts)

# Counterexample: tuple and grant both say p2, callback is still bound to p1.
counts.update(transport=0, reader=0, read=0)
with guarded_document_controller(**base, m03_scope=("task-p2", "p2"),
                                 is_running=p1_scope.is_running) as (read, running):
    outcome = read(p2_grant, {"path": "fixture.md"})
assert outcome == {"grant_project": "p2", "project_read": "p2"}
assert counts == {"transport": 1, "reader": 1, "read": 1}
assert p1_scope.project == "p1"
print("FINDING_CALLBACK_NOT_BOUND_TO_M03_SCOPE", {
    "callback_project": p1_scope.project,
    "m03_scope_project": "p2",
    "grant_project": p2_grant.project,
    "outcome": outcome,
    "counts": counts,
})
