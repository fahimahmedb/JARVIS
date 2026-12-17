"""Actual loopback TLS + native Hermes landing, only one read-only result."""
import argparse
import asyncio
from contextlib import ExitStack, contextmanager
from hashlib import sha1,sha256
import json
import os
from pathlib import Path
import runpy
import secrets
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from unittest.mock import patch

from test_native_browser_http import HERE, REPO, S, UPSTREAM, WAKE_FILES, inspect_checkout, wake_example
from native_browser_bridge import NEUTRAL, NativeBrowserBridge, OwnerRoute
from native_browser_response import decision_response
from native_release import NativeRelease
from private_trial_window import PrivateTrialWindow
from single_result_surface import LANDING, SingleResultSurface

EXPECTED = "596b00f43661d3cb219686e202c66e2130b68de6d256112d7a48bb5883423685"


def private_loopback_only(event,args):
    if event in {"socket.bind","socket.connect"}:
        host=args[1][0] if type(args[1]) is tuple else None
        if host=="127.0.0.1" and args[0].family==socket.AF_INET:
            return
        raise RuntimeError("the test only permits IPv4 loopback")
    if event in {"socket.getaddrinfo","socket.gethostbyname","socket.gethostbyaddr","socket.getnameinfo"}:
        if args[0]!="127.0.0.1":
            raise RuntimeError("the test does not permit external resolution")


def setup_fixture(root):
    tests=runpy.run_path(str(HERE/"test_authorized_advice_view.py"))
    for rel in ("jarvis/authorized_advice_wake.py","jarvis/authorized_advice_readback.py",
                "tests/test_m03_authorized_advice_wake.py","jarvis/core.py"):
        body=(REPO/rel).read_bytes()
        assert sha1(f"blob {len(body)}\0".encode()+body).hexdigest()==WAKE_FILES[rel], rel
    signing=tests["fixture"].signed
    old=signing.claims
    def longer(action,request):
        c=old(action,request)
        if action=="read":
            c["expires_at"]=c["issued_at"]+930
        return c
    examples={}
    with patch.object(signing,"claims",longer):
        witness=wake_example(root,examples,tests)
    return tests,examples["contradiction"],witness


async def run_server(root, tests, x, witness):
    from fastapi import Request
    import httpx
    import uvicorn
    from hermes_cli import browser_credential, web_server, webapp_sign_in as sign
    from hermes_cli.dashboard_auth import register_provider
    from plugins.dashboard_auth.basic import BasicAuthProvider, hash_password

    before=x.snapshot()
    expiry=json.loads(x.original.signed_read)["claims"]["expires_at"]
    with x.store_class(x.db,x.stock) as s:
        created=s.db.execute("SELECT created FROM receipts WHERE task_id=?", (x.original.task_id,)).fetchone()[0]
    offset=[0.0]
    stamped_wall,stamped_ticks=time.time(),time.monotonic()
    window=PrivateTrialWindow(seconds=900,receipt_created=created,receipt_max_age=930,
                              verified_read_expires=expiry,ticks=lambda:time.monotonic()+offset[0],
                              authorization_started_utc=stamped_wall,authorization_started_ticks=stamped_ticks,
                              authorization_boot="fixture-boot",current_boot="fixture-boot",
                              authorized_browser_subject=S,authorized_recipient=x.original.recipient,
                              authorized_task_id=x.original.task_id,
                              authorized_receipt_sha256=x.original.receipt_sha256)
    pwd=secrets.token_urlsafe(27)
    provider=BasicAuthProvider(username=S,password_hash=hash_password(pwd),secret=secrets.token_bytes(32))
    register_provider(provider)
    browser_credential.rotate(secrets.token_urlsafe(24))

    app=web_server.app
    app.state.auth_required=True
    app.state.ui_surface="webapp"
    app.state.webapp_home=root/"home"
    app.state.bound_host="127.0.0.1"
    app.state.loopback_companion=True
    calls=[]
    gate=threading.RLock()

    def endpoint(request: Request):
        calls.append(True)
        with ExitStack() as stack:
            read=stack.enter_context(x.store_class(x.db,x.stock))
            fence=stack.enter_context(x.store_class(x.db,x.stock))
            def supply(ctrl,v,g,**pins):
                return tests["advice_for_current"](ctrl,v,g,checkpoint_dir=x.path,**pins)
            bridge=NativeBrowserBridge(owner_route=OwnerRoute(S,S,LANDING),browser_gate=lambda:gate,
                verify_basic=provider.verify_session,
                recheck_generation=lambda r:sign.sign_in_of(r) if sign.applies(r) and sign.check(r) else None,
                private_ingress_admits=lambda r:r.url.scheme=="https",resolve_grant=lambda _:x.permit,
                make_release=lambda auth:NativeRelease(
                    x.controller,read,fence,locked_authority=auth,advice_for_current=supply,
                    max_receipt_age=930,max_prepared_age=4),trial_window=window)
            return decision_response(bridge,request)
    assert not any(getattr(r,"path",None)==LANDING for r in app.router.routes)
    app.add_api_route(LANDING,endpoint,methods=["GET"],include_in_schema=False)
    app.router.routes.insert(0,app.router.routes.pop())

    cert,key=root/"fixture-cert.pem",root/"fixture-key.pem"
    subprocess.run(["openssl","req","-x509","-sha256","-newkey","rsa:2048","-nodes","-days","1",
                    "-subj","/CN=127.0.0.1","-addext","subjectAltName=IP:127.0.0.1",
                    "-keyout",str(key),"-out",str(cert)],capture_output=True,timeout=10,check=True)
    key.chmod(0o600)
    ssl_context=ssl.create_default_context(cafile=str(cert))

    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1",0))
        port=listener.getsockname()[1]
        origin=f"https://127.0.0.1:{port}"
        c=uvicorn.Config(SingleResultSurface(app,window),host="127.0.0.1",port=port,
                         ssl_certfile=str(cert),ssl_keyfile=str(key),lifespan="off",
                         proxy_headers=False,access_log=False,log_level="error",
                         timeout_graceful_shutdown=1)
        server=uvicorn.Server(c)
        running=asyncio.create_task(server.serve(sockets=[listener]))
        async def expire_listener():
            while window.active():
                await asyncio.sleep(.035)
            server.should_exit=True
        watchdog=asyncio.create_task(expire_listener())
        try:
            async with asyncio.timeout(6):
                while not server.started:
                    assert not running.done()
                    await asyncio.sleep(.02)

            async with httpx.AsyncClient(base_url=origin,verify=ssl_context,trust_env=False,
                                          follow_redirects=False,timeout=3) as browser:
                begin=await browser.get(LANDING)
                assert begin.status_code==302 and not calls
                local_login=begin.headers["location"]
                assert local_login.startswith("/login?next=")
                page=await browser.get(local_login)
                assert page.status_code==200 and "connect-src 'self'" in page.headers["content-security-policy"]
                assert page.headers["referrer-policy"]=="no-referrer"
                login=await browser.post("/auth/password-login",headers={"Origin":origin,"Sec-Fetch-Site":"same-origin"},
                    json={"provider":"basic","username":S,"password":pwd,"next":LANDING})
                assert login.status_code==200 and login.json()=={"ok":True,"next":LANDING}
                assert len(login.headers.get_list("set-cookie"))>=3
                assert (await browser.get("/api/status")).status_code==404
                assert (await browser.post("/auth/native/token")).status_code==404
                assert (await browser.post(LANDING)).status_code==404
                assert (await browser.get(LANDING,params={"another":"task"})).status_code==404
                r=await browser.get(login.json()["next"])
                assert r.status_code==200 and len(calls)==1
                assert r.headers["cache-control"].startswith("private, no-store")
                assert sha256(r.content).hexdigest()==EXPECTED
                assert b'#avis-justification-2' in r.content and r.content!=NEUTRAL.body
        finally:
            offset[0]=900.0                          # test monotonic cutoff, not a real 15 min wait
            async with asyncio.timeout(4):
                await watchdog
                await running

    probe=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
    try:
        probe.settimeout(.75)
        assert probe.connect_ex(("127.0.0.1",port))!=0
    finally:
        probe.close()
    assert before==x.snapshot()
    return dict(hermes_commit=UPSTREAM, loopback_real_socket=True, tls_test_CA_verified=True,
                only_localhost_used=True, native_login_returned_to_same_link=True,
                only_scoped_result_and_login_routes=True, restricted_other_routes_after_login=True,
                result_sha256=EXPECTED, sqlite_unchanged=True, verified_wake_receipt=witness,
                listener_closed_at_simulated_deadline=True,
                no_oracle_no_iphone=True, private_route_opened=False, deployed=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hermes",type=Path,required=True)
    parser.add_argument("--scratch",type=Path,required=True)
    args=parser.parse_args()
    stock=args.hermes.resolve(strict=True)
    inspect_checkout(stock)
    with tempfile.TemporaryDirectory(prefix="m05-real-loopback-",dir=args.scratch) as out:
        root=Path(out)
        home=root/"home"
        home.mkdir(mode=0o700)
        env={k:os.environ[k] for k in ("PATH","LANG","LC_ALL") if k in os.environ}
        env.update(HOME=str(home),HERMES_HOME=str(home),XDG_CONFIG_HOME=str(home),
                   XDG_CACHE_HOME=str(home),HERMES_RUNTIME_DIR=str(root/"runtime"),
                   PYTHONDONTWRITEBYTECODE="1",PYTHONNOUSERSITE="1")
        with patch.dict(os.environ,env,clear=True):
            sys.addaudithook(private_loopback_only)
            fixtures=setup_fixture(root)
            sys.path.append(str(stock))
            print(json.dumps(asyncio.run(run_server(root,*fixtures)),sort_keys=True,indent=2))


if __name__=="__main__":
    main()
