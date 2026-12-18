"""One real signed Store with a bounded trusted set of seven-piece DEV orders."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from dev.m01.document_ed25519 import make_verifier
from dev.m04.git_document_fixture import make_local_git_adapter, make_local_git_size_inspector
from jarvis.authorized_documents import (
    AuthorizedDocumentSchedule, AuthorizedDocuments, DocumentSizePolicy, LEASE_OWNER, build_request,
)
from jarvis.core import Refusal, Store, canonical, digest
from jarvis.daemon import serve
from tests.test_m03_authorized_documents import (
    AUDIENCE, HERE, OWNER, RECIPIENT, REPO, claims, setup_key, signed, source, supervisor,
)

A, B = "fixture-alpha", "fixture-beta"


def controller(root, project, req, *, audience=AUDIENCE, size_filter=None):
    info = (root/"native.db").stat()
    inspect = make_local_git_size_inspector(root/"git", req["repository"], req["commit"])
    def size(path, oid):
        n = inspect(path, oid)
        return n if size_filter is None else size_filter(path, oid, n)
    def reader(q, running):
        return make_local_git_adapter(root/"git", q["repository"], q["commit"], running)
    return AuthorizedDocuments(project=project, request=req, audience=audience,
        db_path=root/"native.db", db_identity=(info.st_dev, info.st_ino), service_uid=os.geteuid(),
        trusted_owner_verify=make_verifier(root/(project+".owner.pub")),
        trusted_recipient_verify=make_verifier(root/(project+".recipient.pub")),
        reader_factory=reader, size_policy=DocumentSizePolicy(size))


def _wake(root, batch=8):
    # The detached worker gets configured scopes plus public keys only.
    assert not (root/"private").exists()
    assert not any(stream.isatty() for stream in (sys.stdin, sys.stdout, sys.stderr))
    roster = json.loads((root/"roster.json").read_bytes())
    ctrls = tuple(controller(root, entry["project"], entry["request"]) for entry in roster)
    schedule = AuthorizedDocumentSchedule(ctrls)
    print(canonical(serve(root/"native.db", root/"fixtures", .1, batch, 1,
                         step=lambda store: supervisor(store).cycle(authorized_documents=schedule))))


def lease_ids(store):
    return [r[0] for r in store.db.execute("SELECT task_id FROM events WHERE kind='LEASED' ORDER BY seq")]


def row(store, task):
    r = store.db.execute("SELECT status,attempts,generation,reason FROM tasks WHERE id=?", (task,)).fetchone()
    return dict(r) if r is not None else None


class AuthorizedDocumentScheduleTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="m03-native-schedule-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root/"native.db"
        self.fixtures = self.root/"fixtures"
        self.fixtures.mkdir()
        (self.fixtures/"a.txt").write_bytes(b"synthetic ordinary work\n")
        stamp = "2026-12-18T12:00:00+00:00"
        with patch.dict(os.environ, {"GIT_AUTHOR_DATE": stamp, "GIT_COMMITTER_DATE": stamp}):
            self.stock, _, _, _ = source(self.root/"git")
        self.private = self.root/"private"
        self.private.mkdir(mode=0o700)
        self.owner, self.recipient = {}, {}
        for project in (A, B):
            self.owner[project] = setup_key(self.private, self.root/(project+".owner.pub"), project+"-owner")
            self.recipient[project] = setup_key(self.private, self.root/(project+".recipient.pub"), project+"-rcpt")
        with Store(self.path, self.fixtures, create=True):
            pass

    def request(self, project, label):
        files = json.loads(canonical(self.stock["files"]))
        files[0]["terms"].append(label)
        return build_request(project=project, owner=OWNER, recipient=RECIPIENT, repository=REPO,
                             commit=self.stock["commit"], files=files)

    def wire(self, action, project, request, *, audience=AUDIENCE):
        key = self.owner[project] if action == "admit" else self.recipient[project]
        return signed(key, dict(claims(action, request), project=project, audience=audience))

    def submit(self, store, project, label):
        req = self.request(project, label)
        ctrl = controller(self.root, project, req)
        wire = self.wire("admit", project, req)
        self.assertEqual(ctrl.admit(store, wire), {"status":"PENDING", "task_id":ctrl.task_id})
        return ctrl, req, wire

    def walk(self, store, *ctrls):
        return supervisor(store).cycle(authorized_documents=AuthorizedDocumentSchedule(ctrls))["execution"]

    def detached_fair_proof(self):
        public = []
        alpha, beta = [], []
        with Store(self.path, self.fixtures) as original:
            # Deliberately group all Alpha requests before Beta in the
            # configuration, and reverse FIFO priority within each group.
            for project, destination in ((A, alpha), (B, beta)):
                reqs = sorted((self.request(project, f"request-{i}") for i in range(2)),
                              key=lambda r:r["task_id"], reverse=True)
                for req in reqs:
                    ctrl = controller(self.root, project, req)
                    envelope = self.wire("admit", project, req)
                    self.assertEqual(ctrl.admit(original, envelope)["status"], "PENDING")
                    self.assertEqual(ctrl.admit(original, envelope)["status"], "NO_CHANGE_REQUIRED")
                    destination.append((ctrl, self.wire("read", project, req)))
                    public.append(dict(project=project, request=req))
            raw = b"synthetic ordinary work\n"
            ordinary = original.submit("fixture-ordinary", "sha256", "a.txt", digest(raw), digest(raw))
            self.assertEqual(lease_ids(original), [])
        shutil.rmtree(self.private)
        (self.root/"roster.json").write_text(canonical(public))
        worker = subprocess.run([sys.executable, "-B", "-m", "tests.test_m03_authorized_schedule",
                                 "--wake", str(self.root)], cwd=HERE, start_new_session=True,
                                stdin=subprocess.DEVNULL, capture_output=True, timeout=25, text=True, check=True)
        heartbeat = json.loads(worker.stdout)
        self.assertEqual((heartbeat["wake"],heartbeat["verified"],heartbeat["phase"]),(1,5,"EXITED"))
        queues = [sorted(group, key=lambda it:it[0].task_id) for group in (alpha,beta)]
        queues.sort(key=lambda group:group[0][0].task_id)
        expected = [group[i] for i in range(2) for group in queues]
        with Store(self.path, self.fixtures) as reopened:
            self.assertEqual(lease_ids(reopened), [it[0].task_id for it in expected]+[ordinary["task_id"]])
            self.assertIsNotNone(heartbeat["pid"])
            self.assertNotEqual(os.getpid(), heartbeat["pid"])
            evidence = []
            for ctl, wire in expected:
                record = row(reopened, ctl.task_id)
                self.assertEqual(record,dict(status="DONE_VERIFIED",attempts=1,generation=1,
                                             reason="AUTHORIZED_DOCUMENT_LITERAL_REVIEW"))
                first = ctl.read_result(reopened, wire)
                self.assertEqual(first["result"]["documents"],7)
                self.assertEqual(first["result"]["queries"],15)
                foreign_wire = next(w for c,w in expected if c.project != ctl.project)
                with self.assertRaisesRegex(Refusal,"DOCUMENT_APPROVAL_REQUIRED"):
                    ctl.read_result(reopened, foreign_wire)
                evidence.append(dict(project=ctl.project,task_id=ctl.task_id,attempts=1,generation=1,
                                     receipt_sha256=first["receipt_sha256"]))
            self.assertEqual(len(reopened.status()["receipts"]),5)
            self.assertEqual(row(reopened, ordinary["task_id"])["status"],"DONE_VERIFIED")
            self.assertEqual(reopened.status()["synthetic_quota_remaining"],2)
        return dict(schema="JARVIS-M03-AUTHORIZED-SCHEDULE-DEV/1",scope="SYNTHETIC_GIT_ONLY",
                    store_count=1,wakes=1,document_order=evidence,ordinary_finished_last=True,
                    detached_worker=True,owner_keys_removed_before_wake=True,
                    no_duplicate_admission_effect=True,live_service=False)

    def test_detached_projects_alternate_not_controller_order(self):
        self.detached_fair_proof()

    def restart_turn_proof(self):
        # Choose a discriminating fixed synthetic case: both A ids sort before
        # B. Resetting the persisted turn would let A take wake 2 incorrectly.
        req_a=sorted((self.request(A,f"restart-a-{i}") for i in range(8)),key=lambda r:r["task_id"])[:2]
        req_b=max((self.request(B,f"restart-b-{i}") for i in range(8)),key=lambda r:r["task_id"])
        self.assertLess(req_a[1]["task_id"],req_b["task_id"])
        bindings=[(A,req_a[0]),(A,req_a[1]),(B,req_b)]
        ctrl=[controller(self.root,p,r) for p,r in bindings]
        read_a,read_b=(self.wire("read",p,r) for p,r in (bindings[0],bindings[2]))
        with Store(self.path,self.fixtures) as store:
            for c,(p,r) in zip(ctrl,bindings):
                self.assertEqual(c.admit(store,self.wire("admit",p,r))["status"],"PENDING")
        shutil.rmtree(self.private)
        (self.root/"roster.json").write_text(canonical([dict(project=p,request=r) for p,r in bindings]))
        steps=[]
        for expected in (ctrl[0].task_id,ctrl[2].task_id,ctrl[1].task_id):
            out=subprocess.run([sys.executable,"-B","-m","tests.test_m03_authorized_schedule",
                                "--wake",str(self.root),"1"],cwd=HERE,start_new_session=True,
                               stdin=subprocess.DEVNULL,capture_output=True,timeout=25,text=True,check=True)
            out=json.loads(out.stdout)
            self.assertEqual((out["verified"],out["wake"],out["phase"]),(1,1,"EXITED"))
            steps.append(out["pid"])
            with Store(self.path,self.fixtures) as store:
                self.assertEqual(lease_ids(store)[-1],expected)
                if len(steps)==1:
                    first=ctrl[0].read_result(store,read_a)
                    self.assertEqual(row(store,ctrl[2].task_id)["attempts"],0)
                elif len(steps)==2:
                    self.assertEqual(row(store,ctrl[1].task_id)["attempts"],0)
                    self.assertEqual(ctrl[0].read_result(store,read_a),first)
                    second=ctrl[2].read_result(store,read_b)
        self.assertEqual(len(set(steps)),3)
        with Store(self.path,self.fixtures) as store:
            self.assertEqual(lease_ids(store),[ctrl[0].task_id,ctrl[2].task_id,ctrl[1].task_id])
            self.assertEqual(ctrl[2].read_result(store,read_b),second)
            self.assertEqual([row(store,c.task_id)["attempts"] for c in ctrl],[1,1,1])
        return dict(schema="JARVIS-M03-AUTHORIZED-SCHEDULE-RESTART-DEV/1",scope="SYNTHETIC_GIT_ONLY",
                    store_count=1,distinct_exited_workers=3,document_project_order=[A,B,A],
                    first_two_lexical_ids_belong_to=A,leases=3,readback_changed=False,
                    first_readback_sha256=first["receipt_sha256"],
                    second_readback_sha256=second["receipt_sha256"],live_service=False)

    def test_round_robin_survives_three_fresh_worker_processes(self):
        self.restart_turn_proof()

    def test_project_stop_does_not_preflight_stopped_order_or_starve_peer(self):
        with Store(self.path,self.fixtures) as store:
            a,req,_=self.submit(store,A,"request-a")
            b,_,_=self.submit(store,B,"request-b")
            store.stop(A)
            def unexpected(*_):
                self.fail("STOP project entered metadata or reader")
            stopped=controller(self.root,A,req,size_filter=unexpected)
            stopped._reader_factory=unexpected
            self.assertEqual(self.walk(store,stopped,b)["task_id"],b.task_id)
            self.assertEqual(row(store,a.task_id),dict(status="PENDING",attempts=0,generation=0,reason=None))
            store.stop(A,False)
            self.assertEqual(self.walk(store,a,b)["task_id"],a.task_id)
            self.assertEqual(self.walk(store,b,a)["status"],"IDLE_NO_ADMISSIBLE_WORK")
            self.assertEqual(lease_ids(store),[b.task_id,a.task_id])

    def test_expired_lease_quarantined_once_and_peer_finishes_same_wake(self):
        with Store(self.path,self.fixtures) as store:
            a,req,_=self.submit(store,A,"request-a")
            b,_,_=self.submit(store,B,"request-b")
            lease=store.claim(LEASE_OWNER,allowed_projects=(A,),_authorized_documents=a)
            self.assertEqual(lease["id"],a.task_id)
            def unexpected(*_):
                self.fail("expired lease touched metadata or contents")
            old=controller(self.root,A,req,size_filter=unexpected)
            old._reader_factory=unexpected
            with patch.object(time,"time",return_value=lease["lease_until"]+0.001):
                self.assertEqual(self.walk(store,old,b)["task_id"],b.task_id)
                self.assertEqual(self.walk(store,old,b)["status"],"IDLE_NO_ADMISSIBLE_WORK")
            self.assertEqual(row(store,a.task_id),dict(status="BLOCK",attempts=1,generation=2,
                                                      reason="DOCUMENT_LEASE_EXPIRED_NO_REPLAY"))
            self.assertEqual(lease_ids(store),[a.task_id,b.task_id])
            self.assertEqual([r["task_id"] for r in store.status()["receipts"]],[b.task_id])

    def test_stop_resume_after_real_verification_never_replays_even_with_peer_queued(self):
        with Store(self.path,self.fixtures) as store:
            prior,previous,_=self.submit(store,A,"already-verified")
            self.assertEqual(self.walk(store,prior)["status"],"DONE_VERIFIED")
            read=self.wire("read",A,previous)
            before=prior.read_result(store,read)
            interrupted,_,_=self.submit(store,A,"active-when-stopped")
            peer,b_request,_=self.submit(store,B,"peer")
            # Prime B's previous project turn so the next native rank is A.
            prior_b,_,_=self.submit(store,B,"prior-beta-turn")
            self.assertEqual(self.walk(store,prior_b)["status"],"DONE_VERIFIED")
            original=interrupted._reader_factory
            class StoppedAfterRead:
                def __init__(self, adapter):
                    self.inner=adapter
                def read(self, *args):
                    return self.inner.read(*args)
                def verify(self, *args):
                    verified=self.inner.verify(*args)
                    with Store(self_root.path,self_root.fixtures) as other:
                        other.stop(A)
                        other.stop(A,False)
                    return verified
            self_root=self
            interrupted._reader_factory=lambda q,r: StoppedAfterRead(original(q,r))
            blocked=self.walk(store,peer,interrupted)
            self.assertEqual(blocked,dict(status="BLOCK",task_id=interrupted.task_id,
                                         reason="STOP_EFFECT_OUTCOME_UNKNOWN"))
            done=self.walk(store,peer,interrupted)
            self.assertEqual(done["task_id"],peer.task_id)
            self.assertEqual(done["status"],"DONE_VERIFIED")
            self.assertEqual(prior.read_result(store,read),before)
            self.assertEqual(
                peer.read_result(store,self.wire("read",B,b_request))["status"],
                "VERIFIED_DOCUMENT_RESULT_AVAILABLE")
            self.assertEqual(self.walk(store,peer,interrupted)["status"],"IDLE_NO_ADMISSIBLE_WORK")
            self.assertEqual(lease_ids(store),[prior.task_id,prior_b.task_id,interrupted.task_id,peer.task_id])
            self.assertTrue(all(r["task_id"]!=interrupted.task_id for r in store.status()["receipts"]))

    def test_foreign_db_configuration_is_rejected_before_selected_scope(self):
        with Store(self.path,self.fixtures) as store:
            a,_,_=self.submit(store,A,"request-a")
            b,req,_=self.submit(store,B,"request-b")
            foreign_dir=self.root/"foreign"
            foreign_dir.mkdir(mode=0o700)
            with Store(foreign_dir/"native.db", self.fixtures, create=True):
                pass
            foreign_info=(foreign_dir/"native.db").stat()
            foreign=AuthorizedDocuments(project=B,request=req,audience=AUDIENCE,
                db_path=foreign_dir/"native.db",db_identity=(foreign_info.st_dev,foreign_info.st_ino),
                service_uid=os.geteuid(),trusted_owner_verify=make_verifier(self.root/(B+".owner.pub")),
                trusted_recipient_verify=make_verifier(self.root/(B+".recipient.pub")),
                reader_factory=lambda *_: self.fail("foreign DB reached the adapter"))
            with self.assertRaisesRegex(Refusal,"DOCUMENT_STORE_IDENTITY_MISMATCH"):
                self.walk(store,a,foreign)
            self.assertEqual(lease_ids(store),[])
            self.assertEqual(row(store,b.task_id)["status"],"PENDING")

    def test_other_audience_cannot_claim_or_reap_then_real_owner_continues(self):
        with Store(self.path,self.fixtures) as store:
            a,req,_=self.submit(store,A,"request-a")
            b,_,_=self.submit(store,B,"request-b")
            def unexpected(*_):
                self.fail("wrong audience touched metadata or contents")
            foreign=controller(self.root,A,req,audience="fixture-other-audience",size_filter=unexpected)
            foreign._reader_factory=unexpected
            self.assertEqual(self.walk(store,foreign,b)["task_id"],b.task_id)
            self.assertEqual(row(store,a.task_id)["attempts"],0)
            lease=store.claim(LEASE_OWNER,allowed_projects=(A,),_authorized_documents=a)
            with patch.object(time,"time",return_value=lease["lease_until"]+0.001):
                self.assertEqual(self.walk(store,foreign,b)["status"],"IDLE_NO_ADMISSIBLE_WORK")
                self.assertEqual(row(store,a.task_id)["status"],"LEASED")
                self.walk(store,a,b)
            self.assertEqual(row(store,a.task_id)["reason"],"DOCUMENT_LEASE_EXPIRED_NO_REPLAY")
            self.assertEqual(lease_ids(store),[b.task_id,a.task_id])

    def test_fair_compare_and_claim_after_concurrent_project_turn(self):
        self._changed_turn(bad_size=False)

    def test_size_refusal_does_not_block_stale_head_before_other_project(self):
        self._changed_turn(bad_size=True)

    def _changed_turn(self, *, bad_size):
        with Store(self.path,self.fixtures) as store:
            a,self_a,_=self.submit(store,A,"request-a")
            b,self_b,_=self.submit(store,B,"request-b")
            first, req, second = (a,self_a,b) if a.task_id<b.task_id else (b,self_b,a)
            mark=first.project
            other,_,_=self.submit(store,mark,"independent-turn")
            progressed=[]
            def simultaneous_turn(path, oid, n):
                if not progressed:
                    self.assertFalse(store.db.in_transaction)
                    with Store(self.path,self.fixtures) as peer:
                        progressed.append(supervisor(peer).cycle(authorized_documents=other)["execution"]["task_id"])
                return n if not bad_size else 524289
            changing=controller(self.root,mark,req,size_filter=simultaneous_turn)
            self.assertEqual(self.walk(store,changing,second)["task_id"],second.task_id)
            self.assertEqual(progressed,[other.task_id])
            self.assertEqual(row(store,first.task_id)["status"],"PENDING")
            result=self.walk(store,changing,second)
            self.assertEqual(result["task_id"],first.task_id)
            if bad_size:
                self.assertEqual(result["reason"],"DOCUMENT_FILE_SIZE_EXCEEDS_POLICY_BEFORE_CLAIM")
                self.assertEqual(row(store,first.task_id)["attempts"],0)
                self.assertEqual(lease_ids(store),[other.task_id,second.task_id])
            else:
                self.assertEqual(result["status"],"DONE_VERIFIED")
                self.assertEqual(lease_ids(store),[other.task_id,second.task_id,first.task_id])

    def test_global_stop_never_prefights_and_injected_approval_refused(self):
        with Store(self.path,self.fixtures) as store:
            a,req,wire=self.submit(store,A,"request-a")
            def unexpected(*_):
                self.fail("global STOP entered metadata or contents")
            ctrl=controller(self.root,A,req,size_filter=unexpected)
            ctrl._reader_factory=unexpected
            store.stop()
            self.assertEqual(self.walk(store,ctrl)["status"],"STOP")
            self.assertEqual(row(store,a.task_id)["attempts"],0)
            schedule=AuthorizedDocumentSchedule((ctrl,))
            with self.assertRaisesRegex(Refusal,"DOCUMENT_ROUTE_CONFLICT"):
                supervisor(store).cycle(authorized_documents=schedule,owner_approval=wire)
            with self.assertRaisesRegex(Refusal,"DOCUMENT_SCHEDULE_CONFIG_INVALID"):
                AuthorizedDocumentSchedule((a,ctrl))
            self.assertEqual(lease_ids(store),[])

    def test_independent_ordinary_work_continues_but_cannot_claim_docs(self):
        with Store(self.path,self.fixtures) as store:
            a,_,_=self.submit(store,A,"request-a")
            self.assertIsNone(store.claim("ordinary"))
            raw=b"synthetic ordinary work\n"
            ordinary=store.submit(B,"sha256","a.txt",digest(raw),digest(raw))
            store.stop(A)
            self.assertEqual(self.walk(store,a)["task_id"],ordinary["task_id"])
            self.assertEqual(row(store,a.task_id)["attempts"],0)


if __name__=="__main__":
    if len(sys.argv) in (3,4) and sys.argv[1]=="--wake":
        _wake(Path(sys.argv[2]), int(sys.argv[3]) if len(sys.argv)==4 else 8)
    elif sys.argv[1:] in (["--receipt"],["--restart-receipt"]):
        case=AuthorizedDocumentScheduleTest()
        try:
            case.setUp()
            proof=(case.restart_turn_proof if sys.argv[1]=="--restart-receipt" else case.detached_fair_proof)
            print(canonical(proof()))
        finally:
            case.doCleanups()
    else:
        unittest.main()
