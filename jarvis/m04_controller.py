"""Controller-side M04 wiring, not a new authority or runtime.

Use only within an independently admitted controller process/UID. The caller
owns the actual M03 authority, credential delivery, repo and immutable grant.
Never instantiate this context in AIAgent or expose it to model/tool arguments.
"""
from contextlib import contextmanager
from threading import Event
from typing import Protocol

from .core import Refusal
from .github_document import GhReadOnlyGet, GitHubDocumentReader
from .hermes_document import document_result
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

class _M03LeaseScope(Protocol):
    """Structural contract of the in-process M03 LeaseScope handle."""

    project: str

    def is_running(self) -> bool: ...


@contextmanager
def guarded_document_controller_from_lease_scope(
        *, repo, grant, gh, home, token, max_calls, wall_seconds,
        lease_scope: _M03LeaseScope, timeout=12.0):
    """Consume the project-bound M03 lease scope through the existing M04 latch.

    The caller must obtain lease_scope from trusted M03 Store.scope_for_lease()
    using grant.project as expected_project. This adapter checks the exposed
    project and poll contract; it does not authenticate object provenance or
    make remote effects atomic with STOP/lease expiry.
    """
    if type(grant) is not DocumentGrant:
        raise Refusal("DOCUMENT_CONTROLLER_CONFIG_INVALID")
    try:
        scope_project = lease_scope.project
        is_running = lease_scope.is_running
    except Exception:
        raise Refusal("DOCUMENT_CONTROLLER_SCOPE_INVALID") from None
    if (type(scope_project) is not str or scope_project != grant.project
            or not callable(is_running)):
        raise Refusal("DOCUMENT_CONTROLLER_SCOPE_INVALID")

    with guarded_document_controller(
            repo=repo, grant=grant, gh=gh, home=home, token=token,
            max_calls=max_calls, wall_seconds=wall_seconds,
            is_running=is_running, timeout=timeout) as result:
        yield result
