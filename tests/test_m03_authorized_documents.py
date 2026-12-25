"""Exact DEV path: owner key -> native Store -> detached daemon -> verified recipient."""
from copy import deepcopy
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
    AuthorizedDocuments, DocumentSizePolicy, DOMAIN, LEASE_OWNER, L06_PLAN_SHA256, OP, build_request,
    request_from_pinned_plan,
)
from jarvis.core import Refusal, Store, canonical, digest
from jarvis.daemon import serve
from jarvis.supervisor import Supervisor

PROJECT = "JARVIS"
AUDIENCE = "jarvis-document-dev:worker-1"
OWNER = "fixture-owner"
RECIPIENT = "fixture-recipient"
REPO = "fixture/jarvis-documents"
HERE = Path(__file__).resolve().parents[1]
GIT = "/usr/bin/git"
SSL = "/usr/bin/openssl"
L06_SIZES = [9306,9702,661023,13688,1219,559,565]
L06_QUERY_COUNTS = [2,2,2,2,4,3,4]
L06_LITERAL_FIXTURE = ["alpha", "gamma", "beta", "delta"]


def _command(argv, cwd=None):
    return subprocess.check_output(argv, cwd=cwd, stdin=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=12)


def source(root, *, representative=False):
    root.mkdir()
    def git(*args):
        return _command([GIT, "-C", str(root), *args])
    git("init", "--quiet")
    files = []
    for i in range(7):
        name = f"doc/{i}.txt"
        raw = f"fixture {i}\nalpha alpha\nbeta\n".encode()
        terms = ["alpha", "gamma"]
        if representative:
            target = L06_SIZES[i]
            raw += b"z" * (target - len(raw) - 1) + bytes([10])
            terms = L06_LITERAL_FIXTURE[:L06_QUERY_COUNTS[i]]
        path = root / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(raw)
        git("add", name)
        files.append(dict(path=name, blob_oid=git("hash-object", name).decode().strip(),
                          sha256=digest(raw), terms=terms))
    git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
        "commit", "--quiet", "-m", "seven synthetic files")
    commit = git("rev-parse", "HEAD").decode().strip()
    # Optional different HEAD/post-pin object. The first valid read must use the
    # earlier mapping; a blob present at the newer commit is not enough.
    later = b"a file from a different commit\n"
    (root / files[0]["path"]).write_bytes(later)
    git("add", files[0]["path"])
    git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
        "commit", "--quiet", "-m", "different HEAD")
    head = git("rev-parse", "HEAD").decode().strip()
    later_oid = git("rev-parse", "HEAD:"+files[0]["path"]).decode().strip()
    request = build_request(project=PROJECT, owner=OWNER, repository=REPO, commit=commit,
                            recipient=RECIPIENT, files=files)
    return request, head, later_oid, digest(later)


def setup_key(private_dir, public_path, name):
    key = private_dir / (name+".pem")
    _command([SSL, "genpkey", "-algorithm", "Ed25519", "-out", str(key)])
    key.chmod(0o600)
    _command([SSL, "pkey", "-in", str(key), "-pubout", "-out", str(public_path)])
    public_path.chmod(0o644)
    return key


def claims(action, request):
    now = int(time.time())
    c = dict(action=action, audience=AUDIENCE, principal=OWNER if action == "admit" else RECIPIENT,
             project=PROJECT, issued_at=now, expires_at=now+120)
    if action == "admit":
        c["request"] = deepcopy(request)
    else:
        c["task_id"] = request["task_id"]
    return c


def signed(private, c):
    with tempfile.TemporaryDirectory(prefix="m03-test-signer-") as directory:
        message = Path(directory) / "claims"
        message.write_bytes(DOMAIN + canonical(c).encode())
        sig = _command([SSL, "pkeyutl", "-sign", "-rawin", "-inkey", str(private), "-in", str(message)])
    return canonical(dict(claims=c, signature=sig.hex())).encode()


def runtime(directory, state, *, factory=None, audience=AUDIENCE):
    bare = bool(state.get("bare"))
    cache = directory / state.get("checkout", "git-bare" if bare else "git")
    limit = state.get("max_file_bytes", 524288)
    rq = state["request"]
    policy = None
    if state.get("scope_sizes"):
        inspect = make_local_git_size_inspector(cache, rq["repository"], rq["commit"], bare=bare)
        policy = DocumentSizePolicy(inspect, max_file_bytes=limit)
    if factory is None:
        def factory(req, is_running):
            return make_local_git_adapter(cache, req["repository"], req["commit"], is_running,
                                          bare=bare, max_file_bytes=limit)
    return AuthorizedDocuments(project=PROJECT, request=rq, audience=audience,
        db_path=directory/"native.db", db_identity=tuple(state["db_identity"]), service_uid=os.geteuid(),
        trusted_owner_verify=make_verifier(directory/"owner.public.pem"),
        trusted_recipient_verify=make_verifier(directory/"recipient.public.pem"), reader_factory=factory,
        size_policy=policy)


def supervisor(store):
    # The configured document route does not use this legacy catalog. An
    # exploding legacy path detects accidental fixture resolution/call.
    class UnusedLegacyCatalog:
        project = "unused-fixtures"
        def snapshot(self):
            raise AssertionError("document route reached a fixture catalog")
    return Supervisor(store, [UnusedLegacyCatalog()])


def child(mode, directory, state):
    ctrl = runtime(directory, state)
    if mode == "submit":
        with Store(directory/"native.db", directory/"fixtures") as store:
            result = ctrl.admit(store, (directory/"owner.approval").read_bytes())
        (directory/"submitted.json").write_text(canonical(result))
        return
    if mode in {"daemon", "daemon-expired"}:
        # No private key, approval file, interactive terminal or owner process
        # available. The only approval is the signed durable native Store event.
        assert not (directory/"owner.approval").exists()
        assert not (directory/"separate-producer").exists()
        assert not sys.stdin.isatty() and not sys.stdout.isatty() and not sys.stderr.isatty()
        def wake():
            return serve(directory/"native.db", directory/"fixtures", 0.1, 2, 1,
                step=lambda store: supervisor(store).cycle(authorized_documents=ctrl))
        if mode == "daemon-expired":
            def no_read(*_):
                raise AssertionError("expired consultation touched Git")
            ctrl._reader_factory=no_read
            ctrl.size_policy=DocumentSizePolicy(no_read)
            with Store(directory/"native.db",directory/"fixtures") as store:
                expires=store.provenance(ctrl.task_id)["envelope"]["claims"]["expires_at"]
            with patch.object(time,"time",return_value=float(expires)):
                result=wake()
        else:
            result=wake()
        (directory/"daemon.json").write_text(canonical(result))
        return
    raise AssertionError(mode)


class AuthorizedDocumentTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="m03-authorized-docs-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.req, self.head, self.later_oid, self.later_sha = source(self.root/"git")
        self.fixtures = self.root/"fixtures"
        self.fixtures.mkdir()
        (self.fixtures/"a.txt").write_bytes(b"fixture\n")
        self.signers = self.root/"separate-producer"
        self.signers.mkdir(mode=0o700)
        self.owner = setup_key(self.signers, self.root/"owner.public.pem", "owner")
        self.receiver = setup_key(self.signers, self.root/"recipient.public.pem", "recipient")
        self.path = self.root/"native.db"
        with Store(self.path,self.fixtures,create=True):
            pass
        db = self.path.stat()
        self.state = {"db_identity": [db.st_dev,db.st_ino], "request": self.req}
        self.ctrl = runtime(self.root,self.state)

    def wire(self, action="admit"):
        return signed(self.owner if action=="admit" else self.receiver,claims(action,self.req))

    def store(self):
        return Store(self.path,self.fixtures)

    def assert_no_credit(self, store):
        snap = store.status()
        self.assertEqual(snap["receipts"], [])
        return snap


    def _detached_readback(self, state, expected_counts, worktree):
        _command([GIT, "-c", "protocol.file.allow=always", "clone", "--bare", "--no-local",
                  str(self.root/worktree), str(self.root/"git-bare")])
        state={**state, "bare": True, "checkout": "git-bare"}
        req=state["request"]
        ctrl=runtime(self.root,state)
        (self.root/"state.json").write_text(canonical(state))
        wire=signed(self.owner,claims("admit",req))
        read=signed(self.receiver,claims("read",req))
        (self.root/"owner.approval").write_bytes(wire)
        def run_child(mode):
            return subprocess.Popen([sys.executable, "-B", str(Path(__file__).resolve()), mode, str(self.root)],
                    cwd=HERE, env={**os.environ,"PYTHONPATH":str(HERE)}, stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
        depositor=run_child("submit")
        out, err=depositor.communicate(timeout=18)
        self.assertEqual(depositor.returncode,0,err.decode())
        self.assertEqual(json.loads((self.root/"submitted.json").read_text())["status"],"PENDING")
        # Detached worker starts after owner process/key/input file are gone.
        shutil.rmtree(self.signers)
        (self.root/"owner.approval").unlink()
        worker=run_child("daemon")
        out, err=worker.communicate(timeout=22)
        self.assertEqual(worker.returncode,0,err.decode())
        self.assertNotEqual(depositor.pid,worker.pid)
        daemon=json.loads((self.root/"daemon.json").read_text())
        self.assertEqual(daemon["verified"],1)
        self.assertEqual(daemon["blocked"],0)
        with self.store() as store:

            native_row=store.db.execute("SELECT generation,evidence FROM receipts WHERE task_id=?", (req["task_id"],)).fetchone()
            expected_sha=json.loads(native_row["evidence"])["receipt_sha256"]
            response=ctrl.read_result(store,read)
            self.assertEqual(response["task_id"],req["task_id"])
            self.assertEqual(response["receipt_sha256"],expected_sha)
            counts=response["result"]
            self.assertEqual({k: counts[k] for k in ("documents","queries","matched_terms","distinct_matched_lines","total_occurrences")},
                     expected_counts)
            public=canonical(response)
            for needle in (OWNER, RECIPIENT, REPO, "lease_id", "signature", req["commit"],
                           *(f["path"] for f in req["files"]),
                           *(q for f in req["files"] for q in f["terms"])):
                self.assertNotIn(needle,json.dumps(response["result"],ensure_ascii=False))
                self.assertNotIn(needle,public)
            self.assertEqual(ctrl.admit(store,wire)["status"],"NO_CHANGE_REQUIRED")
            self.assertEqual(supervisor(store).cycle(authorized_documents=ctrl)["execution"]["status"],"IDLE_NO_ADMISSIBLE_WORK")
            full=store.status()
            self.assertEqual(len(full["tasks"]),1)
            self.assertEqual(len(full["receipts"]),1)
            self.assertEqual(full["tasks"][0]["attempts"],1)
            evidence=json.loads(full["receipts"][0]["evidence"])
            self.assertEqual(evidence["receipt_sha256"],response["receipt_sha256"])
            self.assertEqual(evidence["lease"]["attempt_count"],1)
            self.assertEqual(evidence["lease"]["generation"],native_row["generation"])
            self.assertEqual(len([v for v in store.db.execute("SELECT kind FROM events") if v["kind"]=="LEASED"]),1)
            self.synthetic_proof=dict(scope="SYNTHETIC_DETACHED_LITERALS_ONLY",
               policy="authorized-7-literal-files-v1", project=PROJECT, task_id=req["task_id"],
               attempt=evidence["lease"]["attempt_count"], generation=native_row["generation"],
               receipt_sha256=expected_sha, response=response)

    def test_auth_admission_persists_detached_worker_and_signed_private_readback(self):
        self._detached_readback(self.state,
            {"documents":7,"queries":14,"matched_terms":7,"distinct_matched_lines":7,"total_occurrences":14},"git")

    def _l06(self, **kw):
        request, _, _, _=source(self.root/"l06-git",representative=True)
        return {**self.state, "request": request, "checkout":"l06-git", "scope_sizes":True,
                "max_file_bytes":max(L06_SIZES), **kw}

    def test_l06_representative_signed_detached_19_queries(self):
        from dev.m04.l06_representative_fixture import make_request, oracle_counts
        parent=self.root/"m04-stock"
        parent.mkdir()
        repo, original, synthetic=make_request(parent,owner=OWNER,recipient=RECIPIENT,repository=REPO)
        req=build_request(project=PROJECT, **{k:v for k,v in original.items() if k!="task_id"})
        plan_path=HERE/"dev/m04/plans/L06-capture-f4c015a.json"
        plan=request_from_pinned_plan(plan_path.read_bytes(),expected_sha256=L06_PLAN_SHA256,
                                    project=PROJECT,owner=OWNER,recipient=RECIPIENT)
        self.assertEqual([(i["path"],i["terms"]) for i in req["files"]],
                         [(i["path"],i["terms"]) for i in plan["files"]])
        self.assertNotEqual(req["commit"],plan["commit"])
        self.assertTrue(all(i["blob_oid"]!=j["blob_oid"] for i,j in zip(req["files"],plan["files"],strict=True)))
        checkout=str(repo.relative_to(self.root))
        state={**self.state,"request":req,"checkout":checkout,"scope_sizes":True,
                              "max_file_bytes":max(L06_SIZES)}
        inspect=make_local_git_size_inspector(repo,REPO,req["commit"])
        self.assertEqual([inspect(f["path"],f["blob_oid"]) for f in req["files"]],L06_SIZES)
        self.assertEqual(sum(L06_SIZES),696062)
        counts=oracle_counts(req,synthetic)
        self.assertEqual(counts,{"documents":7,"queries":19,"matched_terms":2,
                                 "distinct_matched_lines":2,"total_occurrences":2})
        self._detached_readback(state,counts,checkout)
        self.synthetic_proof.update(file_bytes=L06_SIZES,total_source_bytes=sum(L06_SIZES),
                                    queries_by_file=L06_QUERY_COUNTS, owner_process_exited=True,
                                    source="exact_M04_synthetic_generator_and_L06_questions_not_actual_corpus")

    def test_l06_strict_policy_refuses_before_claim_and_rechecks_after_reopen(self):
        state=self._l06()
        req=state["request"]
        strict=runtime(self.root,{**state,"max_file_bytes":524288})
        extended=runtime(self.root,state)
        wire=signed(self.owner,claims("admit",req))
        with self.store() as store:
            with self.assertRaisesRegex(Refusal,"DOCUMENT_FILE_SIZE_EXCEEDS_POLICY_BEFORE_CLAIM"):
                strict.admit(store,wire)
            self.assertEqual(store.status()["tasks"],[])
            self.assertEqual(store.status()["event_count"],0)
            self.assertEqual(extended.admit(store,wire)["status"],"PENDING")
        with self.store() as store:
            block=supervisor(store).cycle(authorized_documents=strict)["execution"]
            self.assertEqual(block["reason"],"DOCUMENT_FILE_SIZE_EXCEEDS_POLICY_BEFORE_CLAIM")
            self.assertEqual(self.assert_no_credit(store)["tasks"][0]["attempts"],0)
            self.assertEqual([v for v in store.db.execute("SELECT kind FROM events WHERE kind='LEASED'")],[])

    def test_l06_metadata_not_a_substitute_for_bound_reader_limit(self):
        state=self._l06()
        req=state["request"]
        # Exact preflight passes. Inject a misconfigured, stricter reader:
        # it must refuse actual read instead of crediting metadata as work.
        def narrow(incoming, running):
            return make_local_git_adapter(self.root/state["checkout"], incoming["repository"],
                                          incoming["commit"], running, max_file_bytes=524288)
        ctrl=runtime(self.root,state,factory=narrow)
        with self.store() as store:
            r=supervisor(store).cycle(authorized_documents=ctrl,
                owner_approval=signed(self.owner,claims("admit",req)))["execution"]
            self.assertEqual(r["reason"],"DOCUMENT_REVIEW_OR_SOURCE_REFUSED")
            self.assertEqual(self.assert_no_credit(store)["tasks"][0]["attempts"],1)

    def _l06_prior_and_interrupt(self, seconds, *, issue_stop=False):
        target=self._l06()
        before_req=self.req
        target_req=target["request"]
        clock=[float(int(time.time()))]
        observed={}
        with patch.object(time, "time", side_effect=lambda: clock[0]):
            c=claims("admit",target_req)
            # Approval remains current at 147 s; the 30 s lease must be the blocker.
            c["expires_at"]=c["issued_at"]+240
            wire=signed(self.owner,c)
            self.read_before=signed(self.receiver,claims("read",before_req))
            with self.store() as store:
                proof=supervisor(store).cycle(authorized_documents=self.ctrl,owner_approval=self.wire())["execution"]
                self.assertEqual(proof["status"],"DONE_VERIFIED")
                previous=store.db.execute("SELECT evidence FROM receipts WHERE task_id=?",(before_req["task_id"],)).fetchone()[0]
                store.submit("independent","line_count","a.txt",1,digest(b"fixture"+bytes([10])))
                def factory(incoming,running):
                    actual=make_local_git_adapter(self.root/target["checkout"],incoming["repository"],
                                incoming["commit"],running,max_file_bytes=max(L06_SIZES))
                    class InterruptAfterVerification:
                        def read(self, req, lease):
                            deadline=store.db.execute("SELECT lease_until FROM tasks WHERE id=?",(lease["task_id"],)).fetchone()[0]
                            observed.update(lease_seconds=deadline-clock[0],binding=deepcopy(lease))
                            return actual.read(req,lease)
                        def verify(self, req, lease, obs):
                            self_outer.assertEqual(observed["binding"],lease)
                            result=actual.verify(req,lease,obs)
                            if issue_stop:
                                with self_outer.store() as revoker:
                                    revoker.stop(PROJECT)
                                    revoker.stop(PROJECT,value=False)
                            clock[0]+=seconds
                            return result
                    return InterruptAfterVerification()
                self_outer=self
                ctrl=runtime(self.root,target,factory=factory)
                terminal=supervisor(store).cycle(authorized_documents=ctrl,owner_approval=wire)["execution"]
                self.assertEqual(observed["lease_seconds"],30)
                self.assertLess(clock[0],c["expires_at"])
                if not issue_stop and seconds < 30:
                    self.assertEqual(terminal["status"],"DONE_VERIFIED")
                else:
                    self.assertEqual(terminal["status"],"BLOCK")
                    self.assertEqual(terminal["reason"],"STOP_EFFECT_OUTCOME_UNKNOWN" if issue_stop
                                     else "DOCUMENT_LEASE_EXPIRED_NO_REPLAY")
                    self.assertIsNone(store.db.execute("SELECT 1 FROM receipts WHERE task_id=?",(target_req["task_id"],)).fetchone())
                clock[0]+=1
                self.assertEqual(ctrl.admit(store,wire)["status"],"NO_CHANGE_REQUIRED")
                independent=supervisor(store).cycle(authorized_documents=ctrl)["execution"]
                self.assertEqual(independent["status"],"DONE_VERIFIED")
                tasks=store.status()["tasks"]
                self.assertEqual({t["id"]:t["project"] for t in tasks}[independent["task_id"]],"independent")
                self.assertEqual(next(t["attempts"] for t in tasks if t["id"]==target_req["task_id"]),1)
                self.assertEqual(store.db.execute("SELECT evidence FROM receipts WHERE task_id=?",(before_req["task_id"],)).fetchone()[0],previous)
                self.assertEqual(len(list(store.db.execute("SELECT 1 FROM events WHERE kind='LEASED' AND task_id=?",(target_req["task_id"],)))),1)

    def test_l06_configured_lease_is_30s_under_controlled_clock(self):
        for seconds in (29.999,30,147):
            # Each subcase has independent signed identities and native Store.
            with self.subTest(seconds=seconds):
                sub=AuthorizedDocumentTest()
                try:
                    sub.setUp()
                    sub._l06_prior_and_interrupt(seconds)
                finally:
                    sub.doCleanups()

    def test_l06_stop_then_resume_revokes_only_current_bail(self):
        self._l06_prior_and_interrupt(1,issue_stop=True)

    def test_no_default_route_forged_principal_or_cross_scope(self):
        good=self.wire()
        original=claims("admit",self.req)
        variants=[]
        for key, value in (("audience","another-worker"),("principal",RECIPIENT),("project","another-project"),
                           ("expires_at",original["issued_at"]),("issued_at",original["issued_at"]+9999)):
            item=deepcopy(original)
            item[key]=value
            variants.append(signed(self.owner,item))
        for key, value in (("commit",self.head),("repository","other/repo"),("recipient",OWNER),
                           ("task_id","f"*64),("owner",RECIPIENT)):
            item=deepcopy(original)
            item["request"][key]=value
            variants.append(signed(self.owner,item))
        for key, value in (("path","doc/elsewhere"),("blob_oid",self.later_oid),
                           ("sha256",self.later_sha),("terms",["new question"])):
            item=deepcopy(original)
            item["request"]["files"][0][key]=value
            variants.append(signed(self.owner,item))
        item=deepcopy(original)
        item["request"]["files"].pop()
        variants.append(signed(self.owner,item))
        variants += [b"{}",b'{"claims": {}, "claims": {}, "signature": "x"}',
                     b" "+good, signed(self.receiver,original)]
        with self.store() as store:
            with self.assertRaisesRegex(Refusal,"DOCUMENT_RUNTIME_NOT_CONFIGURED"):
                supervisor(store).cycle(owner_approval=good)
            with self.assertRaisesRegex(Refusal,"OPERATION_OR_CAPABILITY_NOT_ALLOWLISTED"):
                store.submit(PROJECT, OP, "fake", 0, "0"*64)
            for malformed in variants:
                with self.subTest(wire=digest(malformed)[:8]), self.assertRaises(Refusal):
                    self.ctrl.admit(store,malformed)
            self.assertEqual(self.assert_no_credit(store)["event_count"],0)
            self.assertEqual(store.status()["tasks"],[])

    def test_generic_queue_cannot_claim_bound_document_and_can_process_ordinary_task(self):
        with self.store() as store:
            self.ctrl.admit(store,self.wire())
            self.assertIsNone(store.claim("ordinary",allowed_projects=(PROJECT,)))
            existing=store.submit(PROJECT,"line_count","a.txt",1,digest(b"fixture\n"))
            ordinary=store.run_once()
            self.assertEqual(ordinary["task_id"],existing["task_id"])
            self.assertEqual(ordinary["status"],"DONE_VERIFIED")
            native=supervisor(store).cycle(authorized_documents=self.ctrl)["execution"]
            self.assertEqual(native["task_id"],self.req["task_id"])
            self.assertEqual(native["status"],"DONE_VERIFIED")
            ordinary_again=store.submit(PROJECT,"sha256","a.txt",digest(b"fixture\n"),digest(b"fixture\n"))
            fallback=supervisor(store).cycle(authorized_documents=self.ctrl)["execution"]
            self.assertEqual((fallback["task_id"],fallback["status"]),(ordinary_again["task_id"],"DONE_VERIFIED"))
            self.assertEqual(len(store.status()["receipts"]),3)

    def test_stopped_before_admission_or_before_readback(self):
        with self.store() as store:
            store.stop()
            with self.assertRaisesRegex(Refusal,"GLOBAL_STOP"):
                self.ctrl.admit(store,self.wire())
            self.assertEqual(self.assert_no_credit(store)["tasks"],[])
            store.stop(value=False)
            self.ctrl.admit(store,self.wire())
            store.stop(PROJECT)
            with self.assertRaisesRegex(Refusal,"PROJECT_STOP"):
                self.ctrl.admit(store,self.wire())
            self.assertEqual(supervisor(store).cycle(authorized_documents=self.ctrl)["execution"]["status"],"IDLE_NO_ADMISSIBLE_WORK")
            store.stop(PROJECT,value=False)
            self.assertEqual(supervisor(store).cycle(authorized_documents=self.ctrl)["execution"]["status"],"DONE_VERIFIED")
            correct=self.wire("read")
            wrong=signed(self.owner,claims("read",self.req))
            with self.assertRaisesRegex(Refusal,"DOCUMENT_APPROVAL_REQUIRED"):
                self.ctrl.read_result(store,wrong)
            store.stop(PROJECT)
            with self.assertRaisesRegex(Refusal,"DOCUMENT_RESULT_NOT_AVAILABLE"):
                self.ctrl.read_result(store,correct)

    def test_stop_after_independent_verify_withholds_result_and_no_replay(self):
        with self.store() as store:
            self.ctrl.admit(store,self.wire())
            bindings=[]
            def factory(req,running):
                actual=make_local_git_adapter(self.root/"git",REPO,req["commit"],running)
                class StopAfterVerify:
                    def read(self,req,ls):
                        bindings.append(deepcopy(ls))
                        return actual.read(req,ls)
                    def verify(self,req,ls,obs):
                        bindings.append(deepcopy(ls))
                        result=actual.verify(req,ls,obs)
                        with self_outer.store() as second:
                            second.stop(PROJECT)
                        return result
                return StopAfterVerify()
            self_outer=self
            override=runtime(self.root,self.state,factory=factory)
            result=supervisor(store).cycle(authorized_documents=override)["execution"]
            self.assertEqual(result["status"],"BLOCK")
            self.assertEqual(result["reason"],"STOP_EFFECT_OUTCOME_UNKNOWN")
            self.assertEqual(len(bindings),2)
            self.assertEqual(bindings[0],bindings[1])
            store.stop(PROJECT,value=False)
            self.assertEqual(supervisor(store).cycle(authorized_documents=override)["execution"]["status"],"IDLE_NO_ADMISSIBLE_WORK")
            self.assertEqual(self.assert_no_credit(store)["tasks"][0]["attempts"],1)

    def test_mutated_observation_even_with_recomputed_hash_is_not_verified(self):
        with self.store() as store:
            def factory(req,running):
                actual=make_local_git_adapter(self.root/"git",REPO,req["commit"],running)
                class Altered:
                    def read(self,req,ls):
                        obs=actual.read(req,ls)
                        obs["found"]["total_occurrences"]+=1
                        obs["observation_sha256"]=digest(canonical({k: v for k,v in obs.items() if k!="observation_sha256"}).encode())
                        return obs
                    def verify(self,req,ls,obs):
                        return actual.verify(req,ls,obs)
                return Altered()
            override=runtime(self.root,self.state,factory=factory)
            result=supervisor(store).cycle(authorized_documents=override,owner_approval=self.wire())["execution"]
            self.assertEqual(result["status"],"BLOCK")
            self.assertEqual(self.assert_no_credit(store)["tasks"][0]["attempts"],1)

    def test_blob_from_later_commit_does_not_pass_real_reader(self):
        wrong=deepcopy(self.req)
        wrong["files"][0]["blob_oid"]=self.later_oid
        wrong["files"][0]["sha256"]=self.later_sha
        wrong=build_request(project=PROJECT,**{k:v for k,v in wrong.items() if k!="task_id"})
        override=runtime(self.root,{**self.state,"request":wrong})
        with self.store() as store:
            result=supervisor(store).cycle(authorized_documents=override,
                owner_approval=signed(self.owner,claims("admit",wrong)))["execution"]
            self.assertEqual(result["status"],"BLOCK")
            self.assert_no_credit(store)

    def test_ordinary_finish_cannot_set_document_credit_and_expiry_never_is_replayed(self):
        with self.store() as store:
            self.ctrl.admit(store,self.wire())
            lease=store.claim(LEASE_OWNER,available=("local",),allowed_projects=(PROJECT,),
                              _authorized_documents=self.ctrl)
            self.assertEqual(lease["attempts"],1)
            with self.assertRaisesRegex(Refusal,"AUTHORIZED_DOCUMENT_REVIEW_REQUIRED"):
                store.finish(lease,{"forged":"ordinary"})
        # Force the elapsed-lease boundary locally without delaying the suite.
        with self.store() as store:
            with store.tx():
                store.db.execute("UPDATE tasks SET lease_until=? WHERE id=?", (0,self.req["task_id"]))
            self.assertEqual(store.run_once()["status"],"IDLE_NO_ADMISSIBLE_WORK")
            self.assertEqual(store.status()["tasks"][0]["status"],"LEASED")
            self.assertEqual(supervisor(store).cycle(authorized_documents=self.ctrl)["execution"]["status"],"IDLE_NO_ADMISSIBLE_WORK")
            row=self.assert_no_credit(store)["tasks"][0]
            self.assertEqual((row["status"],row["reason"],row["attempts"]),("BLOCK","DOCUMENT_LEASE_EXPIRED_NO_REPLAY",1))

    def test_injected_authentic_scope_cannot_replay_on_replaced_store(self):
        with self.store() as store:
            self.ctrl.admit(store,self.wire())
            self.assert_no_credit(store)
            store.backup(self.root/"backup.db")
        self.path.rename(self.root/"old.db")
        (self.root/"backup.db").rename(self.path)
        with self.store() as store:
            with self.assertRaisesRegex(Refusal,"DOCUMENT_STORE_IDENTITY_MISMATCH"):
                supervisor(store).cycle(authorized_documents=self.ctrl)
            self.assert_no_credit(store)
            self.assertEqual(store.status()["tasks"][0]["attempts"],0)

    def _no_expired_acquisition(self, store, res):
        self.assertEqual((res["status"],res["reason"]),("BLOCK","DOCUMENT_APPROVAL_EXPIRED_BEFORE_CLAIM"))
        rid=self.req["task_id"]
        row=next(row for row in store.status()["tasks"] if row["id"]==rid)
        self.assertEqual((row["status"],row["attempts"],row["generation"]),("BLOCK",0,0))
        self.assertIsNone(store.db.execute("SELECT 1 FROM events WHERE task_id=? AND kind='LEASED'",(rid,)).fetchone())
        self.assertIsNone(store.db.execute("SELECT 1 FROM receipts WHERE task_id=?",(rid,)).fetchone())

    def test_detached_expired_document_never_claims_but_another_project_finishes(self):
        domain=self.req["task_id"]
        with self.store() as store:
            other=store.submit("independent-project","line_count","a.txt",1,digest(b"fixture\n"))["task_id"]
        (self.root/"state.json").write_text(canonical(self.state))
        (self.root/"owner.approval").write_bytes(self.wire())
        run=lambda mode: subprocess.run([sys.executable,"-B",str(Path(__file__).resolve()),mode,str(self.root)],
                    cwd=HERE,env={**os.environ,"PYTHONPATH":str(HERE)},stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True,timeout=22)
        p=run("submit")
        self.assertEqual(p.returncode,0,p.stderr.decode())
        self.assertEqual(json.loads((self.root/"submitted.json").read_text())["status"],"PENDING")
        shutil.rmtree(self.signers)
        (self.root/"owner.approval").unlink()
        shutil.rmtree(self.root/"git")
        w=run("daemon-expired")
        self.assertEqual(w.returncode,0,w.stderr.decode())
        daemon=json.loads((self.root/"daemon.json").read_text())
        self.assertEqual((daemon["phase"],daemon["verified"],daemon["blocked"]),("EXITED",1,1))
        with self.store() as store:
            tasks={row["id"]:row for row in store.status()["tasks"]}
            doc=tasks[domain]
            self._no_expired_acquisition(store,{"status":doc["status"],"reason":doc["reason"]})
            self.assertEqual((tasks[other]["attempts"],tasks[other]["status"]),(1,"DONE_VERIFIED"))
            self.assertEqual([r["task_id"] for r in store.status()["receipts"]],[other])
            digest_row=store.db.execute("SELECT generation,evidence FROM receipts WHERE task_id=?",(other,)).fetchone()
            ordinary=canonical({"generation":digest_row["generation"],"evidence":json.loads(digest_row["evidence"])})
            receipts=[r["task_id"] for r in store.status()["receipts"]]
        self.preclaim_proof={"scope":"DEV_SYNTHETIC_SEPARATE_ADMISSION_AND_DAEMON",
            "producer_exited_before_worker":True,"producer_keys_removed":True,
            "source_removed_before_wake":True,"clock":"at signed producer expiry",
            "document_status":"BLOCK","document_reason":"DOCUMENT_APPROVAL_EXPIRED_BEFORE_CLAIM",
            "document_generation":0,"document_attempts":0,"document_leases":0,"document_receipts":0,
            "unrelated_task_status":"DONE_VERIFIED","unrelated_task_attempts":1,
            "unrelated_receipts":len(receipts),"unrelated_receipt_sha256":digest(ordinary.encode()),
            "one_existing_store":True,"one_daemon_wake":daemon["wake"],"worker_exit":w.returncode,
            "service_installed":False,"oracle":False,"model":False}

    def test_expired_approval_survives_as_no_credit_without_source_reads(self):
        wire=self.wire()
        deadline=json.loads(wire)["claims"]["expires_at"]
        def unavailable(*_):
            raise AssertionError("an expired approval must not invoke the reader")
        override=runtime(self.root,self.state,factory=unavailable)
        with self.store() as store:
            self.ctrl.admit(store,wire)
            independent=store.submit("independent-project","line_count","a.txt",1,digest(b"fixture\n"))
        # Reopen the native queue after the admission producer has finished.
        with self.store() as store, patch.object(time,"time",return_value=float(deadline)):
            res=supervisor(store).cycle(authorized_documents=override)["execution"]
            self._no_expired_acquisition(store,res)
            other=supervisor(store).cycle(authorized_documents=override)["execution"]
            self.assertEqual((other["task_id"],other["status"]),(independent["task_id"],"DONE_VERIFIED"))
            self.assertEqual(override.admit(store,self.wire())["status"],"NO_CHANGE_REQUIRED")
            self.assertEqual(supervisor(store).cycle(authorized_documents=override)["execution"]["status"],
                             "IDLE_NO_ADMISSIBLE_WORK")
            self._no_expired_acquisition(store,res)

    def test_admission_expired_before_reopened_preflight_never_loads_metadata(self):
        wire=self.wire()
        deadline=json.loads(wire)["claims"]["expires_at"]
        def no_metadata(*_):
            self.fail("expired request touched Git metadata")
        override=runtime(self.root,self.state,factory=lambda *_:self.fail("expired request loaded data"))
        override.size_policy=DocumentSizePolicy(no_metadata)
        with self.store() as store:
            self.ctrl.admit(store,wire)
        with self.store() as store, patch.object(time,"time",return_value=float(deadline)):
            self._no_expired_acquisition(store,supervisor(store).cycle(authorized_documents=override)["execution"])

    def test_expiry_during_preflight_cannot_take_a_lease(self):
        wire=self.wire()
        deadline=json.loads(wire)["claims"]["expires_at"]
        override=runtime(self.root,self.state,factory=lambda *_:self.fail("expired request loaded data"))
        touched=[]
        now=[float(deadline)-1]
        def bounded_metadata(*_):
            touched.append(True)
            if len(touched)==7:
                now[0]=float(deadline)
            return 50
        override.size_policy=DocumentSizePolicy(bounded_metadata)
        with self.store() as store:
            self.ctrl.admit(store,wire)
        with self.store() as store, patch.object(time,"time",side_effect=lambda: now[0]):
            self._no_expired_acquisition(store,supervisor(store).cycle(authorized_documents=override)["execution"])
        self.assertEqual(len(touched),7)

    def test_expiry_on_signature_verification_cannot_start_the_lease(self):
        wire=self.wire()
        deadline=json.loads(wire)["claims"]["expires_at"]
        override=runtime(self.root,self.state,factory=lambda *_:self.fail("expired request loaded data"))
        now=[float(deadline)-1]
        real=override._owner_verify
        called=[]
        def finish_verification(data,sig):
            valid=real(data,sig)
            called.append(valid)
            now[0]=float(deadline)
            return valid
        override._owner_verify=finish_verification
        with self.store() as store:
            self.ctrl.admit(store,wire)
        with self.store() as store, patch.object(time,"time",side_effect=lambda: now[0]):
            self._no_expired_acquisition(store,supervisor(store).cycle(authorized_documents=override)["execution"])
        self.assertEqual(called,[True])

    def test_approval_is_also_live_at_the_native_lease_start_timestamp(self):
        wire=self.wire()
        deadline=json.loads(wire)["claims"]["expires_at"]
        override=runtime(self.root,self.state,factory=lambda *_:self.fail("expired request loaded data"))
        real=override._owner_verify
        dates=[]
        def finish_verification(data,sig):
            valid=real(data,sig)
            self.assertTrue(valid)
            dates.extend([float(deadline)-1,float(deadline)])
            return valid
        def at():
            return dates.pop(0) if dates else float(deadline)-1
        override._owner_verify=finish_verification
        with self.store() as store:
            self.ctrl.admit(store,wire)
        with self.store() as store, patch.object(time,"time",side_effect=at):
            self._no_expired_acquisition(store,supervisor(store).cycle(authorized_documents=override)["execution"])
        self.assertEqual(dates,[])

    def _owner_deadline_while_confirming(self, at_check):
        wire=self.wire()
        deadline=json.loads(wire)["claims"]["expires_at"]
        controller=runtime(self.root,self.state)
        real=controller._owner_verify
        called=[]
        now=[float(deadline)-1]
        sizes=[]
        def finish_verification(data,sig):
            valid=real(data,sig)
            called.append(valid)
            if len(called)==at_check:
                now[0]=float(deadline)
            return valid
        def size_observer(*_):
            sizes.append(True)
            return 50
        controller._owner_verify=finish_verification
        controller.size_policy=DocumentSizePolicy(size_observer)
        with self.store() as store, patch.object(time,"time",side_effect=lambda: now[0]):
            with self.assertRaisesRegex(Refusal,"DOCUMENT_APPROVAL_EXPIRED_OR_INVALID"):
                controller.admit(store,wire)
            self.assertEqual(self.assert_no_credit(store)["tasks"],[])
            self.assertIsNone(store.db.execute("SELECT 1 FROM events WHERE kind IN ('SUBMITTED','LEASED')").fetchone())
        self.assertEqual(called,[True]*at_check)
        self.assertEqual(len(sizes),0 if at_check==1 else 7)

    def test_owner_expired_as_initial_auth_returns_neither_enqueues_nor_checks_metadata(self):
        self._owner_deadline_while_confirming(1)

    def test_owner_expired_as_locked_auth_returns_never_enqueues(self):
        self._owner_deadline_while_confirming(2)

    def test_recipient_expired_on_final_signature_keeps_receipt_but_withholds_delivery(self):
        read=self.wire("read")
        deadline=json.loads(read)["claims"]["expires_at"]
        with self.store() as store:
            result=supervisor(store).cycle(authorized_documents=self.ctrl,owner_approval=self.wire())
            self.assertEqual(result["execution"]["status"],"DONE_VERIFIED")
            genuine=self.ctrl.read_result(store,read)
            before=self.path.read_bytes()
            real=self.ctrl._recipient_verify
            now=[float(deadline)-1]
            calls=[]
            def finish_verification(data,sig):
                valid=real(data,sig)
                calls.append(valid)
                if len(calls)==2:
                    now[0]=float(deadline)
                return valid
            self.ctrl._recipient_verify=finish_verification
            with patch.object(time,"time",side_effect=lambda: now[0]):
                with self.assertRaisesRegex(Refusal,"DOCUMENT_APPROVAL_EXPIRED_OR_INVALID"):
                    self.ctrl.read_result(store,read)
                fresh=self.wire("read")
                self.ctrl._recipient_verify=real
                self.assertEqual(self.ctrl.read_result(store,fresh),genuine)
            self.assertEqual(calls,[True,True])
            self.assertEqual(self.path.read_bytes(),before)

    def test_reopened_result_keeps_its_original_service_audience(self):
        grant = self.wire()
        expiration = json.loads(grant)["claims"]["expires_at"]
        with self.store() as producer:
            self.assertEqual(self.ctrl.admit(producer, grant)["status"], "PENDING")
        with self.store() as worker:
            self.assertEqual(supervisor(worker).cycle(authorized_documents=self.ctrl)["execution"]["status"],
                             "DONE_VERIFIED")
            row = worker.db.execute("SELECT generation,evidence FROM receipts").fetchone()
            expected = json.loads(row["evidence"])["receipt_sha256"]
            self.assertEqual(row["generation"], 1)
        shutil.rmtree(self.root/"git")

        def no_source(*_):
            self.fail("archived receipt opened source or started work")

        base = runtime(self.root, self.state, factory=no_source)
        alternate = runtime(self.root, self.state, factory=no_source, audience="jarvis-document-dev:other")
        before = self.path.read_bytes()
        with patch.object(time, "time", return_value=float(expiration + 1)), self.store() as recipient:
            read = claims("read", self.req)
            alt_read = signed(self.receiver, {**read, "audience": alternate.audience})
            admissible_only_for_alternate = signed(self.owner, {
                **claims("admit", self.req), "audience": alternate.audience})
            with self.assertRaisesRegex(Refusal, "DOCUMENT_APPROVAL_SCOPE_MISMATCH"):
                alternate.read_result(recipient, alt_read)
            with self.assertRaisesRegex(Refusal, "DOCUMENT_APPROVAL_SCOPE_MISMATCH"):
                alternate.admit(recipient, admissible_only_for_alternate)
            same = base.read_result(recipient, signed(self.receiver, read))
            self.assertEqual((same["task_id"], same["receipt_sha256"]), (self.req["task_id"], expected))
            self.assertEqual(base.admit(recipient, self.wire())["status"], "NO_CHANGE_REQUIRED")
            self.assertEqual(recipient.db.execute("SELECT count(*) FROM receipts").fetchone()[0], 1)
            self.assertEqual(recipient.db.execute("SELECT attempts FROM tasks").fetchone()[0], 1)
            self.assertEqual(recipient.db.execute("SELECT count(*) FROM events WHERE kind='LEASED'").fetchone()[0], 1)
        self.assertEqual(self.path.read_bytes(), before)
        self.synthetic_proof = {
            "scope": "SYNTHETIC_HISTORICAL_RECEIPT_ONLY",
            "policy": "authorized-7-literal-files-v1",
            "project": PROJECT, "task_id": same["task_id"],
            "receipt_sha256": same["receipt_sha256"],
            "generation": row["generation"], "attempt_count": 1, "lease_count": 1,
            "original_audience_after_owner_expiry": "SAME_VERIFIED_RECEIPT",
            "other_audience_existing_task": "SCOPE_REFUSED",
            "other_audience_receipt": "SCOPE_REFUSED",
            "same_audience_duplicate": "NO_CHANGE_REQUIRED",
            "source_removed_before_readback": True, "sqlite_unchanged": True,
            "route_opened": False, "oracle": False, "iphone_scope_changed": False,
        }

    def _wake_scope_snapshot(self, store):
        row = store.db.execute("SELECT * FROM tasks WHERE id=?", (self.req["task_id"],)).fetchone()
        events = tuple(map(tuple, store.db.execute(
            "SELECT kind,detail FROM events WHERE task_id=? ORDER BY seq", (self.req["task_id"],))))
        receipts = tuple(map(tuple, store.db.execute(
            "SELECT generation,evidence FROM receipts WHERE task_id=?", (self.req["task_id"],))))
        return dict(row), events, receipts

    def test_other_service_wake_preserves_pending_document_and_can_finish_ordinary_work(self):
        def no_document(*_):
            self.fail("worker from another service touched the document")

        with self.store() as producer:
            self.assertEqual(self.ctrl.admit(producer, self.wire())["status"], "PENDING")
            ordinary = producer.submit("other-project", "line_count", "a.txt", 1, digest(b"fixture\n"))
            before = self._wake_scope_snapshot(producer)

        for use_preflight in (True, False):
            with self.subTest(use_preflight=use_preflight), self.store() as worker:
                other = runtime(self.root, self.state, audience="jarvis-document-dev:other", factory=no_document)
                other.size_policy = DocumentSizePolicy(no_document) if use_preflight else None
                # One of the two wakes runs ordinary work; neither can close
                # the document or call its metadata provider.
                result = supervisor(worker).cycle(authorized_documents=other)["execution"]
                if use_preflight:
                    self.assertEqual((result["status"], result["task_id"]), ("DONE_VERIFIED", ordinary["task_id"]))
                else:
                    self.assertEqual(result["status"], "IDLE_NO_ADMISSIBLE_WORK")
                self.assertEqual(self._wake_scope_snapshot(worker), before)

        with self.store() as worker:
            self.assertEqual(supervisor(worker).cycle(authorized_documents=self.ctrl)["execution"]["status"],
                             "DONE_VERIFIED")
            row, events, receipts = self._wake_scope_snapshot(worker)
            self.assertEqual((row["attempts"], row["generation"], len(receipts)), (1, 1, 1))
            self.assertEqual(sum(kind == "LEASED" for kind, _ in events), 1)
        shutil.rmtree(self.root/"git")
        with self.store() as recipient:
            got = self.ctrl.read_result(recipient, self.wire("read"))
            self.assertEqual(got["receipt_sha256"], json.loads(receipts[0][1])["receipt_sha256"])
        self.synthetic_proof = {
            "task_id": got["task_id"], "receipt_sha256": got["receipt_sha256"],
            "foreign_preflight": "DOCUMENT_UNCHANGED", "foreign_claim": "DOCUMENT_UNCHANGED",
            "ordinary_work": "DONE_VERIFIED", "original_worker": "SAME_DOCUMENT_DONE_VERIFIED",
            "attempts": row["attempts"], "generation": row["generation"], "leases": 1,
        }

    def test_other_service_wake_cannot_close_a_foreign_expired_lease(self):
        def no_document(*_):
            self.fail("expired lease was sent back to the reader")

        with self.store() as producer:
            self.assertEqual(self.ctrl.admit(producer, self.wire())["status"], "PENDING")
            lease = producer.claim(LEASE_OWNER, allowed_projects=(PROJECT,), _authorized_documents=self.ctrl)
            self.assertEqual((lease["status"], lease["attempts"], lease["generation"]), ("LEASED", 1, 1))
            before = self._wake_scope_snapshot(producer)

        other = runtime(self.root, self.state, audience="jarvis-document-dev:other", factory=no_document)
        original = runtime(self.root, self.state, factory=no_document)
        with patch.object(time, "time", return_value=float(lease["lease_until"])+1), self.store() as worker:
            initial = self.path.read_bytes()
            self.assertEqual(other.cycle(worker)["execution"]["status"], "IDLE_NO_ADMISSIBLE_WORK")
            self.assertEqual(self._wake_scope_snapshot(worker), before)
            self.assertEqual(self.path.read_bytes(), initial)
            self.assertEqual(original.cycle(worker)["execution"]["status"], "IDLE_NO_ADMISSIBLE_WORK")
            row, events, receipts = self._wake_scope_snapshot(worker)
            self.assertEqual((row["status"], row["reason"], row["attempts"], row["generation"]),
                ("BLOCK", "DOCUMENT_LEASE_EXPIRED_NO_REPLAY", 1, 2))
            self.assertEqual(sum(kind == "LEASED" for kind, _ in events), 1)
            self.assertEqual(receipts, ())
            self.assertEqual(original.cycle(worker)["execution"]["status"], "IDLE_NO_ADMISSIBLE_WORK")
            self.assertEqual(self._wake_scope_snapshot(worker), (row, events, receipts))
        self.synthetic_proof = {
            "task_id": row["id"], "foreign_reaper": "DOCUMENT_UNCHANGED",
            "original_reaper": "DOCUMENT_LEASE_EXPIRED_NO_REPLAY",
            "attempts": row["attempts"], "generation": row["generation"],
            "leases": 1, "receipts": 0,
        }

    def test_mangled_receipt_or_untrusted_persisted_signature_cannot_read_as_verified(self):
        with self.store() as store:
            self.assertEqual(supervisor(store).cycle(authorized_documents=self.ctrl,owner_approval=self.wire())
                             ["execution"]["status"],"DONE_VERIFIED")
            read=self.wire("read")
            # Clobber just the signed approval, then recompute the structural
            # origin digest: structural DB integrity alone may not grant a read.
            origin=store.provenance(self.req["task_id"])
            origin["envelope"]["signature"]="0"*128
            with store.tx():
                store.db.execute("UPDATE events SET detail=? WHERE task_id=? AND kind='SUBMITTED'",
                    (canonical({"origin":origin,"origin_sha256":digest(canonical(origin).encode())}),self.req["task_id"]))
            with self.assertRaisesRegex(Refusal,"DOCUMENT_APPROVAL_REQUIRED"):
                self.ctrl.read_result(store,read)
            ev=json.loads(store.status()["receipts"][0]["evidence"])
            ev["result"]["matched_terms"]+=1
            with store.tx():
                store.db.execute("UPDATE receipts SET evidence=? WHERE task_id=?",
                    (canonical(ev),self.req["task_id"]))
        with self.assertRaisesRegex(Refusal,"DOCUMENT_RECEIPT_INVARIANT_FAILURE"):
            self.store()

    def test_historical_plan_metadata_is_exact_but_does_not_admit(self):
        exact_path=HERE/"dev/m04/plans/L06-capture-f4c015a.json"
        raw=exact_path.read_bytes()
        rq=request_from_pinned_plan(raw,expected_sha256=L06_PLAN_SHA256,project=PROJECT,
                                    owner=OWNER,recipient=RECIPIENT)
        self.assertEqual(rq["commit"],"f4c015a33d55eaba33e0dae5d721d2738740f29a")
        self.assertEqual(len(rq["files"]),7)
        with self.assertRaisesRegex(Refusal,"DOCUMENT_PLAN_PIN_MISMATCH"):
            request_from_pinned_plan(raw+b" ",expected_sha256=L06_PLAN_SHA256,project=PROJECT,
                                      owner=OWNER,recipient=RECIPIENT)
        with self.store() as store:
            self.assertEqual(store.status()["tasks"],[])


if __name__ == "__main__":
    if len(sys.argv)==3:
        directory=Path(sys.argv[2])
        child(sys.argv[1], directory, json.loads((directory/"state.json").read_text()))
    else:
        unittest.main()
