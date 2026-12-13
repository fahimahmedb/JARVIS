#!/usr/bin/env python3
"""M05 test-only loopback WebSocket fixture around pinned native Hermes primitives.
No gateway launch, persistent server, model, real credentials or external network.
Requires websockets already present in the isolated developer environment.
"""
import argparse
import asyncio
import contextlib
import logging
import secrets
import sys
import threading
import types
import unittest
import weakref
from pathlib import Path
from typing import Any, Optional
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from websockets.asyncio.server import serve
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed
from starlette.websockets import WebSocketDisconnect
import m05_native_auth_probe as common

SOURCES = {
    "tickets": common.SOURCES["tickets"],
    "browser": ("hermes_cli/browser_credential.py", "c7580598b1ec49fc30ddb275d7307d40fcc3e178", None, "0de1f99f8da2bd446dee2b21004038be73f06e7cee5765a77527a4363ae62597"),
    "sockets": ("hermes_cli/web_session_sockets.py", "bd8ae0ec6a2ae673e2a40cb3bf6d9d01e56b5ea5", (116, 199), "dc5acf7bdfc4ab2b905cd2a0c19715148ef6fc14f26eaa585cdc955ab305a591"),
}

class SignOutTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        # Substitute only the gateway's token storage and imports outside the
        # selected native functions. No production module or token is loaded.
        self.hermes = types.ModuleType("hermes_cli")
        self.hermes.web_server = types.SimpleNamespace(_SESSION_TOKEN=secrets.token_urlsafe(32))
        self.modules = patch.dict(sys.modules, {"hermes_cli": self.hermes})
        self.modules.start()
        self.addCleanup(self.modules.stop)
        self.browser = types.ModuleType("native_browser_credential")
        exec(compile(SOURCE_DATA["browser"], "native_browser_credential", "exec"), self.browser.__dict__)
        self.tickets = types.ModuleType("native_tickets")
        exec(compile(SOURCE_DATA["tickets"], "native_tickets", "exec"), self.tickets.__dict__)
        self.s = {"threading": threading, "asyncio": asyncio, "weakref": weakref,
                  "Any": Any, "Optional": Optional, "contextlib": contextlib,
                  "WebSocketDisconnect": WebSocketDisconnect,
                  "browser_credential": self.browser,
                  "OWN_TICKET_SOCKETS": frozenset({"host-terminal", "relay", "plugin"}),
                  "SIGNED_OUT_CODE": 4401, "_log": logging.getLogger("m05.fixture")}
        exec(compile(SOURCE_DATA["sockets"], "native_web_session_sockets_extract", "exec"), self.s)
        # The same registration as the last line of the native sockets module.
        self.browser.on_rotate("sockets", self.s["close_all"])
        self.late_admitted = asyncio.Event()
        self.late_release = asyncio.Event()
        self.server = await serve(self.handle, "127.0.0.1", 0, close_timeout=1)
        self.port = self.server.sockets[0].getsockname()[1]
        self.assertEqual(self.server.sockets[0].getsockname()[0], "127.0.0.1")
        self.addAsyncCleanup(self.cleanup_server)

    async def cleanup_server(self):
        self.late_release.set()
        self.server.close()
        await asyncio.wait_for(self.server.wait_closed(), 4)

    async def handle(self, ws):
        # Test fixture only. Exercise native ticket store, scope check and
        # tracking/close logic on actual loopback WebSockets. The HTTP login,
        # gateway route, ticket-mint endpoint and cookie binding are NOT here.
        params = parse_qs(urlsplit(ws.request.path).query)
        try:
            info = self.tickets.consume_ticket(params.get("ticket", [""])[0])
        except self.tickets.TicketInvalid:
            await ws.close(code=4401)
            return
        if self.s["ticket_refusal"](info, "gateway", auth_required=True) is not None:
            await ws.close(code=4401)
            return
        generation = self.s["admitted_with"](info)
        if params.get("late") == ["1"]:
            self.late_admitted.set()
            await asyncio.wait_for(self.late_release.wait(), 3)
        if generation is not None:
            self.s["track"](ws, generation)
        try:
            await ws.send("fixture-ready")
            await ws.wait_closed()
        except ConnectionClosed:
            pass

    def mint(self, *, socket="gateway", browser=True):
        extra = {"socket": socket}
        if browser:
            extra["sign_in"] = self.browser.generation()
        return self.tickets.mint_ticket(user_id="fixture-owner", provider="basic", extra=extra)

    def dial(self, ticket, *, late=False):
        return connect(f"ws://127.0.0.1:{self.port}/?ticket={ticket}" + ("&late=1" if late else ""),
                       proxy=None, open_timeout=2, close_timeout=1)

    async def refused(self, ws):
        # The race test may receive the harmless fixture-ready frame just
        # before the native close coroutine is scheduled.
        try:
            while True:
                await asyncio.wait_for(ws.recv(), 3)
        except ConnectionClosed as e:
            self.assertIsNotNone(e.rcvd)
            self.assertEqual(e.rcvd.code, 4401)

    async def test_native_rotation_closes_browser_and_refuses_old_ticket(self):
        stale = self.mint()
        async with self.dial(self.mint()) as ws:
            self.assertEqual(await asyncio.wait_for(ws.recv(), 2), "fixture-ready")
            self.assertEqual(self.browser.rotate(secrets.token_urlsafe(32)), {"sockets": 1})
            await self.refused(ws)
        async with self.dial(stale) as ws:
            await self.refused(ws)
        async with self.dial(self.mint()) as fresh:
            self.assertEqual(await asyncio.wait_for(fresh.recv(), 2), "fixture-ready")

    async def test_native_rotation_preserves_unbound_fixture_connection(self):
        async with self.dial(self.mint(browser=False)) as other:
            self.assertEqual(await asyncio.wait_for(other.recv(), 2), "fixture-ready")
            self.assertEqual(self.browser.rotate(secrets.token_urlsafe(32)), {"sockets": 0})
            self.assertIsNone(other.close_code)
            pong = await other.ping()
            await asyncio.wait_for(pong, 2)

    async def test_native_wrong_socket_ticket_is_refused(self):
        async with self.dial(self.mint(socket="host-terminal")) as ws:
            await self.refused(ws)

    async def test_native_late_tracking_under_old_generation_closes(self):
        ticket = self.mint()
        async with self.dial(ticket, late=True) as ws:
            await asyncio.wait_for(self.late_admitted.wait(), 2)
            self.assertEqual(self.browser.rotate(secrets.token_urlsafe(32)), {"sockets": 0})
            self.late_release.set()
            await self.refused(ws)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--source", type=Path)
    group.add_argument("--extracts", type=Path)
    args = parser.parse_args()
    common.SOURCES = SOURCES
    SOURCE_DATA = common.load_sources(args)
    logging.disable(logging.INFO)
    unittest.main(argv=["m05_native_signout_probe", "-v"])
