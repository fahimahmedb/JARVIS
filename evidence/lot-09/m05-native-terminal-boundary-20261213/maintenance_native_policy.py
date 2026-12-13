import asyncio, hashlib, os, sys, types
from contextlib import contextmanager
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, FastAPI, Depends
import httpx

RESTART = '''@router.post("/api/gateway/restart")
async def restart_gateway(profile: Optional[str] = None):
    """Kick off a ``hermes gateway restart --interrupt`` in the background: the user-commanded force
    path that supersedes a drain (D6, 19b26244046), so live sessions do not refuse it."""
    with http_failure("Failed to spawn gateway restart", 500, "Failed to restart gateway"):
        proc, _reused = _spawn_gateway_restart(profile, interrupt=True)
    return {"ok": True, "pid": proc.pid, "name": "gateway-restart"}
'''
def fnv(s):
    h=14695981039346656037
    for b in s.encode(): h=((h^b)*1099511628211)&((1<<64)-1)
    return f'{h:016x}'
def gitblob(b): return hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
def replace_once(s, old, new):
    assert s.count(old)==1,old
    return s.replace(old,new,1)
raw=Path(sys.argv[1]).read_bytes()
assert gitblob(raw)=='9d16817952d0e4e95a19bdcda94690bb17d2fabe'
assert fnv(RESTART)=='baa79c1f750f5691'
s=raw.decode()
s=replace_once(s,'serves_spa=True, html_token=False, host_terminal=True,','serves_spa=True, html_token=False, host_terminal=False,')
s=replace_once(s,'    gateway_connections: bool = False\n','    gateway_connections: bool = False\n    # Dedicated JARVIS Webapp: no raw host configuration, credentials or cron.\n    host_admin_config_cron: bool = True\n')
s=replace_once(s,'gateway_connections=True),','gateway_connections=True, host_admin_config_cron=False),')
assert fnv(s)=='36493b006ab48840'
new=replace_once(s,'    host_admin_config_cron: bool = True\n','    host_admin_config_cron: bool = True\n    host_maintenance: bool = True\n')
new=replace_once(new,'gateway_connections=True, host_admin_config_cron=False),','gateway_connections=True, host_admin_config_cron=False, host_maintenance=False),')
module=types.ModuleType('m05_native_surface_fixture');sys.modules[module.__name__]=module
exec(compile(new,'native_surface_candidate','exec'),module.__dict__)
assert module.POLICIES['webapp'].host_terminal is False
assert module.POLICIES['webapp'].host_admin_config_cron is False
assert module.POLICIES['webapp'].gateway_ticket is True
print('pin='+gitblob(raw),'composed_before_fnv='+fnv(s),'candidate_blob='+gitblob(new.encode()))
@contextmanager
def http_failure(*args): yield
calls=[]
def spawn(profile, *, interrupt):
    calls.append((profile,interrupt)); return types.SimpleNamespace(pid=123),False
router=APIRouter()
exec(compile(RESTART,'native_restart_fragment','exec'),dict(router=router,Optional=Optional,http_failure=http_failure,_spawn_gateway_restart=spawn))
async def main():
    n=0
    for surface in ('webapp','gateway','dashboard','serve'):
        app=FastAPI();app.state.ui_surface=surface
        app.include_router(router,dependencies=[Depends(module.route_on('host_maintenance'))])
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://fixture') as c:
            for query in ('','?profile=fixture'):
                calls.clear();res=await c.post('/api/gateway/restart'+query)
                deny=surface=='webapp';assert res.status_code==(404 if deny else 200)
                assert calls==([] if deny else [(None if not query else 'fixture',True)])
                if not deny: assert res.json()=={'ok':True,'pid':123,'name':'gateway-restart'}
                n+=1;print(f'surface={surface} profile={bool(query)} status={res.status_code} spawn_double={len(calls)}')
    print(f'PASS_SCOPE_M05_NATIVE_POLICY_RESTART_FRAGMENT_ASGI_DOUBLES_ONLY cases={n} pid={os.getpid()} python={sys.version.split()[0]}')
asyncio.run(main())
