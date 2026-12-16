"""Only a new synthetic HEAD drift / continuation scenario, no shared state."""
import unittest
from unittest.mock import patch
from jarvis.core import Store
from jarvis.supervisor import Supervisor, task_id
from test_supervisor import SupervisorTests as Fixture

class StaleOriginContinuation(Fixture):
    def test_unchanged_source_after_head_drift(self):
        memory, repo, specs = self.create("alpha", two=False)
        sup = Supervisor(self.store, [memory])
        before = memory.snapshot()
        admitted = sup.admit_next()
        self.assertEqual(admitted["status"], "ADMITTED")
        ident = admitted["task_id"]
        (repo / "unrelated.txt").write_text("unrelated note")
        self.write_commit(repo, "alpha", specs, "unrelated change")
        after = memory.snapshot()
        self.assertNotEqual(before.commit, after.commit)
        self.assertEqual(before.manifest_blob, after.manifest_blob)
        self.assertEqual(before.tasks[0].blob, after.tasks[0].blob)
        self.assertEqual(before.tasks[0].spec, after.tasks[0].spec)
        self.assertEqual(task_id("alpha", after.tasks[0].spec), ident)
        def forbidden(*_):
            self.fail("stale or blocked task reached reader")
        with patch.object(self.store, "finish", side_effect=AssertionError("unexpected finish")):
            first = sup.cycle(document_observer=forbidden)
            second = sup.cycle(document_observer=forbidden)
        row = next(t for t in self.store.status()["tasks"] if t["id"] == ident)
        print("FIRST", first, "SECOND", second, "ROW", row, flush=True)
        self.assertEqual(first["execution"]["status"], "BLOCK")
        self.assertEqual(first["execution"]["reason"], "DOCUMENT_SCOPE_PRE_EFFECT_REFUSED")
        self.assertEqual(first["document_observation"]["status"], "PRE_EFFECT_REFUSED")
        self.assertEqual(row["status"], "BLOCK")
        self.assertEqual(row["generation"], 1)
        self.assertEqual(self.store.status()["receipts"], [])
        self.assertEqual(second["execution"]["status"], "IDLE_NO_ADMISSIBLE_WORK")
        # Characterization, not desired policy: does admission disclose the unresolved task?
        self.assertEqual(second["admission"]["status"], "IDLE_NO_ADMISSIBLE_WORK")
        self.assertEqual(second["admission"]["blocks"], [])
        fresh = Store(self.base / "fresh.sqlite", self.cache, create=True)
        try:
            result = Supervisor(fresh, [memory]).cycle(
                document_observer=lambda grant, claim: self._read_document_pages(memory, grant, claim))
            print("FRESH_CONTROL", result, flush=True)
            self.assertEqual(result["execution"]["status"], "DONE_VERIFIED")
            self.assertEqual(result["execution"]["task_id"], ident)
            self.assertEqual(len(fresh.status()["receipts"]), 1)
        finally:
            fresh.close()
