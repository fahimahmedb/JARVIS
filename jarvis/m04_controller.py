"""Controller-side M04 wiring, not a new authority or runtime.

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
                                      cache_verified_trees=True,
                                      cache_verified_documents=True)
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
    """Consume an already-claimed M03 LeaseScope pair bound to this grant.

    `claim` is the exact `(lease, scope.is_running)` pair derived from the
    existing M03 execution lease, e.g. via
    `Store.scope_for_lease(lease, expected_project=grant.project)`.
    Do not acquire a second lease here: this adapter never calls `Store.claim`,
    `renew` or `finish`; the trusted caller retains the same lease for its
    existing lifecycle. The lease is never a model/tool argument.

    When the trusted synthetic producer provides
    `grant, claim = supervisor.document_scope_for_lease(lease)`, pass that
    exact pair unchanged. This adapter checks lease identity and project;
    it does not independently establish the origin of the grant sources.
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
