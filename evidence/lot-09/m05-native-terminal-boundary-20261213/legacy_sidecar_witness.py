"""M05 synthetic pre-accept gate test; no credentials, PTY, console, event bus or network."""
import asyncio
import os
import sys
import time
from typing import Optional
from types import ModuleType, SimpleNamespace as NS
from witness import fnv64, surface

GATE = '''async def _ws_gate(ws: WebSocket, kind: str) -> Optional[tuple[str, str, str]]:
    """Run the pre-accept gates for /api/console, /api/pty and /api/host-terminal.

    Each gate maps to a distinct close code so the log and the browser banner
    agree on the cause: 4404 chat disabled, 4401 bad credential, 4403 host/origin
    mismatch, 4408 peer not allowed. Returns ``(peer, mode, cred)``
    once every gate passes, or None after closing the socket.
    """
    from hermes_cli.web_server import _DASHBOARD_EMBEDDED_CHAT_ENABLED
    peer = ws.client.host if ws.client else "?"
    if not _DASHBOARD_EMBEDDED_CHAT_ENABLED:
        _log.info("%s refused: embedded chat disabled peer=%s", kind, peer)
        await ws.close(code=4404, reason="embedded chat disabled")
        return None

    auth_reason, cred = _ws_auth_reason(ws, socket=kind)
    mode = _ws_auth_mode()
    if auth_reason is not None:
        _log.warning("%s auth rejected reason=%s mode=%s cred=%s peer=%s", kind, auth_reason, mode, cred, peer)
        await ws.close(code=4401, reason=_ws_close_reason(f"auth: {auth_reason}"))
        return None

    host_origin_reason = _ws_host_origin_reason(ws)
    if host_origin_reason is not None:
        _log.warning("%s refused: %s peer=%s", kind, host_origin_reason, peer)
        await ws.close(code=4403, reason=_ws_close_reason(host_origin_reason))
        return None

    client_reason = _ws_client_reason(ws)
    if client_reason is not None:
        _log.warning("%s refused: %s", kind, client_reason)
        await ws.close(code=4408, reason=_ws_close_reason(client_reason))
        return None
    return peer, mode, cred
'''
CHANNEL = '''async def _accept_channel_ws(ws: WebSocket, *, allow_internal: bool = False) -> Optional[str]:
    if not await _close_unless_sidecar_allowed(ws, allow_internal=allow_internal):
        return None
    channel = _channel_or_close_code(ws)
    if not channel:
        await ws.close(code=4400)
        return None
    await ws.accept()
    return channel
'''
assert fnv64(GATE.rsplit('    return peer, mode, cred\n',1)[0].encode('ascii')) == '819ef4cd4afb6de2'
assert fnv64(CHANNEL.encode('ascii')) == '83780dc6e77dc910'
GATE_OLD = '    from hermes_cli.web_server import _DASHBOARD_EMBEDDED_CHAT_ENABLED\n'
GATE_NEW = GATE_OLD + '''    from hermes_cli.web_server_surface import surface, policy
    if kind in ("console", "pty", "host-terminal") and surface(ws.app.state) == "webapp" and not policy(ws.app.state).host_terminal:
        await ws.close(code=4403, reason="terminal surface disabled")
        return None
'''
CHANNEL_OLD = '    if not await _close_unless_sidecar_allowed(ws, allow_internal=allow_internal):\n'
CHANNEL_NEW = '''    from hermes_cli.web_server_surface import surface, policy
    if surface(ws.app.state) == "webapp" and not policy(ws.app.state).host_terminal:
        await ws.close(code=4403)
        return None
''' + CHANNEL_OLD

def change(source, old, new):
    assert source.count(old) == 1
    result = source.replace(old,new,1)
    assert result.replace(new,old,1) == source
    return result

def mod(name, **kwargs):
    m = ModuleType(name)
    m.__dict__.update(kwargs)
    sys.modules[name] = m

class WS:
    def __init__(self, surf, terminal, auth=True):
        self.app = NS(state=NS(ui_surface=surf, terminal=terminal))
        self.client = NS(host='fixture')
        self.auth = auth
        self.auth_calls = 0
        self.accepts = 0
        self.closed = None
    async def close(self, code, reason=None):
        self.closed = code
    async def accept(self):
        self.accepts += 1

def auth(ws, **kw):
    ws.auth_calls += 1
    return (None if ws.auth else 'fixture-denied', 'fixture')
async def sidecar(ws, **kw):
    ws.auth_calls += 1
    if not ws.auth:
        await ws.close(4401)
    return ws.auth

def build(guarded):
    noop = lambda *a, **k: None
    g = dict(WebSocket=WS, Optional=Optional, _log=NS(info=noop,warning=noop), _ws_auth_reason=auth,
             _ws_auth_mode=lambda:'fixture', _ws_close_reason=lambda x:x, _ws_host_origin_reason=noop,
             _ws_client_reason=noop, _close_unless_sidecar_allowed=sidecar, _channel_or_close_code=lambda ws:'fixture')
    exec(compile(change(GATE,GATE_OLD,GATE_NEW) if guarded else GATE,'gate_fragment','exec'),g)
    exec(compile(change(CHANNEL,CHANNEL_OLD,CHANNEL_NEW) if guarded else CHANNEL,'channel_fragment','exec'),g)
    return g

async def main():
    mod('hermes_cli')
    mod('hermes_cli.web_server',_DASHBOARD_EMBEDDED_CHAT_ENABLED=True)
    mod('hermes_cli.web_server_surface',surface=surface,policy=lambda s:NS(host_terminal=s.terminal))
    count=0
    for guarded,surf,terminal,auth_ok,blocked in [(False,'webapp',False,True,False),(True,'webapp',False,True,True),(True,'webapp',False,False,True),(True,'webapp',True,True,False),(True,'dashboard',False,True,False),(True,'gateway',False,True,False),(True,'serve',False,True,False)]:
        g=build(guarded)
        for kind in ('console','pty','host-terminal','pub','events'):
            ws=WS(surf,terminal,auth_ok)
            result=await (g['_accept_channel_ws'](ws,allow_internal=kind=='pub') if kind in ('pub','events') else g['_ws_gate'](ws,kind))
            assert (result is None)==blocked, (kind,ws.closed,result)
            assert ws.auth_calls == (0 if blocked else 1)
            assert ws.closed == (4403 if blocked else None)
            assert ws.accepts == (int(kind in ('pub','events')) if not blocked else 0)
            count += 1
        print(f'{guarded=} {surf=} {terminal=} {auth_ok=} 5 gates: {"REFUSED_PREAUTH" if blocked else "PASS_DOUBLE"}')
    print(f'cases={count} PASS_SCOPE_M05_NATIVE_LEGACY_WS_PREACCEPT_DOUBLES_ONLY')

if __name__=='__main__':
    start=time.monotonic()
    print(f'PID={os.getpid()} gate_fnv={fnv64(GATE.encode("ascii"))} channel_fnv={fnv64(CHANNEL.encode("ascii"))}')
    asyncio.run(main())
    print(f'elapsed_s={time.monotonic()-start:.6f}')
