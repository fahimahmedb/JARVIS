#!/usr/bin/env python3
"""M05 development-only native authentication probe. No server, no real home,
no external network, no secret output. Run in an isolated development process.

Use --source with an exact Hermes checkout, or --extracts with the transferred
source excerpts. The latter is not a full native module import. Storage and
framework imports are test adapters; the native provider, boundary functions,
revocation fallback and WS ticket implementation are the test subjects.
"""
import argparse
import base64
import concurrent.futures
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import tempfile
import threading
import time
import types
import unittest
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
from unittest.mock import patch

PIN = "750c82d8c6ea29fe0d431cd71d4baef86692eb64"
# path, upstream full blob, exact extracted lines (1-based), extract SHA256
SOURCES = {
    "basic": ("plugins/dashboard_auth/basic/__init__.py", "5e430a38fb680b2d18b9e849af1c408bccadb51e", (35, 288), "ec9f848b1a4cc34d8398d0364d144711f117d39d531d119ce9c703a8fb79e618"),
    "shared": ("plugins/dashboard_auth/_shared.py", "fbdeecb7005061120c9b47d875d0d121630423ca", (81, 118), "78611a8e931644f3bacf98e08247f3cd79b5c770950287f5758dfffea039691e"),
    "boundary": ("hermes_cli/web_server_boundary.py", "4cd1aee5a80170aa921783e00edf5d9dff870bd4", (106, 224), "37bad4fe17e4a708414bac4595d347616f2f5b72f236596067ba131306672cda"),
    "tickets": ("hermes_cli/dashboard_auth/ws_tickets.py", "e7b1098c7308d431aa03309c071700dcdd9cd3b2", None, "c0a1a63623df7c7291d06a85c18f583ab112fa8b73ccc6359bbdbbd938f376a7"),
}


def git_blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


def load_sources(args):
    out = {}
    for key, (path, blob, lines, digest) in SOURCES.items():
        if args.source:
            data = (args.source / path).read_bytes()
            if git_blob(data) != blob:
                raise SystemExit("BLOCK_NATIVE_BLOB " + path)
            if lines:
                data = b"".join(data.splitlines(keepends=True)[lines[0]-1:lines[1]])
        else:
            data = (args.extracts / (key + ".py")).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise SystemExit("BLOCK_EXTRACT_SHA256 " + key)
        if not lines and git_blob(data) != blob:
            raise SystemExit("BLOCK_FULL_BLOB " + key)
        out[key] = data
        print("SOURCE", key, blob, digest, flush=True)
    return out


# Test framework adapters: never import the native gateway or register providers.
class NonInteractiveMixin:
    pass


class DashboardAuthProvider:
    pass


class InvalidCredentialsError(Exception):
    pass


class RefreshExpiredError(Exception):
    pass


@dataclass(frozen=True)
class Session:
    user_id: str
    email: str
    display_name: str
    org_id: str
    provider: str
    expires_at: int
    access_token: str
    refresh_token: str
    issuer: str = ""


def read_json_or_empty(path):
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
        return obj if isinstance(obj, dict) else {}
    except (OSError, ValueError):
        return {}


def atomic_json_write(path, data, *, mode):
    # Real temp file / chmod / fsync / replace, test-only adapter for utils.
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            os.fchmod(f.fileno(), mode)
            json.dump(data, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def native_modules(src, home):
    shared = {"threading": threading, "__name__": "native_shared_extract"}
    exec(compile(src["shared"], "native_shared_extract", "exec"), shared)
    basic = {**globals(), "__name__": "native_basic_extract", "get_hermes_home": lambda: home,
             "hermes_home_key": lambda: str(home), "process_unsaved_revocations": shared["process_unsaved_revocations"]}
    exec(compile(src["basic"], "native_basic_extract", "exec"), basic)
    boundary = {"urllib": urllib, "re": re, "os": os, "Optional": Optional,
                "_LOOPBACK_HOST_VALUES": frozenset({"localhost", "127.0.0.1", "::1"})}
    exec(compile(src["boundary"], "native_boundary_extract", "exec"), boundary)
    tickets = types.ModuleType("native_tickets")
    exec(compile(src["tickets"], "native_tickets", "exec"), tickets.__dict__)
    return basic, boundary, tickets


class NativeAuthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="m05-auth-fixtures-")
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.home = Path(cls.tmp.name)
        cls.basic, cls.boundary, cls.tickets = native_modules(SOURCE_DATA, cls.home)
        cls.password = secrets.token_urlsafe(24)
        cls.hashed = cls.basic["hash_password"](cls.password)
        cls.key = secrets.token_bytes(32)

    def setUp(self):
        self.tickets._reset_for_tests()
        self.provider = self.make_provider()

    def make_provider(self, key=None):
        return self.basic["BasicAuthProvider"](username="fixture-owner", password_hash=self.hashed,
                                                secret=self.key if key is None else key, ttl_seconds=60)

    def login(self, provider=None):
        return (provider or self.provider).complete_password_login(username="fixture-owner", password=self.password)

    def test_native_private_proxy_engages_gate(self):
        b = self.boundary
        host = b["public_url_hosts"]("https://jarvis.example.invalid")
        with patch.dict(os.environ, {}, clear=True):
            self.assertTrue(b["listener_auth_required"]("127.0.0.1", host))
            self.assertFalse(b["listener_auth_required"]("127.0.0.1", frozenset()))
            self.assertTrue(b["listener_auth_required"]("100.64.1.5", frozenset()))
            self.assertTrue(b["should_require_auth"]("100.64.1.5", allow_public=True))

    def test_native_host_boundary(self):
        b = self.boundary
        hosts = b["public_url_hosts"]("https://jarvis.example.invalid")
        accept = b["_is_accepted_host"]
        for host in ("jarvis.example.invalid", "jarvis.example.invalid:443", "127.0.0.1:9120"):
            self.assertTrue(accept(host, "127.0.0.1", hosts))
        for host in ("other.example.invalid", "jarvis.example.invalid.evil.invalid", "jarvis.example.invalid@evil.invalid", "http://jarvis.example.invalid", "[localhost]:443", "jarvis.example.invalid:bad"):
            self.assertFalse(accept(host, "127.0.0.1", hosts))

    def test_counterexample_desktop_env_exempts_loopback_gate(self):
        b = self.boundary
        hosts = b["public_url_hosts"]("https://jarvis.example.invalid")
        with patch.dict(os.environ, {"HERMES_DESKTOP": "1", "HERMES_DASHBOARD_SESSION_TOKEN": "fixture-not-a-credential"}, clear=True):
            self.assertFalse(b["listener_auth_required"]("127.0.0.1", hosts))
        with patch.dict(os.environ, {}, clear=True):
            self.assertTrue(b["listener_auth_required"]("127.0.0.1", hosts))

    def test_native_password_and_token_kinds(self):
        with self.assertRaises(InvalidCredentialsError):
            self.provider.complete_password_login(username="fixture-owner", password="invalid")
        with self.assertRaises(InvalidCredentialsError):
            self.provider.complete_password_login(username="not-owner", password=self.password)
        s = self.login()
        self.assertIsNotNone(self.provider.verify_session(access_token=s.access_token))
        self.assertIsNone(self.provider.verify_session(access_token=s.refresh_token))
        self.assertIsNone(self.provider.verify_session(access_token="invalid"))
        with self.assertRaises(RefreshExpiredError):
            self.provider.refresh_session(refresh_token=s.access_token)

    def test_native_expiration_and_refresh(self):
        with patch.object(time, "time", return_value=1000):
            s = self.login()
        with patch.object(time, "time", return_value=1060):
            self.assertIsNone(self.provider.verify_session(access_token=s.access_token))
            renewed = self.provider.refresh_session(refresh_token=s.refresh_token)
            self.assertIsNotNone(self.provider.verify_session(access_token=renewed.access_token))

    def test_native_logout_survives_provider_restart(self):
        s = self.login()
        renewed = self.provider.refresh_session(refresh_token=s.refresh_token)
        independent = self.login()
        self.provider.revoke_session(refresh_token=s.refresh_token)
        restarted = self.make_provider()
        self.assertEqual(self.provider._revoked_path.stat().st_mode & 0o777, 0o600)
        for session in (s, renewed):
            self.assertIsNone(restarted.verify_session(access_token=session.access_token))
            with self.assertRaises(RefreshExpiredError):
                restarted.refresh_session(refresh_token=session.refresh_token)
        self.assertIsNotNone(restarted.verify_session(access_token=independent.access_token))

    def test_counterexample_rollback_and_native_key_rotation(self):
        # Simulated restore of only the old revocation file; no real project or secret.
        s = self.login()
        file = self.provider._revoked_path
        before = file.read_bytes() if file.exists() else None
        self.provider.revoke_session(refresh_token=s.refresh_token)
        self.assertIsNone(self.make_provider().verify_session(access_token=s.access_token))
        if before is None:
            file.unlink()
        else:
            file.write_bytes(before)
        self.assertIsNotNone(self.make_provider().verify_session(access_token=s.access_token))
        # Reuse the native signing-key boundary: re-admit only with a fresh external key.
        rotated = self.make_provider(secrets.token_bytes(32))
        self.assertIsNone(rotated.verify_session(access_token=s.access_token))
        with self.assertRaises(RefreshExpiredError):
            rotated.refresh_session(refresh_token=s.refresh_token)
        fresh = self.login(rotated)
        self.assertIsNotNone(rotated.verify_session(access_token=fresh.access_token))

    def test_native_ws_ticket_single_use_and_expiry(self):
        t = self.tickets
        with patch.object(time, "time", return_value=1000):
            a = t.mint_ticket(user_id="fixture-owner", provider="basic")
            expired = t.mint_ticket(user_id="fixture-owner", provider="basic")
            self.assertEqual(t.consume_ticket(a)["user_id"], "fixture-owner")
            with self.assertRaises(t.TicketInvalid):
                t.consume_ticket(a)
        with patch.object(time, "time", return_value=1031):
            with self.assertRaises(t.TicketInvalid):
                t.consume_ticket(expired)

    def test_native_ws_ticket_concurrent_consume(self):
        t = self.tickets
        ticket = t.mint_ticket(user_id="fixture-owner", provider="basic")
        def attempt(_):
            try:
                t.consume_ticket(ticket)
                return True
            except t.TicketInvalid:
                return False
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(sum(pool.map(attempt, range(16))), 1)

    def test_counterexample_ticket_store_not_session_revocation(self):
        # A standalone ticket store does not check the Basic provider's sid.
        # This is not a test of the complete gateway sign-out path.
        s = self.login()
        t = self.tickets
        ticket = t.mint_ticket(user_id="fixture-owner", provider="basic")
        self.provider.revoke_session(refresh_token=s.refresh_token)
        self.assertIsNone(self.provider.verify_session(access_token=s.access_token))
        self.assertEqual(t.consume_ticket(ticket)["user_id"], "fixture-owner")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--source", type=Path)
    group.add_argument("--extracts", type=Path)
    args = parser.parse_args()
    SOURCE_DATA = load_sources(args)
    unittest.main(argv=["m05_native_auth_probe", "-v"])
