"""Existing signed Store and an unrelated signed continuation. No model or notice."""
import dataclasses
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

from jarvis.authorized_documents import (
    LEASE_OWNER, _ALTERNATIVE_EVENT, admit_document_alternative, capture_document_alternative_basis,
)
from jarvis.core import Store, Refusal, canonical, digest
from tests import test_m03_authorized_schedule as fixture
from tests.test_m03_authorized_schedule import A, B, controller, lease_ids, row


def _crash_alternative_admission(root, where):
    fixture_wire=root/"fresh-alternative-test-input.json"
    values=json.loads(fixture_wire.read_bytes())
    # Only a one-use signed envelope, no private signer is copied to this child.
    first=controller(root,A,values["blocked"])
    second=controller(root,B,values["independent"])
    wire=bytes.fromhex(values["wire"])
    with Store(root/"native.db",root/"fixtures") as store:
        basis=capture_document_alternative_basis(store,first)
        if where=="before-commit":
            event=store.event
            def kill_before_commit(kind,*args,**kwargs):
                effect=event(kind,*args,**kwargs)
                if kind==_ALTERNATIVE_EVENT:
                    assert store.db.in_transaction
                    assert row(store,second.task_id)["status"]=="PENDING"
                    print("LINK_INSERTED_NOT_COMMITTED",flush=True)
                    os.kill(os.getpid(),signal.SIGKILL)
                return effect
            store.event=kill_before_commit
            admit_document_alternative(store,second,wire,basis)
            raise AssertionError("child did not reach transaction boundary")
        if where=="after-commit":
            admitted=admit_document_alternative(store,second,wire,basis)
            assert admitted["status"]=="PENDING" and not store.db.in_transaction
            print("LINK_AND_ADMISSION_COMMITTED_NO_ACK",flush=True)
            os.kill(os.getpid(),signal.SIGKILL)
        raise AssertionError(where)


class AlternativeTest(unittest.TestCase):
    def setUp(self):
        scope=fixture.AuthorizedDocumentScheduleTest()
        self.addCleanup(scope.doCleanups)
        scope.setUp()
        self.case=scope

    def setup_alternative(self, store, *, expiry=False):
        first,_,_=self.case.submit(store,A,"request-a")
        lease=store.claim(LEASE_OWNER,allowed_projects=(A,),_authorized_documents=first)
        if expiry:
            with patch.object(time,"time",return_value=lease["lease_until"]+0.001):
                self.case.walk(store,first)
        else:
            store.stop(A)
        request=self.case.request(B,"request-b")
        selected=controller(self.case.root,B,request)
        wire=self.case.wire("admit",B,request)
        return first,selected,wire,request

    def assert_no_alternative(self, store, ctrl):
        self.assertIsNone(row(store,ctrl.task_id))
        self.assertEqual(store.db.execute("SELECT COUNT(*) FROM events WHERE kind=?",
                                          (_ALTERNATIVE_EVENT,)).fetchone()[0],0)

    def test_stop_keeps_unknown_and_independent_signed_result_survives_reopen(self):
        s=self.case
        with Store(s.path,s.fixtures) as store:
            first,second,wire,req=self.setup_alternative(store)
            before=row(store,first.task_id)
            def unexpected(*_):
                self.fail("blocked document unexpectedly touched its source")
            first._reader_factory=unexpected
            basis=capture_document_alternative_basis(store,first)
            self.assertEqual(admit_document_alternative(store,second,wire,basis)["status"],"PENDING")
            self.assertEqual(admit_document_alternative(store,second,wire,basis)["status"],"NO_CHANGE_REQUIRED")
            self.assertEqual(store.stop(A,False),None)
            self.assertEqual(row(store,first.task_id),before)
        with Store(s.path,s.fixtures) as store:
            self.assertEqual(s.walk(store,first,second)["task_id"],second.task_id)
            self.assertEqual(s.walk(store,first,second)["status"],"IDLE_NO_ADMISSIBLE_WORK")
            self.assertEqual(row(store,first.task_id),before)
            self.assertEqual(lease_ids(store),[first.task_id,second.task_id])
            view=second.read_result(store,s.wire("read",B,req))
            trail=store.db.execute("SELECT task_id,detail FROM events WHERE kind=?",(_ALTERNATIVE_EVENT,)).fetchall()
            self.assertEqual(len(trail),1)
            self.assertEqual(trail[0]["task_id"],view["task_id"])
            linked=json.loads(trail[0]["detail"])
            self.assertEqual(linked["blocked_task_id"],first.task_id)
            self.assertEqual(linked["blocked_effect"],"UNKNOWN_NOT_REPLAYED")
            self.assertEqual(linked["blocked_reason"],"STOP_EFFECT_OUTCOME_UNKNOWN")
            self.assertEqual([r["task_id"] for r in store.status()["receipts"]],[second.task_id])

    def test_expired_lease_remains_unknown_and_uncommitted_alternative_rolls_back(self):
        s=self.case
        with Store(s.path,s.fixtures) as store:
            first,second,wire,_=self.setup_alternative(store,expiry=True)
            before=row(store,first.task_id)
            basis=capture_document_alternative_basis(store,first)
            self.assertEqual(basis.reason,"DOCUMENT_LEASE_EXPIRED_NO_REPLAY")
            def refuse_link(kind,*args,**kwargs):
                if kind==_ALTERNATIVE_EVENT:
                    raise OSError("fixture: commit marker not written")
                return original(kind,*args,**kwargs)
            original=store.event
            with patch.object(store,"event",side_effect=refuse_link):
                with self.assertRaisesRegex(OSError,"marker not written"):
                    admit_document_alternative(store,second,wire,basis)
            self.assert_no_alternative(store,second)
            self.assertEqual(row(store,first.task_id),before)
            self.assertEqual(lease_ids(store),[first.task_id])
            self.assertEqual(admit_document_alternative(store,second,wire,basis)["status"],"PENDING")
            self.assertEqual(s.walk(store,first,second)["status"],"DONE_VERIFIED")

    def test_revoked_scope_wrong_project_false_anchor_and_forged_approval_fail_closed(self):
        s=self.case
        with Store(s.path,s.fixtures) as store:
            first,second,wire,_=self.setup_alternative(store)
            alternate_aud=controller(s.root,A,s.request(A,"request-a"),audience="foreign-fixture")
            with self.assertRaisesRegex(Refusal,"DOCUMENT_APPROVAL_SCOPE_MISMATCH"):
                capture_document_alternative_basis(store,alternate_aud)
            basis=capture_document_alternative_basis(store,first)
            with self.assertRaisesRegex(Refusal,"DOCUMENT_ALTERNATIVE_MUST_BE_INDEPENDENT"):
                admit_document_alternative(store,first,wire,basis)
            altered=dataclasses.replace(basis,origin_sha256="0"*64)
            with self.assertRaisesRegex(Refusal,"DOCUMENT_ALTERNATIVE_BASIS_CHANGED"):
                admit_document_alternative(store,second,wire,altered)
            with self.assertRaisesRegex(Refusal,"DOCUMENT_APPROVAL"):
                admit_document_alternative(store,second,s.wire("read",A,s.request(A,"request-a")),basis)
            self.assert_no_alternative(store,second)
            self.assertEqual(lease_ids(store),[first.task_id])

    def detached_alternative_proof(self):
        s=self.case
        with Store(s.path,s.fixtures) as store:
            first,second,wire,req=self.setup_alternative(store)
            original=capture_document_alternative_basis(store,first)
            self.assertEqual(admit_document_alternative(store,second,wire,original)["status"],"PENDING")
            receipt_wire=s.wire("read",B,req)
            self.assertEqual(row(store,second.task_id)["attempts"],0)
            first_state=row(store,first.task_id)
        scope=dict(project=B,request=req)
        denied=dict(project=A,request=s.request(A,"request-a"))
        (s.root/"roster.json").write_text(canonical([denied,scope]))
        shutil.rmtree(s.private)
        proc=subprocess.run([sys.executable,"-B","-m","tests.test_m03_authorized_schedule",
                             "--wake",str(s.root),"1"],cwd=fixture.HERE,start_new_session=True,
                            stdin=subprocess.DEVNULL,capture_output=True,timeout=25,text=True,check=True)
        heartbeat=json.loads(proc.stdout)
        self.assertEqual((heartbeat["phase"],heartbeat["wake"],heartbeat["verified"]),("EXITED",1,1))
        with Store(s.path,s.fixtures) as store:
            self.assertEqual(row(store,first.task_id),first_state)
            self.assertEqual(lease_ids(store),[first.task_id,second.task_id])
            linked=store.db.execute("SELECT COUNT(*) FROM events WHERE kind=? AND task_id=?",
                                    (_ALTERNATIVE_EVENT,second.task_id)).fetchone()[0]
            self.assertEqual(linked,1)
            receipt=second.read_result(store,receipt_wire)
            self.assertEqual(receipt["task_id"],second.task_id)
            self.assertEqual([r["task_id"] for r in store.status()["receipts"]],[second.task_id])
            return dict(schema="JARVIS-M03-DOCUMENT-ALTERNATIVE-DEV/1",scope="SYNTHETIC_GIT_ONLY",
                        blocked_status=first_state["status"],blocked_effect="UNKNOWN_NOT_REPLAYED",
                        blocked_reason=first_state["reason"],blocked_attempts=1,alternative_attempts=1,
                        context_links=linked,alternative_receipt_sha256=receipt["receipt_sha256"],
                        distinct_detached_worker=True,owner_signer_keys_removed=True,live_service=False)

    def test_detached_worker_finishes_only_the_separately_approved_alternative(self):
        self.detached_alternative_proof()

    def test_approval_expires_during_final_blocked_context_verification(self):
        s=self.case
        with Store(s.path,s.fixtures) as store:
            first,second,wire,_=self.setup_alternative(store)
            cutoff=json.loads(wire)["claims"]["expires_at"]
            basis=capture_document_alternative_basis(store,first)
            verify=first._owner_verify
            now=[time.time()]
            def verify_crosses_deadline(payload,signature):
                valid=verify(payload,signature)
                now[0]=cutoff
                return valid
            with patch.object(time,"time",side_effect=lambda: now[0]), patch.object(
                    first,"_owner_verify",side_effect=verify_crosses_deadline):
                with self.assertRaisesRegex(Refusal,"DOCUMENT_APPROVAL_EXPIRED_OR_INVALID"):
                    admit_document_alternative(store,second,wire,basis)
            self.assert_no_alternative(store,second)
            self.assertEqual(lease_ids(store),[first.task_id])

    def _after_admission_sigkill(self, where):
        s=self.case
        with Store(s.path,s.fixtures) as store:
            first,second,wire,req=self.setup_alternative(store)
            first_state=row(store,first.task_id)
            self.assert_no_alternative(store,second)
            after=s.wire("read",B,req)
        packed=s.root/"fresh-alternative-test-input.json"
        packed.write_text(canonical(dict(blocked=s.request(A,"request-a"),independent=req,wire=wire.hex())))
        packed.chmod(0o600)
        shutil.rmtree(s.private)
        proc=subprocess.run([sys.executable,"-B","-m","tests.test_m03_document_alternative",
                             "--crash-admission",str(s.root),where],cwd=fixture.HERE,start_new_session=True,
                            stdin=subprocess.DEVNULL,capture_output=True,timeout=25,text=True)
        self.assertEqual(proc.returncode,-signal.SIGKILL,proc.stderr)
        packed.unlink()
        stage=("LINK_INSERTED_NOT_COMMITTED" if where=="before-commit"
               else "LINK_AND_ADMISSION_COMMITTED_NO_ACK")
        self.assertEqual(proc.stdout.strip(),stage)
        with Store(s.path,s.fixtures) as reopened:
            self.assertEqual(row(reopened,first.task_id),first_state)
            self.assertEqual(lease_ids(reopened),[first.task_id])
            basis=capture_document_alternative_basis(reopened,first)
            if where=="before-commit":
                self.assert_no_alternative(reopened,second)
                self.assertEqual(s.walk(reopened,first,second)["status"],"IDLE_NO_ADMISSIBLE_WORK")
                expected="PENDING"
            else:
                self.assertEqual(row(reopened,second.task_id)["status"],"PENDING")
                expected="NO_CHANGE_REQUIRED"
            # An independently submitted, still-valid owner wire, never an
            # automatic retry from the previous effect or from the worker.
            self.assertEqual(admit_document_alternative(reopened,second,wire,basis)["status"],expected)
            self.assertEqual(s.walk(reopened,first,second)["task_id"],second.task_id)
            self.assertEqual(s.walk(reopened,first,second)["status"],"IDLE_NO_ADMISSIBLE_WORK")
            self.assertEqual(row(reopened,first.task_id),first_state)
            self.assertEqual(lease_ids(reopened),[first.task_id,second.task_id])
            self.assertEqual(reopened.db.execute("SELECT COUNT(*) FROM events WHERE kind=?",
                                                 (_ALTERNATIVE_EVENT,)).fetchone()[0],1)
            rec=second.read_result(reopened,after)
            origin_sha=digest(canonical(reopened.provenance(second.task_id)).encode())
            return dict(boundary=stage,sigkill=True,continued_with_owner_wire=expected,
                        blocked_attempts=1,alternative_attempts=1,context_links=1,
                        alternative_origin_sha256=origin_sha,
                        alternative_receipt_sha256=rec["receipt_sha256"],live_service=False)

    def test_real_admission_writer_crash_before_commit_leaves_no_task_or_link(self):
        self._after_admission_sigkill("before-commit")

    def test_real_admission_writer_crash_after_commit_lost_ack_leaves_one_task_and_link(self):
        self._after_admission_sigkill("after-commit")

    def test_only_ambiguous_block_is_a_basis(self):
        s=self.case
        with Store(s.path,s.fixtures) as store:
            old,_,_=s.submit(store,A,"request-a")
            with self.assertRaisesRegex(Refusal,"DOCUMENT_ALTERNATIVE_BASIS_NOT_AMBIGUOUS"):
                capture_document_alternative_basis(store,old)
            self.assertEqual(s.walk(store,old)["status"],"DONE_VERIFIED")
            with self.assertRaisesRegex(Refusal,"DOCUMENT_ALTERNATIVE_BASIS_NOT_AMBIGUOUS"):
                capture_document_alternative_basis(store,old)

    def test_global_stop_never_admits_even_with_historical_basis_and_valid_owner(self):
        s=self.case
        with Store(s.path,s.fixtures) as store:
            first,second,wire,_=self.setup_alternative(store)
            basis=capture_document_alternative_basis(store,first)
            store.stop()
            with self.assertRaisesRegex(Refusal,"GLOBAL_STOP"):
                admit_document_alternative(store,second,wire,basis)
            self.assert_no_alternative(store,second)
            self.assertEqual(lease_ids(store),[first.task_id])


if __name__=="__main__":
    if len(sys.argv)==4 and sys.argv[1]=="--crash-admission":
        _crash_alternative_admission(Path(sys.argv[2]),sys.argv[3])
    elif sys.argv[1:] in (["--receipt"],["--crash-receipt-before"],["--crash-receipt-after"]):
        case=AlternativeTest()
        try:
            case.setUp()
            if sys.argv[1]=="--receipt":
                proof=case.detached_alternative_proof()
            else:
                boundary="before-commit" if sys.argv[1]=="--crash-receipt-before" else "after-commit"
                proof=case._after_admission_sigkill(boundary)
            print(canonical(proof))
        finally:
            case.doCleanups()
    else:
        unittest.main()
