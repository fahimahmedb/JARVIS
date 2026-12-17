"""M06 independent two live-signed DEV checks. No target, runtime model or listener."""
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
import re
import runpy
import tempfile
from unittest.mock import patch

from dev.m02.authorized_closed_advice import after_authorized_readback
from dev.m02.l06_tool_judgment import direct_judgment
from dev.m04.authorized_decision_facts import for_decision
from dev.m04.authorized_decision_facts_fixture import IDENTITY, fixture
from dev.m04.bound_tool_advice_fixture import OTHER_TOOLS
from jarvis.authorized_advice_readback import BOUND, advice_for_current
from jarvis.core import Store, canonical

COUNTS=("documents","queries","matched_terms","distinct_matched_lines","total_occurrences")
ROOT=Path(__file__).resolve().parent

def need(ok):
    if not ok:
        raise AssertionError("independent case did not meet its invariant")

@contextmanager
def subject(demo,wire):
    before=demo.snapshot()
    baseline=demo.serve()
    def facts_still_only():
        return True
    with Store(demo.db,demo.stock) as view,Store(demo.db,demo.stock) as fence:
        state=view.status()
        need(len(state["receipts"]) == 1)
        task,=state["tasks"]
        need((task["status"],task["attempts"],task["generation"])==("DONE_VERIFIED",1,1))
        need(view.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0]==1)
        with fence.tx():
            live=demo.controller.read_result(view,wire)
            retained=advice_for_current(demo.controller,view,fence,signed_read=wire,current_readback=live,
                      checkpoint_dir=demo.path,may_release=facts_still_only)
            need(retained.status==BOUND)
            counts=[live["result"][x] for x in COUNTS]
            need(counts==[7,19,3,3,3] and list(map(int,re.findall(rb"<dd>(\d+)</dd>",baseline)))==counts)
            kw={"tool":"git.source","may_release":facts_still_only}
            packet=for_decision(retained,live,requested_tools=("git.source",),may_release=facts_still_only)
            evidence,=packet["tools"]
            result={"counters":counts,"receipt":["unchanged",live["receipt_sha256"]],
                    "historical_html_sha256":sha256(baseline).hexdigest(),
                    "attempts":1,"leases":1,"receipts":1}
            yield retained,live,kw,evidence,result
    need(demo.snapshot()==before and demo.serve()==baseline)
    result["original_m04_html_unchanged"]=True
    result["native_store_logical_state_unchanged"]=True

def main():
    example=runpy.run_path(str(ROOT/"dev/m05/lease-readback/test_authorized_advice_view.py"))["Example"]
    with tempfile.TemporaryDirectory(prefix="m06-signed-closed-guard-") as path:
        root=Path(path)
        # Both citations are authentic and the action is correct. One pointer
        # deliberately changes from the decisive TEST/FAIL to a PLAN assertion.
        obj,wire=fixture(root,"separate_failure",example)
        with subject(obj,wire) as (retained,live,kw,tool,typed):
            p=tool["requirement"]; records=tool["archived_tests"]["references"]
            need(p["stage"]=="PLAN" and p["constat"]=="SPECIFIE")
            need(tool["archived_tests"]["state"]=="RESULTATS_CONTRADICTOIRES")
            need({(x["stage"],x["constat"]) for x in records}=={("TEST","PASS"),("TEST","FAIL")})
            positive={"action":"RECONCILE_SOURCE_TEST","tool":"git.source",
                      "evidence":[x["ref"] for x in records],"usage":"NON_ETABLI"}
            wrong=dict(positive,evidence=[p["ref"] if x["constat"]=="FAIL" else x["ref"] for x in records])
            need(positive["action"]==wrong["action"] and len(positive["evidence"])==len(wrong["evidence"])==2)
            result=after_authorized_readback(retained,live,proposal=canonical(wrong),**kw)
            need(result=={"status":"PROPOSAL_CONTRADICTS_VERIFIED_FACTS","advice":None,"authority_granted":False})
            control=after_authorized_readback(retained,live,proposal=canonical(positive),**kw)
            need(control["origin"]=="CHECKED_PROPOSAL" and control["advice"]==positive and not control["authority_granted"])
            typed["rejected"]=result["status"]
            typed["wrong_refs_are_plan_and_test"]=["PLAN","TEST"]
            typed["correct_refs_are_two_independent_tests"]=["TEST","TEST"]
            typed["correct_action_recovered_only_from_valid_proposal"]=True

        # Use the author fixture's fully signed native path with a new raw
        # fixture: git.source now has PASS and FAIL on the *same* identity.
        # Only the fixture generator mapping changes, never the wake/reader.
        with patch.dict(OTHER_TOOLS,{IDENTITY:("git.source","IDENTITY_CONTRADICTION")}):
            obj,wire=fixture(root,IDENTITY,example)
        with subject(obj,wire) as (retained,live,kw,tool,identity):
            state=tool["archived_tests"]
            need(state["state"]=="IDENTITE_CONTRADICTOIRE")
            need({(r["stage"],r["constat"]) for r in state["references"]}=={("TEST","FAIL"),("TEST","PASS")})
            need(typed["receipt"][1] != identity["receipt"][1])
            proposal=canonical({"action":"RECONCILE_SOURCE_TEST","tool":"git.source",
                               "evidence":[r["ref"] for r in state["references"]],"usage":"NON_ETABLI"})
            refused=after_authorized_readback(retained,live,proposal=proposal,**kw)
            need(refused=={"status":"ABSTAIN_VERIFY_OBSERVATION_IDENTITY","advice":None,"authority_granted":False})
            historic=direct_judgment(retained.advice,lambda:True,intent="L06_NEXT_STEP_FROM_VERIFIED_PROOFS")
            need(historic["decision_route"]=="RULE_NOT_DETERMINATE" and historic["public_action"] is None)
            identity["rejected"]=refused["status"]
            identity["legacy_path_no_action"]=historic["decision_route"]
            identity["readback_evidence_generated_from_signed_original_source"]=True
    print(canonical(dict(scope="DEV_SYNTHETIC_GENUINE_NATIVE_READBACK_INDEPENDENT_NARROW",
                         wrong_evidence_stage=typed,contradictory_shared_git_source_identity=identity,
                         m05_route_binding_new_consumer=False,oracle=False,model=False,iphone=False,deployed=False)))

if __name__=="__main__":
    main()
