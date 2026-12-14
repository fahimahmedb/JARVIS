"""M05 independent DEV review, actual native verification excerpts; synthetic only."""
from __future__ import annotations
import asyncio
import base64
import hashlib
import hmac
import json
import logging
import os
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Optional
from fastapi.responses import JSONResponse
from starlette.requests import Request
from starlette.concurrency import run_in_threadpool

ROOT=Path(__file__).resolve().parent
raw=(ROOT/'candidate.py').read_bytes()
assert hashlib.sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()=='a9ceb4c5821ff66a81337eaf970381179addd8a1'
SOURCES={
'session': '''@dataclass(frozen=True)
class Session:
    """A verified interactive identity (from ``complete_login`` / ``verify_session``). All fields
    mandatory; providers without orgs set ``org_id=""``. The tokens are opaque to Hermes."""
    user_id: str
    email: str
    display_name: str
    org_id: str
    provider: str
    expires_at: int  # unix seconds; the access_token's exp claim
    access_token: str
    refresh_token: str
    issuer: str = ""  # Verified issuer; empty for non-federated providers.


''',
'peek': '''def peek_session(request: Request):
    """The verified Session a request to a PUBLIC path carries, or ``None``, with the gate's own
    checks (Webapp sign-in binding, bearers only a native app was given) and none of its side
    effects: no refresh, no cookie writes, no audit records, no 401. A public route uses it to
    decide how much to show; an expired or unverifiable session reads as signed out."""
    bearer = _extract_bearer(request)
    if bearer:
        try:
            return verify_bearer(request, bearer)
        except ProviderError:
            return None
    gateway = webapp_sign_in.cookie_gateway(request)
    access_token, _rt = read_session_cookies(request, gateway)
    if not access_token and not _rt:
        return _session_token_header_session(request)
    if not access_token or (webapp_sign_in.applies(request) and not webapp_sign_in.check(request)):
        return None
    provider_hint = read_session_provider(request, gateway)
    try:
        return _verify_access_token(
            request, access_token=access_token, provider_hint=provider_hint, audit=False)
    except ProviderError:
        return None


''',
'verify': '''def _verify_access_token(
    request: Request, *, access_token: str, provider_hint: str | None = None, audit: bool = True):
    """Run ``verify_session`` across the provider stack; Session or ``None``. ``audit=False`` is
    the native-app bearer path (no cookie, no server-side refresh — the desktop rotates via
    ``/auth/native/refresh``); 503-on-outage semantics come from :func:`scan_session_providers`."""
    def _audit_unreachable(provider):
        if audit:
            audit_log(AuditEvent.SESSION_VERIFY_FAILURE, provider=provider.name,
                      reason="provider_unreachable", ip=_client_ip(request))

    return scan_session_providers(
        provider_hint, lambda p: p.verify_session(access_token=access_token),
        phase="verify" if audit else "bearer verify", log=_log, on_unreachable=_audit_unreachable)


''',
'sign': '''def _sign(payload: dict, secret: bytes) -> str:
    raw = json.dumps(payload, separators=(",", ":")).encode()
    sig = hmac.new(secret, raw, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(raw + sig).decode()


''',
'unsign': '''def _unsign(token: str, secret: bytes, kind: str) -> Optional[dict]:
    """Return the payload if the signature is valid, ``kind`` matches and it
    is unexpired; ``None`` otherwise (including on any decode error)."""
    try:
        blob = base64.urlsafe_b64decode(token.encode())
        if len(blob) <= _SIG_LEN:
            return None
        raw, sig = blob[:-_SIG_LEN], blob[-_SIG_LEN:]
        expected = hmac.new(secret, raw, hashlib.sha256).digest()
        if not hmac.compare_digest(sig, expected):
            return None
        payload = json.loads(raw)
    except Exception:
        return None
    if payload.get("kind") != kind or payload.get("exp", 0) <= int(time.time()):
        return None
    return payload


''',
'provider_verify': '''    def verify_session(self, *, access_token: str) -> Optional[Session]:
        payload = _unsign(access_token, self._secret, "access")
        if payload is None or self._is_revoked(payload):
            return None
        return self._session(str(payload.get("sub", "")), int(payload["exp"]), access_token, "")

''',
'load': '''    def _load_revoked(self) -> None:
        """Merge the revocation file (another process sharing the secret, or this one before a
        restart, may have written it) plus any in-process revocations whose disk write failed.
        Read every time: a replacement can keep the old mtime on a coarse-timestamp filesystem,
        and skipping it would also let this process's next write drop that revocation. The file
        only holds unexpired logouts, so the read is small."""
        stored = read_json_or_empty(self._revoked_path)
        self._revoked.update({str(k): v for k, v in stored.items() if isinstance(v, int)})
        for sid, exp in self._unsaved_revoked.snapshot(int(time.time())).items():
            if exp > self._revoked.get(sid, 0):
                self._revoked[sid] = exp

''',
'revoked': '''    def _is_revoked(self, payload: dict) -> bool:
        sid = payload.get("sid")
        if not sid:
            return True
        self._load_revoked()
        return self._revoked.get(str(sid), 0) > int(time.time())

''',
'provider_session': '''    def _session(self, user_id: str, exp: int, access_token: str, refresh_token: str) -> Session:
        return Session(
            user_id=user_id, email="", display_name=user_id, org_id="", provider=self.name,
            expires_at=exp, access_token=access_token, refresh_token=refresh_token)


'''}
PINS={'session':(507,'3ddef2c4'),'peek':(1151,'e58efe2b'),'verify':(843,'328e9757'),
      'sign':(225,'ecd96463'),'unsign':(735,'26185633'),'provider_verify':(316,'c810dc00'),
      'load':(801,'9b9f86da'),'revoked':(222,'7432087c'),'provider_session':(300,'c8479ba7')}
for name,s in SOURCES.items():
    h=2166136261
    for c in s: h=((h^ord(c))*16777619)&0xffffffff
    assert (len(s),f'{h:08x}')==PINS[name],name
    print('SOURCE',name,hashlib.sha256(s.encode()).hexdigest(),flush=True)
for name in ('session','peek','verify','sign','unsign'):
    exec(compile('from __future__ import annotations\n'+SOURCES[name],name,'exec'),globals())
exec(compile('from __future__ import annotations\nclass Provider:\n    name="basic"\n'+''.join(SOURCES[n] for n in ('provider_verify','load','revoked','provider_session')),'provider','exec'),globals())
exec(compile(raw,'candidate.py','exec'),globals())

# Explicit doubles: provider registry/config, clock, cookie names and Webapp binding,
# file-reader dependency (real isolated file I/O), unsaved revocation registry.
_SIG_LEN=32
OWNER=('basic','','fixture-owner','')
NO_STORE={'Cache-Control':'no-store'}
_log=logging.getLogger('review')
class ProviderError(Exception): pass
_extract_bearer=lambda r: None
_session_token_header_session=lambda r: None
read_session_cookies=lambda r,g:(r.cookies.get('fixture_access',''),'')
read_session_provider=lambda r,g:'basic'
webapp_sign_in=SimpleNamespace(cookie_gateway=lambda r:None,applies=lambda r:True,check=lambda r: state.binding)

def scan_session_providers(hint,callback,**kwargs):
    state.verifications+=1
    assert hint=='basic' and kwargs['phase']=='bearer verify'
    return callback(state.provider)

def read_json_or_empty(path):
    state.file_reads+=1
    return json.loads(path.read_text())

time=SimpleNamespace(time=lambda:state.now)

def observe(grant):
    assert grant=='fixture-grant'
    state.observations+=1
    return state.during()

class Review(unittest.TestCase):
    def setUp(self):
        global state
        self.scratch=tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(self.scratch.cleanup)
        path=Path(self.scratch.name)/'revocations.json'
        path.write_text('{}')
        provider=Provider()
        provider._secret=os.urandom(32)
        provider._revoked_path=path
        provider._revoked={}
        provider._unsaved_revoked=SimpleNamespace(snapshot=lambda n:{})
        state=SimpleNamespace(provider=provider,now=100,binding=True,verifications=0,
            file_reads=0,observations=0,during=lambda:{'proof':'fixture'})
    def request(self, *, user='fixture-owner', valid=True):
        token=_sign({'sub':user,'sid':'fixture-sid','kind':'access','exp':110},state.provider._secret if valid else b'x'*32)
        app=SimpleNamespace(state=SimpleNamespace(ui_surface='webapp',auth_required=True,m05_consultation_grant='fixture-grant'))
        return Request({'type':'http','method':'GET','path':'/fixture','query_string':b'',
                        'headers':[(b'cookie',b'fixture_access='+token.encode())],'app':app})
    def run_request(self,request=None):
        r=asyncio.run(consultation_status(request or self.request()))
        self.assertEqual(r.headers['cache-control'],'no-store')
        return r.status_code,json.loads(r.body)
    def revoke(self, *, value={'proof':'fixture'}):
        p=state.provider._revoked_path
        st=p.stat()
        tmp=p.with_suffix('.next')
        tmp.write_text(json.dumps({'fixture-sid':200}))
        os.utime(tmp,ns=(st.st_atime_ns,st.st_mtime_ns))
        os.replace(tmp,p)
        self.assertEqual(p.stat().st_mtime_ns,st.st_mtime_ns)
        return value
    def test_nominal_two_native_verifications(self):
        self.assertEqual(self.run_request(),(200,{'proof':'fixture'}))
        self.assertEqual((state.verifications,state.file_reads,state.observations),(2,2,1))
    def test_revocation_file_replacement_same_mtime(self):
        state.during=self.revoke
        self.assertEqual(self.run_request(),(401,{'detail':'Unauthorized'}))
        self.assertEqual((state.verifications,state.file_reads,state.observations),(2,2,1))
    def test_expiry_at_exact_boundary(self):
        def expire():
            state.now=110
            return {'proof':'fixture'}
        state.during=expire
        self.assertEqual(self.run_request(),(401,{'detail':'Unauthorized'}))
        self.assertEqual((state.verifications,state.file_reads,state.observations),(2,1,1))
    def test_binding_changes_between_checks(self):
        def unbind():
            state.binding=False
            return {'proof':'fixture'}
        state.during=unbind
        self.assertEqual(self.run_request(),(401,{'detail':'Unauthorized'}))
        self.assertEqual((state.verifications,state.observations),(1,1))
    def test_bad_signature_or_owner_no_observation(self):
        for request in (self.request(valid=False),self.request(user='other-fixture')):
            self.assertEqual(self.run_request(request),(401,{'detail':'Unauthorized'}))
        self.assertEqual(state.observations,0)
    def test_unavailable_and_revoked_no_data_next_request_denied(self):
        state.during=lambda:self.revoke(value=None)
        self.assertEqual(self.run_request(),(503,{'source':'UNAVAILABLE','execution':'UNKNOWN','verified_completion':'UNKNOWN'}))
        self.assertEqual(self.run_request(),(401,{'detail':'Unauthorized'}))
        self.assertEqual(state.observations,1)

if __name__=='__main__':
    print('PID',os.getpid(),flush=True)
    unittest.main(verbosity=2)
