"""The one-result HTTPS app for an isolated, short M05 recipient trial."""
import hashlib
import http.client
from http.cookies import SimpleCookie
from contextlib import ExitStack
import json
import os
from pathlib import Path
import secrets
import socket
import ssl
import threading
import time

from fixed_trial_origin import FixedTrialOrigin
from native_browser_bridge import NEUTRAL, NativeBrowserBridge, OwnerRoute
from native_browser_response import decision_response
from native_release import NativeRelease
from private_trial_window import PrivateTrialWindow
from single_result_surface import LANDING, SingleResultSurface
from test_native_browser_http import S
from test_single_result_live_loopback import EXPECTED, setup_fixture


def require(value,label):
    if not value:
        raise RuntimeError(label)


class CheckedLocalTLS(http.client.HTTPSConnection):
    def __init__(self,name,local_port,context):
        super().__init__(name,port=443,context=context,timeout=3)
        self.local_port=local_port

    def connect(self):
        raw=socket.create_connection(("127.0.0.1",self.local_port),3)
        try:
            self.sock=self._context.wrap_socket(raw,server_hostname=self.host)
        except BaseException:
            raw.close()
            raise


class Backend:
    def __init__(self,root,stock,hostname,cert,key,seconds=900):
        import sys
        self.origin="https://"+hostname
        self.hostname=hostname
        self.root=root
        self.form_user=S
        self.form_secret=secrets.token_urlsafe(28)
        self.calls=0
        os.umask(0o077)
        (root/"home").mkdir(mode=0o700)
        env={k:os.environ[k] for k in ("PATH","LANG","LC_ALL","GIT_OPTIONAL_LOCKS") if k in os.environ}
        home=str(root/"home")
        env.update(HOME=home,HERMES_HOME=home,XDG_CONFIG_HOME=home,XDG_CACHE_HOME=home,
                   HERMES_RUNTIME_DIR=str(root/"runtime"),PYTHONDONTWRITEBYTECODE="1")
        from unittest.mock import patch
        with patch.dict(os.environ,env,clear=True):
            tests,x,witness=setup_fixture(root)
            require(witness.get("attempts")==1 and witness.get("exact_m03_receipt"),"M03_RESULT_NOT_EXACT")
            sys.path.append(str(stock))
            from fastapi import Request
            import uvicorn
            from hermes_cli import browser_credential, web_server, webapp_sign_in as sign
            from hermes_cli.dashboard_auth import register_provider
            from plugins.dashboard_auth.basic import BasicAuthProvider, hash_password

            require(Path(web_server.__file__).resolve().is_relative_to(stock),"HERMES_SOURCE_DRIFT")
            self.snapshot=x.snapshot
            self.before=x.snapshot()
            self.m03_receipt=x.original.receipt_sha256
            require(self.m03_receipt=="7290a1884c556882865cbb1d5c8a4eacffe425066d3fa6ce31b1be5282beb58a",
                    "DIFFERENT_M03_RECEIPT")
            expiry=json.loads(x.original.signed_read)["claims"]["expires_at"]
            with x.store_class(x.db,x.stock) as st:
                created=st.db.execute("SELECT created FROM receipts WHERE task_id=?",(x.original.task_id,)).fetchone()[0]
            provider=BasicAuthProvider(username=S,password_hash=hash_password(self.form_secret),
                                       secret=secrets.token_bytes(32))
            register_provider(provider)
            browser_credential.rotate(secrets.token_urlsafe(32))
            app=web_server.app
            app.state.ui_surface="webapp"
            app.state.webapp_home=root/"home"
            app.state.bound_host="127.0.0.1"
            app.state.loopback_companion=True
            app.state.listener_public_url=self.origin
            web_server._configure_auth_gate("127.0.0.1",False,None,None)
            require(app.state.auth_required is True and app.state.trusted_public_hosts==frozenset({hostname}),
                    "NATIVE_ORIGIN_UNVERIFIED")

            boot=Path("/proc/sys/kernel/random/boot_id").read_text().strip()
            self.start_utc,self.start_mono=time.time(),time.monotonic()
            self.expiry=self.start_utc+seconds
            self.expiry_mono=self.start_mono+seconds
            self.window=PrivateTrialWindow(seconds=seconds,receipt_created=created,receipt_max_age=930,
                                          verified_read_expires=expiry,
                                          authorization_started_utc=self.start_utc,
                                          authorization_started_ticks=self.start_mono,
                                          authorization_boot=boot,current_boot=boot,
                                          authorized_browser_subject=S,authorized_recipient=x.original.recipient,
                                          authorized_task_id=x.original.task_id,
                                          authorized_receipt_sha256=x.original.receipt_sha256)
            gate=threading.RLock()
            def endpoint(request: Request):
                self.calls+=1
                with ExitStack() as stack:
                    read=stack.enter_context(x.store_class(x.db,x.stock))
                    fence=stack.enter_context(x.store_class(x.db,x.stock))
                    def supply(ctrl,v,g,**pins):
                        return tests["advice_for_current"](ctrl,v,g,checkpoint_dir=x.path,**pins)
                    bridge=NativeBrowserBridge(owner_route=OwnerRoute(S,S,LANDING),browser_gate=lambda:gate,
                        verify_basic=provider.verify_session,
                        recheck_generation=lambda r: sign.sign_in_of(r) if sign.applies(r) and sign.check(r) else None,
                        private_ingress_admits=lambda r:r.url.scheme=="https",
                        resolve_grant=lambda _:x.permit,
                        make_release=lambda auth:NativeRelease(x.controller,read,fence,locked_authority=auth,
                            advice_for_current=supply,max_receipt_age=930,max_prepared_age=4),
                        trial_window=self.window)
                    return decision_response(bridge,request)

            require(not any(getattr(r,"path",None)==LANDING for r in app.router.routes),"LANDING_ALREADY_REGISTERED")
            app.add_api_route(LANDING,endpoint,methods=["GET"],include_in_schema=False)
            app.router.routes.insert(0,app.router.routes.pop())
            self.socket=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
            self.socket.bind(("127.0.0.1",0))
            self.port=self.socket.getsockname()[1]
            uvconfig=uvicorn.Config(FixedTrialOrigin(SingleResultSurface(app,self.window),hostname),
                host="127.0.0.1",port=self.port,ssl_certfile=str(cert),ssl_keyfile=str(key),lifespan="off",
                proxy_headers=False,access_log=False,log_level="critical",timeout_graceful_shutdown=1)
            self.server=uvicorn.Server(uvconfig)
            self.thread=threading.Thread(target=self.server.run,kwargs={"sockets":[self.socket]},daemon=True)

    def start(self):
        self.thread.start()
        deadline=time.monotonic()+6
        while not self.server.started and self.thread.is_alive() and time.monotonic()<deadline:
            time.sleep(.04)
        require(self.server.started and self.thread.is_alive(),"BACKEND_DID_NOT_START")

    def close(self):
        self.server.should_exit=True
        if self.thread.ident is not None:
            self.thread.join(3)
        self.socket.close()
        return not self.thread.is_alive()

    def preflight(self,ca=None):
        cl=CheckedLocalTLS(self.hostname,self.port,ssl.create_default_context(cafile=ca))
        def ask(method,url,headers=None,body=None):
            cl.request(method,url,body=body,headers=headers or {})
            r=cl.getresponse()
            b=r.read()
            return r.status,r.getheaders(),b
        try:
            status,h,_=ask("GET",LANDING)
            hello=dict((k.lower(),v) for k,v in h).get("location","")
            require(status==302 and hello.startswith("/login?next=") and not self.calls,"ANONYMOUS_RESULT_NOT_BLOCKED")
            require(ask("GET",hello)[0]==200,"NATIVE_LOGIN_PAGE_REFUSED")
            value=json.dumps({"provider":"basic","username":self.form_user,"password":self.form_secret,"next":LANDING})
            status,h,body=ask("POST","/auth/password-login",{"Content-Type":"application/json",
                "Origin":self.origin,"Sec-Fetch-Site":"same-origin"},value)
            require(status==200 and json.loads(body)=={"ok":True,"next":LANDING},"NATIVE_LOGIN_NOT_EXACT")
            jar=SimpleCookie()
            for k,v in h:
                if k.lower()=="set-cookie":
                    jar.load(v)
            require(len(jar)>=3,"NATIVE_COOKIE_MISSING")
            session={"Cookie":"; ".join(f"{k}={m.coded_value}" for k,m in jar.items())}
            status,headers,body=ask("GET",LANDING,session)
            require(status==200 and self.calls==1 and hashlib.sha256(body).hexdigest()==EXPECTED
                    and b"#avis-justification-2" in body and body!=NEUTRAL.body,"DIFFERENT_AUTHORIZED_BODY")
            require(ask("GET","/api/status",session)[0]==404 and ask("POST",LANDING,session)[0]==404
                    and ask("GET",LANDING+"?different=task",session)[0]==404,"UNEXPECTED_ROUTE")
            require(ask("GET",LANDING,{"Host":"unrelated.invalid"})[0]==421,"UNEXPECTED_HOST")
            require(self.before==self.snapshot(),"PREFLIGHT_CHANGED_DATABASE")
            return True
        finally:
            cl.close()
