import json
from contextlib import contextmanager
from dataclasses import dataclass
from threading import Event

class Refusal(Exception):
    pass

@dataclass(frozen=True)
class DocumentGrant:
    project: str

transport_constructions = []

class GhReadOnlyGet:
    def __init__(self, *args, **kwargs):
        transport_constructions.append("constructed")

class GitHubDocumentReader:
    def __init__(self, repo, project, transport, cache_verified_trees=True):
        self.read_document = lambda grant, path: {"project": project}

def document_result(grant, args, reader, running):
    return {"project": grant.project}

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

def options(scope, guard=lambda: True):
    return dict(repo="fixture/repo", grant=DocumentGrant("p1"), m03_scope=scope,
                gh="synthetic-gh", home="private-home", token="SYNTHETIC_ONLY",
                max_calls=12, wall_seconds=20, is_running=guard)

# Negative: mismatched, absent, malformed, or non-sequence scopes fail
# before the credential-bearing transport is even constructed.
for scope in (["root", "p2"], ["root", None], ["root"], None, "root/p1"):
    before = len(transport_constructions)
    try:
        with guarded_document_controller(**options(scope)):
            raise AssertionError("unexpected admission")
    except Refusal as exc:
        assert str(exc) == "DOCUMENT_CONTROLLER_PROJECT_SCOPE", (scope, exc)
    assert len(transport_constructions) == before

# Positive: exact project binding works for JSON list and internal tuple.
for scope in (["root", "p1"], ("root", "p1")):
    opts = options(scope)
    with guarded_document_controller(**opts) as (read, running):
        assert running() is True
        assert read(opts["grant"], {}) == {"project": "p1"}
    assert running() is False

# Existing STOP and unknown/exception behavior remains fail-closed.
for guard in (lambda: False, lambda: None, lambda: 1,
              lambda: (_ for _ in ()).throw(RuntimeError("PRIVATE"))):
    before = len(transport_constructions)
    try:
        with guarded_document_controller(**options(["root", "p1"], guard)):
            raise AssertionError("unexpected admission")
    except Refusal as exc:
        assert str(exc) == "DOCUMENT_REVOKED"
    assert len(transport_constructions) == before

print(json.dumps({
    "mismatched_or_malformed_scope_refusals": 5,
    "matching_list_and_tuple_scopes": 2,
    "stop_unknown_exception_refusals": 4,
    "transport_constructions": len(transport_constructions),
    "real_credential_or_network": False
}, sort_keys=True))
