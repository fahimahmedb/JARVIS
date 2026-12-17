"""Prove the M02 deferred consumer uses the fresh native M03 release fence."""
from pathlib import Path
import runpy
import json
import tempfile
import time
from unittest.mock import patch

from dev.m02.authorized_closed_advice import after_authorized_readback,after_deferred_calculation
from dev.m04.authorized_decision_facts_fixture import fixture
from dev.m04.cross_tool_advice_fixture import ROOT
from jarvis.authorized_advice_readback import advice_for_current,capture_advice_basis
from jarvis.core import Refusal,Store,canonical


def check():
    example=runpy.run_path(str(ROOT/"dev/m05/lease-readback/test_authorized_advice_view.py"))["Example"]
    with tempfile.TemporaryDirectory(prefix="m02-deferred-native-release-") as p:
        demo,wire=fixture(Path(p),"nominal",example)
        start=time.time()
        with Store(demo.db,demo.stock) as view,Store(demo.db,demo.stock) as fence:
            with fence.tx():
                signed=demo.controller.read_result(view,wire)
                common=dict(signed_read=wire,current_readback=signed,checkpoint_dir=demo.path,may_release=lambda:True)
                basis=capture_advice_basis(demo.controller,view,fence,authority_revision=7,**common)
                assert basis is not None
                resolved=advice_for_current(demo.controller,view,fence,**common)
                expected=after_authorized_readback(resolved,signed,tool="git.source",may_release=lambda:True)
                frozen_reference=canonical(expected["advice"])
                assert after_deferred_calculation(basis,demo.controller,view,fence,authority_revision=7,
                                                  tool="git.source",proposal="{}",**common)["status"]=="READBACK_REFUSED"

            # Build the inert proposal strictly outside either transaction. Only
            # the immutable fact-derived reference is read, never the resolver,
            # its authority callback, a live view or the source checkout.
            assert not view.db.in_transaction and not fence.db.in_transaction
            fake_good=canonical(json.loads(frozen_reference))
            fake_bad=canonical({**json.loads(frozen_reference),"action":"RECONCILE_SOURCE_TEST"})

            def current_release(proposal=fake_good, revision=7, allowed=True):
                assert not view.db.in_transaction and not fence.db.in_transaction
                with fence.tx():
                    try:
                        neutral=demo.controller.read_result(view,wire)
                    except Refusal:
                        return {"status":"READBACK_REFUSED_AT_SOURCE","advice":None,"authority_granted":False}
                    out=after_deferred_calculation(
                        basis,demo.controller,view,fence,authority_revision=revision,
                        signed_read=wire,current_readback=neutral,checkpoint_dir=demo.path,
                        may_release=lambda:allowed,tool="git.source",proposal=proposal)
                    assert neutral == signed  # literal read remains unchanged when allowed
                    return out

            with patch.object(time,"time",return_value=start+35):
                healthy=current_release()
                assert healthy["status"]=="NON_AUTHORIZING_ADVICE" and healthy["advice"]==expected["advice"]
                negative=current_release(proposal=fake_bad)
                assert negative["status"]=="PROPOSAL_CONTRADICTS_VERIFIED_FACTS" and negative["advice"] is None
                assert current_release(revision=8)["status"]=="COUNTS_ONLY"
                assert current_release(allowed=False)["status"]=="READBACK_REFUSED"
                with Store(demo.db,demo.stock) as writer:
                    writer.stop(demo.controller.project)
                    assert current_release()["status"]=="READBACK_REFUSED_AT_SOURCE"
                    writer.stop(demo.controller.project,value=False)
                stale=current_release()
                assert stale=={"status":"COUNTS_ONLY","advice":None,"authority_granted":False}
                assert len(view.status()["receipts"])==1
                assert len(view.status()["tasks"])==1 and view.status()["tasks"][0]["attempts"]==1
                assert view.db.execute("SELECT count(*) FROM events WHERE kind='LEASED'").fetchone()[0]==1
    return {"schema":"JARVIS-M02-DEFERRED-ADVICE-CONSUMER-DEV/1",
            "sample":"single native signed synthetic nominal case",
            "clock_offset_seconds":35,"actual_wait_performed":False,
            "transaction_or_lease_during_calculation":False,
            "correct_current_proposal":healthy,"wrong_perfectly_formed_proposal":negative,
            "different_revision":"COUNTS_ONLY","withdrawn_permission":"READBACK_REFUSED",
            "active_stop":"READBACK_REFUSED_AT_SOURCE","stop_then_resume":stale,
            "same_fence":"READBACK_REFUSED","same_literal_read_preserved":True,
            "model_calls":0,"oracle":False,"m05_activation":False,"authority_granted":False,
            "total_attempts":1,"total_receipts":1}


if __name__=="__main__":
    print(canonical(check()))
