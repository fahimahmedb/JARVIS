"""M06 closed copy checks from the real M03 synthetic absence path."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from dev.m06.native_absence_backup import inspect
from jarvis.core import Refusal
from tools import m03_document_cycle_dev as cycle


class NegativeCopy(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.case=cycle.Scenario(self.root)
        self.addCleanup(self.case.store.close)

    def test_historical_absence_is_locally_readable_without_an_external_register(self):
        case=self.case
        missing="missing-synthetic-literal"
        case.auth=case.authorize(queries={p:[missing] for p in (cycle.A,cycle.B,cycle.C)})
        hit=case.call()["document_observation"]
        self.assertEqual(hit["status"],"DEV_REQUESTED_LITERALS_ABSENT")
        case.store.stop()
        snapshot=self.root/"closed.sqlite"
        case.store.backup(snapshot)
        before=snapshot.read_bytes()
        first=inspect(snapshot,project="alpha",task_id=case.task)
        self.assertEqual(first["status"],"HISTORICAL_ABSENCE_LOCALLY_CONSISTENT_UNATTESTED")
        self.assertEqual((first["paths"],first["literals_checked"],first["literal_matches"]),(3,3,0))
        self.assertEqual(first["report_sha256"],hit["report_sha256"])
        self.assertEqual(first["snapshot_sha256"],sha256(before).hexdigest())
        self.assertTrue(first["snapshot_stopped"])
        self.assertEqual(first["current_authority"],"UNKNOWN")
        self.assertIsNone(first["independent_pin_matched"])
        self.assertFalse(first["authority_granted"] or first["resume_allowed"])
        self.assertNotIn(missing,str(first))
        again=inspect(snapshot,project="alpha",task_id=case.task,
                      expected_report_sha256=hit["report_sha256"])
        self.assertTrue(again["independent_pin_matched"])
        with self.assertRaises(Refusal):
            inspect(snapshot,project="alpha",task_id=case.task,expected_report_sha256="0"*64)
        self.assertEqual(snapshot.read_bytes(),before)
        self.assertFalse(Path(str(snapshot)+"-journal").exists())

    def test_pending_copy_is_not_an_absent_term(self):
        case=self.case
        snapshot=self.root/"pending.sqlite"
        case.store.backup(snapshot)
        result=inspect(snapshot,project="alpha",task_id=case.task)
        self.assertEqual(result["status"],"NO_CLASSIFIABLE_NEGATIVE_OBSERVATION")
        self.assertNotIn("literal_matches",result)
        self.assertEqual(inspect(snapshot,project="alpha",task_id="0"*64)["status"],
                         "TASK_NOT_IN_COPY")
        with self.assertRaises(Refusal):
            inspect(snapshot,project="missing-project",task_id=case.task)


if __name__=="__main__":
    unittest.main()
