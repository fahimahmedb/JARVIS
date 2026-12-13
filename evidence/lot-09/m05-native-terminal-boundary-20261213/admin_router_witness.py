"""M05 scoped ASGI witness: native dependency + route inventory, inert handlers.
No runtime, auth, credential, network, shell or actual admin handler invoked.
"""
from dataclasses import dataclass
from typing import Any, Callable
import os
import time
import fastapi
import starlette
import httpx
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.testclient import TestClient

# Exact native fragment, verified against upstream pin by independent FNV64.
NATIVE = '''def surface(state: Any) -> str:
    """The surface *state*'s app serves (see the module docstring)."""
    recorded = getattr(state, "ui_surface", None)
    if recorded:
        return recorded
    return "gateway" if getattr(state, "gateway_runner", None) is not None else "dashboard"


def policy(state: Any) -> SurfacePolicy:
    return POLICIES[surface(state)]


def route_on(field: str) -> Callable[[Request], None]:
    """A route dependency answering 404 where the serving surface's policy leaves *field* off, so
    the route does not exist there for any caller."""
    def surface_serves(request: Request) -> None:
        if not getattr(policy(request.app.state), field):
            raise HTTPException(status_code=404, detail="Not Found")

    return surface_serves
'''

# Exact route method/path inventory from three upstream router mounts;
# handler signatures, dependencies and bodies are deliberately inert doubles.
ROUTES = [
    ('config_router', 'GET', '/api/config'),
    ('config_router', 'GET', '/api/config/issues'),
    ('config_router', 'GET', '/api/config/defaults'),
    ('config_router', 'GET', '/api/config/schema'),
    ('config_router', 'GET', '/api/egress/status'),
    ('router', 'PUT', '/api/config'),
    ('router', 'GET', '/api/env'),
    ('router', 'PUT', '/api/env'),
    ('router', 'GET', '/api/providers/custom-endpoints'),
    ('router', 'POST', '/api/providers/custom-endpoints'),
    ('router', 'POST', '/api/providers/custom-endpoints/{endpoint_id}/activate'),
    ('router', 'DELETE', '/api/providers/custom-endpoints/{endpoint_id}'),
    ('router', 'POST', '/api/providers/custom-endpoints/validate'),
    ('router', 'POST', '/api/providers/validate'),
    ('router', 'DELETE', '/api/env'),
    ('router', 'POST', '/api/env/reveal'),
    ('cron', 'GET', '/api/cron/jobs'),
    ('cron', 'GET', '/api/cron/jobs/{job_id}'),
    ('cron', 'GET', '/api/cron/jobs/{job_id}/runs'),
    ('cron', 'POST', '/api/cron/jobs'),
    ('cron', 'GET', '/api/cron/delivery-targets'),
    ('cron', 'PUT', '/api/cron/jobs/{job_id}'),
    ('cron', 'POST', '/api/cron/jobs/{job_id}/pause'),
    ('cron', 'POST', '/api/cron/jobs/{job_id}/resume'),
    ('cron', 'POST', '/api/cron/jobs/{job_id}/trigger'),
    ('cron', 'POST', '/api/cron/jobs/{job_id}/cancel'),
    ('cron', 'DELETE', '/api/cron/jobs/{job_id}'),
    ('cron', 'POST', '/api/cron/fire'),
    ('cron', 'GET', '/api/cron/blueprints'),
    ('cron', 'POST', '/api/cron/blueprints/instantiate'),
]

def fnv64(data):
    h = 14695981039346656037
    for b in data:
        h = ((h ^ b) * 1099511628211) & ((1 << 64) - 1)
    return f'{h:016x}'

@dataclass(frozen=True)
class SurfacePolicy:  # only relevant fields represented; not native full table
    host_admin_config_cron: bool = True
    gateway_ticket: bool = False

POLICIES = {k: SurfacePolicy() for k in ('serve', 'dashboard', 'gateway')}
POLICIES['webapp'] = SurfacePolicy(False, True)
assert fnv64(NATIVE.encode('ascii')) == 'eaf4653804a0901e'
exec(compile(NATIVE, 'native_surface_fragment', 'exec'))

# Mirror exact native mount ordering among these three routers; unrelated
# routes are deliberately excluded, one unrelated ticket double is a witness.
def make_app(surface_name, guarded):
    app = FastAPI()
    if surface_name is not None:
        app.state.ui_surface = surface_name
    calls = []
    routers = {k: APIRouter() for k in ('config_router', 'router', 'cron')}
    for group, method, path in ROUTES:
        def make_handler(identity):
            async def inert():
                calls.append(identity)
                return {'inert': identity}
            return inert
        routers[group].add_api_route(path, make_handler((method, path)), methods=[method])
    for router in routers.values():
        app.include_router(router, dependencies=[Depends(route_on('host_admin_config_cron'))] if guarded else [])
    @app.post('/api/webapp/socket-ticket', dependencies=[Depends(route_on('gateway_ticket'))])
    async def ticket():
        return {'synthetic': True}
    return app, calls


def check(surface_name, guarded, expected, headers):
    app, calls = make_app(surface_name, guarded)
    with TestClient(app) as client:
        for _, method, path in ROUTES:
            actual_path = path.replace('{job_id}', 'fixture').replace('{endpoint_id}', 'fixture')
            before = len(calls)
            response = client.request(method, actual_path, headers=headers)
            assert response.status_code == expected, (method, actual_path, response.status_code, response.text)
            assert len(calls) == before + (expected == 200), (method, actual_path, calls)
        if surface_name == 'webapp':
            assert client.post('/api/webapp/socket-ticket', headers=headers).status_code == 200
    print(f'{surface_name=} {guarded=} routes={len(ROUTES)} status={expected} handler_calls={len(calls)} ticket={"PASS" if surface_name == "webapp" else "NOT_RUN"}')

if __name__ == '__main__':
    start = time.monotonic()
    print(f'PID={os.getpid()} FastAPI={fastapi.__version__} Starlette={starlette.__version__} httpx={httpx.__version__}')
    print('native_fragment_fnv64=' + fnv64(NATIVE.encode('ascii')))
    print('route_inventory_fnv64=' + fnv64(('\n'.join('|'.join(r) for r in ROUTES)+'\n').encode('ascii')))
    check('webapp', False, 200, {})
    check('webapp', True, 404, {})
    check('webapp', True, 404, {'Origin': 'https://fixture.invalid', 'Cookie': 'synthetic=only'})
    check('webapp', True, 404, {'Authorization': 'Bearer synthetic-only'})
    for name in ('serve', 'dashboard', 'gateway', None):
        check(name, True, 200, {})
    print('PASS_SCOPE_M05_NATIVE_ADMIN_ROUTER_DEPENDENCY_ASGI_DOUBLES_ONLY')
    print(f'elapsed_s={time.monotonic()-start:.6f}')
