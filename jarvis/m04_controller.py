"""Controller-side M04 wiring, not a new authority or runtime.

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
