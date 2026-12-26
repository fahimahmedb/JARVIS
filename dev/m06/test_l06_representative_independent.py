"""Independent recipient/exact-byte test on the composed native DEV candidate."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sqlite3
import unittest

from tests import test_m03_authorized_documents as f
from m06_l06_profile import PROFILE, COUNTS, documents

CAP = 661023


class IndependentRepresentativeTests(f.AuthorizedDocumentTest):
    def own_case(self, profile=PROFILE, *, fault=None, cap=CAP):
        root = self.root / "m06-tail"
        root.mkdir()
        files, content = documents(profile)
        by_slot = {x["path"]:n for n,x in enumerate(files,1)}
        git=lambda *a:f._command([f.GIT,"-C",str(root),*a])
        git("init","-q")
        for name,raw in content.items():
            dest=root/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(raw)
            git("add",name)
        git("-c","user.name=M06 Fixture","-c","user.email=m06@example.invalid","commit","-qm","Entirely invented L06 byte profile")
        pin=git("rev-parse","HEAD").decode("ascii").strip()
        req=f.build_request(project=f.PROJECT,owner=f.OWNER,repository=f.REPO,commit=pin,recipient=f.RECIPIENT,files=files)
        st=dict(self.state,request=req,checkout="m06-tail",scope_sizes=True,max_file_bytes=cap)
        reads=[]
        def factory(rq,running):
            obj=f.make_local_git_adapter(root,rq["repository"],rq["commit"],running,max_file_bytes=cap)
            exact_loader=obj._load
            def measured(path, oid):
                raw=exact_loader(path,oid)
                slot=by_slot[path]
                if slot==3:
                    if fault=="removed": raise FileNotFoundError("synthetic delivery omitted")
                    if fault=="truncated": raw=raw[:-1]
                    if fault=="substitution": raw=raw[:-1]+b"!"
                reads.append((slot,len(raw)))
                return raw
            obj._load=measured
            return obj
        return req, f.runtime(self.root,st,factory=factory), reads

    def sign(self, req, which):
        key = self.owner if which=="admit" else self.receiver
        return f.signed(key,f.claims(which,req))

    def test_exact_profile_and_closed_copy_after_revocation(self):
        req,ctrl,reads=self.own_case()
        submit=self.sign(req,"admit")
        reader=self.sign(req,"read")
        with self.store() as store:
            out=f.supervisor(store).cycle(authorized_documents=ctrl,owner_approval=submit)["execution"]
            self.assertEqual(out["status"],"DONE_VERIFIED")
            public=ctrl.read_result(store,reader)
            self.assertEqual(public["task_id"],req["task_id"])
            self.assertEqual({k:public["result"][k] for k in COUNTS},COUNTS)
            self.assertEqual(reads,[(i,n) for i,(n,_) in enumerate(PROFILE,1)]*2)
            self.assertEqual(sum(n for _,n in reads),1392124)
            st=store.status()
            self.assertEqual(len(st["receipts"]),1)
            rec=json.loads(st["receipts"][0]["evidence"])
            expected=rec["receipt_sha256"]
            self.assertEqual(expected,public["receipt_sha256"])
            self.assertEqual(rec["lease"]["task_id"],req["task_id"])
            self.assertEqual(st["tasks"][0]["attempts"],rec["lease"]["attempt_count"])
            self.assertEqual(st["tasks"][0]["generation"],rec["lease"]["generation"])
        # Take a *closed* copy while original authority is still present.
        for side in ("-wal","-shm","-journal"):
            self.assertFalse(Path(str(self.path)+side).exists())
        old=self.root/"frozen-past.sqlite"
        shutil.copyfile(self.path,old)
        old.chmod(0o600)
        prior_sha=sha256(old.read_bytes()).hexdigest()
        with self.store() as store:
            store.stop(f.PROJECT)
            with self.assertRaisesRegex(f.Refusal,"DOCUMENT_RESULT_NOT_AVAILABLE"):
                ctrl.read_result(store,reader)
        # Historical storage integrity is deliberately separate from current access.
        with closing(sqlite3.connect(old.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0],"ok")
            row=db.execute("SELECT status,attempts,generation FROM tasks WHERE id=?",(req["task_id"],)).fetchone()
            self.assertEqual(row,("DONE_VERIFIED",1,1))
            old_raw=db.execute("SELECT evidence FROM receipts WHERE task_id=?",(req["task_id"],)).fetchone()[0]
            historical=json.loads(old_raw)
            self.assertEqual(historical["receipt_sha256"],expected)
            self.assertEqual(f.digest(f.canonical({k:v for k,v in historical.items() if k!="receipt_sha256"}).encode()),expected)
        with f.Store(old,self.fixtures) as frozen:
            with self.assertRaisesRegex(f.Refusal,"DOCUMENT_STORE_IDENTITY_MISMATCH"):
                ctrl.read_result(frozen,reader)
        self.assertEqual(sha256(old.read_bytes()).hexdigest(),prior_sha)
        with self.store() as store:
            store.stop(f.PROJECT,value=False)
            self.assertEqual(ctrl.admit(store,submit)["status"],"NO_CHANGE_REQUIRED")
            self.assertEqual(f.supervisor(store).cycle(authorized_documents=ctrl)["execution"]["status"],"IDLE_NO_ADMISSIBLE_WORK")
            self.assertEqual(len(store.status()["receipts"]),1)
            self.assertEqual(len(reads),14)
            self.assertEqual(len(list(store.db.execute("SELECT 1 FROM events WHERE kind='LEASED' AND task_id=?",(req["task_id"],)))),1)

    def test_one_byte_above_the_specific_cap_has_no_claim(self):
        oversized=PROFILE[:2]+((CAP+1,PROFILE[2][1]),)+PROFILE[3:]
        req,ctrl,reads=self.own_case(oversized)
        with self.store() as store:
            with self.assertRaisesRegex(f.Refusal,"DOCUMENT_FILE_SIZE_EXCEEDS_POLICY_BEFORE_CLAIM"):
                ctrl.admit(store,self.sign(req,"admit"))
            self.assertEqual(store.status()["tasks"],[])
            self.assertEqual(store.status()["event_count"],0)
            self.assertEqual(reads,[])

    def inject(self,fault):
        req,ctrl,reads=self.own_case(fault=fault)
        with self.store() as store:
            response=f.supervisor(store).cycle(authorized_documents=ctrl,
                      owner_approval=self.sign(req,"admit"))["execution"]
            self.assertEqual((response["status"],response["reason"]),("BLOCK","DOCUMENT_REVIEW_OR_SOURCE_REFUSED"))
            state=self.assert_no_credit(store)
            self.assertEqual(state["tasks"][0]["attempts"],1)
            self.assertEqual(ctrl.admit(store,self.sign(req,"admit"))["status"],"NO_CHANGE_REQUIRED")
            self.assertEqual(f.supervisor(store).cycle(authorized_documents=ctrl)["execution"]["status"],"IDLE_NO_ADMISSIBLE_WORK")
    def test_omitted_at_read(self): self.inject("removed")
    def test_truncated_at_read(self): self.inject("truncated")
    def test_substituted_at_read(self): self.inject("substitution")

if __name__=="__main__":
    suite=unittest.TestSuite(IndependentRepresentativeTests(name) for name in (
       "test_exact_profile_and_closed_copy_after_revocation","test_one_byte_above_the_specific_cap_has_no_claim",
       "test_omitted_at_read","test_truncated_at_read","test_substituted_at_read"))
    raise SystemExit(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())
