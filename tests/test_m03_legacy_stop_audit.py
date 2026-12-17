"""Audit only synthetic, closed Store copies; no lease or production access."""
import hashlib
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from jarvis.core import Store, digest
from tools.m03_legacy_stop_audit import Refused, analyze, canonical, read_closed

LEGACY_BLOB="c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601"


class HistoryAudit(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        home=Path(tmp.name)
        self.root=home/"cache";self.root.mkdir()
        self.path=home/"state.sqlite"

    def submit(self, s, project, name):
        raw=name.encode();(self.root/name).write_bytes(raw)
        pin=digest(raw)
        return s.submit(project,"sha256",name,pin,pin)["task_id"]

    def audit(self):
        raw=read_closed(self.path)
        result=analyze(raw)
        self.assertEqual(self.path.read_bytes(),raw)
        self.assertFalse(result["authority_granted"] or result["automatic_readmission"])
        self.assertEqual(result["external_effect_replayed"],"NOT_ESTABLISHED")
        return result

    @unittest.skipUnless(os.getenv("JARVIS_M03_TEST_LEGACY_CORE"),"legacy object not supplied")
    def test_exact_old_worker_has_erased_marker_but_its_reacquisition_is_visible(self):
        old=Path(os.environ["JARVIS_M03_TEST_LEGACY_CORE"])
        content=old.read_bytes()
        oid=hashlib.sha1(b"blob "+str(len(content)).encode()+b"\x00"+content).hexdigest()
        self.assertEqual(oid,LEGACY_BLOB)
        source='''import importlib.util,sys
from pathlib import Path
old,path,root=map(Path,sys.argv[1:])
spec=importlib.util.spec_from_file_location("past_core",old)
m=importlib.util.module_from_spec(spec);sys.modules[spec.name]=m;spec.loader.exec_module(m)
with m.Store(path,root,create=True) as s:
 name="would-be-private-name.txt"; needle=b"synthetic"
 (root/name).write_bytes(needle)
 pin=m.digest(needle)
 task=s.submit("private_demo","sha256",name,pin,pin)["task_id"]
 assert s.claim("old-first")["id"]==task
 s.stop()
 assert s.status()["tasks"][0]["reason"]=="STOP_REVOKED"
 s.stop(value=False)
 assert s.run_once("old-second")["status"]=="DONE_VERIFIED"
 assert s.status()["tasks"][0]["reason"] is None
'''
        subprocess.run([sys.executable,"-I","-S","-B","-c",source,str(old),str(self.path),str(self.root)],
                       check=True,capture_output=True,timeout=10)
        out=self.audit()
        self.assertEqual(out["status"],"MANUAL_REVIEW_REQUIRED")
        self.assertEqual(out["counts"]["retained_legacy_markers"],0)
        self.assertEqual(out["counts"]["reacquired_after_stop"],1)
        self.assertEqual(out["counts"]["reacquired_now_done"],1)
        self.assertNotIn("would-be-private",canonical(out))
        self.assertNotIn("private_demo",canonical(out))

    def test_modern_quarantine_not_misclassified_as_replay(self):
        with Store(self.path,self.root,create=True) as s:
            task=self.submit(s,"alpha","proof.txt")
            self.assertEqual(s.claim("owner1")["id"],task)
            s.stop();s.stop(value=False)
        out=self.audit()
        self.assertEqual(out["status"],"NO_RETAINED_REPLAY_SIGNAL")
        self.assertEqual(out["counts"]["quarantined_after_stop"],1)
        self.assertEqual(out["counts"]["reacquired_after_stop"],0)
        self.assertEqual(out["history_complete"],"NOT_ATTESTED")

    def test_another_project_stop_does_not_make_retry_suspicious(self):
        with Store(self.path,self.root,create=True) as s:
            a=self.submit(s,"alpha","a.txt")
            self.submit(s,"other","b.txt")
            first=s.claim("alpha_first",now=5,seconds=1,allowed_projects=("alpha",))
            self.assertEqual(first["id"],a)
            s.stop(project="other")
            retry=s.claim("alpha_second",now=7,seconds=1,allowed_projects=("alpha",))
            self.assertEqual((retry["id"],retry["attempts"]),(a,2))
        self.assertEqual(self.audit()["counts"]["reacquired_after_stop"],0)

    def test_lease_expired_before_stop_does_not_cover_a_later_unrelated_retry(self):
        with Store(self.path,self.root,create=True) as s:
            a=self.submit(s,"alpha","a.txt")
            s.claim("first",now=5,seconds=1)
            # Stage the actual expiry transition before STOP without starting
            # another lease, so the historical claim was already closed.
            with s.tx():
                s.db.execute("UPDATE tasks SET status='PENDING',owner=NULL,lease_until=NULL,reason='LEASE_EXPIRED' WHERE id=?",(a,))
                s.event("LEASE_EXPIRED",a,next="PENDING")
            s.stop();s.stop(value=False)
            self.assertEqual(s.claim("second",now=9,seconds=1)["attempts"],2)
        self.assertEqual(self.audit()["counts"]["reacquired_after_stop"],0)

    def test_sidecar_or_invalid_event_refuses_the_snapshot(self):
        with Store(self.path,self.root,create=True) as s:
            s.stop()
        side=Path(str(self.path)+"-wal");side.write_bytes(b"synthetic")
        with self.assertRaisesRegex(Refused,"SIDECAR_PRESENT"):
            read_closed(self.path)
        side.unlink()
        with sqlite3.connect(self.path) as db:
            db.execute("UPDATE events SET detail=? WHERE kind='STOP'",('{"project":null,"project":"alpha"}',))
        with self.assertRaisesRegex(Refused,"DUPLICATE_EVENT_KEY"):
            analyze(read_closed(self.path))


if __name__=="__main__":
    unittest.main()
