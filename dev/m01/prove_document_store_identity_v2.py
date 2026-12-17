"""DEV only: compare two independently leased Stores with identical ticket identity.

The real scheduler and Hermes run against the same scoped synthetic reader and
MockTransport. No live Oracle, Qwen, restoration, service, or document authority.
"""
from pathlib import Path
import os
import sys
from dev_lease_identity import establish, issue_fixture_lease_identity
from jarvis.core import Refusal, canonical
from prove_native_tool_store_fixture import EXPECTED, checked, producer, prove, require, worker

UPSTREAM=os.environ.get("JARVIS_DEV_HERMES_SRC","")
FIELDS=("task_id","generation","ticket_sha256","store_instance_id","lease_instance_id")

def m04_v2(case,lease,home):
    require(lease["source_sha"]==EXPECTED and case in ("green","midstop"),"wrong test ticket")
    from dev.m04.native_document_bridge_rehearsal import get_registry
    native=get_registry(UPSTREAM)
    from run_agent import AIAgent
    from dev.m04.scoped_document_attempt import check_v2,run_document_attempt_v2
    scope=issue_fixture_lease_identity(home.parent,lease)
    context={"task_id":lease["id"],"generation":lease["generation"],"ticket_sha256":EXPECTED,**scope}
    receipt=run_document_attempt_v2(native,AIAgent,home/"document-scope",**context,observed_count=8)
    require(check_v2(receipt,**context,expected_receipt_sha256=receipt["receipt_sha256"]),"wrong native v2 receipt")
    require(receipt["observed"]==8 and receipt["line"]==3,"wrong mock answer")
    return {"status":"SYNTHETIC_CAUSAL_EXCHANGE","wire_calls":2,"tool_calls":1,
            "final_equals_tool_result":True,"document_attempt":receipt,"controller_context":context}

def check_cross():
    from dev.m04.scoped_document_attempt import check_v2
    pair=[prove("green",entry=__file__) for _ in range(2)]
    a,b=(case["native"][0] for case in pair)
    ra,rb=a["document_attempt"],b["document_attempt"]
    ca,cb=a["controller_context"],b["controller_context"]
    require(all(ca[k]==cb[k] for k in FIELDS[:3]),"cases must share task, generation, and ticket")
    require(all(ca[k]!=cb[k] for k in FIELDS[3:]),"the stores/leases were not distinct")
    require(ra["receipt_sha256"]!=rb["receipt_sha256"] and ra["source_sha256"]!=rb["source_sha256"],
            "unexpected reuse of proof between test stores")
    rejected=[]
    for receipt,wrong in ((ra,cb),(rb,ca),(ra,{**ca,"store_instance_id":cb["store_instance_id"]}),
                          (ra,{**ca,"lease_instance_id":cb["lease_instance_id"]})):
        try:
            # Keep the originating receipt's real digest. Only the expected
            # independent controller scope changes; rejection is not a hash typo.
            check_v2(receipt,**wrong,expected_receipt_sha256=receipt["receipt_sha256"])
        except Refusal as fault:
            require(str(fault)=="DOCUMENT_BRIDGE_REHEARSAL","unexpected check failure")
            rejected.append(True)
        else:
            raise RuntimeError("foreign store/lease receipt was accepted")
    stop=prove("midstop",entry=__file__)
    return {"scope":"actual local scheduler, actual Hermes and document tool, mock provider",
            "same_task_generation_ticket":True,"different_stores_and_leases":True,
            "foreign_checks_refused":len(rejected),"independent_cases":pair,
            "v2_stop_after_reading":stop,"has_durable_production_identity":False,
            "oracle_used":False,"service_installed":False,"real_mission":False}

if __name__=="__main__":
    require(bool(UPSTREAM),"verified read-only Hermes checkout required")
    if len(sys.argv)==1:
        print(canonical(check_cross()))
    elif len(sys.argv)==3 and sys.argv[1]=="--producer":
        root=Path(sys.argv[2])
        checked(root)
        establish(root)
        producer(root)
    elif len(sys.argv)==5 and sys.argv[1]=="--worker":
        worker(Path(sys.argv[2]),sys.argv[3],sys.argv[4],probe=m04_v2)
    else:
        raise SystemExit("use without arguments for the DEV proof")
