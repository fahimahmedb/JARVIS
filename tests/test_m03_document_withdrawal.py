"""A signed change of objective removes only the admitted old task (DEV)."""
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from jarvis.authorized_documents import (
    WITHDRAW_DOMAIN, _WITHDRAW_EVENT, admit_document_alternative, capture_document_alternative_basis,
)
from jarvis.core import Store, Refusal, canonical, digest
from tests import test_m03_authorized_schedule as fixture
from tests.test_m03_authorized_schedule import A, B, AUDIENCE, OWNER, controller, lease_ids, row
from tests.test_m03_authorized_documents import DOMAIN, SSL, _command


def signed_withdrawal(key, claims, domain=WITHDRAW_DOMAIN):
    with tempfile.TemporaryDirectory(prefix="m03-withdraw-signature-") as directory:
        path=Path(directory)/"claims"
        path.write_bytes(domain+canonical(claims).encode())
        sig=_command([SSL,"pkeyutl","-sign","-rawin","-inkey",str(key),"-in",str(path)])
    return canonical(dict(claims=claims,signature=sig.hex())).encode()


class DocumentWithdrawalTest(unittest.TestCase):
    def setUp(self):
        scope=fixture.AuthorizedDocumentScheduleTest()
        self.addCleanup(scope.doCleanups)
        scope.setUp()
        self.case=scope

    def claims(self,store,control):
        now=int(time.time())
        return dict(action="withdraw",project=control.project,audience=AUDIENCE,principal=OWNER,
                    task_id=control.task_id,origin_sha256=digest(canonical(store.provenance(control.task_id)).encode()),
                    issued_at=now,expires_at=now+120)

    def wire(self,store,control):
        return signed_withdrawal(self.case.owner[control.project],self.claims(store,control))

    def event_count(self,store,task):
        return store.db.execute("SELECT COUNT(*) FROM events WHERE kind=? AND task_id=?",
                                (_WITHDRAW_EVENT,task)).fetchone()[0]

    def retired_objective_proof(self):
        s=self.case
        with Store(s.path,s.fixtures) as store:
            old_fact, prior, _=s.submit(store,A,"validated-prerequisite")
            self.assertEqual(s.walk(store,old_fact)["status"],"DONE_VERIFIED")
            read_prior=s.wire("read",A,prior)
            historical=old_fact.read_result(store,read_prior)
            old,old_req,owner_admission=s.submit(store,A,"objective-v1")
            neighbor,neighbor_req,_=s.submit(store,B,"independent-project")
            old_wire=self.wire(store,old)
            notice=old.withdraw(store,old_wire)
            self.assertEqual(notice,dict(status="WITHDRAWN_BEFORE_CLAIM",task_id=old.task_id,
                                         reason="DOCUMENT_OWNER_WITHDRAWN_BEFORE_CLAIM"))
            self.assertEqual(old.withdraw(store,old_wire)["status"],"NO_CHANGE_REQUIRED")
            self.assertEqual(old.admit(store,owner_admission)["status"],"NO_CHANGE_REQUIRED")
            new,new_req,_=s.submit(store,A,"objective-v2")
            self.assertNotEqual(old.task_id,new.task_id)
            self.assertNotEqual(old_req["files"],new_req["files"])
            stopped_snap={x["id"]:x["stopped"] for x in store.status()["projects"]}
            self.assertEqual(stopped_snap,{A:0,B:0})
            self.assertEqual(self.event_count(store,old.task_id),1)
        with Store(s.path,s.fixtures) as store:
            def unexpected(*_):
                self.fail("withdrawn A was read or inspected")
            old_again=controller(s.root,A,old_req,size_filter=unexpected)
            old_again._reader_factory=unexpected
            self.assertEqual(s.walk(store,new,old_again,neighbor)["task_id"],neighbor.task_id)
            self.assertEqual(s.walk(store,old_again,neighbor,new)["task_id"],new.task_id)
            self.assertEqual(s.walk(store,old_again,neighbor,new)["status"],"IDLE_NO_ADMISSIBLE_WORK")
            self.assertEqual(lease_ids(store),[old_fact.task_id,neighbor.task_id,new.task_id])
            self.assertEqual(row(store,old.task_id),dict(status="BLOCK",attempts=0,generation=0,
                                                       reason="DOCUMENT_OWNER_WITHDRAWN_BEFORE_CLAIM"))
            self.assertEqual(old_fact.read_result(store,read_prior),historical)
            n=neighbor.read_result(store,s.wire("read",B,neighbor_req))
            v2=new.read_result(store,s.wire("read",A,new_req))
            self.assertEqual([x["status"] for x in (n,v2)],["VERIFIED_DOCUMENT_RESULT_AVAILABLE"]*2)
            return dict(schema="JARVIS-M03-DOCUMENT-OBJECTIVE-WITHDRAW-DEV/1",scope="SYNTHETIC_GIT_ONLY",
                        retired_attempts=0,retired_receipt=False,withdrawal_events=1,global_stop_changed=False,
                        retained_receipt_sha256=historical["receipt_sha256"],
                        independent_receipt_sha256=n["receipt_sha256"],next_objective_receipt_sha256=v2["receipt_sha256"],
                        distinct_next_request=True,live_service=False)

    def test_owner_withdrawal_does_not_stop_project_or_erase_valid_prerequisite(self):
        self.retired_objective_proof()

    def test_withdraw_after_real_review_never_claims_no_effect_or_recovers_old_attempt(self):
        s=self.case
        with Store(s.path,s.fixtures) as store:
            a,r,_=s.submit(store,A,"retired-during-verification")
            wait_for_withdraw=self.wire(store,a)
            factory=a._reader_factory
            withdrawal=[]
            class Adapter:
                def __init__(self,src):
                    self.src=src
                def read(self,*args):
                    return self.src.read(*args)
                def verify(self,*args):
                    checked=self.src.verify(*args)
                    with Store(s.path,s.fixtures) as other:
                        withdrawal.append(a.withdraw(other,wait_for_withdraw))
                    return checked
            a._reader_factory=lambda q,r:Adapter(factory(q,r))
            old=s.walk(store,a)
            self.assertEqual(old,dict(status="BLOCK",task_id=a.task_id,
                                      reason="DOCUMENT_OWNER_WITHDRAWN_EFFECT_UNKNOWN"))
            self.assertEqual(withdrawal[0]["status"],"WITHDRAWN_EFFECT_UNKNOWN")
            self.assertEqual(row(store,a.task_id)["generation"],2)
            self.assertEqual(row(store,a.task_id)["attempts"],1)
            b_req=s.request(B,"independently-approved")
            b=controller(s.root,B,b_req)
            basis=capture_document_alternative_basis(store,a)
            admitted=admit_document_alternative(store,b,s.wire("admit",B,b_req),basis)
            self.assertEqual(admitted["status"],"PENDING")
            self.assertEqual(s.walk(store,a,b)["task_id"],b.task_id)
            self.assertEqual(s.walk(store,a,b)["status"],"IDLE_NO_ADMISSIBLE_WORK")
            self.assertEqual(lease_ids(store),[a.task_id,b.task_id])
            self.assertEqual([x["task_id"] for x in store.status()["receipts"]],[b.task_id])

    def test_at_commit_existing_receipt_cannot_be_cancelled_or_replaced(self):
        s=self.case
        with Store(s.path,s.fixtures) as store:
            first,req,_=s.submit(store,A,"completed-before-withdrawal")
            token=self.wire(store,first)
            self.assertEqual(s.walk(store,first)["status"],"DONE_VERIFIED")
            raw=s.wire("read",A,req)
            before=first.read_result(store,raw)
            self.assertEqual(first.withdraw(store,token)["status"],"RETIRED_HISTORY_PRESERVED")
            self.assertEqual(first.withdraw(store,token)["status"],"NO_CHANGE_REQUIRED")
            self.assertEqual(before,first.read_result(store,raw))
            self.assertEqual(self.event_count(store,first.task_id),1)
            self.assertEqual(lease_ids(store),[first.task_id])

    def test_wrong_owner_domain_audience_or_old_origin_can_never_cancel(self):
        s=self.case
        with Store(s.path,s.fixtures) as store:
            first,req,_=s.submit(store,A,"must-remain-queued")
            c=self.claims(store,first)
            tests=((s.recipient[A],c,WITHDRAW_DOMAIN,"DOCUMENT_WITHDRAWAL_REQUIRED"),
                   (s.owner[A],c,DOMAIN,"DOCUMENT_WITHDRAWAL_REQUIRED"),
                   (s.owner[A],dict(c,origin_sha256="b"*64),WITHDRAW_DOMAIN,"DOCUMENT_WITHDRAWAL_SCOPE_MISMATCH"),
                   (s.owner[A],dict(c,audience="fixture-other"),WITHDRAW_DOMAIN,"DOCUMENT_WITHDRAWAL_SCOPE_MISMATCH"),
                   (s.owner[A],dict(c,task_id="c"*64),WITHDRAW_DOMAIN,"DOCUMENT_WITHDRAWAL_SCOPE_MISMATCH"))
            for key,claims,domain,error in tests:
                with self.subTest(error=error, claims=claims):
                    with self.assertRaisesRegex(Refusal,error):
                        first.withdraw(store,signed_withdrawal(key,claims,domain))
            self.assertEqual(self.event_count(store,first.task_id),0)
            self.assertEqual(row(store,first.task_id)["attempts"],0)
            self.assertEqual(s.walk(store,first)["status"],"DONE_VERIFIED")

    def test_owner_wire_expiry_during_historical_reauthentication_does_not_cancel(self):
        s=self.case
        with Store(s.path,s.fixtures) as store:
            first,_,_=s.submit(store,A,"expiry-while-checking")
            wire=self.wire(store,first)
            deadline=json.loads(wire)["claims"]["expires_at"]
            verifier=first._owner_verify
            now=[time.time()]
            def delayed(payload,signature):
                valid=verifier(payload,signature)
                if payload.startswith(DOMAIN):
                    now[0]=deadline
                return valid
            with patch.object(time,"time",side_effect=lambda:now[0]),patch.object(first,"_owner_verify",side_effect=delayed):
                with self.assertRaisesRegex(Refusal,"DOCUMENT_WITHDRAWAL_EXPIRED"):
                    first.withdraw(store,wire)
            self.assertEqual(row(store,first.task_id)["status"],"PENDING")
            self.assertEqual(self.event_count(store,first.task_id),0)

    def test_global_stop_is_neither_lifted_nor_required_for_withdrawal(self):
        s=self.case
        with Store(s.path,s.fixtures) as store:
            first,_,_=s.submit(store,A,"safe-to-retire-during-stop")
            second,_,_=s.submit(store,B,"next-when-resumed")
            token=self.wire(store,first)
            store.stop()
            self.assertEqual(first.withdraw(store,token)["status"],"WITHDRAWN_BEFORE_CLAIM")
            self.assertTrue(store.status()["global_stop"])
            self.assertEqual(s.walk(store,first,second)["status"],"STOP")
            self.assertEqual(row(store,second.task_id)["attempts"],0)
            store.stop(value=False)
            self.assertEqual(s.walk(store,first,second)["task_id"],second.task_id)
            self.assertEqual(lease_ids(store),[second.task_id])


    def deferred_reply_proof(self):
        # The real local child can return a well-formed proposal after the
        # owner retargets the work. Neither the old child nor a fresh question
        # may convert the still-readable old receipt into a present advice.
        from dev.m03 import scoped_proposal_ipc as ipc
        from dev.m03 import scoped_signed_question as q
        from tests import test_m03_scoped_signed_question as signed_question
        from tests.test_m03_scoped_proposal_ipc import run_one
        suite=signed_question.SignedQuestionTest()
        self.addCleanup(suite.doCleanups)
        suite.setUp()
        root,state,read_wire,pin,signers,db,_,control,_=suite.prepare_signed_question_fixture()
        with tempfile.TemporaryDirectory(prefix="m03-retired-proposal-") as scratch, \
                Store(db,root/"fixtures") as view,Store(db,root/"fixtures") as fence:
            with fence.tx():
                native=control.read_result(view,read_wire)
                native_bytes=view.db.execute("SELECT evidence FROM receipts WHERE task_id=?", (control.task_id,)
                                             ).fetchone()[0]
                now=int(time.time())
                q_claims={"action":q.QUESTION_ACTION,"owner":state["request"]["owner"],
                    "recipient":state["request"]["recipient"],"task_id":control.task_id,
                    "audience":control.audience,"project":control.project,"request_sha256":pin,
                    "receipt_sha256":native["receipt_sha256"],"signed_read_sha256":digest(read_wire),
                    "tool":"git.source","issued_at":now,"expires_at":now+70}
                question=signed_question.owner_question(signers/"owner",q_claims,signers)
                withdraw_claims=dict(action="withdraw",project=control.project,audience=control.audience,
                    principal=state["request"]["owner"],task_id=control.task_id,issued_at=now,expires_at=now+120,
                    origin_sha256=digest(canonical(view.provenance(control.task_id)).encode()))
                withdraw_wire=signed_withdrawal(signers/"owner",withdraw_claims)
                ctx=dict(signed_read=read_wire,current_readback=native,signed_question=question,
                         checkpoint_dir=root,may_release=lambda:True,textual_evidence_request_sha256=pin,
                         authority_revision=1)
                ticket=ipc.prepare_worker_proposal(control,view,fence,**ctx)
                self.assertIs(type(ticket),ipc.ProposalTicket)
                payload=ticket.take_worker_request()
                self.assertIsNotNone(payload)
            def retire_while_child_waits():
                self.assertFalse(view.db.in_transaction or fence.db.in_transaction)
                with Store(db,root/"fixtures") as update:
                    self.assertEqual(control.withdraw(update,withdraw_wire)["status"],"RETIRED_HISTORY_PRESERVED")
            _,reply=run_one(payload,scratch,retire_while_child_waits)
            self.assertEqual(json.loads(reply)["proposal"]["action"],"RECONCILE_SOURCE_TEST")
            fresh=signed_question.owner_question(signers/"owner",dict(q_claims,expires_at=now+71),signers)
            self.assertNotEqual(fresh,question)
            with fence.tx():
                self.assertIsNone(ipc.finish_worker_proposal(ticket,control,view,fence,worker_reply=reply,**ctx))
                self.assertIsNone(ipc.prepare_worker_proposal(control,view,fence,**dict(ctx,signed_question=fresh)))
                self.assertEqual(control.read_result(view,read_wire),native)
                self.assertEqual(view.db.execute("SELECT evidence FROM receipts WHERE task_id=?", (control.task_id,)
                                                ).fetchone()[0],native_bytes)
                self.assertEqual(lease_ids(view),[control.task_id])
                self.assertEqual(self.event_count(view,control.task_id),1)
                self.assertFalse(view.status()["global_stop"])
        return dict(schema="JARVIS-M03-WITHDRAW-DEFERRED-REPLY-DEV/1",scope="SYNTHETIC_GIT_ONLY",
                    child_returned_shape_valid_fixture_reply=True,retired_while_true_child_in_flight=True,
                    final_proposal_withheld=True,freshly_signed_old_subject_question_refused=True,
                    same_receipt_sha256=native["receipt_sha256"],counts_read_back=True,native_leases=1,oracle=False)

    def test_correct_in_flight_proposal_cannot_reactivate_retired_advice(self):
        self.deferred_reply_proof()


if __name__=="__main__":
    import sys
    if sys.argv[1:] in (["--receipt"],["--deferred-receipt"]):
        case=DocumentWithdrawalTest()
        try:
            case.setUp()
            action=case.deferred_reply_proof if sys.argv[1]=="--deferred-receipt" else case.retired_objective_proof
            print(canonical(action()))
        finally:
            case.doCleanups()
    else:
        unittest.main()
