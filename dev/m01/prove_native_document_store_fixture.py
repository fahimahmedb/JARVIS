"""DEV only: the real M04 scoped reader inside the real M03 worker after admission.

The single source is a new synthetic in-memory page. Hermes uses MockTransport
only, no model server, original C2, external delivery, or real document.
"""
from pathlib import Path
import os
import sys
from jarvis.core import Refusal, canonical
from prove_native_tool_store_fixture import EXPECTED, producer, prove, require, worker

UPSTREAM = os.environ.get("JARVIS_DEV_HERMES_SRC", "")

def m04_probe(case, lease, home):
    # Called only by the already leased local consumer of the exact fixture ticket.
    require(lease["source_sha"] == EXPECTED and case in ("green", "midstop"), "wrong DEV document ticket")
    from dev.m04.native_document_bridge_rehearsal import get_registry
    native = get_registry(UPSTREAM)
    from run_agent import AIAgent
    from dev.m04.scoped_document_attempt import check, run_document_attempt
    context = {"task_id": lease["id"], "generation": lease["generation"], "ticket_sha256": EXPECTED}
    receipt = run_document_attempt(native, AIAgent, home/"document-scope", **context, observed_count=8)
    require(check(receipt, **context, expected_receipt_sha256=receipt["receipt_sha256"]), "wrong native receipt")
    altered = {**context, "generation": context["generation"]+1}
    try:
        check(receipt, **altered, expected_receipt_sha256=receipt["receipt_sha256"])
    except Refusal as fault:
        require(str(fault) == "DOCUMENT_BRIDGE_REHEARSAL", "unexpected cause of receipt rejection")
    else:
        raise RuntimeError("receipt reused as another generation")
    require(receipt["observed"] == 8 and receipt["line"] == 3, "unexpected worker document reading")
    return {"status": "SYNTHETIC_CAUSAL_EXCHANGE", "wire_calls": 2, "tool_calls": 1,
            "final_equals_tool_result": True, "document_attempt": receipt,
            "reuse_as_next_generation_refused": True}

if __name__ == "__main__":
    require(bool(UPSTREAM), "use a verified read-only pinned Hermes Git checkout")
    if len(sys.argv)==1:
        print(canonical({"scope":"DEV actual M03 scheduler + actual Hermes / M04 reader; mock provider only",
                         "results":[prove(s,entry=__file__) for s in ("green","stop","midstop")],
                         "oracle_used":False,"service_installed":False,"real_mission":False}))
    elif len(sys.argv)==3 and sys.argv[1]=="--producer":
        producer(Path(sys.argv[2]))
    elif len(sys.argv)==5 and sys.argv[1]=="--worker":
        worker(Path(sys.argv[2]),sys.argv[3],sys.argv[4],probe=m04_probe)
    else:
        raise SystemExit("use without arguments for the DEV proof")
