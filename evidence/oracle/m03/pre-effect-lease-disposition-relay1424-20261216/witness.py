"""Synthetic only. Trusted caller retains the original claim. No native effects."""
import sqlite3
import time
import unittest
from unittest.mock import patch
from jarvis.core import Store, Refusal, observe
from jarvis.memory import DocumentGrant
from jarvis.supervisor import Supervisor, stage
from maintained_fixture import SupervisorTests

def dispose_pre_effect(store, lease):
    """Candidate witness, not public API; only before any effect is attempted."""
    with store.tx():
        row = store._active(lease, time.time())
        if row["project"] != lease["project"]:
            raise Refusal("M03_SCOPE_GRANT_MISMATCH")
        return store._terminal(row, "BLOCK", "DOCUMENT_SCOPE_PRE_EFFECT_REFUSED")

class DispositionTests(SupervisorTests):
    def row(self, lease):
        return next(t for t in self.store.status()["tasks"] if t["id"] == lease["id"])

    def acquire(self, *, origin=True):
        memory, _, specs = self.create("alpha", two=False)
        sup = Supervisor(self.store, [memory])
        if origin:
            self.assertEqual(sup.admit_next()["status"], "ADMITTED")
        else:
            spec = dict(specs[0])
            spec["name"] = stage(self.cache, memory.snapshot().tasks[0])
            self.store.submit("alpha", **spec)
        lease = self.store.claim("scope-worker", seconds=60)
        self.assertIsNotNone(lease)
        return sup, lease

    def test_disposition_legacy_wrapper_loses_lease_on_reader_refusal(self):
        memory, _, _ = self.create("alpha", two=False)
        sup = Supervisor(self.store, [memory])
        self.assertEqual(sup.admit_next()["status"], "ADMITTED")
        snap = memory.snapshot()
        source = snap.tasks[0]
        grant = DocumentGrant("alpha", snap.commit, ((source.spec["name"], source.blob),))
        with patch.object(sqlite3, "threadsafety", 1):
            with self.assertRaisesRegex(Refusal, "LEASE_SCOPE_SQLITE_THREAD_MODE"):
                sup.claim_document_scope(grant)
        state = self.store.status()
        self.assertEqual(len(state["tasks"]), 1)
        self.assertEqual(state["tasks"][0]["status"], "LEASED")
        self.assertEqual(state["tasks"][0]["attempts"], 1)
        self.assertEqual(state["receipts"], [])

    def test_disposition_pre_effect_failure_blocks_original_without_observe(self):
        sup, lease = self.acquire(origin=False)
        with self.assertRaisesRegex(Refusal, "DOCUMENT_LEASE_ORIGIN_UNAVAILABLE"):
            sup.document_scope_for_lease(lease)
        before = self.store.status()
        with patch.object(self.store, "claim", side_effect=AssertionError("second claim")), patch("jarvis.core.observe", side_effect=AssertionError("observe")), patch.object(self.store, "finish", side_effect=AssertionError("finish")):
            result = dispose_pre_effect(self.store, lease)
        self.assertEqual(result, {"status":"BLOCK", "task_id":lease["id"], "reason":"DOCUMENT_SCOPE_PRE_EFFECT_REFUSED"})
        after = self.store.status()
        self.assertEqual(after["event_count"], before["event_count"] + 1)
        self.assertEqual(after["receipts"], [])
        row = self.row(lease)
        self.assertEqual((row["status"],row["owner"],row["lease_until"],row["generation"],row["attempts"]), ("BLOCK",None,None,lease["generation"],1))
        with self.assertRaisesRegex(Refusal, "STALE_OR_STOPPED_LEASE"):
            dispose_pre_effect(self.store, lease)

    def test_disposition_independent_project_progress_and_reopen(self):
        sup, lease = self.acquire()
        with patch.object(sqlite3,"threadsafety",1):
            with self.assertRaisesRegex(Refusal,"LEASE_SCOPE_SQLITE_THREAD_MODE"):
                sup.document_scope_for_lease(lease)
        dispose_pre_effect(self.store,lease)
        self.store.submit("beta","line_count",lease["input"],2,lease["source_sha"])
        second=self.store.claim("other-worker",seconds=60,allowed_projects=("beta",))
        self.assertEqual(second["project"],"beta")
        self.assertEqual(self.store.finish(second,observe(self.cache,second["op"],second["input"]))["status"],"DONE_VERIFIED")
        expected=self.store.status()
        self.store.close()
        self.store=Store(self.db,self.cache)
        self.assertEqual(self.store.status(),expected)
        self.assertEqual(self.row(lease)["reason"],"DOCUMENT_SCOPE_PRE_EFFECT_REFUSED")
        self.assertIsNone(self.store.claim("other-worker",allowed_projects=("alpha",)))

    def test_disposition_wrong_identity_no_mutation(self):
        _,lease=self.acquire()
        before=self.store.status()
        for bad in (dict(lease, owner="other-worker"),dict(lease,generation=lease["generation"]+1),dict(lease,project="beta")):
            with self.assertRaises(Refusal):
                dispose_pre_effect(self.store,bad)
            self.assertEqual(self.store.status(),before)

    def test_disposition_fixture_stop_quarantine_not_overwritten(self):
        sup,lease=self.acquire()
        grant,claim=sup.document_scope_for_lease(lease)
        self.assertTrue(claim[1]())
        self.store.stop("alpha")
        before=self.store.status()
        self.assertFalse(claim[1]())
        self.assertEqual(self.row(lease)["reason"],"STOP_EFFECT_OUTCOME_UNKNOWN")
        with self.assertRaisesRegex(Refusal,"STALE_OR_STOPPED_LEASE"):
            dispose_pre_effect(self.store,lease)
        self.assertEqual(self.store.status(),before)

    def test_disposition_expired_not_retried_or_declared_blocked(self):
        memory,_,_=self.create("alpha",two=False)
        self.assertEqual(Supervisor(self.store,[memory]).admit_next()["status"],"ADMITTED")
        lease=self.store.claim("scope-worker",seconds=1,now=time.time()-5)
        before=self.store.status()
        with self.assertRaisesRegex(Refusal,"STALE_OR_STOPPED_LEASE"):
            dispose_pre_effect(self.store,lease)
        self.assertEqual(self.store.status(),before)

    def test_disposition_busy_no_false_terminal(self):
        _,lease=self.acquire()
        before=self.store.status()
        other=sqlite3.connect(self.db,timeout=0,isolation_level=None)
        try:
            self.store.db.execute("PRAGMA busy_timeout=0")
            other.execute("BEGIN IMMEDIATE")
            with self.assertRaises(sqlite3.OperationalError):
                dispose_pre_effect(self.store,lease)
        finally:
            other.rollback()
            other.close()
        self.assertEqual(self.store.status(),before)

if __name__=="__main__":
    names=[n for n in dir(DispositionTests) if n.startswith("test_disposition_")]
    assert len(names)==7
    suite=unittest.TestSuite(DispositionTests(n) for n in names)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() and result.testsRun==7 and not result.skipped else 1)
