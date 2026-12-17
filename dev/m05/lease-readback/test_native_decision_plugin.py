"""Real Hermes user-plugin consent, with temporary config and no listener."""
from contextlib import contextmanager, ExitStack
from hashlib import sha1
import json
import os
from pathlib import Path
import runpy
import secrets
import sys
import tempfile
import threading
from types import ModuleType
from unittest.mock import patch

from test_native_browser_http import (
    HERE, ORIGIN, S, UPSTREAM, inspect_checkout, no_network, origin_headers, PREVIOUS_BODIES,
)
from native_browser_bridge import NativeBrowserBridge, NEUTRAL, OwnerRoute
from native_decision_router import PLUGIN_NAME, PLUGIN_PATH, make_router
from native_release import NativeRelease

HANDLER_MODULE = "jarvis_m05_plugin_fixture_binding"


def write_config(home, *, enabled=False, disabled=False):
    # This file is the disposable fixture's config only, never the owner's.
    (home/"config.yaml").write_text(json.dumps({"plugins": {
        "enabled": [PLUGIN_NAME] if enabled else [],
        "disabled": [PLUGIN_NAME] if disabled else [],
    }}))


def run(root, checkout):
    home = root/"home"
    home.mkdir(mode=0o700)
    env = {k: os.environ[k] for k in ("PATH","LANG","LC_ALL") if k in os.environ}
    env.update(HOME=str(home), HERMES_HOME=str(home), XDG_CONFIG_HOME=str(home),
               XDG_CACHE_HOME=str(home), HERMES_RUNTIME_DIR=str(root/"runtime"),
               PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1")
    with patch.dict(os.environ,env,clear=True):
        sys.addaudithook(no_network)
        tests=runpy.run_path(str(HERE/"test_authorized_advice_view.py"))
        sys.path.append(str(checkout))
        marker=root/"fixture-import"
        binding=ModuleType(HANDLER_MODULE)
        binding.mark_import=lambda:marker.touch(exist_ok=False)
        sys.modules[HANDLER_MODULE]=binding

        dash=home/"plugins"/PLUGIN_NAME/"dashboard"
        dash.mkdir(parents=True,mode=0o700)
        (dash/"manifest.json").write_text(json.dumps({"name":PLUGIN_NAME,"api":"local_fixture.py"}))
        (dash/"local_fixture.py").write_text(
            "from jarvis_m05_plugin_fixture_binding import mark_import, router\n"
            "mark_import()\n")
        write_config(home)

        from hermes_cli import browser_credential, web_server, webapp_sign_in as sign
        from hermes_cli.dashboard_auth import register_provider
        from hermes_cli.plugins_cmd import _get_disabled_set, _get_enabled_set
        from plugins.dashboard_auth.basic import BasicAuthProvider, hash_password
        from fastapi.testclient import TestClient

        assert not marker.exists() and PLUGIN_NAME not in _get_enabled_set()
        app=web_server.app
        app.state.auth_required=True
        app.state.ui_surface="webapp"
        app.state.webapp_home=home
        app.state.bound_host="127.0.0.1"
        app.state.trusted_public_hosts=frozenset({"decision.example.invalid"})
        app.state.loopback_companion=True
        pwd=secrets.token_urlsafe(27)
        provider=BasicAuthProvider(username=S,password_hash=hash_password(pwd),secret=secrets.token_bytes(32))
        register_provider(provider)
        browser_credential.rotate(secrets.token_urlsafe(24))

        p=root/"source-fixture"
        x=tests["Example"](p,tests["demo"](p,"nominal","after"),"nominal")
        before=x.snapshot()
        calls=[]
        gate=threading.RLock()
        ingress=[False]

        @contextmanager
        def open_bridge(request):
            calls.append(True)
            with ExitStack() as stack:
                view=stack.enter_context(x.store_class(x.db,x.stock))
                fence=stack.enter_context(x.store_class(x.db,x.stock))
                def private(r):
                    # A second, synthetic ingress decision is necessary.
                    # Neither the route path nor profile consent proves it.
                    return (ingress[0] and r.url.scheme=="https"
                            and PLUGIN_NAME in _get_enabled_set() and PLUGIN_NAME not in _get_disabled_set())
                def generation(r):
                    return sign.sign_in_of(r) if sign.applies(r) and sign.check(r) else None
                def advise(ctrl,v,g,**pins):
                    return tests["advice_for_current"](ctrl,v,g,checkpoint_dir=x.path,**pins)
                yield NativeBrowserBridge(owner_route=OwnerRoute(S,S,PLUGIN_PATH),browser_gate=lambda:gate,
                    verify_basic=provider.verify_session,recheck_generation=generation,
                    private_ingress_admits=private,resolve_grant=lambda _:x.permit,
                    make_release=lambda auth:NativeRelease(
                        x.controller,view,fence,locked_authority=auth,advice_for_current=advise,
                        max_receipt_age=110,max_prepared_age=4))

        binding.router=make_router(open_bridge)
        # No context entry: TestClient does not run the real app's lifespan.
        with ExitStack() as resources:
            client=TestClient(app,base_url=ORIGIN,follow_redirects=False)
            resources.callback(client.close)
            anon=TestClient(app,base_url=ORIGIN,follow_redirects=False)
            resources.callback(anon.close)
            login=client.post("/auth/password-login",headers=origin_headers(),
                json={"provider":"basic","username":S,"password":pwd})
            assert login.status_code==200
            assert client.get(PLUGIN_PATH).status_code==404 and not marker.exists() and not calls

            with gate:
                write_config(home,enabled=True)
            assert PLUGIN_NAME in _get_enabled_set()
            no_ingress=client.get(PLUGIN_PATH)
            assert marker.is_file() and no_ingress.status_code==200 and no_ingress.content==NEUTRAL.body
            with gate:
                ingress[0]=True
            assert anon.get(PLUGIN_PATH).status_code==401 and len(calls)==1
            r=client.get(PLUGIN_PATH)
            assert r.status_code==200 and r.headers["cache-control"].startswith("private, no-store")
            assert sha1(f"blob {len(r.content)}\0".encode()+r.content).hexdigest()==PREVIOUS_BODIES["nominal"]

            # The signed response is actually prepared before applying a
            # profile consent withdrawal. It must not reach the consumer.
            preparation=NativeRelease.prepare
            prepared=[]
            def disable_between(self, recipient):
                staged=preparation(self,recipient)
                prepared.append(staged._snap is not None)
                with gate:
                    write_config(home,enabled=True,disabled=True)
                return staged
            with patch.object(NativeRelease,"prepare",disable_between):
                interrupted=client.get(PLUGIN_PATH)
            assert prepared==[True] and interrupted.status_code==200 and interrupted.content==NEUTRAL.body
            assert PLUGIN_NAME in _get_disabled_set()
            assert client.get(PLUGIN_PATH).status_code==404 and len(calls)==3

        assert before==x.snapshot()
        return dict(hermes_commit=UPSTREAM, plugin_not_imported_without_profile_consent=True, native_hot_mount_after_consent=True,
                    refuses_anonymous=True, refuses_when_disabled=True,
                    consent_withdrawn_after_prepare_returns_neutral=True, ingress_is_separate_and_mocked=True,
                    neutral_without_ingress=True, same_verified_nominal_bytes=True,
                    sqlite_unchanged=True, hosted_plugin_mode_tested=False, native_server_listening=False,
                    real_private_ingress=False, iphone=False, deployed=False)


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hermes",type=Path,required=True)
    parser.add_argument("--scratch",type=Path,required=True)
    args=parser.parse_args()
    checkout=args.hermes.resolve(strict=True)
    inspect_checkout(checkout)
    with tempfile.TemporaryDirectory(prefix="m05-plugin-fixture-",dir=args.scratch) as out:
        print(json.dumps(run(Path(out),checkout),sort_keys=True,indent=2))
