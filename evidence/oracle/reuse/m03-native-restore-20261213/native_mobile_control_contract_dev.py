"""M03/M05 DEV: exact native connect function, stub transport, real STOP fixture.
No gateway, socket, network, production action, or service start."""
import ast,asyncio,contextvars,hashlib,logging,os,sys,tempfile,types
from contextlib import asynccontextmanager,contextmanager
from pathlib import Path
from urllib.parse import urlsplit

PINS=("5f41a1a82ed9183b89e768fe8e1f8d87a50bd2e0","5179ae257d166ec48d94a2d5334fa4ec3618f7a3")
def need(ok,label):
    if not ok: raise RuntimeError(label)
def pin(s):
    b=s.encode()
    return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def run(client_source,stop_source):
    need((pin(client_source),pin(stop_source))==PINS,"SOURCE_PIN")
    calls=[]
    class GatewayClientError(Exception):pass
    class GatewayUnavailableError(GatewayClientError):pass
    class DiscoveryError(Exception):pass
    class FakeEndpoint: pass
    endpoint=FakeEndpoint()
    failure=None
    def ensure(*a,**kw):
        calls.append("ENSURE_START_PATH")
        raise GatewayClientError("ensure fixture trap")
    def ticket(*a,**kw):
        calls.append("ticket")
        if failure=="ticket":raise GatewayClientError("ticket refused")
        return "fixture-ticket"
    @asynccontextmanager
    async def connect(*a,**kw):
        calls.append("connect")
        if failure=="socket":raise OSError("fixture failure")
        yield types.SimpleNamespace(subprotocol="fixture-protocol")
    @asynccontextmanager
    async def client(ws):
        yield "fixture-client"
    def module(name,**attrs):
        m=types.ModuleType(name)
        m.__dict__.update(attrs)
        sys.modules[name]=m
        return m
    module("websockets",__path__=[])
    module("websockets.asyncio",__path__=[])
    module("websockets.asyncio.client",connect=connect)
    module("hermes_constants",get_hermes_home=lambda:"/fixture/home")
    module("hermes_cli",__path__=[])
    module("hermes_cli.gateway_runtime",attachable=lambda _:False,ensure_gateway_runtime=ensure,
           gateway_profile_home=lambda x:x,run_elsewhere_verdict=lambda x:None)
    module("hermes_cli.gateway_runtime_discovery",DiscoveryError=DiscoveryError)
    g=dict(globals())
    g.update(DEFAULT_MAX_FRAME_BYTES=4096,GatewayClientError=GatewayClientError,
             GatewayUnavailableError=GatewayUnavailableError,_session_ticket=ticket,
             gateway_ws_target=lambda ep,t:("ws://127.0.0.1:1",["fixture-protocol"]),
             gateway_owner_keepalive=lambda url:{},GatewayClient=client,
             GATEWAY_WS_PROTOCOL="fixture-protocol",
             _REFUSE_RESTART_WAIT=contextvars.ContextVar("fixture_wait",default=False))
    tree=ast.parse(client_source)
    node=next(n for n in tree.body if isinstance(n,ast.AsyncFunctionDef) and n.name=="connect_gateway")
    exec(compile(ast.Module(body=[node],type_ignores=[]),"pinned-connect","exec"),g)
    async def test():
        nonlocal failure
        os.environ.pop("HERMES_TUI_GATEWAY_URL",None)
        async with g["connect_gateway"](endpoint=endpoint) as got:
            need(got=="fixture-client","EXPLICIT_RESULT")
        need(calls==["ticket","connect"],"EXPLICIT_ENSURE")
        print("PASS_EXPLICIT_ENDPOINT_NO_START_PATH",flush=True)
        for label in ("ticket","socket"):
            failure=label;calls.clear()
            try:
                async with g["connect_gateway"](endpoint=endpoint):pass
            except GatewayClientError:pass
            else:raise RuntimeError("FAILURE_ACCEPTED")
            need("ENSURE_START_PATH" not in calls,"FALLBACK_START")
            print("PASS_EXPLICIT_FAILURE_NO_FALLBACK",label,flush=True)
        failure=None;calls.clear()
        try:
            async with g["connect_gateway"]():pass
        except GatewayClientError:pass
        else:raise RuntimeError("DEFAULT_TRAP")
        need(calls==["ENSURE_START_PATH"],"DEFAULT_PATH")
        print("OBSERVED_DEFAULT_CONNECT_ENTERED_START_PATH",flush=True)
        calls.clear();os.environ["HERMES_TUI_GATEWAY_URL"]="not-a-url"
        try:
            async with g["connect_gateway"]():pass
        except GatewayClientError:pass
        else:raise RuntimeError("INVALID_URL")
        need(not calls,"INVALID_URL_FALLBACK")
        print("PASS_INVALID_REMOTE_NO_LOCAL_FALLBACK",flush=True)
    asyncio.run(test())
    with tempfile.TemporaryDirectory(prefix="m03-m05-stop-alias-") as d:
        home=Path(d)
        module("agent",__path__=[])
        module("agent.file_safety",_hermes_home_path=lambda:home,_hermes_root_path=lambda:home)
        module("agent.i18n",t=lambda key,**kw:key)
        estop=types.ModuleType("exact_estop")
        exec(compile(stop_source,"pinned-estop","exec"),estop.__dict__)
        estop.engage("synthetic stop fixture")
        need(estop.is_engaged(),"NOT_ENGAGED")
        answer=estop.pause_command("stop")
        need(answer=="gateway.pause.resumed" and not estop.is_engaged(),"STOP_ALIAS_NOT_RESUME")
        print("OBSERVED_PAUSE_STOP_ALIAS_REMOVES_SENTINEL",flush=True)
    need(not home.exists(),"SCRATCH")
    print("SOURCE_BLOBS",*PINS,flush=True)
    print("PASS_SCOPE_M03_M05_NATIVE_CONNECT_AND_STOP_ALIAS_ADAPTERS_ONLY",flush=True)
if __name__=="__main__":
    run(*(Path(p).read_text() for p in sys.argv[1:]))
