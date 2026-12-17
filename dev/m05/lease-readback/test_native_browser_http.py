"""Invoke the exact Hermes app and native login/logout over ASGI, not a listener."""

import argparse
import asyncio
from contextlib import ExitStack
from hashlib import sha1, sha256
import json
import os
from pathlib import Path
import runpy
import secrets
import subprocess
import sys
import tempfile
import threading
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path[:0] = [str(REPO), str(HERE)]
from native_browser_bridge import NativeBrowserBridge, OwnerRoute, NEUTRAL
from native_browser_response import decision_response
from native_release import NativeRelease

UPSTREAM = "750c82d8c6ea29fe0d431cd71d4baef86692eb64"
ORIGIN = "https://decision.example.invalid"
ROUTE = "/jarvis-dev-decision"
S = "fixture-recipient"
PREVIOUS_BODIES = {
    # Git blob identities from 7819bd0's verified WebKit input and local frame.
    "nominal": "6708132d0ad5f230a86b9932d282ce0a8bc023a3",
    "contradiction": "0e31ddba0b10e752c1bf7e9b50bfe6987cf2c110",
    "neutral": "99364eaab1f460c7898490e6ec0b9e143a09fef6",
}


def inspect_checkout(checkout):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(checkout), *args], text=True).strip()
    if git("rev-parse", "HEAD") != UPSTREAM or git("status", "--porcelain", "--untracked-files=no"):
        raise ValueError("use the exact clean Hermes source")


def no_network(event, _):
    if event in {"socket.bind", "socket.connect", "socket.getaddrinfo", "socket.gethostbyname",
                 "socket.gethostbyaddr", "socket.getnameinfo"}:
        raise RuntimeError("no named socket, listener or name resolution in the ASGI runner")


def origin_headers():
    return {"Origin": ORIGIN, "Sec-Fetch-Site": "same-origin"}


def test_in_app(app, root, examples, sign, provider):
    from fastapi import Request
    from httpx import ASGITransport, AsyncClient

    app.state.ui_surface = "webapp"
    app.state.auth_required = True
    app.state.webapp_home = root
    app.state.bound_host = "127.0.0.1"
    app.state.trusted_public_hosts = frozenset({"decision.example.invalid"})
    app.state.loopback_companion = True
    # Authority is test configuration, not read from headers or query params.
    example = [examples["nominal"]]
    active_private_ingress = [True]
    calls = []
    arm = []
    prepared_verified = []
    gate = provider.authority_gate

    def current_generation(request):
        return sign.sign_in_of(request) if sign.applies(request) and sign.check(request) else None

    def endpoint(request: Request):
        x = example[0]
        calls.append(True)
        with ExitStack() as stack:
            read = stack.enter_context(x.store_class(x.db, x.stock))
            fence = stack.enter_context(x.store_class(x.db, x.stock))

            def advice(ctrl, view, guarded, **pins):
                return examples["api"](ctrl, view, guarded, checkpoint_dir=x.checkpoint, **pins)

            bridge = NativeBrowserBridge(
                owner_route=OwnerRoute(S, S, ROUTE),
                browser_gate=lambda: gate,
                verify_basic=provider.verify_session,
                recheck_generation=current_generation,
                private_ingress_admits=lambda r: active_private_ingress[0] and r.url.scheme == "https",
                resolve_grant=lambda _: x.permit,
                make_release=lambda auth: NativeRelease(
                    x.controller, read, fence, locked_authority=auth, advice_for_current=advice,
                    max_receipt_age=110, max_prepared_age=4),
            )
            if arm:
                # The production response adapter never receives test controls.
                # This instrumentation pauses only the fixture's prepare call.
                entered, proceed = arm.pop()
                prepare = NativeRelease.prepare

                def pause(self, recipient):
                    snapshot = prepare(self, recipient)
                    prepared_verified.append(snapshot._snap is not None)
                    entered.set()
                    if not proceed.wait(3.0):
                        raise RuntimeError("fixture logout barrier timed out")
                    return snapshot

                with patch.object(NativeRelease, "prepare", pause):
                    return decision_response(bridge, request)
            return decision_response(bridge, request)

    # Development-only registration, performed in the fresh process. Move the
    # single fixture route before any catch-all SPA in a built checkout.
    assert not any(getattr(r, "path", None) == ROUTE for r in app.router.routes)
    app.add_api_route(ROUTE, endpoint, methods=["GET"], include_in_schema=False)
    app.router.routes.insert(0, app.router.routes.pop())

    before = {name: x.snapshot() for name, x in examples.items() if hasattr(x, "snapshot")}
    receipts = {}

    def record(label, result, body_type=None):
        data = result.content
        blob = sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
        if body_type is not None:
            assert blob == PREVIOUS_BODIES[body_type], (label, blob)
        receipts[label] = {"status": result.status_code, "body_sha256": sha256(data).hexdigest(),
                           "body_bytes": len(data), "body_git_blob": blob}
        return result

    def scoped(result, fixture, expected_counts):
        assert result.status_code == 200
        assert result.headers["cache-control"] == "private, no-store, max-age=0"
        vary = {token.strip().lower() for token in result.headers["vary"].split(",")}
        assert {"authorization", "cookie"} <= vary <= {"authorization", "cookie", "accept-encoding", "origin"}, vary
        assert result.headers.get("etag") is None
        assert result.headers.get("set-cookie") is None
        assert ([int(v) for v in examples["counts"].findall(result.content)] == expected_counts), (
            len(result.content), result.status_code, expected_counts)
        if fixture is not None:
            haystack = result.content + repr(list(result.headers.items())).encode()
            for item in (S, fixture.original.task_id, fixture.original.receipt_sha256):
                assert item.encode() not in haystack

    async def verify():
        async with AsyncClient(transport=ASGITransport(app=app), base_url=ORIGIN, trust_env=False,
                               follow_redirects=False) as client:
            response = record("no_login", await client.get(ROUTE))
            assert response.status_code == 302 and response.headers["location"].startswith("/login")
            assert not calls

            login = await client.post("/auth/password-login", headers=origin_headers(),
                                      json={"provider": "basic", "username": S,
                                            "password": provider.fixture_password, "next": ROUTE})
            assert login.status_code == 200 and login.json() == {"ok": True, "next": ROUTE}
            cookie_headers = login.headers.get_list("set-cookie")
            assert len(cookie_headers) >= 3 and all("secure" in c.lower() for c in cookie_headers)
            principal = await client.get("/api/auth/me")
            assert principal.status_code == 200

            first = record("nominal", await client.get(ROUTE), "nominal")
            scoped(first, examples["nominal"], [7, 19, 3, 3, 3])
            assert "Vérifier l’usage de git.source".encode() in first.content
            assert b"#avis-justification-1" in first.content and b"#avis-justification-2" not in first.content

            example[0] = examples["contradiction"]
            second = record("contradiction", await client.get(ROUTE), "contradiction")
            scoped(second, examples["contradiction"], [7, 19, 3, 3, 3])
            assert "réconcilier d’abord les deux résultats contradictoires".encode() in second.content
            assert b"#avis-justification-2" in second.content
            assert second.content != first.content

            active_private_ingress[0] = False
            closed = record("ingress_unavailable", await client.get(ROUTE), "neutral")
            scoped(closed, None, [])
            assert closed.content == NEUTRAL.body
            active_private_ingress[0] = True

            # Genuine concurrent request to the upstream native logout handler.
            # The provider in this test shares the same gate as the M05 response;
            # an installed host must separately demonstrate that property.
            entered, proceed = threading.Event(), threading.Event()
            arm.append((entered, proceed))
            pending = asyncio.create_task(client.get(ROUTE))
            try:
                assert await asyncio.to_thread(entered.wait, 2.5), "did not reach local preparation"
                logout = await client.post("/auth/logout", headers=origin_headers())
                assert logout.status_code == 302 and logout.headers["location"] == "/login"
            finally:
                proceed.set()
            late = record("logout_after_prepare", await pending, "neutral")
            scoped(late, None, [])
            assert prepared_verified == [True] and late.content == closed.content
            again = record("after_logout", await client.get(ROUTE))
            assert again.status_code == 302 and len(calls) == 4

    asyncio.run(verify())
    assert before == {name: x.snapshot() for name, x in examples.items() if hasattr(x, "snapshot")}
    return receipts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hermes", required=True, type=Path)
    parser.add_argument("--scratch", required=True, type=Path)
    args = parser.parse_args()
    checkout = args.hermes.resolve(strict=True)
    scratch = args.scratch.resolve(strict=True)
    inspect_checkout(checkout)
    with tempfile.TemporaryDirectory(prefix="m05-http-", dir=scratch) as new:
        root = Path(new)
        home = root / "home"
        home.mkdir(mode=0o700)
        conf = {"HOME": str(home), "HERMES_HOME": str(home),
                "XDG_CONFIG_HOME": str(home), "XDG_CACHE_HOME": str(home),
                "HERMES_RUNTIME_DIR": str(root / "runtime"),
                "PYTHONDONTWRITEBYTECODE": "1", "PYTHONNOUSERSITE": "1"}
        # Fresh process only; read neither the actual owner's home nor inherited
        # service credentials, profiles, proxy configuration or plugin variables.
        safe_env = {k: os.environ[k] for k in ("PATH", "LANG", "LC_ALL") if k in os.environ}
        safe_env.update(conf)
        with patch.dict(os.environ, safe_env, clear=True):
            tests = runpy.run_path(str(HERE / "test_authorized_advice_view.py"))
            sys.path.append(str(checkout))
            sys.addaudithook(no_network)
            from hermes_cli import browser_credential, web_server, webapp_sign_in
            from hermes_cli.dashboard_auth import register_provider
            from plugins.dashboard_auth.basic import BasicAuthProvider, hash_password

            class GuardedFixtureProvider(BasicAuthProvider):
                authority_gate = threading.RLock()

                def revoke_session(self, *, refresh_token):
                    with self.authority_gate:
                        return super().revoke_session(refresh_token=refresh_token)

                def revoke_access_session(self, *, access_token):
                    with self.authority_gate:
                        return super().revoke_access_session(access_token=access_token)

            pwd = secrets.token_urlsafe(27)
            provider = GuardedFixtureProvider(username=S, password_hash=hash_password(pwd),
                                              secret=secrets.token_bytes(32))
            provider.fixture_password = pwd
            register_provider(provider)
            # Uses the real global generation manager, only in this test process.
            with provider.authority_gate:
                browser_credential.rotate(secrets.token_urlsafe(32))
            examples = {"api": tests["advice_for_current"], "counts": tests["COUNTS"]}
            for name in ("nominal", "contradiction"):
                p = root / name
                examples[name] = tests["Example"](p, tests["demo"](p, name, "after"), name)
            receipts = test_in_app(web_server.app, home, examples, webapp_sign_in, provider)
            print(json.dumps({"hermes_commit": UPSTREAM, "results": receipts,
                              "native_login": True, "native_logout_after_prepare": True,
                              "exact_matches_to_7819bd0": True, "authenticated_frames_no_store": True,
                              "database_scope": "signed M03/M04 synthetic fixtures",
                              "sqlite_unchanged": True, "asgi_only": True, "tls_exercised": False,
                              "real_private_ingress": False, "safari_ios": False,
                              "real_recipient": False, "deployed": False}, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
