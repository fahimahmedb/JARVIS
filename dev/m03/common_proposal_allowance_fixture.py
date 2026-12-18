"""Existing local signed pilot; budget and reserve committed with its only offer."""
from __future__ import annotations

from dataclasses import replace
import json
import os
import signal
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

SOURCE=Path(__file__).resolve().parents[2]
PATH=Path(__file__).resolve()


def control(stage,data,reader,pin,*,mode):
    sys.path.insert(0,str(SOURCE))
    from dev.m03.common_proposal_controller_restart import components, context
    from dev.m03 import durable_common_proposal as durable
    from jarvis.core import Store, canonical, digest, Refusal
    from tests.test_m03_scoped_proposal_ipc import run_one

    ctrl,wire,question,pack=components(stage,data,reader,pin)
    send=mode=="send"
    stop=mode=="stopped"
    A=durable.FixtureWorkAllowance
    direct=A(3,1,"DIRECT_FIXTURE")
    contextual=A(3,1,"PARALLEL_HYPOTHETICAL")
    with Store(data/"native.db",data/"fixtures") as view,Store(data/"native.db",data/"fixtures") as fence:
        ctx=context(data,ctrl,view,wire,question)
        native=view.db.execute("SELECT evidence FROM receipts WHERE task_id=?", (ctrl.task_id,)).fetchone()[0]
        with fence.tx():
            with patch.object(durable.ipc,"prepare_worker_proposal",side_effect=AssertionError("premature proposal")):
                assert durable.prepare(ctrl,view,fence,fixture_allowance=contextual,**ctx) is None
                assert durable.prepare(ctrl,view,fence,fixture_allowance=A(2,1,"DIRECT_FIXTURE"),**ctx) is None
                assert durable.prepare(ctrl,view,fence,fixture_allowance=A(10,1,"PARALLEL_HYPOTHETICAL"),**ctx) is None
            try:
                durable.prepare(ctrl,view,fence,fixture_allowance=A(True,1,"DIRECT_FIXTURE"),**ctx)
            except Refusal as exc:
                assert str(exc)=="M03_FIXTURE_ALLOWANCE_INVALID"
            else:
                raise AssertionError("ill-typed budget")
            assert durable.committed_fixture_allowance(ctrl,fence,ctx["current_readback"]) is None
            offer=durable.prepare(ctrl,view,fence,fixture_allowance=direct,**ctx)
            assert type(offer) is durable.DurableOffer
        class Rollback(Exception):
            pass
        try:
            with fence.tx():
                assert durable.reserve(offer,ctrl,view,fence,**ctx)
                assert durable.take_after_commit(offer,ctrl,view,fence,**ctx) is None
                raise Rollback()
        except Rollback:
            pass
        with fence.tx():
            assert durable.committed_fixture_allowance(ctrl,fence,ctx["current_readback"]) is None
            assert durable.reserve(offer,ctrl,view,fence,**ctx)
        assert not fence.db.in_transaction
        wrong=replace(offer,_work_terms=(4,1,"DIRECT_FIXTURE",2))
        assert durable.take_after_commit(wrong,ctrl,view,fence,**ctx) is None
        if stop:
            fence.stop(project=ctrl.project)
            assert durable.take_after_commit(offer,ctrl,view,fence,**ctx) is None
            fence.stop(project=ctrl.project,value=False)
            assert ctrl.read_result(view,wire)==ctx["current_readback"]
            assert durable.take_after_commit(offer,ctrl,view,fence,**ctx) is None
        if send:
            request=durable.take_after_commit(offer,ctrl,view,fence,**ctx)
            assert type(request) is bytes
            assert b"budget" not in request and b"reserve" not in request
            with tempfile.TemporaryDirectory(prefix="m03-budget-empty-child-") as cwd:
                _,reply=run_one(request,cwd,lambda:None)
            assert durable.take_after_commit(offer,ctrl,view,fence,**ctx) is None
            with fence.tx():
                check=durable.finish(offer,ctrl,view,fence,worker_reply=reply,**ctx)
                assert check["advice"]["action"]=="RECONCILE_SOURCE_TEST" and check["authority_granted"] is False
        origin_sha=digest(canonical(view.provenance(ctrl.task_id)).encode())
        return dict(receipt_sha256=pack.RECEIPT,native_row_sha256=digest(native.encode()),admission_origin_sha256=origin_sha,
                    fixture_worker_dispatched=send,logical_hypothetical_cost=4,logical_direct_cost=2,
                    fallback_mode="DIRECT_FIXTURE",parallel_denied_before_any_worker=True,
                    unknown_or_inapplicable_budget_never_falls_back=True,rollback_consumed_no_allowance=True,
                    mismatched_budget_frame_refused=True,started_children=int(send),
                    committed_before_stop_then_resume=stop)


def recover(stage,data,reader,pin,first):
    sys.path.insert(0,str(SOURCE))
    from dev.m03.common_proposal_controller_restart import components, context
    from dev.m03 import durable_common_proposal as durable
    from jarvis.core import Store, digest
    ctrl,wire,question,pack=components(stage,data,reader,pin)
    with Store(data/"native.db",data/"fixtures") as view,Store(data/"native.db",data/"fixtures") as fence,fence.tx():
        ctx=context(data,ctrl,view,wire,question)
        fact=durable.committed_fixture_allowance(ctrl,fence,ctx["current_readback"])
        expect=dict(total=3,verification_reserve=1,mode="DIRECT_FIXTURE",reserved_work=2,remaining_unreserved=0,
                    possible_offer_only=True,actual_runtime_cost_measured=False)
        assert fact==expect
        for override in (None,durable.FixtureWorkAllowance(3,1,"DIRECT_FIXTURE"),
                         durable.FixtureWorkAllowance(16,1,"DIRECT_FIXTURE")):
            assert durable.prepare(ctrl,view,fence,fixture_allowance=override,**ctx) is None
        native=view.db.execute("SELECT evidence FROM receipts WHERE task_id=?", (ctrl.task_id,)).fetchone()[0]
        assert digest(native.encode())==first["native_row_sha256"]
        assert view.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0]==1
        assert view.db.execute("SELECT COUNT(*) FROM events WHERE kind=?", (durable.EVENT,)).fetchone()[0]==1
        assert view.status()["synthetic_quota_remaining"]==2
        return dict(**first,committed_allowance=fact,another_process_read_same_committed_allowance=True,
                    same_receipt_preserved=True,no_new_child_on_restart=True,legacy_quota_unchanged=True,
                    documentary_attempts=1)


def proof(stage,mode):
    sys.path.insert(0,str(SOURCE))
    from dev.m03.common_signed_pilot import prove
    def after(stage,data,reader,pin,h,used):
        first=h.separate([PATH,"--control",stage,data,reader,pin,mode],SOURCE,used,
                         expected=-signal.SIGKILL if mode=="no-send" else 0)
        restored=h.separate([PATH,"--recover",stage,data,reader,pin,json.dumps(first)],SOURCE,used)
        assert len(used)==4
        return restored
    receipt=prove(stage,after_worker=after)
    return {**receipt,"schema":"JARVIS-M03-SCOPED-LOGICAL-ALLOWANCE-DEV/1","m05_frame_component":None}


if __name__=="__main__":
    os.umask(0o077)
    assert os.geteuid()>0
    if sys.argv[1:2]==["--control"]:
        mode=sys.argv[-1]
        assert mode in ("send","no-send","stopped")
        out=control(*(Path(x).resolve(strict=True) for x in sys.argv[2:-2]),sys.argv[-2],mode=mode)
        out["controller_sigkill_before_dispatch"]=mode=="no-send"
        if mode=="no-send":
            print(json.dumps(out,sort_keys=True,ensure_ascii=False,separators=(",",":")),flush=True)
            os.kill(os.getpid(),signal.SIGKILL)
    elif sys.argv[1:2]==["--recover"]:
        out=recover(*(Path(x).resolve(strict=True) for x in sys.argv[2:-2]),sys.argv[-2],json.loads(sys.argv[-1]))
    else:
        modes={"--direct":"send","--no-dispatch":"no-send","--stop-before-offer":"stopped"}
        assert len(sys.argv)==3 and sys.argv[1] in modes
        out=proof(Path(sys.argv[2]).resolve(strict=True),modes[sys.argv[1]])
    print(json.dumps(out,sort_keys=True,ensure_ascii=False,separators=(",",":")))
