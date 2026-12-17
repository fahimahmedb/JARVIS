"""The 15-minute window keeps a signed result readable, then closes locally."""
from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
import runpy
import tempfile
import time
import threading
from types import SimpleNamespace as NS
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
BASE=runpy.run_path(str(HERE/"test_authorized_advice_view.py"))
from native_browser_bridge import NativeBrowserBridge, NEUTRAL, OwnerRoute
from native_release import NativeRelease
from private_trial_window import PrivateTrialWindow


def main():
    with tempfile.TemporaryDirectory(prefix="m05-private-window-") as p:
        path=Path(p)/"attempt"
        signing=BASE["fixture"].signed
        default_claims=signing.claims
        def claims(action,request):
            c=default_claims(action,request)
            if action=="read":
                c["expires_at"]=c["issued_at"]+930
            return c
        # The real fixture signer issues a separate exact-test recipient wire
        # under the existing M03 maximum, without changing production limits.
        with patch.object(signing,"claims",claims):
            x=BASE["Example"](path,BASE["demo"](path,"contradiction","after"),"contradiction")
            other=path.with_name("another-signed-attempt")
            y=BASE["Example"](other,BASE["demo"](other,"nominal","after"),"nominal")
        grant=x.original
        expiry=json.loads(grant.signed_read)["claims"]["expires_at"]
        with x.store_class(x.db,x.stock) as s:
            created=s.db.execute("SELECT created FROM receipts WHERE task_id=?", (grant.task_id,)).fetchone()[0]
        before=x.snapshot()
        opening=time.time()
        ticks_start=1.0
        wall=[opening]
        ticks=[ticks_start]
        age_bound=930
        def bounds(**extra):
            return {"seconds":900,"receipt_created":created,"receipt_max_age":age_bound,
                    "verified_read_expires":expiry,"wall":lambda:wall[0],"ticks":lambda:ticks[0],
                    "authorization_started_utc":opening,"authorization_started_ticks":ticks_start,
                    "authorization_boot":"fixture-boot","current_boot":"fixture-boot",
                    "authorized_browser_subject":BASE["S"],"authorized_recipient":grant.recipient,
                    "authorized_task_id":grant.task_id,"authorized_receipt_sha256":grant.receipt_sha256,**extra}
        for overrides in ({"verified_read_expires":int(opening)+120},{"receipt_max_age":110},{"seconds":901}):
            try:
                PrivateTrialWindow(**bounds(**overrides))
            except ValueError:
                pass
            else:
                raise AssertionError("an incompatible authority window must be refused before opening")
        window=PrivateTrialWindow(**bounds())
        # This process has independent state; the original stamps still cap
        # the resumed instance. A new boot is not an implicit authorization.
        wall[0],ticks[0]=opening+300,ticks_start+300
        resumed=PrivateTrialWindow(**bounds())
        assert resumed.active() and resumed.expires_utc==window.expires_utc
        try:
            PrivateTrialWindow(**bounds(current_boot="another-fixture-boot"))
        except ValueError:
            pass
        else:
            raise AssertionError("a reboot cannot reuse the old trial")
        wall[0],ticks[0]=opening,ticks_start
        times=[]
        late_citation=[]
        late_cases=[False]
        scope="/m05-fixture"
        identity=NS(provider="basic",user_id=BASE["S"],access_token="fixture-local")
        request=NS(method="GET",url=NS(path=scope,query=""),headers={},
                   app=NS(state=NS(auth_required=True,ui_surface="webapp")),
                   state=NS(session=identity,webapp_sign_in="fixture-generation"))
        lock=threading.RLock()
        with ExitStack() as cleanup:
            read=cleanup.enter_context(x.store_class(x.db,x.stock))
            fence=cleanup.enter_context(x.store_class(x.db,x.stock))
            other_read=cleanup.enter_context(y.store_class(y.db,y.stock))
            other_fence=cleanup.enter_context(y.store_class(y.db,y.stock))
            def advice(ctrl,v,g,**pins):
                value=BASE["advice_for_current"](ctrl,v,g,checkpoint_dir=x.path,**pins)
                if late_cases[0]:
                    late_citation.append(value.status)
                    if len(late_citation)==2:
                        # Both signed snapshots are valid and wall time has not
                        # reached expiry. Cross the monotonic trial cutoff just
                        # before LocalMailbox acceptance, within prepare age.
                        ticks[0]=ticks_start+900
                return value
            def release(auth):
                times.append(ticks[0]-ticks_start)
                return NativeRelease(x.controller,read,fence,locked_authority=auth,
                    max_receipt_age=age_bound,max_prepared_age=4,
                    wall_time=lambda:wall[0],ticks=lambda:ticks[0],advice_for_current=advice)
            bridge=NativeBrowserBridge(owner_route=OwnerRoute(BASE["S"],BASE["S"],scope),
                browser_gate=lambda:lock,verify_basic=lambda **_:identity,
                recheck_generation=lambda _:"fixture-generation",
                private_ingress_admits=lambda _:True,resolve_grant=lambda _:grant,make_release=release,
                trial_window=window)
            def advance(n):
                wall[0]=opening+n
                ticks[0]=ticks_start+n

            def other_release(auth):
                return NativeRelease(y.controller,other_read,other_fence,locked_authority=auth,
                    max_receipt_age=age_bound,max_prepared_age=4,
                    wall_time=lambda:wall[0],ticks=lambda:ticks[0])
            def other_bridge(window_bound):
                return NativeBrowserBridge(owner_route=OwnerRoute(BASE["S"],BASE["S"],scope),
                    browser_gate=lambda:lock,verify_basic=lambda **_:identity,
                    recheck_generation=lambda _:"fixture-generation",
                    private_ingress_admits=lambda _:True,resolve_grant=lambda _:y.original,
                    make_release=other_release,trial_window=window_bound)

            with patch.object(time,"time",lambda:wall[0]):
                assert y.original.task_id!=grant.task_id and y.original.receipt_sha256!=grant.receipt_sha256
                assert other_bridge(None).serve(request)!=NEUTRAL
                assert other_bridge(window).serve(request)==NEUTRAL
                early=bridge.serve(request)
                assert early!=NEUTRAL and b"#avis-justification-2" in early.body
                advance(899)
                late=bridge.serve(request)
                assert late==early and x.controller.check_wire(grant.signed_read,"read")["claims"]["expires_at"]==expiry
                # Keep the read signature valid but cross the exact outer
                # deadline between successful preparation and final handoff.
                interrupted=bridge.serve(request,after_prepare=lambda:advance(900))
                assert interrupted==NEUTRAL and x.controller.check_wire(grant.signed_read,"read")
                assert bridge.serve(request)==NEUTRAL and not resumed.active()
                try:
                    PrivateTrialWindow(**bounds())
                except ValueError:
                    pass
                else:
                    raise AssertionError("starting the controller again must not renew an expired trial")
                advance(899)
                assert bridge.serve(request)==NEUTRAL  # both clocks regressing do not reopen it

                # Independent fixture window, never reopening the first one.
                # It isolates the final-emission check from the prior refusal.
                advance(0)
                final_window=PrivateTrialWindow(**bounds())
                late_bridge=NativeBrowserBridge(owner_route=OwnerRoute(BASE["S"],BASE["S"],scope),
                    browser_gate=lambda:lock,verify_basic=lambda **_:identity,
                    recheck_generation=lambda _:"fixture-generation",
                    private_ingress_admits=lambda _:True,resolve_grant=lambda _:grant,make_release=release,
                    trial_window=final_window)
                late_cases[0]=True
                advance(899)
                assert late_bridge.serve(request)==NEUTRAL
                assert late_citation==["BOUND_M04_ADVICE","BOUND_M04_ADVICE"]
                assert x.controller.check_wire(grant.signed_read,"read")["claims"]["expires_at"]==expiry

        assert times==[0,899,899,899] and before==x.snapshot()
        assert sha256(early.body).hexdigest()=="596b00f43661d3cb219686e202c66e2130b68de6d256112d7a48bb5883423685"
        print(json.dumps({"scope":"DEV_CLOUD_SIMULATED_CLOCK_ACTUAL_SIGNED_FIXTURE",
            "requested_seconds":900, "valid_at_seconds":[0,899],"neutral_from_seconds":900,
            "expired_after_prepare":True,"expired_immediately_before_local_acceptance":True, "no_reopened_window_on_clock_regression":True,
            "restart_keeps_original_expiry":True,"boot_change_rejected":True,
            "other_verified_result_for_same_recipient_rejected":True,
            "earlier_authority_bound_rejected":True,"sqlite_unchanged":True,
            "exact_body_sha256":sha256(early.body).hexdigest(),
            "private_transport_opened":False,"iphone":False},sort_keys=True,indent=2))


if __name__=="__main__":
    main()
