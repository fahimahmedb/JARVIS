"""DEV opt-in: existing Hermes browser authentication -> JARVIS read-only frame.

No registration, network, credential installation or login implementation.
"""
from contextlib import contextmanager
from dataclasses import dataclass, field
import hmac
import sqlite3

from native_release import AlreadyHandedOff, Grant, HEADERS, NativeRelease, UNAVAILABLE
from private_trial_window import PrivateTrialWindow

@dataclass(frozen=True)
class OwnerRoute:
    subject: str = field(repr=False)
    recipient: str = field(repr=False)
    path: str

@dataclass(frozen=True)
class Frame:
    status: int
    headers: tuple
    body: bytes = field(repr=False)

BROWSER_HEADERS=tuple((key,"Authorization, Cookie" if key=="Vary" else value) for key,value in HEADERS)
NEUTRAL=Frame(200,BROWSER_HEADERS,UNAVAILABLE)

class LocalMailbox:
    """Assign one bounded frame in memory; no callback, IO or retry."""
    def __init__(self):
        self.frame=None

    def append(self,status,headers,body):
        if self.frame is not None:
            raise AlreadyHandedOff("local response already assigned")
        if status!=200 or headers!=HEADERS or type(body) is not bytes or not 1<=len(body)<=65536:
            raise ValueError("invalid private response frame")
        self.frame=Frame(status,BROWSER_HEADERS,body)

def _same(a,b):
    return (type(a) is str and type(b) is str and 0<len(a)<=2048 and 0<len(b)<=2048
            and hmac.compare_digest(a.encode(),b.encode()))

def _browser_request(req,cfg):
    state=req.state
    host=req.app.state
    if (getattr(host,"auth_required",None) is not True or getattr(host,"ui_surface",None)!="webapp"
            or req.method!="GET" or req.url.path!=cfg.path or req.url.query
            or req.headers.get("authorization") or getattr(state,"token_authenticated",None)
            or getattr(state,"native_http_principal",None)):
        return None
    s=getattr(state,"session",None)
    g=getattr(state,"webapp_sign_in",None)
    t=getattr(s,"access_token",None)
    if getattr(s,"provider",None)!="basic" or not _same(getattr(s,"user_id",None),cfg.subject):
        return None
    if type(g) is not str or not g or len(g)>2048 or type(t) is not str or not t or len(t)>2048:
        return None
    return t,g

class NativeBrowserBridge:
    """Host supplies one gate shared by every real session/credential mutation.

    Only a trusted host decides private ingress and the owner-to-recipient map.
    No default gate/provider/route and no user-supplied scope.
    """
    def __init__(self, *, owner_route, browser_gate, verify_basic, recheck_generation,
                 private_ingress_admits, resolve_grant, make_release, trial_window=None):
        if (type(owner_route) is not OwnerRoute
                or (trial_window is not None and (type(trial_window) is not PrivateTrialWindow
                    or not trial_window.matches_route(owner_route.subject,owner_route.recipient)))
                or not all(callable(v) for v in
                (browser_gate,verify_basic,recheck_generation,private_ingress_admits,resolve_grant,make_release))):
            raise ValueError("explicit native authority is required")
        self.cfg,self.gate,self.verify,self.generation,self.private,self.grant,self.release=(
            owner_route,browser_gate,verify_basic,recheck_generation,private_ingress_admits,resolve_grant,make_release)
        self.window=trial_window

    def _active(self):
        return self.window is None or self.window.active()

    def _ingress(self,request):
        return self._active() and self.private(request) is True

    def serve(self,request,*, after_prepare=None):
        """Return at most one bounded frame. after_prepare is a fixture seam."""
        try:
            captured=_browser_request(request,self.cfg) if self._ingress(request) else None
        except (OSError, RuntimeError, AttributeError, TypeError, ValueError):
            return NEUTRAL
        if captured is None:
            return NEUTRAL
        token,generation=captured

        @contextmanager
        def read_authority():
            with self.gate():
                permit=None
                # Previously authenticated request.state is not current authority.
                current=self.verify(access_token=token) if self._ingress(request) else None
                if (getattr(current,"provider",None)=="basic"
                        and _same(getattr(current,"user_id",None),self.cfg.subject)
                        and _same(self.generation(request),generation)):
                    candidate=self.grant(current.user_id)
                    if (type(candidate) is Grant and _same(candidate.recipient,self.cfg.recipient)
                            and (self.window is None or self.window.permits_result(
                                candidate.recipient,candidate.task_id,candidate.receipt_sha256))):
                        permit=candidate
                yield permit

        handoff=LocalMailbox()
        try:
            release=self.release(read_authority)
            if type(release) is not NativeRelease:
                return NEUTRAL
            prepared=release.prepare(self.cfg.recipient)
            if after_prepare is not None:
                after_prepare()
            def accept(status,headers,body):
                # Last local handoff under the same controller fence. A request
                # already in progress cannot disclose a frame at/after expiry.
                if not self._active():
                    body=UNAVAILABLE
                handoff.append(status,headers,body)
            release.handoff(self.cfg.recipient,prepared,accept)
            return handoff.frame
        except (AlreadyHandedOff, OSError, sqlite3.Error, RuntimeError, TypeError, ValueError, AttributeError):
            # Unknown or failed acceptance: forbid a fallback or second write.
            return None
