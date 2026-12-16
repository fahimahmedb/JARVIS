"""Evidence-only synthetic candidate; never import into native runtime."""
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from jarvis.core import Store, Refusal
from jarvis.supervisor import Supervisor
from test_supervisor import SupervisorTests as Fixture

class ReconciliationTests(Fixture):
    def test_reconciled_thread_single_claim(self):
        memory,_,_=self.create("alpha",two=False)
        sup=Supervisor(self.store,[memory])
        seen=[]
        def reader(grant,claim):
            lease,running=claim
            seen.append((dict(lease),running))
            with ThreadPoolExecutor(max_workers=1) as pool:
                return pool.submit(self._read_document_pages,memory,grant,claim).result(timeout=10)
        with patch.object(self.store,"claim",wraps=self.store.claim) as claims:
            r=sup.cycle(document_observer=reader)
            self.assertEqual(claims.call_count,1)
        self.assertEqual(r["execution"]["status"],"DONE_VERIFIED")
        self.assertEqual(r["document_observation"]["status"],"PAGES_VERIFIED")
        self.assertEqual(len(seen),1)
        self.assertFalse(seen[0][1]())
        self.assertEqual(len(self.store.status()["receipts"]),1)

    def test_pre_effect_refusal_no_observe_or_finish(self):
        memory,_,specs=self.create("alpha",two=False)
        from jarvis.supervisor import stage
        spec=dict(specs[0]);spec["name"]=stage(self.cache,memory.snapshot().tasks[0])
        task=self.store.submit("alpha",**spec)["task_id"]
        with patch("jarvis.core.observe",side_effect=AssertionError("observe")),patch.object(self.store,"finish",side_effect=AssertionError("finish")):
            r=Supervisor(self.store,[memory]).cycle(document_observer=lambda *_:self.fail("observer"))
        self.assertEqual(r["execution"],{"status":"BLOCK","task_id":task,"reason":"DOCUMENT_SCOPE_PRE_EFFECT_REFUSED"})
        self.assertEqual(r["document_observation"]["status"],"PRE_EFFECT_REFUSED")
        self.assertEqual(self.store.status()["receipts"],[])

    def test_pre_effect_persistence_failure_not_success(self):
        memory,_,specs=self.create("alpha",two=False)
        from jarvis.supervisor import stage
        spec=dict(specs[0]);spec["name"]=stage(self.cache,memory.snapshot().tasks[0])
        task=self.store.submit("alpha",**spec)["task_id"]
        with patch.object(self.store,"_terminal",side_effect=sqlite3.OperationalError("synthetic busy")):
            with self.assertRaises(sqlite3.OperationalError):
                Supervisor(self.store,[memory]).cycle(document_observer=lambda *_:self.fail("observer"))
        self.assertEqual(self.store.status()["tasks"][0]["id"],task)
        self.assertEqual(self.store.status()["tasks"][0]["status"],"LEASED")
        self.assertEqual(self.store.status()["receipts"],[])

    def _stop_case(self,global_stop):
        memory,_,_=self.create("alpha",two=False)
        sup=Supervisor(self.store,[memory])
        seen=[]
        def reader(grant,claim):
            lease,running=claim
            self.assertTrue(running())
            seen.append(running)
            self.store.stop(None if global_stop else "alpha")
            with ThreadPoolExecutor(max_workers=1) as pool:
                self.assertFalse(pool.submit(running).result(timeout=10))
            raise Refusal("FIXTURE_STOPPED")
        r=sup.cycle(document_observer=reader)
        self.assertEqual(r["execution"]["status"],"STOP" if global_stop else "BLOCK")
        self.assertEqual(r["execution"]["reason"],"STOP_EFFECT_OUTCOME_UNKNOWN")
        task=self.store.status()["tasks"][0]
        self.assertEqual(task["status"],"BLOCK")
        self.assertEqual(task["generation"],2)
        self.assertEqual(self.store.status()["receipts"],[])
        if not global_stop:
            beta,_,_=self.create("beta",two=False)
            self.assertEqual(Supervisor(self.store,[memory,beta]).cycle()["execution"]["status"],"DONE_VERIFIED")
            self.assertFalse(seen[0]())
        # No resume necessary: leave fixture STOP as persisted.
    def test_project_stop_quarantine(self):
        self._stop_case(False)
    def test_global_stop_quarantine(self):
        self._stop_case(True)

    def test_post_observer_refusal_not_pre_effect(self):
        memory,_,_=self.create("alpha",two=False)
        calls=[]
        def reader(*_):
            calls.append(1)
            raise Refusal("SYNTHETIC_READER_REFUSED")
        r=Supervisor(self.store,[memory]).cycle(document_observer=reader)
        self.assertEqual(calls,[1])
        self.assertEqual(r["document_observation"]["status"],"REFUSED")
        self.assertEqual(r["execution"]["reason"],"PROPOSAL_MISMATCH")
        self.assertEqual(self.store.status()["receipts"],[])
