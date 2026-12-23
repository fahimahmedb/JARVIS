"""An old STOP marker must never be treated as an ordinary retry on upgrade."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from jarvis.core import Store, Refusal, digest

BLOCK="STOP_EFFECT_OUTCOME_UNKNOWN"
LEGACY_BLOB="c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601"


class UpgradeStop(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.cache=self.root/"fixtures"; self.cache.mkdir()
        self.path=self.root/"state.sqlite"

    def add(self, store, project="alpha", name="first.txt", *, priority=1, cap="local"):
        content=(project+" "+name+" synthetic\n").encode()
        (self.cache/name).write_bytes(content)
        sha=digest(content)
        return store.submit(project,"sha256",name,sha,sha,priority=priority,capability=cap)["task_id"]

    def historical(self, store, project="alpha", name="first.txt", *, stopped=False, cap="local"):
        tid=self.add(store,project,name,priority=60,cap=cap)
        leased=store.claim("legacy-worker",available=(cap,),allowed_projects=(project,))
        self.assertEqual(leased["id"],tid)
        # Exact older persisted shape, with the old lease already revoked.
        # The independent old-to-new executable case below also produces this
        # row using the byte-pinned prior Store instead of SQL.
        with store.tx():
            store.db.execute("UPDATE tasks SET status='PENDING',owner=NULL,lease_until=NULL,"
                             "generation=generation+1,reason='STOP_REVOKED' WHERE id=?",(tid,))
            store.db.execute("UPDATE control SET stopped=? WHERE id=1",(int(stopped),))
            store.event("STOP")
            if not stopped:
                store.event("RESUME")
        return tid,leased

    @staticmethod
    def phase(state, tid):
        row=next(t for t in state["tasks"] if t["id"]==tid)
        return row["status"],row["reason"],row["attempts"],row["generation"]

    def test_explicit_resume_quarantines_then_other_work_finishes(self):
        with Store(self.path,self.cache,create=True) as db:
            prior,lease=self.historical(db,stopped=True)
            next_id=self.add(db,"beta","unstarted.txt")
            before=db.status()
            self.assertEqual(self.phase(before,prior),("PENDING","STOP_REVOKED",1,2))
        with Store(self.path,self.cache) as n:
            self.assertEqual(n.status(),before)  # opening or inspecting does not reconcile
            self.assertEqual(n.run_once()["status"],"STOP")
            self.assertEqual(n.status(),before)
            n.stop(value=False)
            self.assertEqual(self.phase(n.status(),prior),("BLOCK",BLOCK,1,3))
            with self.assertRaisesRegex(Refusal,"STALE_OR_STOPPED_LEASE"):
                n.finish(lease,None)
            self.assertEqual(n.run_once()["task_id"],next_id)
            self.assertEqual(n.run_once()["status"],"IDLE_NO_ADMISSIBLE_WORK")
            self.assertEqual([r["task_id"] for r in n.status()["receipts"]],[next_id])
            n.stop(value=False)
            events=n.db.execute("SELECT kind,detail FROM events WHERE task_id=? ORDER BY seq",(prior,)).fetchall()
            self.assertEqual([r["kind"] for r in events],["SUBMITTED","LEASED","BLOCK"])
            self.assertEqual(json.loads(events[-1]["detail"])["reconciled_marker"],"STOP_REVOKED")
            saved=self.root/"clean-copy.sqlite"; n.backup(saved)
        with Store(saved,self.cache) as restored:
            self.assertEqual(restored.run_once()["status"],"IDLE_NO_ADMISSIBLE_WORK")
            self.assertEqual(self.phase(restored.status(),prior),("BLOCK",BLOCK,1,3))

    def test_older_resume_already_done_is_protected_on_claim(self):
        with Store(self.path,self.cache,create=True) as db:
            a,_=self.historical(db,"alpha","a.txt")
            b,_=self.historical(db,"beta","b.txt")
            independent=self.add(db,"alpha","next.txt")
            scoped=db.claim("only-alpha",allowed_projects=("alpha",))
            self.assertEqual(scoped["id"],independent)
            self.assertEqual(self.phase(db.status(),a),("BLOCK",BLOCK,1,3))
            self.assertEqual(self.phase(db.status(),b),("PENDING","STOP_REVOKED",1,2))
            self.assertIsNone(db.claim("only-beta",allowed_projects=("beta",)))
            self.assertEqual(self.phase(db.status(),b),("BLOCK",BLOCK,1,3))

    def test_other_project_resume_does_not_remove_its_stop(self):
        with Store(self.path,self.cache,create=True) as db:
            a,_=self.historical(db,"alpha","a.txt")
            b,_=self.historical(db,"beta","b.txt")
            db.stop("alpha")
            db.stop("beta",value=False)
            self.assertEqual(self.phase(db.status(),a),("PENDING","STOP_REVOKED",1,2))
            self.assertEqual(self.phase(db.status(),b),("BLOCK",BLOCK,1,3))
            self.assertEqual(db.run_once()["status"],"IDLE_NO_ADMISSIBLE_WORK")
            db.stop("alpha",value=False)
            self.assertEqual(self.phase(db.status(),a),("BLOCK",BLOCK,1,3))

    def test_missing_capability_cannot_park_then_unpark_legacy_stop(self):
        with Store(self.path,self.cache,create=True) as db:
            tid,_=self.historical(db,cap="mac")
            self.assertEqual(db.run_once()["status"],"IDLE_NO_ADMISSIBLE_WORK")
            self.assertEqual(self.phase(db.status(),tid),("BLOCK",BLOCK,1,3))
            self.assertEqual(db.unpark("mac"),0)
            self.assertEqual(db.run_once(available=("local","mac"))["status"],"IDLE_NO_ADMISSIBLE_WORK")

    def test_current_expired_read_only_fixture_and_new_stop_keep_existing_behavior(self):
        with Store(self.path,self.cache,create=True) as db:
            old=self.add(db,"alpha","expiry.txt")
            first=db.claim("worker",now=100,seconds=1)
            retry=db.claim("new-worker",now=102,seconds=1)
            self.assertEqual((retry["id"],retry["attempts"]),(old,2))
            db.stop()
            db.stop(value=False)
            self.assertEqual(self.phase(db.status(),old),("BLOCK",BLOCK,2,3))
            self.assertEqual(db.run_once()["status"],"IDLE_NO_ADMISSIBLE_WORK")

    @unittest.skipUnless(os.getenv("JARVIS_M03_TEST_LEGACY_CORE"),"legacy object not supplied")
    def test_original_engine_upgraded_without_touching_original_snapshot(self):
        old=Path(os.environ["JARVIS_M03_TEST_LEGACY_CORE"])
        content=old.read_bytes()
        oid=hashlib.sha1(b"blob "+str(len(content)).encode()+b"\x00"+content).hexdigest()
        self.assertEqual(oid,LEGACY_BLOB)
        old_db=self.root/"legacy.sqlite"
        source='''import importlib.util,sys
from pathlib import Path
old,path,root=map(Path,sys.argv[1:])
spec=importlib.util.spec_from_file_location("prior_core",old)
m=importlib.util.module_from_spec(spec);sys.modules[spec.name]=m;spec.loader.exec_module(m)
with m.Store(path,root,create=True) as store:
 for name in ("ambiguous.txt","unstarted.txt"):
  data=(name+" fictitious").encode()
  (root/name).write_bytes(data)
  pin=m.digest(data)
  p=store.submit("alpha","sha256",name,pin,pin,priority=60 if name.startswith("ambiguous") else 1)
  if name.startswith("ambiguous"):
   old_id=p["task_id"]
 assert store.claim("legacy-worker")["id"]==old_id
 store.stop()
 assert store.status()["global_stop"] and any(t["reason"]=="STOP_REVOKED" for t in store.status()["tasks"])
 print(old_id)
'''
        r=subprocess.check_output([sys.executable,"-I","-S","-B","-c",source,str(old),str(old_db),str(self.cache)],
                                  text=True,timeout=10)
        tid=r.strip()
        source_before=old_db.read_bytes()
        self.path.write_bytes(source_before)
        with Store(self.path,self.cache) as upgraded:
            self.assertEqual(self.phase(upgraded.status(),tid),("PENDING","STOP_REVOKED",1,2))
            upgraded.stop(value=False)
            run=upgraded.run_once()
            self.assertEqual(run["status"],"DONE_VERIFIED")
            self.assertNotEqual(run["task_id"],tid)
            self.assertEqual(self.phase(upgraded.status(),tid),("BLOCK",BLOCK,1,3))
            self.assertEqual(upgraded.run_once()["status"],"IDLE_NO_ADMISSIBLE_WORK")
        self.assertEqual(old_db.read_bytes(),source_before)


if __name__=="__main__":
    unittest.main()
