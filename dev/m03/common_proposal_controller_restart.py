"""Real local crash of the proposal controller after receiving an inert reply."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import signal
import sys
import tempfile

SOURCE=Path(__file__).resolve().parents[2]
PATH=Path(__file__).resolve()


def components(old_stage,data,reader,pin):
    sys.path.insert(0,str(SOURCE))
    from dev.m03.common_signed_pilot import old, PROJECT
    from dev.m01.document_ed25519 import make_verifier
    from jarvis.authorized_documents import AuthorizedDocuments
    from jarvis.core import Refusal
    pack=old(old_stage)
    cfg=pack.loaded("m03_resume_config",old_stage/"harness/lazy-mirror/service_fixture.py").config(data,pin)
    def no_source(*_):
        raise Refusal("CRASH_TEST_NO_DOCUMENT_REOPEN")
    ctrl=AuthorizedDocuments(project=PROJECT,request=cfg["request"],audience="jarvis-document-dev:worker-1",
        db_path=data/"native.db",db_identity=tuple(cfg["db_identity"]),service_uid=os.geteuid(),
        trusted_owner_verify=make_verifier(data/"owner.public.pem"),
        trusted_recipient_verify=make_verifier(reader/"recipient.public.pem"),reader_factory=no_source)
    assert not (data/"mirror.git").exists()
    return ctrl,(reader/"read-wire").read_bytes(),(reader/"signed-question").read_bytes(),pack


def context(root,ctrl,view,signed_read,question):
    return dict(signed_read=signed_read, current_readback=ctrl.read_result(view,signed_read),
                signed_question=question,checkpoint_dir=root,may_release=lambda:True,
                textual_evidence_request_sha256=None,authority_revision=1)


def crash(stage,data,reader,pin,*,checkpoint=False):
    ctrl,wire,question,pack=components(stage,data,reader,pin)
    from dev.m03 import durable_common_proposal as durable
    from jarvis.core import Store, digest
    from tests.test_m03_scoped_proposal_ipc import run_one
    db,stock=data/"native.db",data/"fixtures"
    raw=b"ordinary fixture pending before controller crash\n"
    (stock/"ordinary.txt").write_bytes(raw)
    with Store(db,stock) as view,Store(db,stock) as fence:
        independent=fence.submit("unrelated-fixture","sha256","ordinary.txt",digest(raw),digest(raw))
        ctx=context(data,ctrl,view,wire,question)
        native=view.db.execute("SELECT evidence FROM receipts WHERE task_id=?",(ctrl.task_id,)).fetchone()[0]
        with fence.tx():
            offer=durable.prepare(ctrl,view,fence,**ctx)
            assert type(offer) is durable.DurableOffer
            assert not durable.reserve(offer,ctrl,view,fence,**ctx)
        assert durable.take_after_commit(offer,ctrl,view,fence,**ctx) is None
        class RollBack(Exception):
            pass
        try:
            with fence.tx():
                assert durable.reserve(offer,ctrl,view,fence,**ctx)
                assert durable.take_after_commit(offer,ctrl,view,fence,**ctx) is None
                raise RollBack()
        except RollBack:
            pass
        assert durable.take_after_commit(offer,ctrl,view,fence,**ctx) is None
        with fence.tx():
            assert durable.reserve(offer,ctrl,view,fence,**ctx)
        payload=durable.take_after_commit(offer,ctrl,view,fence,**ctx)
        assert type(payload) is bytes and not (view.db.in_transaction or fence.db.in_transaction)
        assert durable.take_after_commit(offer,ctrl,view,fence,**ctx) is None
        with tempfile.TemporaryDirectory(prefix="m03-crash-proposal-input-") as cwd:
            _,out=run_one(payload,cwd,lambda:None)
        assert out and fence.db.execute("SELECT count(*) FROM events WHERE task_id=? AND kind=?",
                               (ctrl.task_id,durable.EVENT)).fetchone()[0]==1
        with fence.tx():
            checked=durable.finish(offer,ctrl,view,fence,worker_reply=out,checkpoint=checkpoint,**ctx)
            assert checked["advice"]["tool"]=="git.source" and checked["origin"]=="CHECKED_PROPOSAL"
            assert checked["authority_granted"] is False
            assert durable.finish(offer,ctrl,view,fence,worker_reply=out,**ctx) is None
        # The inert result has passed M02 locally; immediately kill this test
        # controller before any render/delivery. The checkpoint mode keeps
        # only the bounded result in the private Store, never the raw reply.
        print(json.dumps({"phase":"CHECKPOINT_COMMITTED_BEFORE_ANY_DELIVERY" if checkpoint
                           else "PROPOSAL_VERIFIED_BEFORE_ANY_DELIVERY","checkpoint_committed":checkpoint,
              "same_document_receipt":ctx["current_readback"]["receipt_sha256"],
              "expected_receipt_row_digest":digest(native.encode()),"ordinary_task":independent["task_id"],
              "proposal_child_already_exited":True,"rollback_issued_no_request":True}),flush=True)
        os.kill(os.getpid(),signal.SIGKILL)


def recover(stage,data,reader,pin,dead):
    ctrl,wire,question,pack=components(stage,data,reader,pin)
    from dev.m03 import durable_common_proposal as durable
    from jarvis.core import Store, canonical, digest
    db,stock=data/"native.db",data/"fixtures"
    with Store(db,stock) as view,Store(db,stock) as fence:
        ctx=context(data,ctrl,view,wire,question)
        assert ctx["current_readback"]["receipt_sha256"]==pack.RECEIPT==dead["same_document_receipt"]
        with fence.tx():
            assert durable.prepare(ctrl,view,fence,**ctx) is None
        recovered=durable.recover_checked(ctrl,view,fence,**ctx)
        if dead["checkpoint_committed"]:
            assert recovered is not None and recovered["advice"]["tool"]=="git.source"
            assert recovered["advice"]["action"]=="RECONCILE_SOURCE_TEST" and recovered["authority_granted"] is False
            assert durable.recover_checked(ctrl,view,fence,**{**ctx,"authority_revision":2}) is None
            fence.stop(project=ctrl.project)
            assert durable.recover_checked(ctrl,view,fence,**ctx) is None
            fence.stop(project=ctrl.project,value=False)
            assert ctrl.read_result(view,wire)==ctx["current_readback"]
            assert durable.recover_checked(ctrl,view,fence,**ctx) is None
        else:
            assert recovered is None
        restarted=fence.run_once("fixture-recovery")
        assert restarted["task_id"]==dead["ordinary_task"] and restarted["status"]=="DONE_VERIFIED"
        with fence.tx():
            assert durable.prepare(ctrl,view,fence,**ctx) is None
            status=fence.db.execute("SELECT generation,attempts FROM tasks WHERE id=?",(ctrl.task_id,)).fetchone()
            leases=fence.db.execute("SELECT count(*) FROM events WHERE task_id=? AND kind='LEASED'",
                                   (ctrl.task_id,)).fetchone()[0]
            markers=fence.db.execute("SELECT count(*) FROM events WHERE task_id=? AND kind=?",
                                    (ctrl.task_id,durable.EVENT)).fetchone()[0]
            original=fence.db.execute("SELECT evidence FROM receipts WHERE task_id=?",(ctrl.task_id,)).fetchone()[0]
            checkpoints=fence.db.execute("SELECT count(*) FROM events WHERE task_id=? AND kind=?",
                                         (ctrl.task_id,durable.CHECKPOINT)).fetchone()[0]
            origin=fence.provenance(ctrl.task_id)
        assert (status["generation"],status["attempts"],leases,markers)==(1,1,1,1)
        assert checkpoints == int(dead["checkpoint_committed"])
        assert digest(original.encode())==dead["expected_receipt_row_digest"]
    print(json.dumps(dict(receipt_sha256=pack.RECEIPT,task_id=ctrl.task_id,proposal_replayed=False,
                          original_receipt_bytes_unchanged=True,independent_task_done=True,
                          documentary_attempts=1,documentary_leases=1,possible_offer_markers=1,
                          committed_checkpoints=checkpoints,
                          admission_sha256=digest(canonical(origin["envelope"]).encode()),
                          phase=dead["phase"],checkpoint_recovered_without_recalc=recovered is not None,
                          checkpoint_refused_after_stop_resume_and_authority_change=dead["checkpoint_committed"],
                          rollback_issued_no_request=dead["rollback_issued_no_request"],
                          proposal_child_already_exited=dead["proposal_child_already_exited"],
                          no_m05_no_device_no_model_no_route=True)))


def proof(stage,*,checkpoint=False):
    sys.path.insert(0,str(SOURCE))
    from dev.m03.common_signed_pilot import prove
    def after_worker(stage,data,reader,pin,h,used):
        mode="--cut-with-checkpoint" if checkpoint else "--cut"
        dead=h.separate([PATH,mode,stage,data,reader,pin],SOURCE,used,expected=-signal.SIGKILL)
        assert dead["same_document_receipt"]
        result=h.separate([PATH,"--recover",stage,data,reader,pin,json.dumps(dead)],SOURCE,used)
        assert len(used)==4
        return result
    base=prove(stage,after_worker=after_worker)
    schema="JARVIS-M03-PROPOSAL-CHECKPOINT-RESTART-DEV/1" if checkpoint else "JARVIS-M03-PROPOSAL-CONTROLLER-RESTART-DEV/1"
    return {**base,"schema":schema,
            "m05_frame_component":None,"controller_really_killed_after_receiving_proposal":True}


if __name__=="__main__":
    os.umask(0o077)
    assert os.geteuid()>0 and sys.flags.optimize==0
    if sys.argv[1:2] in (["--cut"],["--cut-with-checkpoint"]):
        crash(*(Path(x).resolve(strict=True) for x in sys.argv[2:-1]),sys.argv[-1],
              checkpoint=sys.argv[1]=="--cut-with-checkpoint")
    elif sys.argv[1:2]==["--recover"]:
        recover(*(Path(x).resolve(strict=True) for x in sys.argv[2:-2]),sys.argv[-2],json.loads(sys.argv[-1]))
    else:
        checkpoint=sys.argv[1:2]==["--with-checkpoint"]
        assert len(sys.argv)==(3 if checkpoint else 2)
        print(json.dumps(proof(Path(sys.argv[-1]).resolve(strict=True),checkpoint=checkpoint),sort_keys=True,indent=2))
