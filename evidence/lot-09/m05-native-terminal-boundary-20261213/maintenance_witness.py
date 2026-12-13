import asyncio, os, sys
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Optional, Callable
from fastapi import APIRouter, FastAPI, Request, HTTPException, Depends
import httpx

RESTART = '''@router.post("/api/gateway/restart")
async def restart_gateway(profile: Optional[str] = None):
    """Kick off a ``hermes gateway restart --interrupt`` in the background: the user-commanded force
    path that supersedes a drain (D6, 19b26244046), so live sessions do not refuse it."""
    with http_failure("Failed to spawn gateway restart", 500, "Failed to restart gateway"):
        proc, _reused = _spawn_gateway_restart(profile, interrupt=True)
    return {"ok": True, "pid": proc.pid, "name": "gateway-restart"}
'''
GATE_TAIL = '''    the route does not exist there for any caller."""
    def surface_serves(request: Request) -> None:
        if not getattr(policy(request.app.state), field):
            raise HTTPException(status_code=404, detail="Not Found")

    return surface_serves

'''
GATE = '''def route_on(field: str) -> Callable[[Request], None]:
    """A route dependency answering 404 where the serving surface's policy leaves *field* off, so
''' + GATE_TAIL

def fnv(s):
    h=14695981039346656037
    for b in s.encode(): h=((h^b)*1099511628211)&((1<<64)-1)
    return f'{h:016x}'
assert fnv(RESTART)=='baa79c1f750f5691'
assert fnv(GATE_TAIL)=='5b891b16bf010b27'
@contextmanager
def http_failure(*args):
    yield
calls=[]
def spawn(profile, *, interrupt):
    calls.append((profile,interrupt)); return SimpleNamespace(pid=123),False

def policy(state): return SimpleNamespace(host_maintenance=state.ui_surface!='webapp')
router=APIRouter()
ns=dict(router=router,Optional=Optional,http_failure=http_failure,_spawn_gateway_restart=spawn,Callable=Callable,Request=Request,HTTPException=HTTPException,policy=policy)
exec(compile(RESTART,'native_restart_fragment','exec'),ns)
exec(compile(GATE,'native_route_on_fragment','exec'),ns)

async def main():
    n=0
    for gated in (False,True):
        for surface in ('webapp','gateway','dashboard','serve'):
            app=FastAPI();app.state.ui_surface=surface
            app.include_router(router,dependencies=[Depends(ns['route_on']('host_maintenance'))] if gated else [])
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://fixture') as c:
                for query in ('','?profile=fixture'):
                    calls.clear();res=await c.post('/api/gateway/restart'+query)
                    deny=gated and surface=='webapp';assert res.status_code==(404 if deny else 200)
                    assert calls==([] if deny else [(None if not query else 'fixture',True)])
                    if not deny: assert res.json()=={'ok':True,'pid':123,'name':'gateway-restart'}
                    n+=1;print(f'gated={gated} surface={surface} profile={bool(query)} status={res.status_code} spawn_double={len(calls)}')
    print(f'PASS_SCOPE_M05_NATIVE_RESTART_FRAGMENT_ASGI_DOUBLES_ONLY cases={n} pid={os.getpid()} python={sys.version.split()[0]}')
asyncio.run(main())
