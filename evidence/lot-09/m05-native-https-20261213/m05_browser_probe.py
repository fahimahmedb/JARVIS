#!/usr/bin/env python3
"""M05 DEV-only browser integration: native cookie, origin and generation helpers.
Fixture session issuance/verification and ASGI routes are adapters, NOT the Hermes
gateway or its password provider. No external URL, project, secret or daemon.
"""
from __future__ import annotations
import argparse, contextlib, hashlib, hmac, json, os, re, secrets, socket, subprocess, sys, tempfile, threading, time, types, urllib.parse
from pathlib import Path
from typing import Optional, Literal
from urllib.parse import urlsplit
from fastapi import FastAPI, Request
from fastapi.responses import Response, JSONResponse, HTMLResponse
import httpx
import uvicorn
from playwright.sync_api import sync_playwright

PACK_SHA256='2fd74b622c00fa1e82826ee592253f1ee0ea00836c3c8b25b8da8cbd75e9884c'
PIN='750c82d8c6ea29fe0d431cd71d4baef86692eb64'

def load_native(path):
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=PACK_SHA256: raise SystemExit('BLOCK_NATIVE_PACK_IDENTITY')
    src=json.loads(raw)
    def package(name):
        mod=types.ModuleType(name); mod.__path__=[]; sys.modules[name]=mod
        return mod
    root=package('hermes_cli'); auth=package('hermes_cli.dashboard_auth'); root.dashboard_auth=auth
    def module(name,parent,source=None,**env):
        mod=types.ModuleType(name); sys.modules[name]=mod; setattr(parent,name.rsplit('.',1)[-1],mod)
        mod.__dict__.update(env)
        if source:
            data=src[source]['source'].encode()
            if hashlib.sha256(data).hexdigest()!=src[source]['sha256']: raise SystemExit('BLOCK_NATIVE_SOURCE '+source)
            if source=='browser' and hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()!=src[source]['blob']: raise SystemExit('BLOCK_NATIVE_BLOB '+source)
            exec(compile(data,name,'exec'),mod.__dict__)
            print('SOURCE',source,src[source]['blob'],src[source]['sha256'],flush=True)
        return mod
    # Fixture-only explicit state/prefix adapters. No implicit auth provider or native server.
    prefix=module('hermes_cli.dashboard_auth.prefix',auth,prefix_from_request=lambda r:getattr(r.app.state,'fixture_prefix',''),resolve_public_url=lambda s:getattr(s,'listener_public_url',''))
    web=module('hermes_cli.web_server',root,'boundary',urllib=urllib,re=re,_SESSION_TOKEN=secrets.token_urlsafe(32))
    cookie=module('hermes_cli.dashboard_auth.cookies',auth,'cookies',Request=Request,Response=Response,Optional=Optional,Literal=Literal,prefix_from_request=prefix.prefix_from_request)
    browser=module('hermes_cli.browser_credential',root,'browser')
    signin=module('hermes_cli.webapp_sign_in',root,'signin',Request=Request,Response=Response,Path=Path,Optional=Optional,hashlib=hashlib,hmac=hmac,browser_credential=browser)
    origin=module('hermes_cli.dashboard_auth.request_utils',auth,'origin',Request=Request,urlsplit=urlsplit)
    middleware=module('hermes_cli.dashboard_auth.middleware',auth,'middleware',Request=Request,Response=Response,JSONResponse=JSONResponse,cookie_origin_is_allowed=origin.cookie_origin_is_allowed)
    return web,cookie,browser,signin,middleware

@contextlib.contextmanager
def listener(app, cert, key):
    sock=socket.socket(); sock.bind(('127.0.0.1',0)); sock.listen(16)
    port=sock.getsockname()[1]
    app.state.listener_public_url=f'https://127.0.0.1:{port}'
    server=uvicorn.Server(uvicorn.Config(app,log_level='critical',access_log=False,ssl_certfile=str(cert),ssl_keyfile=str(key),lifespan='off',proxy_headers=False))
    th=threading.Thread(target=server.run,kwargs={'sockets':[sock]},daemon=True); th.start()
    try:
        until=time.monotonic()+5
        while not server.started and th.is_alive() and time.monotonic()<until:time.sleep(.01)
        if not server.started:raise RuntimeError('BLOCK_LISTENER_START')
        yield app.state.listener_public_url
    finally:
        server.should_exit=True;th.join(5);sock.close()
        if th.is_alive():raise RuntimeError('BLOCK_LISTENER_CLEANUP')
        with socket.socket() as test:
            test.settimeout(.5)
            if test.connect_ex(('127.0.0.1',port))==0:raise RuntimeError('BLOCK_PORT_STILL_OPEN')
        print('CLOSED',port,flush=True)


def run(pack):
    web,cookies,browser,signin,mid=load_native(pack)
    counters={}; observed=[]
    def app(home, *, prefix=''):
        # Every app has a different fixture credential pair even if sharing browser generation.
        # This is NOT a password login implementation; only native cookie/binding/origin is under test.
        a=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
        a.state.ui_surface='webapp'; a.state.auth_required=True;a.state.webapp_home=home
        a.state.bound_host='127.0.0.1';a.state.trusted_public_hosts=frozenset();a.state.fixture_prefix=prefix
        access,refresh=secrets.token_urlsafe(24),secrets.token_urlsafe(24); counters[str(home)]=0
        @a.middleware('http')
        async def host_guard(req,call_next):
            if not web._is_accepted_host(req.headers.get('host',''),a.state.bound_host,a.state.trusted_public_hosts):return JSONResponse({'fixture':'foreign_host'},403)
            return await call_next(req)
        @a.get(prefix+'/fixture-login')
        async def login(req:Request):
            resp=HTMLResponse('<!doctype html><title>Synthetic fixture only</title><p>Fixture cookies set</p>')
            cookies.set_session_cookies(resp,access_token=access,refresh_token=refresh,access_token_expires_in=600,use_https=cookies.detect_https(req),prefix=prefix,provider='fixture',gateway=signin.cookie_gateway(req))
            signin.bind(resp,req);return resp
        @a.get(prefix+'/page')
        async def page():return HTMLResponse('<!doctype html><title>M05 synthetic browser test</title><p>Fixture</p>')
        @a.api_route(prefix+'/api/status',methods=['GET','POST'])
        async def status(req:Request):
            at,rt=cookies.read_session_cookies(req,signin.cookie_gateway(req))
            seen={'method':req.method,'has_cookie':bool(at or rt),'fetch_site':req.headers.get('sec-fetch-site',''),'origin_present':'origin' in req.headers}
            refusal=mid._cookie_write_refusal(req,own_origin=True,other_page=False,has_cookies=bool(at or rt))
            if refusal is not None:seen['status']=403;observed.append(seen);return refusal
            if not (at and hmac.compare_digest(at,access) and signin.check(req)):
                seen['status']=401;observed.append(seen);return JSONResponse({'fixture':'signed_out'},401)
            if req.method=='POST':counters[str(home)]+=1
            seen['status']=200;observed.append(seen)
            return JSONResponse({'fixture':'synthetic_only','execution_authorized':False,'count':counters[str(home)]},headers={'Cache-Control':'no-store'})
        @a.get(prefix+'/fixture-renew-race')
        async def renew_race(req:Request):
            if not signin.check(req):return JSONResponse({'fixture':'signed_out'},401)
            browser.rotate(secrets.token_urlsafe(32))
            resp=Response(status_code=204);signin.renew(resp,req);return resp
        @a.get(prefix+'/fixture-clear')
        async def clear(req:Request):
            resp=Response(status_code=204);cookies.clear_session_cookies(resp,prefix=prefix,gateway=signin.cookie_gateway(req));return resp
        return a
    passed=[]
    def ok(name,condition):
        if not condition:raise AssertionError(name)
        passed.append(name);print('PASS',name,flush=True)
    with tempfile.TemporaryDirectory(prefix='m05-browser-fixture-') as d:
        home=Path(d); cert=home/'cert.pem';key=home/'key.pem'
        subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-keyout',str(key),'-out',str(cert),'-days','1','-subj','/CN=127.0.0.1','-addext','subjectAltName=IP:127.0.0.1'],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        with listener(app(home/'A'),cert,key) as a,listener(app(home/'B'),cert,key) as b,listener(app(home/'C',prefix='/hermes'),cert,key) as c:
            with sync_playwright() as pw:
                chromium=pw.chromium.launch(executable_path='/usr/bin/chromium',headless=True,args=['--disable-background-networking','--disable-sync','--no-first-run','--disable-component-update','--no-default-browser-check'])
                try:
                    context=chromium.new_context(ignore_https_errors=True,viewport={'width':390,'height':844},is_mobile=True,has_touch=True)
                    # Reject any accidental off-loopback request before sending it.
                    context.route('**/*',lambda route:route.continue_() if urlsplit(route.request.url).hostname=='127.0.0.1' else route.abort())
                    page=context.new_page(); page.goto(a+'/page')
                    status=lambda p,path,method='GET':p.evaluate('async ([u,m]) => (await fetch(u,{method:m})).status',[path,method])
                    ok('anonymous API refused',status(page,'/api/status')==401)
                    page.goto(a+'/fixture-login'); jar=context.cookies(a)
                    ok('native HTTPS host cookies stored',len(jar)==4 and all(x['name'].startswith('__Host-') and x['secure'] and x['httpOnly'] and x['sameSite']=='Lax' and x['path']=='/' for x in jar))
                    ok('browser JavaScript cannot read session cookies',page.evaluate('document.cookie')=='')
                    ok('native cookie binding admits fixture read',status(page,'/api/status')==200)
                    ok('same-origin POST accepted',status(page,'/api/status','POST')==200 and counters[str(home/'A')]==1)
                    # Same site, different port: browser really sends cookies and Sec-Fetch-Site=same-site.
                    page.goto(b+'/page')
                    ok('other gateway on same host has no session',status(page,'/api/status')==401 and not observed[-1]['has_cookie'])
                    with page.expect_navigation():
                        page.evaluate('''u=>{const f=document.createElement('form'); f.method='POST'; f.action=u; document.body.appendChild(f); f.submit()}''',a+'/api/status')
                    row=observed[-1]
                    ok('real same-site sibling form blocked despite cookie',row=={'method':'POST','has_cookie':True,'fetch_site':'same-site','origin_present':True,'status':403} and counters[str(home/'A')]==1)
                    # Old cookie is still present in browser, but its binding cannot survive rotation.
                    browser.rotate(secrets.token_urlsafe(32)); page.goto(a+'/page')
                    ok('rotation rejects browser cookie still present',status(page,'/api/status')==401 and observed[-1]['has_cookie'])
                    page.goto(a+'/fixture-login');ok('new generation admits fresh fixture login',status(page,'/api/status')==200)
                    # Native renewal must not bind an old request to a replacement generation.
                    race=page.request.get(a+'/fixture-renew-race')
                    ok('renewal race emits no new binding',race.status==204 and not any(h['name'].lower()=='set-cookie' for h in race.headers_array()) and status(page,'/api/status')==401)
                    page.goto(c+'/hermes/fixture-login'); scoped=[x for x in context.cookies(c+'/hermes/page') if x['path']=='/hermes']
                    ok('prefix cookies scoped to proxy mount',len(scoped)==4 and all(x['name'].startswith('__Secure-') and x['secure'] and x['httpOnly'] and x['sameSite']=='Lax' for x in scoped))
                    ok('prefixed fixture API accepts scoped cookies',status(page,'/hermes/api/status')==200)
                    page.request.get(c+'/hermes/fixture-clear')
                    ok('clear removes scoped AT RT and provider',status(page,'/hermes/api/status')==401 and len([x for x in context.cookies(c+'/hermes/page') if x['path']=='/hermes'])==1)
                    # Direct HTTP client: foreign Host and malformed Origin denied independently of browser JS.
                    with httpx.Client(verify=False,trust_env=False) as direct:
                        ok('foreign Host rejected',direct.get(a+'/api/status',headers={'Host':'foreign.invalid'}).status_code==403)
                        # Native HTTPS cookie reader must not read bare legacy cookie variants.
                        page.goto(a+'/fixture-login'); jar=context.cookies(a); at=next(x for x in jar if x['name'].startswith('__Host-hermes_session_at_'))
                        direct.cookies.set(at['name'].removeprefix('__Host-'),at['value'])
                        ok('bare planted cookie ignored on HTTPS',direct.get(a+'/api/status').status_code==401 and not observed[-1]['has_cookie'])
                        direct.cookies.clear()
                        for x in jar:direct.cookies.set(x['name'],x['value'])
                        ok('malformed Origin refused',direct.post(a+'/api/status',headers={'Origin':'null'}).status_code==403)
                        ok('legacy origin fallback accepts exact HTTPS origin',direct.post(a+'/api/status',headers={'Origin':a}).status_code==200)
                    context.close()
                finally:chromium.close()
    print(json.dumps({'marker':'PASS_SCOPE_M05_NATIVE_COOKIE_BROWSER_FIXTURES','checks':len(passed),'browser':'Chromium','real_tls_loopback':True,'ios':False,'native_gateway':False,'fixture_provider':True,'execution_authorized':False},sort_keys=True),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--pack',required=True,type=Path);args=p.parse_args();run(args.pack)
