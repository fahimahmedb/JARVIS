"""Only the new browser authorization seam; reuses actual Hermes functions."""
import argparse
import ast
import hashlib
import hmac
from pathlib import Path
import runpy
import secrets
import sys
import tempfile
import threading
from types import ModuleType, SimpleNamespace as NS
from typing import Optional
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
SUB=runpy.run_path(str(HERE/"test_native_release.py"))
from native_browser_bridge import NativeBrowserBridge, OwnerRoute, NEUTRAL, LocalMailbox

PINS={
 "hermes_cli/dashboard_auth/cookies.py":"4e3bfee0f5e090f0f502ac2e079e9f633a1a6a5e",
 "hermes_cli/webapp_sign_in.py":"903e029f625e8b21d727a7b226fa4066090dc6b6",
 "hermes_cli/browser_credential.py":"c7580598b1ec49fc30ddb275d7307d40fcc3e178",
}
ROUTE="/dev/mobile/decision"

def functions(path, wanted, context):
    b=(SOURCE/path).read_bytes()
    if hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()!=PINS[path]:
        raise ValueError("unexpected native source blob")
    selected=[x for x in ast.parse(b).body if isinstance(x,ast.FunctionDef) and x.name in wanted]
    if {x.name for x in selected}!=set(wanted):
        raise ValueError("native source functions changed")
    exec(compile(ast.Module(body=selected,type_ignores=[]),path,"exec"),context)
    return context

class BrowserGate(SUB["Review"]):
    @classmethod
    def setUpClass(cls):
        temp=tempfile.TemporaryDirectory(prefix="m05-reused-auth-")
        cls.addClassCleanup(temp.cleanup)
        cls.home=Path(temp.name)
        probe=runpy.run_path(str(SOURCE/"m05_native_auth_probe.py"))
        cls.native,*_=probe["native_modules"](probe["load_sources"](NS(source=SOURCE)),cls.home)
        cls.password=secrets.token_urlsafe(27)
        cls.password_hash=cls.native["hash_password"](cls.password)
        cls.key=secrets.token_bytes(32)

    def setUp(self):
        super().setUp()
        recipient=SUB["RECIPIENT"]
        self.provider=self.native["BasicAuthProvider"](username=recipient,password_hash=self.password_hash,secret=self.key)
        self.token=[secrets.token_urlsafe(30)]
        self.gate_mutex=threading.RLock()
        self.private=True
        self.request=NS(app=NS(state=NS(ui_surface="webapp",auth_required=True,webapp_home=self.home)),
                        state=NS(),method="GET",url=NS(path=ROUTE,query=""),headers={},cookies={})
        self.open_generation_fixture()
        self.original_session=self.provider.complete_password_login(username=recipient,password=self.password)
        self.request.state.session=self.original_session
        self.assertTrue(self.sign["check"](self.request))
        self.permit=self.original
        self.bridge=NativeBrowserBridge(owner_route=OwnerRoute(recipient,recipient,ROUTE),
             browser_gate=lambda:self.gate_mutex,verify_basic=self.provider.verify_session,recheck_generation=self.generation,
             private_ingress_admits=lambda r:self.private,resolve_grant=lambda _:self.permit,make_release=self.release_with)

    def open_generation_fixture(self):
        ctx={"Request":NS,"Optional":Optional,"_NAME_VARIANTS":("__Host-","__Secure-",""),
             "WEBAPP_SIGNIN_COOKIE":"hermes_webapp_signin","prefix_from_request":lambda r:"",
             "detect_https":lambda r:True}
        cookies=functions("hermes_cli/dashboard_auth/cookies.py",
             {"gateway_cookie_name","_resolved_name","_read_with_fallback","read_webapp_signin_cookie"},ctx)
        cookie_module=ModuleType("hermes_cli.dashboard_auth.cookies")
        cookie_module.read_webapp_signin_cookie=cookies["read_webapp_signin_cookie"]
        mods=patch.dict(sys.modules,{"hermes_cli.dashboard_auth.cookies":cookie_module})
        mods.start()
        self.addCleanup(mods.stop)
        cred=functions("hermes_cli/browser_credential.py",{"generation_of"},{"hashlib":hashlib})
        browser=NS(current=lambda:self.token[0],generation_of=cred["generation_of"])
        self.sign=functions("hermes_cli/webapp_sign_in.py",{"binding","applies","check","sign_in_of","_home","_gateway"},
             {"Request":NS,"Optional":Optional,"Path":Path,"hashlib":hashlib,"hmac":hmac,
              "_MESSAGE":b"webapp-sign-in","browser_credential":browser})
        slot="__Host-"+"hermes_webapp_signin_"+self.sign["_gateway"](self.request)
        self.request.cookies[slot]=self.sign["binding"](self.token[0])

    def generation(self,r):
        return self.sign["sign_in_of"](r) if self.sign["applies"](r) and self.sign["check"](r) else None

    def release_with(self, auth):
        view,fence=self.fixture.store(),self.fixture.store()
        self.addCleanup(view.close)
        self.addCleanup(fence.close)
        return SUB["NativeRelease"](self.fixture.ctrl,view,fence,locked_authority=auth,
                                  max_receipt_age=30,max_prepared_age=4)

    def test_correct_cookie_and_native_m03_signed_read(self):
        initial=self.state()
        frame=self.bridge.serve(self.request)
        self.assertEqual(SUB["HTML"](frame.body).fields,[7,14,7,7,14])
        self.assertEqual(self.state(),initial)
        self.assertEqual(dict(frame.headers)["Vary"],"Authorization, Cookie")
        self.assertEqual(dict(frame.headers)["Cache-Control"],"private, no-store, max-age=0")
        self.assertNotIn("ETag",dict(frame.headers))
        for tag in (self.original_session.access_token,self.original.task_id,self.original.receipt_sha256,SUB["RECIPIENT"]):
            self.assertNotIn(tag.encode(),frame.body)

    def test_native_logout_after_preparation_is_honored(self):
        def do_logout():
            with self.gate_mutex:
                self.provider.revoke_access_session(access_token=self.original_session.access_token)
        self.assertEqual(self.bridge.serve(self.request,after_prepare=do_logout),NEUTRAL)
        self.assertIsNone(self.provider.verify_session(access_token=self.original_session.access_token))
        self.assertEqual(self.bridge.serve(self.request),NEUTRAL)

    def test_generation_rotation_with_valid_provider_session(self):
        def rotate():
            with self.gate_mutex:
                self.token[0]=secrets.token_urlsafe(30)
        self.assertEqual(self.bridge.serve(self.request,after_prepare=rotate),NEUTRAL)
        self.assertIsNotNone(self.provider.verify_session(access_token=self.original_session.access_token))

    def test_ingress_and_grant_each_revocable_after_preparation(self):
        def close_ingress():
            with self.gate_mutex:
                self.private=False
        self.assertEqual(self.bridge.serve(self.request,after_prepare=close_ingress),NEUTRAL)
        self.private=True
        def withdraw_grant():
            with self.gate_mutex:
                self.permit=None
        self.assertEqual(self.bridge.serve(self.request,after_prepare=withdraw_grant),NEUTRAL)

    def test_other_auth_modes_or_paths_are_not_browser_authority(self):
        cases=[(self.request,"method","POST"),(self.request.url,"query","ignore=client"),
               (self.request.url,"path","/other"),(self.request.state,"native_http_principal",object()),
               (self.request.state,"token_authenticated",True),(self.request.state,"webapp_sign_in",None),
               (self.request.app.state,"auth_required",False),
               (self.request,"headers",{"authorization":"fixture non-cookie mode"})]
        for obj,key,value in cases:
            with patch.object(obj,key,value,create=True):
                self.assertEqual(self.bridge.serve(self.request),NEUTRAL)

    def test_no_second_attempt_at_local_mailbox(self):
        frame=self.bridge.serve(self.request)
        box=LocalMailbox()
        from native_release import AlreadyHandedOff, HEADERS
        box.append(frame.status,HEADERS,frame.body)
        with self.assertRaises(AlreadyHandedOff):
            box.append(frame.status,HEADERS,frame.body)
        self.assertEqual(box.frame,frame)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--source",type=Path,required=True)
    SOURCE=p.parse_args().source
    tests=[getattr(BrowserGate,n).__name__ for n in BrowserGate.__dict__ if n.startswith("test_")]
    result=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite([BrowserGate(n) for n in tests]))
    sys.exit(not result.wasSuccessful())
