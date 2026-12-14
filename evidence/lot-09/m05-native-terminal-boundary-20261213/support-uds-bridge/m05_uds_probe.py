"""DEV only: synthetic HTTP over pathname UDS and existing socket-proxyd.
No Hermes, Tailscale, network namespace, systemd unit or host change executed.
"""
import asyncio, json, os, pathlib, socket, stat, subprocess, sys, tempfile
import httpx, uvicorn
from starlette.requests import Request
from starlette.responses import JSONResponse

PROXY = '/usr/lib/systemd/systemd-socket-proxyd'
async def app(scope, receive, send):
    request = Request(scope)
    response = JSONResponse({'scheme': request.url.scheme, 'client': scope.get('client'),
                             'host': request.headers.get('host')})
    response.set_cookie('synthetic', 'not-a-credential', httponly=True,
                        samesite='lax', secure=request.url.scheme == 'https')
    await response(scope, receive, send)

def unix_listener(path):
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.bind(str(path)); path.chmod(0o600); sock.listen(8)
    return sock

async def request(path, headers):
    async with httpx.AsyncClient(transport=httpx.AsyncHTTPTransport(uds=str(path)),
                                 base_url='http://fixture.invalid', timeout=3) as client:
        r = await client.get('/', headers=headers)
        r.raise_for_status()
        return {'body':r.json(), 'secure': 'secure' in r.headers['set-cookie'].lower()}

async def main():
    print('PID',os.getpid(),'PYTHON',sys.version.split()[0], 'UVICORN',uvicorn.__version__,
          'HTTPX',httpx.__version__, flush=True)
    assert pathlib.Path(PROXY).is_file()
    with tempfile.TemporaryDirectory(prefix='jarvis-m05-uds-') as name:
        root=pathlib.Path(name); direct=root/'direct.sock'; relay=root/'relay.sock'
        tcp=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
        tcp.bind(('127.0.0.1',0)); tcp.listen(8)
        port=tcp.getsockname()[1]; uds=unix_listener(direct); inherited=unix_listener(relay)
        config=uvicorn.Config(app, lifespan='off', log_level='error', proxy_headers=True,
                              forwarded_allow_ips=['127.0.0.1','::1'])
        config.load(); server=uvicorn.Server(config); server.lifespan=config.lifespan_class(config)
        proc=None
        try:
            await server.startup(sockets=[tcp,uds]); assert server.started
            headers={'X-Forwarded-Proto':'https','X-Forwarded-For':'100.64.0.2'}
            d=await request(direct,headers)
            print('DIRECT_UDS',json.dumps(d,sort_keys=True),flush=True)
            assert d['body']['scheme']=='http' and d['secure'] is False
            shim='''import os,sys\nfd=int(sys.argv[1])\nif fd!=3: os.dup2(fd,3)\nos.set_inheritable(3,True)\nos.environ.update(LISTEN_PID=str(os.getpid()),LISTEN_FDS='1')\nos.execv(sys.argv[2],[sys.argv[2],sys.argv[3]])'''
            proc=subprocess.Popen([sys.executable,'-c',shim,str(inherited.fileno()),PROXY,
                                   '127.0.0.1:'+str(port)],pass_fds=(inherited.fileno(),),
                                  stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            inherited.close()
            result=await request(relay,headers)
            print('UDS_TO_LOOPBACK_PROXY',json.dumps(result,sort_keys=True),flush=True)
            assert result['body']['scheme']=='https' and result['secure'] is True
            assert result['body']['client'][0]=='100.64.0.2'
            bare=await request(relay,{})
            print('PROXY_WITHOUT_FORWARDED_HEADERS',json.dumps(bare,sort_keys=True),flush=True)
            assert bare['body']['scheme']=='http' and bare['secure'] is False
            assert stat.S_IMODE(root.stat().st_mode)==0o700 and stat.S_IMODE(relay.stat().st_mode)==0o600
            if os.getuid()==0:
                cmd=[sys.executable,'-c','import socket,sys; s=socket.socket(socket.AF_UNIX); s.connect(sys.argv[1])',str(relay)]
                unauthorized=subprocess.run(cmd,user=65534,group=65534,extra_groups=[],capture_output=True,timeout=3)
                assert unauthorized.returncode!=0 and b'PermissionError' in unauthorized.stderr
                print('PASS_UNPRIVILEGED_PATH_REFUSAL',flush=True)
        finally:
            if proc is not None:
                proc.terminate(); stdout,stderr=proc.communicate(timeout=3)
                print('PROXY_TERMINAL',proc.returncode,flush=True)
            inherited.close()
            await server.shutdown(sockets=[tcp,uds])
            tcp.close();uds.close()
            for path in (direct,relay):
                path.unlink(missing_ok=True)
                assert not path.exists()
        print('PASS_OWN_SOCKET_CLEANUP',flush=True)
    print('PASS_SCOPE_SYNTHETIC_UDS_PROXY_METADATA_ONLY',flush=True)

if __name__=='__main__': asyncio.run(main())
