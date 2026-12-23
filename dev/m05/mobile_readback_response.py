"""M05 DEV · Scope a read-only mobile response to a trusted publication snapshot.

No listener, login, credential store, task execution, or production route is
defined here. An authenticated producer supplies the permit; an authorized
body renderer supplies a candidate already bound to that permit. The publisher
still owns authorization/STOP fencing at its actual commit boundary.
"""
from __future__ import annotations

from contextlib import AbstractContextManager
from dataclasses import dataclass
import hashlib
import hmac
import re
from typing import Callable, TypeVar


IDENT=re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
SHA256=re.compile(r"[a-f0-9]{64}")
MAX_HTML=65_536
CSP="default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
SAFE_HEADERS=(
    ("Cache-Control","private, no-store, max-age=0"),
    ("Vary","Authorization"),
    ("Content-Security-Policy",CSP),
    ("Referrer-Policy","no-referrer"),
    ("X-Content-Type-Options","nosniff"),
)
NOT_FOUND=b"Lecture indisponible."
NO_RESULT="""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="no-referrer">
<title>JARVIS · Lecture DEV</title><style>body{margin:0;padding:16px;background:#f1f5f8;color:#14243c;font:16px/1.5 system-ui,sans-serif;overflow-wrap:anywhere}main{max-width:640px;margin:auto}h1{font-size:clamp(24px,6vw,32px);line-height:1.15}</style></head>
<body><main data-brief-profile="unavailable">
<small>JARVIS / ESSAI DE DÉVELOPPEMENT HORS LIGNE</small>
<h1>Brief non disponible pour cette demande</h1>
<p>Aucun brief vérifié à afficher pour cette demande.</p>
</main></body></html>""".encode()


@dataclass(frozen=True)
class ReadScope:
    recipient: str
    request_id: str
    attempt: int
    stop_epoch: int
    projection_sha256: str
    stopped: bool=False


@dataclass(frozen=True)
class Candidate:
    scope: ReadScope
    html: bytes


@dataclass(frozen=True)
class Response:
    status: int
    headers: tuple[tuple[str,str], ...]
    body: bytes
    scope: ReadScope|None=None


def _positive_number(n, floor):
    return type(n) is int and floor<=n<=2**53-1


def _is_text(value, regex):
    return type(value) is str and bool(regex.fullmatch(value))


def valid(scope, expected_request):
    return (type(scope) is ReadScope and _is_text(expected_request,IDENT)
            and _is_text(scope.recipient,IDENT) and _is_text(scope.request_id,IDENT) and scope.request_id==expected_request
            and _positive_number(scope.attempt,1) and _positive_number(scope.stop_epoch,0)
            and _is_text(scope.projection_sha256,SHA256) and type(scope.stopped) is bool)


def _response(status,body,*,html,scope=None):
    return Response(status,SAFE_HEADERS+(("Content-Type","text/html; charset=utf-8" if html else
                                        "text/plain; charset=utf-8"),),body,scope)


def _hidden():
    return _response(404,NOT_FOUND,html=False)


def _unavailable(scope):
    return _response(200,NO_RESULT,html=True,scope=scope)


def _verified(pending,scope):
    if (type(pending) is not Candidate or type(pending.scope) is not ReadScope or pending.scope!=scope or type(pending.html) is not bytes
            or not 1<=len(pending.html)<=MAX_HTML or not pending.html.startswith(b"<!doctype html>")):
        return False
    return hmac.compare_digest(hashlib.sha256(pending.html).hexdigest(),scope.projection_sha256)


def read_response(
    request_id: str,
    *,
    authorized_scope: Callable[[],ReadScope|None],
    load_candidate: Callable[[ReadScope],Candidate|None],
) -> Response:
    """Return one immutable body; never a source error, cached document or digest.

    The caller must pass the same trusted scope provider twice. Absence of
    identity is deliberately indistinguishable from an unavailable request.
    When authorized, a withheld result is a neutral screen, not proof of a
    zero-result search, successful task, current STOP or service outage.
    """
    def permitted():
        try:
            return authorized_scope()
        except Exception:
            return None

    initial=permitted()
    if not valid(initial,request_id):
        return _hidden()
    if initial.stopped:
        return _unavailable(initial)
    try:
        candidate=load_candidate(initial)
    except Exception:
        candidate=None
    current=permitted()
    if not valid(current,request_id) or current.recipient!=initial.recipient:
        return _hidden()
    if current!=initial or not _verified(candidate,current):
        return _unavailable(current)
    return _response(200,candidate.html,html=True,scope=current)


T=TypeVar("T")


def finish_response(
    request_id: str,
    prepared: Response,
    *,
    locked_scope: Callable[[],AbstractContextManager[ReadScope|None]],
    publish: Callable[[Response],T],
) -> T:
    """Hand off bytes once, while an authorized caller still holds its scope guard.

    The guard must describe the same request/recipient store as the source
    permit and be held while the sink accepts the selected bytes. It is not
    a cross-process transaction or proof of network delivery. If entering
    the guard or emitting bytes fails, do not attempt a second publication.
    Only responses prepared in this process may reach this function.
    """
    if type(prepared) is not Response or not valid(prepared.scope,request_id):
        return publish(_hidden())
    with locked_scope() as latest:
        if not valid(latest,request_id) or latest.recipient!=prepared.scope.recipient:
            return publish(_hidden())
        if latest!=prepared.scope or latest.stopped or prepared.body==NO_RESULT:
            return publish(_unavailable(latest))
        if prepared.status!=200 or not _verified(Candidate(latest,prepared.body),latest):
            return publish(_unavailable(latest))
        return publish(_response(200,prepared.body,html=True,scope=latest))
