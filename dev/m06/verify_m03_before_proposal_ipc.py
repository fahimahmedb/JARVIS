"""M06 independent local cut after durable reservation and before proposal IPC."""
import hashlib
import json
import os
from pathlib import Path
import signal
import sys

PINS={
    "dev/m03/common_proposal_controller_restart.py": "6958a94f42621eba49e638cd6e88d9fd6fc62597",
    "dev/m03/common_signed_pilot.py": "15aac74316d4d99c68b132b1ddafbe2af725fd30",
    "dev/m03/durable_common_proposal.py": "31e53560c3255e96cef4b367c60304522bc0002b",
    "dev/m03/scoped_proposal_ipc.py": "b4e94de9098b8d681e87524d037deb2da44b0335",
    "dev/m03/scoped_signed_question.py": "f7fcdd6f973a505d98b7a007b348f64019d7b75a",
    "jarvis/core.py": "ec895071ccf0accc97dbad4aaf90a96f4baef173"
}

def oid(blob):
    return hashlib.sha1(f"blob {len(blob)}\0".encode()+blob).hexdigest()

def from_source(root):
    root=root.resolve(strict=True)
    for path,sha in PINS.items():
        p=(root/path).resolve(strict=True)
        assert p.is_relative_to(root) and oid(p.read_bytes())==sha,path
    sys.path.insert(0,str(root))
    from dev.m03.common_proposal_controller_restart import components, context, recover
    from dev.m03.common_signed_pilot import prove
    return components,context,recover,prove

def cut(source,stage,data,reader,pin):
    components,context,_,_=from_source(source)
    from dev.m03 import durable_common_proposal as durable
    from jarvis.core import Store, digest
    ctrl,wire,question,_=components(stage,data,reader,pin)
    db,stock=data/"native.db",data/"fixtures"
    raw=b"M06 unrelated work after durable reservation\n"
    (stock/"ordinary.txt").write_bytes(raw)
    with Store(db,stock) as view,Store(db,stock) as fence:
        independent=fence.submit("unrelated-fixture","sha256","ordinary.txt",digest(raw),digest(raw))
        ctx=context(data,ctrl,view,wire,question)
        native=view.db.execute("SELECT evidence FROM receipts WHERE task_id=?",(ctrl.task_id,)).fetchone()[0]
        with fence.tx():
            offer=durable.prepare(ctrl,view,fence,**ctx)
            assert type(offer) is durable.DurableOffer
        # The scoped contract requires a new writer fence for reservation.
        with fence.tx():
            assert durable.reserve(offer,ctrl,view,fence,**ctx)
        assert not fence.db.in_transaction and not view.db.in_transaction
        # A distinct connection can see the committed reservation before SIGKILL.
        with Store(db,stock) as separate:
            def event_count(kind):
                return separate.db.execute("SELECT count(*) FROM events WHERE task_id=? AND kind=?",
                                           (ctrl.task_id,kind)).fetchone()[0]
            assert event_count(durable.EVENT)==1 and event_count(durable.CHECKPOINT)==0
        # No take_after_commit, no proposal IPC child, no release renderer.
        print(json.dumps({"phase":"RESERVATION_COMMITTED_BEFORE_FIRST_PROPOSAL_BYTE",
              "checkpoint_committed":False,"same_document_receipt":ctx["current_readback"]["receipt_sha256"],
              "expected_receipt_row_digest":digest(native.encode()),"ordinary_task":independent["task_id"],
              "proposal_child_already_exited":False,"rollback_issued_no_request":False,
              "committed_marker_seen_in_distinct_connection":True,
              "take_or_proposer_was_called":False}),flush=True)
        os.kill(os.getpid(),signal.SIGKILL)

def proof(source,stage):
    _,_,_,prove=from_source(source)
    script=Path(__file__).resolve()
    def after_worker(stage,data,reader,pin,h,used):
        dead=h.separate([script,source,"--cut",stage,data,reader,pin],source,used,expected=-signal.SIGKILL)
        assert dead["committed_marker_seen_in_distinct_connection"] and not dead["take_or_proposer_was_called"]
        result=h.separate([script,source,"--recover",stage,data,reader,pin,json.dumps(dead)],source,used)
        assert len(used)==4
        assert not result["proposal_replayed"] and not result["checkpoint_recovered_without_recalc"]
        assert result["original_receipt_bytes_unchanged"] and result["independent_task_done"]
        assert (result["possible_offer_markers"],result["committed_checkpoints"],result["documentary_leases"],result["documentary_attempts"])==(1,0,1,1)
        return {k:v for k,v in result.items() if k not in ("rollback_issued_no_request","proposal_child_already_exited","checkpoint_refused_after_stop_resume_and_authority_change","wall_ms")} | {
            "distinct_connection_saw_committed_reservation_before_cut":True,
            "original_process_sent_any_proposal_bytes":False,
            "actual_cut_verified": "SIGKILL_AFTER_RESERVATION_COMMIT_BEFORE_IPC",
            "m05_release":False}
    result=prove(stage,after_worker=after_worker)
    return {**result,"schema":"JARVIS-M06-BEFORE-PROPOSAL-IPC-CUT-DEV/1"}

def main():
    os.umask(0o077)
    assert os.geteuid()>0 and sys.flags.optimize==0
    source=Path(sys.argv[1]).resolve(strict=True)
    mode=sys.argv[2]
    stage=Path(sys.argv[3]).resolve(strict=True)
    if mode=="--cut":
        cut(source,stage,Path(sys.argv[4]),Path(sys.argv[5]),sys.argv[6])
    elif mode=="--recover":
        _,_,recover,_=from_source(source)
        recover(stage,Path(sys.argv[4]),Path(sys.argv[5]),sys.argv[6],json.loads(sys.argv[7]))
    else:
        assert mode=="--run" and len(sys.argv)==4
        print(json.dumps(proof(source,stage),sort_keys=True,indent=2))

if __name__=="__main__":
    main()
