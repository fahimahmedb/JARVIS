"""M05 host-terminal restriction witness. No listener, shell, or real credential.
Run against an exact Hermes checkout: python witness.py --source CHECKOUT
Or the byte-identical extracted fragments: python witness.py --fragments DIRECTORY
Only auth/principal, mint, profile scope and terminal execution are adapters.
"""
import argparse, hashlib, json, logging, os, re, sys, time, types
from dataclasses import asdict
from pathlib import Path
import fastapi, starlette, httpx
from fastapi import APIRouter, FastAPI, HTTPException, Request, WebSocket
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

SPECS = {
    'surface': ('hermes_cli/web_server_surface.py','9d16817952d0e4e95a19bdcda94690bb17d2fabe',None,None,'aa5afcd4e120bfc9427e8031962ba1c3267445f5'),
    'terminal': ('hermes_cli/web_host_terminal.py','5c63a21b69650e642726615eea1695e25d2b3d0d','def request_allowed()','def shell_command(','3187180a69635ab748134259253b986b8e0cbd37'),
    'ws': ('hermes_cli/web_routers/webapp.py','6b48560c931271f14262d4fd0a8f18f053952634','@router.websocket("/api/host-terminal")','def _mint_handoff_ticket(','f59cbcbb87920ad249ceb87a72ab53fb3b7d7872'),
    'checks': ('hermes_cli/web_routers/webapp.py','6b48560c931271f14262d4fd0a8f18f053952634','SOCKET_TICKETS: dict','def _ticket_scope(','a4d1243a5f10afe6d0b39fc0b57f8c1d91bd96ce'),
    'issue': ('hermes_cli/web_routers/webapp.py','6b48560c931271f14262d4fd0a8f18f053952634','@router.post("/api/webapp/socket-ticket")','def _batch_ticket_response(','ec054d2d5cba177e29fba63206ed972706eb090e'),
    'parse': ('hermes_cli/web_session_sockets.py','bd8ae0ec6a2ae673e2a40cb3bf6d9d01e56b5ea5','GATEWAY_SOCKET = "gateway"','_lock = threading.Lock()','beae6ce9eef4a8327e92289410d1cc24a24a0e8d'),
}
OLD = 'serves_spa=True, html_token=False, host_terminal=True, launch_link=True, gateway_ticket=True,'
NEW = OLD.replace('host_terminal=True','host_terminal=False')

def gitblob(b):
    return hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()

def load(args):
    parts = {}
    for key,(path,blob,start,end,fragment) in SPECS.items():
        if args.source:
            raw=(args.source/path).read_bytes()
            assert gitblob(raw)==blob, path
            s=raw.decode()
            if start:
                i=s.index(start); s=s[i:s.index(end,i)]
            b=(s.rstrip()+'\n').encode()
        else:
            b=(args.fragments/(key+'.py')).read_bytes()
        assert hashlib.sha1(b).hexdigest()==fragment, key
        parts[key]=b.decode()
    assert gitblob(parts['surface'].encode())==SPECS['surface'][1]
    return parts

def mod(name, **attrs):
    m=types.ModuleType(name); m.__dict__.update(attrs); sys.modules[name]=m
    return m

def campaign(parts, patched):
    root=mod('hermes_cli', __path__=[])
    surface=mod('hermes_cli.web_server_surface')
    src=parts['surface']
    assert src.count(OLD)==1
    if patched: src=src.replace(OLD,NEW,1)
    exec(compile(src,'surface-native','exec'),surface.__dict__)
    app=FastAPI(); app.state.ui_surface='webapp'; app.state.auth_required=True; app.state.bound_host='127.0.0.1'
    calls=[]; router=APIRouter()
    mod('hermes_cli.web_server',app=app)
    root.web_host_terminal=mod('hermes_cli.web_host_terminal')
    exec(compile(parts['terminal'],'terminal-native','exec'),root.web_host_terminal.__dict__)
    async def gate(ws,socket):
        calls.append(('gate',socket))
        return ('fixture-peer','fixture-ticket','fixture-credential')
    async def shell(ws):
        calls.append(('shell-sentinel',)); await ws.send_text('fixture-only'); await ws.close()
    async def trap(*a,**kw): raise AssertionError('unexpected PTY failure')
    mod('hermes_cli.web_server_chat',_LOOPBACK_HOSTS={'127.0.0.1','::1','localhost'},_PTY_BRIDGE_AVAILABLE=True,PtyUnavailableError=RuntimeError,_pty_fail=trap,_ws_gate=gate)
    mod('hermes_cli.web_host_terminal_sessions',host_terminal=shell)
    def principal(request): calls.append(('principal',)); return {'user_id':'fixture-owner'},None
    def scope(socket,checks_profile,profile,plugin,connection):
        calls.append(('scope',socket)); return {}
    def mint(request,identity,socket,token,**kwargs):
        calls.append(('mint',socket)); return {'fixture':socket}
    def batch(request,identity,token,names,scopes):
        return {'tickets':[mint(request,identity,n,token,**scopes[n]) for n in names]}
    ns=dict(router=router,Request=Request,WebSocket=WebSocket,HTTPException=HTTPException,policy=surface.policy,
            json=json,re=re,_log=logging.getLogger('fixture'),_ticket_principal=principal,_ticket_scope=scope,
            _socket_ticket_response=mint,_batch_ticket_response=batch)
    for part in ('parse','checks','issue','ws'):
        exec(compile(parts[part],part+'-native','exec'),ns)
    app.include_router(router)
    results=[]
    with TestClient(app) as client:
        def post(label, expected, minted, query='', body=None, raw=None):
            calls.clear(); kw={}
            if body is not None: kw['json']=body
            if raw is not None: kw['content']=raw
            r=client.post('/api/webapp/socket-ticket'+query,**kw)
            observed=[x[1] for x in calls if x[0]=='mint']
            assert (r.status_code,observed)==(expected,minted),(label,r.status_code,observed)
            if expected>=400: assert not calls,(label,calls)
            results.append((label,r.status_code,observed))
        denied=404 if patched else 200
        term=[] if patched else ['host-terminal']
        post('terminal single',denied,term,'?socket=host-terminal')
        post('terminal legacy empty object',denied,term,'?socket=host-terminal',{})
        post('terminal count query fallback',denied,term*2,'?socket=host-terminal',{'count':2})
        post('mixed gateway then terminal',denied,[] if patched else ['gateway','host-terminal'],body={'sockets':['gateway','host-terminal']})
        post('mixed terminal then gateway',denied,[] if patched else ['host-terminal','gateway'],body={'sockets':['host-terminal','gateway']})
        post('gateway single',200,['gateway'],'?socket=gateway')
        post('gateway batch',200,['gateway']*2,body={'socket':'gateway','count':2})
        post('unknown socket',400,[],'?socket=unknown')
        post('oversize batch',413,[],raw=b'x'*8193)
        post('invalid count',429,[],body={'socket':'gateway','count':65})
        # Valid auth/ticket adapter already granted: policy must still deny upgrade.
        for auth,host,label in [(True,'127.0.0.1','preissued ticket'),(False,'127.0.0.1','loopback direct'),(False,'192.0.2.1','non-loopback direct')]:
            app.state.auth_required=auth; app.state.bound_host=host; calls.clear()
            allow=not patched and (auth or host=='127.0.0.1')
            try:
                with client.websocket_connect('/api/host-terminal?ticket=synthetic') as ws:
                    assert allow and ws.receive_text()=='fixture-only',label
                outcome='accepted'
            except WebSocketDisconnect as e:
                assert not allow and e.code==4403,(label,e.code)
                outcome=e.code
            assert any(x[0]=='shell-sentinel' for x in calls)==allow,(label,calls)
            results.append((label,outcome,allow))
    table={k:asdict(v) for k,v in surface.POLICIES.items()}
    return results,table,gitblob(src.encode())

def main():
    p=argparse.ArgumentParser(); g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--source',type=Path);g.add_argument('--fragments',type=Path)
    a=p.parse_args(); t=time.monotonic(); parts=load(a)
    print('ENV',sys.version.split()[0],fastapi.__version__,starlette.__version__,httpx.__version__,'PID',os.getpid())
    before,old,b1=campaign(parts,False);after,new,b2=campaign(parts,True)
    assert old['webapp']['host_terminal'] and not new['webapp']['host_terminal']
    old['webapp']['host_terminal']=False
    assert old==new
    print('SOURCE_BLOBS',json.dumps({k:v[1] for k,v in SPECS.items()},sort_keys=True))
    print('SURFACE_BLOB_BEFORE',b1,'AFTER',b2)
    for tag,rows in [('BASELINE',before),('CANDIDATE',after)]:
        for row in rows: print(tag,json.dumps(row))
    print('PASS_SCOPE_M05_NATIVE_TERMINAL_POLICY_ASGI_ADAPTERS_ONLY',len(before),len(after),'wall_s',round(time.monotonic()-t,6))
if __name__=='__main__':main()
