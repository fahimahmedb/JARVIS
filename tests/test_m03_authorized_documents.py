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

from dev.m01.document_ed25519 import make_verifier
from dev.m04.git_document_fixture import make_local_git_adapter
from jarvis.authorized_documents import (
    AuthorizedDocuments, DOMAIN, LEASE_OWNER, L06_PLAN_SHA256, OP, build_request,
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


def _command(argv, cwd=None):
    return subprocess.check_output(argv, cwd=cwd, stdin=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=12)


def source(root):
    root.mkdir()
    def git(*args):
        return _command([GIT, "-C", str(root), *args])
    git("init", "--quiet")
    files = []
    for i in range(7):
        name = f"doc/{i}.txt"
        raw = f"fixture {i}\nalpha alpha\nbeta\n".encode()
        path = root / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(raw)
        git("add", name)
        files.append(dict(path=name, blob_oid=git("hash-object", name).decode().strip(),
                          sha256=digest(raw), terms=["alpha", "gamma"]))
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


def runtime(directory, state, *, factory=None):
    if factory is None:
        def factory(req, is_running):
            cache = directory/("git-bare" if state.get("bare") else "git")
            return make_local_git_adapter(cache, req["repository"], req["commit"], is_running,
                                          bare=bool(state.get("bare")))
    return AuthorizedDocuments(project=PROJECT, request=state["request"], audience=AUDIENCE,
        db_path=directory/"native.db", db_identity=tuple(state["db_identity"]), service_uid=os.geteuid(),
        trusted_owner_verify=make_verifier(directory/"owner.public.pem"),
        trusted_recipient_verify=make_verifier(directory/"recipient.public.pem"), reader_factory=factory)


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
    if mode == "daemon":
        # No private key, approval file, interactive terminal or owner process
        # available. The only approval is the signed durable native Store event.
        assert not (directory/"owner.approval").exists()
        assert not sys.stdin.isatty() and not sys.stdout.isatty() and not sys.stderr.isatty()
        result = serve(directory/"native.db", directory/"fixtures", 0.1, 2, 1,
            step=lambda store: supervisor(store).cycle(authorized_documents=ctrl))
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

    def test_auth_admission_persists_detached_worker_and_signed_private_readback(self):
        _command([GIT, "-c", "protocol.file.allow=always", "clone", "--bare", "--no-local",
                  str(self.root/"git"), str(self.root/"git-bare")])
        self.state["bare"]=True
        self.ctrl=runtime(self.root,self.state)
        (self.root/"state.json").write_text(canonical(self.state))
        wire, read = self.wire(), self.wire("read")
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
            response=self.ctrl.read_result(store,read)
            counts=response["result"]
            self.assertEqual({k: counts[k] for k in ("documents","queries","matched_terms","distinct_matched_lines","total_occurrences")},
                     {"documents":7,"queries":14,"matched_terms":7,"distinct_matched_lines":7,"total_occurrences":14})
            public=canonical(response)
            for needle in (OWNER,RECIPIENT,REPO,"alpha","gamma","doc/0.txt","lease_id","signature",self.req["commit"]):
                self.assertNotIn(needle,public)
            self.assertEqual(self.ctrl.admit(store,wire)["status"],"NO_CHANGE_REQUIRED")
            self.assertEqual(supervisor(store).cycle(authorized_documents=self.ctrl)["execution"]["status"],"IDLE_NO_ADMISSIBLE_WORK")
            full=store.status()
            self.assertEqual(len(full["tasks"]),1)
            self.assertEqual(len(full["receipts"]),1)
            self.assertEqual(full["tasks"][0]["attempts"],1)
            self.assertEqual(json.loads(full["receipts"][0]["evidence"])["receipt_sha256"],response["receipt_sha256"])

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

    def test_expired_approval_survives_as_no_credit_without_source_reads(self):
        wire=self.wire()
        with self.store() as store:
            self.ctrl.admit(store,wire)
            # Controlled fixture clock advances after signing, before daemon wake.
            # time.time is shared by the queue and its scope reader intentionally.
            from unittest.mock import patch
            from jarvis import authorized_documents as auth
            def unavailable(*_):
                raise AssertionError("an expired approval must not invoke the reader")
            override=runtime(self.root,self.state,factory=unavailable)
            with patch.object(auth.time,"time",return_value=time.time()+180):
                res=supervisor(store).cycle(authorized_documents=override)["execution"]
            self.assertEqual(res["reason"],"DOCUMENT_APPROVAL_EXPIRED_BEFORE_FINISH")
            self.assert_no_credit(store)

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
