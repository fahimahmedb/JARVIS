"""Synthetic transport boundary witness; no WebSocket listener or real authority.
Native fragments from Hermes pin 750c82d8c6ea29fe0d431cd71d4baef86692eb64.
"""
import asyncio
import contextlib
import os
import sys
import time
from pathlib import Path
from types import ModuleType, SimpleNamespace as NS
from fastapi import HTTPException
from witness import fnv64, surface

CHAT = '''def _authority_for_ticket_home(authority, home: str):
    """The authority serving *home*: *authority* itself for its own home, else the served sibling,
    or None when this process does not serve it."""
    from pathlib import Path

    from gateway.session_authorities import authority_for_home
    if Path(authority.profile_id).resolve() == Path(home).resolve():
        return authority
    return authority_for_home(getattr(authority, 'runner', None), home)


@router.websocket("/api/ws")
async def gateway_ws(ws: WebSocket) -> None:
    if not await _close_unless_sidecar_allowed(ws, allow_internal=True, socket=GATEWAY_SOCKET):
        return
    relay = getattr(ws.app.state, "session_relay", None)
    if relay is not None:
        # Standalone process with dashboard.sessions=gateway: the gateway runs every turn
        # (``web_server_session_relay``), except on a host where no gateway runs and none may be
        # started from here: there this process stays the owner, as on main. Profile-bound Webapp
        # tickets are routed by the relay to the ticket's profile gateway (refusing cross-profile
        # ``?profile=`` mismatches with 4403, and allowing local fallback only for the launch home).
        await relay.relay(ws, getattr(ws, "_hermes_auth_identity", None), getattr(ws, "_hermes_ws_subprotocol", None),
                          local=lambda: _gateway_ws_in_process(ws))
        return
    await _gateway_ws_in_process(ws)


async def _gateway_ws_in_process(ws: WebSocket) -> None:
    """Main's path: the in-process dispatcher (or this process's composed authority) answers the socket."""
    from hermes_cli.mcp_startup import start_deferred_mcp_discovery_now
    from tui_gateway.ws import handle_ws

    # First chat client of a standalone dashboard: fire the discovery armed at boot (no-op
    # otherwise). Off-loop: the first act is a config read + the ~350 ms `mcp` SDK import.
    await asyncio.to_thread(start_deferred_mcp_discovery_now)

    # The authenticated identity (ticket / internal credential) stamped by
    # _ws_auth_reason becomes the identity authority for session ownership and
    # relay authorship. None on the legacy token path.
    identity = getattr(ws, "_hermes_auth_identity", None)
    authority = getattr(ws.app.state, "session_authority", None)
    if authority is not None and identity is None:
        # The upgrade gate above has already verified the legacy token. Do not
        # infer owner permissions from an identityless connection downstream.
        identity = {'user_id': 'legacy-token-owner', 'provider': 'session-token',
                    'profile_id': authority.profile_id, 'instance_id': authority.instance_id,
                    'capabilities': ['session:create', 'session:read', 'session:submit',
                                     'session:control', 'session:approve', 'session:respond']}
    if identity is not None:
        # The dashboard gate authorizes the whole host (its REST routes take ``?profile=`` for
        # every profile), so its socket may select any served sibling too.
        identity = {**identity, 'profile_scope': 'host'}
    ticket_home = getattr(ws, "_hermes_ticket_profile_home", None)
    served = authority
    if ticket_home and authority is None:
        # Only the gateway mints a profile-bound ticket, and it unbinds its authority while the
        # listener stops: serving the launch profile now would answer the tab for the wrong one.
        await ws.close(code=1013)
        return
    if ticket_home and identity is not None:
        # A Webapp tab's ticket names its profile (``webapp.issue_gateway_ticket``): bind the socket
        # to that home's authority, as a native ticket does (``gateway/run_api.py``), so a request
        # that names no profile is answered for the tab's profile, not the launch profile.
        served = _authority_for_ticket_home(authority, ticket_home)
        if served is None:
            await ws.close(code=4403)
            return
        ws.scope['hermes.session_authority'] = served
        identity = {**identity, 'profile_id': served.profile_id, 'instance_id': served.instance_id}
    # The socket runs in the served profile's scope, as a native ticket's does (``gateway/run_api.py``):
    # legacy handlers (billing, usage, subscription) read that profile's secrets with no scope of
    # their own, and a multiplexed gateway refuses an unscoped read.
    profile_scope = contextlib.nullcontext()
    if served is not None:
        from gateway.session_authorities import owner_scope
        profile_scope = owner_scope(served)
    with profile_scope:
        await handle_ws(
            ws,
            auth_identity=identity,
            operator=True,  # The dashboard upgrade gate above has verified this operator.
            subprotocol=getattr(ws, "_hermes_ws_subprotocol", None),
        )
'''
MINT = r'''def _ticket_scope(socket: str, checks_profile: bool, profile: str | None, plugin: str | None,
                  connection_id: str | None) -> dict:
    """What one *socket* ticket is bound to (``mint_socket_ticket``'s scope keywords), validated:
    400/404 for a plugin, connection or profile the ticket cannot answer for."""
    from hermes_cli.config import get_process_hermes_home
    from hermes_cli.web_server_cron import _cron_profile_home
    from hermes_cli.web_server_profiles import _is_current_profile

    validated_plugin: str | None = None
    if socket == PLUGIN_SOCKET or (socket == RELAY_SOCKET and plugin is not None):
        validated_plugin = validate_plugin_id(plugin)
        if validated_plugin is None:
            raise HTTPException(400, "Invalid plugin id")
    elif plugin is not None:
        raise HTTPException(400, "Plugin scope is only valid for plugin and relay tickets")
    profile_home = None
    remote_profile: str | None = None
    validated_connection: str | None = None
    if checks_profile:
        if connection_id is not None:
            raise HTTPException(400, "Connection scope is only valid for relayed plugin tickets")
        if socket == PLUGIN_SOCKET:
            if profile is not None and not _is_current_profile(profile):
                _name, home = _cron_profile_home(profile)
                profile_home = str(home.resolve())
            else:
                profile_home = str(get_process_hermes_home().resolve())
        else:
            _name, home = _cron_profile_home(profile)
            if socket == GATEWAY_SOCKET and profile:
                profile_home = str(home)
    elif socket == RELAY_SOCKET and validated_plugin is not None:
        from hermes_cli.profiles import normalize_profile_name, validate_profile_name

        trimmed_conn = (connection_id or "").strip()
        if not trimmed_conn or trimmed_conn == "local" or len(trimmed_conn) > 128 or any(c in "/\\?#" for c in trimmed_conn):
            raise HTTPException(400, "Invalid connection id")
        validated_connection = trimmed_conn
        raw_profile = (profile or "").strip()
        if raw_profile:
            normalized_profile = normalize_profile_name(raw_profile)
            try:
                validate_profile_name(normalized_profile)
            except ValueError as exc:
                raise HTTPException(400, str(exc)) from exc
            remote_profile = normalized_profile
        else:
            remote_profile = ""
    elif connection_id is not None:
        raise HTTPException(400, "Connection scope is only valid for relayed plugin tickets")
    return {"profile_home": profile_home, "plugin": validated_plugin, "remote_profile": remote_profile,
            "connection_id": validated_connection}
'''
assert fnv64(CHAT.encode('ascii')) == '5bf887e4718f30c6'
assert fnv64(MINT.encode('ascii')) == '289d660483b7ea0a'

# Exact minimal text changes; same replacements define the candidate patch.
CHAT_EDITS = [
    ('    if relay is not None:\n        # Standalone process',
     '    from hermes_cli.web_server_surface import surface\n    if relay is not None and surface(ws.app.state) == "webapp":\n        await ws.close(code=1013)\n        return\n    if relay is not None:\n        # Standalone process'),
    ('    await asyncio.to_thread(start_deferred_mcp_discovery_now)\n',
     '    from hermes_cli.web_server_surface import surface\n    webapp = surface(ws.app.state) == "webapp"\n    if not webapp:\n        await asyncio.to_thread(start_deferred_mcp_discovery_now)\n'),
    ('    if authority is not None and identity is None:\n',
     '    if webapp:\n        if not identity or not identity.get("user_id") or not getattr(ws, "_hermes_ticket_profile_home", None):\n            await ws.close(code=4403)\n            return\n        if authority is None:\n            await ws.close(code=1013)\n            return\n    if authority is not None and identity is None:\n'),
    ("        identity = {**identity, 'profile_scope': 'host'}\n",
     "        identity = ({**identity, 'profile_scope': 'profile', 'capabilities': ['session:read'],\n                     'native_bootstrap': False} if webapp else {**identity, 'profile_scope': 'host'})\n"),
    ('            operator=True,  # The dashboard upgrade gate above has verified this operator.\n',
     '            operator=not webapp,  # Webapp raw transport has no operator grant.\n'),
]
MINT_EDITS = [('            if socket == GATEWAY_SOCKET and profile:\n                profile_home = str(home)\n',
               '            if socket == GATEWAY_SOCKET:\n                profile_home = str((home if profile else get_process_hermes_home()).resolve())\n')]


def apply_exact(src, edits):
    out = src
    for old, new in edits:
        assert out.count(old) == 1, old
        out = out.replace(old, new, 1)
    back = out
    for old, new in reversed(edits):
        assert back.count(new) == 1, new
        back = back.replace(new, old, 1)
    assert back == src
    return out


# Imports are inert modules; no real source checkout, relay, gateway or auth.
A = '/fixture/process-home'
B = '/fixture/other-profile'
AUTH_A = NS(profile_id=A, instance_id='A')
AUTH_B = NS(profile_id=B, instance_id='B')
AUTH_A.runner = AUTH_B.runner = NS(authorities={A: AUTH_A, B: AUTH_B})
EVENTS = []

def mod(name, **attrs):
    m = ModuleType(name)
    m.__dict__.update(attrs)
    sys.modules[name] = m
    return m

async def fake_handle(ws, **kw):
    EVENTS.append(('handle', kw))

async def fake_gate(ws, **kw):
    return ws.gate

async def fake_relay(*args, **kw):
    EVENTS.append(('relay', None))

class FakeWS:
    def __init__(self, *, surface_name='webapp', ticket=A, identity=None, authority=AUTH_A, relay=None, gate=True):
        self.app = NS(state=NS(ui_surface=surface_name, session_authority=authority, session_relay=relay))
        self._hermes_auth_identity = identity
        self._hermes_ticket_profile_home = ticket
        self._hermes_ws_subprotocol = 'synthetic-protocol'
        self.scope = {}
        self.gate = gate
        self.closed = None
    async def close(self, *, code):
        self.closed = code


def setup():
    mod('hermes_cli')
    mod('gateway')
    mod('tui_gateway')
    mod('hermes_cli.mcp_startup', start_deferred_mcp_discovery_now=lambda: EVENTS.append(('discovery', None)))
    mod('hermes_cli.web_server_surface', surface=surface)
    mod('tui_gateway.ws', handle_ws=fake_handle)
    mod('gateway.session_authorities', authority_for_home=lambda runner, home: runner.authorities.get(home), owner_scope=lambda a: contextlib.nullcontext())
    mod('hermes_cli.config', get_process_hermes_home=lambda: Path(A))
    # Deliberately different implicit cron profile to detect wrong default binding.
    mod('hermes_cli.web_server_cron', _cron_profile_home=lambda profile: ('other', Path(B)))
    mod('hermes_cli.web_server_profiles', _is_current_profile=lambda profile: False)


def env(guarded):
    g = dict(asyncio=asyncio, contextlib=contextlib, WebSocket=FakeWS, router=NS(websocket=lambda path: lambda fn: fn),
             GATEWAY_SOCKET='gateway', PLUGIN_SOCKET='plugin', RELAY_SOCKET='relay', HTTPException=HTTPException,
             _close_unless_sidecar_allowed=fake_gate, validate_plugin_id=lambda x: x)
    exec(compile(apply_exact(CHAT, CHAT_EDITS) if guarded else CHAT, 'chat_ws_fragment', 'exec'), g)
    exec(compile(apply_exact(MINT, MINT_EDITS) if guarded else MINT, 'ticket_scope_fragment', 'exec'), g)
    return g


async def scenario(g, label, expected_close=None, expected_scope=None, expected_operator=None, expected_discovery=0, expected_relay=0, **kwargs):
    EVENTS.clear()
    ws = FakeWS(**kwargs)
    await g['gateway_ws'](ws)
    handles = [value for kind, value in EVENTS if kind == 'handle']
    assert ws.closed == expected_close, (label, ws.closed, EVENTS)
    assert sum(kind == 'discovery' for kind, _ in EVENTS) == expected_discovery, (label, EVENTS)
    assert sum(kind == 'relay' for kind, _ in EVENTS) == expected_relay, (label, EVENTS)
    if expected_scope is None:
        assert not handles, (label, EVENTS)
    else:
        assert len(handles) == 1
        ident = handles[0]['auth_identity']
        assert ident['profile_scope'] == expected_scope and handles[0]['operator'] is expected_operator
        if expected_scope == 'profile':
            assert ident['capabilities'] == ['session:read'] and ident['native_bootstrap'] is False
            assert ident['profile_id'] == kwargs.get('ticket', A)
            assert ws.scope['hermes.session_authority'].profile_id == ident['profile_id']
    print(f'{label}: close={ws.closed} handles={len(handles)} scope={expected_scope} operator={expected_operator} discovery={expected_discovery} relay={expected_relay}')


async def main():
    setup()
    b, g = env(False), env(True)
    ident = {'user_id': 'synthetic-owner', 'provider': 'fixture', 'capabilities': ['session:control'], 'native_bootstrap': True}
    assert b['_ticket_scope']('gateway', True, None, None, None)['profile_home'] is None
    assert g['_ticket_scope']('gateway', True, None, None, None)['profile_home'] == A
    assert g['_ticket_scope']('gateway', True, 'other', None, None)['profile_home'] == B
    print('mint: baseline default unbound; candidate default process-home, explicit profile bound')
    await scenario(b, 'baseline_bound_host', identity=ident, ticket=B, expected_scope='host', expected_operator=True, expected_discovery=1)
    await scenario(g, 'candidate_bound_profile', identity=ident, ticket=B, expected_scope='profile', expected_operator=False)
    await scenario(g, 'candidate_default_profile', identity=ident, expected_scope='profile', expected_operator=False)
    await scenario(g, 'missing_ticket', identity=ident, ticket=None, expected_close=4403)
    await scenario(g, 'missing_identity', identity=None, expected_close=4403)
    await scenario(g, 'empty_subject', identity={'user_id': ''}, expected_close=4403)
    await scenario(g, 'missing_authority', identity=ident, authority=None, expected_close=1013)
    await scenario(g, 'unknown_ticket_home', identity=ident, ticket='/fixture/missing', expected_close=4403)
    await scenario(g, 'relay_present', identity=ident, relay=NS(relay=fake_relay), expected_close=1013)
    await scenario(g, 'upgrade_refused', identity=ident, gate=False)
    await scenario(g, 'dashboard_preserved', surface_name='dashboard', identity=ident, ticket=B, expected_scope='host', expected_operator=True, expected_discovery=1)
    await scenario(g, 'dashboard_relay_preserved', surface_name='dashboard', identity=ident, relay=NS(relay=fake_relay), expected_relay=1)
    assert ident['capabilities'] == ['session:control'] and ident['native_bootstrap'] is True
    print('PASS_SCOPE_M05_NATIVE_WS_IDENTITY_PROJECTION_AND_MINT_DOUBLES_ONLY')


if __name__ == '__main__':
    start = time.monotonic()
    print(f'PID={os.getpid()} chat_fnv={fnv64(CHAT.encode("ascii"))} mint_fnv={fnv64(MINT.encode("ascii"))}')
    asyncio.run(main())
    print(f'elapsed_s={time.monotonic()-start:.6f}')
