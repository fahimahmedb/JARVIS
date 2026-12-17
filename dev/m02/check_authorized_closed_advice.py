"""DEV only; exercise the real signed native readback before M02 advice."""
from pathlib import Path
import copy
import re
import runpy
import tempfile

from dev.m02.authorized_closed_advice import after_authorized_readback
from dev.m02.l06_tool_judgment import direct_judgment
from dev.m04.authorized_decision_facts import for_decision
from dev.m04.authorized_decision_facts_fixture import IDENTITY, fixture
from dev.m04.cross_tool_advice_fixture import ROOT
from jarvis.authorized_advice_readback import BOUND, COUNT_ONLY, advice_for_current
from jarvis.core import Store, canonical

CASE_NAMES=("nominal","separate_failure",IDENTITY,"legacy_no_profile")
COUNT_KEYS=("documents","queries","matched_terms","distinct_matched_lines","total_occurrences")


def check():
    example=runpy.run_path(str(ROOT/"dev/m05/lease-readback/test_authorized_advice_view.py"))["Example"]
    report={}
    wrong_readback=None
    with tempfile.TemporaryDirectory(prefix="m02-signed-consumer-") as p:
        for mode in CASE_NAMES:
            tool="git.manifest" if mode == IDENTITY else "git.source"
            demo,wire=fixture(Path(p),mode,example)
            before=demo.snapshot()
            normal=demo.serve()
            counts=list(map(int,re.findall(rb"<dd>(\d+)</dd>",normal)))
            with Store(demo.db,demo.stock) as view,Store(demo.db,demo.stock) as fence:
                assert len(view.status()["receipts"]) == 1
                assert view.db.execute("SELECT count(*) FROM events WHERE kind='LEASED'").fetchone()[0] == 1
                with fence.tx():
                    native=demo.controller.read_result(view,wire)
                    held=advice_for_current(demo.controller,view,fence,signed_read=wire,current_readback=native,
                                            checkpoint_dir=demo.path,may_release=lambda:True)
                    assert [native["result"][x] for x in COUNT_KEYS] == counts
                    assert counts == [7,19,3,3,3]
                    args={"tool":tool,"may_release":lambda:True}
                    verified=after_authorized_readback(held,native,**args)
                    factual=for_decision(held,native,requested_tools=(tool,),may_release=lambda:True)
                    if mode == "legacy_no_profile":
                        assert held.status == COUNT_ONLY and factual is None
                        assert verified["status"] == "COUNTS_ONLY" and verified["advice"] is None
                        refs=[]
                    else:
                        assert held.status == BOUND
                        refs=[f["ref"] for f in factual["tools"][0]["archived_tests"]["references"]]
                        if mode == IDENTITY:
                            assert verified["status"]=="ABSTAIN_VERIFY_OBSERVATION_IDENTITY" and verified["advice"] is None
                        else:
                            expected="VERIFY_REAL_PILOT_USE" if mode=="nominal" else "RECONCILE_SOURCE_TEST"
                            assert verified["origin"]=="VERIFIED_NO_MODEL_RULE"
                            assert verified["advice"]=={"action":expected,"tool":tool,
                                                        "evidence":refs,"usage":"NON_ETABLI"}
                    override="RECONCILE_SOURCE_TEST" if mode in ("nominal",IDENTITY) else "VERIFY_REAL_PILOT_USE"
                    # Perfectly formed advice with references really from this same receipt.
                    wrong_candidate=canonical({"action":override,"tool":tool,"evidence":refs,"usage":"NON_ETABLI"})
                    proposed=after_authorized_readback(held,native,proposal=wrong_candidate,**args)
                    assert proposed["advice"] is None and not proposed["authority_granted"]
                    if mode in ("nominal","separate_failure"):
                        assert proposed["status"]=="PROPOSAL_CONTRADICTS_VERIFIED_FACTS"
                        echoed=after_authorized_readback(held,native,proposal=canonical(verified["advice"]),**args)
                        assert echoed["advice"]==verified["advice"] and echoed["origin"]=="CHECKED_PROPOSAL"
                        assert not echoed["authority_granted"]
                    if wrong_readback is None:
                        wrong_readback=native
                    elif held.status == BOUND:
                        assert wrong_readback["result"]==native["result"]
                        assert (wrong_readback["task_id"],wrong_readback["receipt_sha256"]) != (native["task_id"],native["receipt_sha256"])
                        wrong=after_authorized_readback(held,wrong_readback,**args)
                        assert wrong["status"]=="FACTS_NOT_AVAILABLE" and wrong["advice"] is None, (mode,wrong["status"])
                    else:
                        # The no-profile fixture may read an identical literal receipt;
                        # this never authorizes or remints an advice packet.
                        assert held.status == COUNT_ONLY and verified["advice"] is None
                    no_right=after_authorized_readback(held,native,tool=tool,may_release=lambda:False)
                    assert no_right["status"]=="FACTS_NOT_AVAILABLE" and no_right["advice"] is None
                    if mode=="nominal":
                        # Isolate the pre-existing git.source behavior on an injected
                        # identity state. This is a unit sentinel, not an authorized view.
                        legacy=copy.deepcopy(held.advice)
                        next(x for x in legacy["outils"] if x["outil"]=="git.source")["test"]["etat"]="IDENTITE_CONTRADICTOIRE"
                        legacy["decision"]="ABSTENTION_SUR_PREUVES_CONTRADICTOIRES"
                        shim=direct_judgment(legacy,lambda:True,intent="L06_NEXT_STEP_FROM_VERIFIED_PROOFS")
                        assert shim["decision_route"]=="RULE_NOT_DETERMINATE" and shim["public_action"] is None
                expired=after_authorized_readback(held,native,**args)
                assert expired["advice"] is None
            assert demo.snapshot()==before and demo.serve()==normal
            report[mode]={"verified_counts":counts,"readback_status":held.status,
                          "rule":verified,"wrong_perfectly_formed_proposal":proposed,
                          "unchanged_authenticated_response":True,"one_existing_receipt_and_lease":True}
    return {"schema":"JARVIS-M02-AUTHORIZED-CLOSED-ADVICE-DEV/1","cases":report,
            "model_called":False,"oracle_used":False,"deployment":False,"m05_route_modified":False,
            "valid_native_readback_required":True}


if __name__=="__main__":
    print(canonical(check()))
