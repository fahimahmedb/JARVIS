"""M06 diagnosis of a closed copy of M03's synthetic offline-delivery state."""
from hashlib import sha256
from pathlib import Path
import shutil
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from contextlib import closing

from dev.m04.run_dossier import request
from dev.m06.delivery_snapshot import inspect
from jarvis.core import Refusal,digest
from jarvis.m03_dossier_delivery import Delivery


class SnapshotDiagnosticTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        cls.repo, _, _, raw = request(cls.root)
        cls.pin = digest(raw)
        service = Delivery(cls.root / "private")
        cls.payload = service.run("case-delivered",raw,cls.pin,root=cls.repo,mode="LOCAL_MAIN_ONLY")
        with cls.assertRaisesContext():
            service.run("case-interrupted",raw,cls.pin,root=cls.root/"missing",mode="LOCAL_MAIN_ONLY")
        service.set_stop(True)
        cls.snapshot = cls.root / "closed-copy.sqlite"
        with closing(sqlite3.connect(service.file)) as original:
            with closing(sqlite3.connect(cls.snapshot)) as dest:
                original.backup(dest)
        # Later live state is distinct; reader must not infer it from the copy.
        service.set_stop(False)
        cls.service = service

    def test_historical_delivery_without_external_pin_or_service(self):
        before = self.snapshot.read_bytes()
        result = inspect(self.snapshot,"case-delivered",self.pin)
        self.assertEqual(result["status"],"HISTORICAL_DELIVERY_LOCALLY_CONSISTENT")
        self.assertTrue(result["snapshot_stopped"])
        self.assertFalse(self.service.status("case-delivered")["stopped"])
        self.assertEqual(result["current_service_state"],"NOT_OBSERVED")
        self.assertEqual(result["current_authority"],"UNKNOWN")
        self.assertFalse(result["authority_granted"])
        self.assertEqual(result["dispatch"],"NOT_REQUESTED")
        self.assertIsNone(result["delivery_pin_matched"])
        self.assertEqual(result["delivery"]["report_sha256"],self.payload["report"]["report_sha256"])
        self.assertEqual(result["snapshot_sha256"],sha256(before).hexdigest())
        self.assertEqual(self.snapshot.read_bytes(),before)
        self.assertFalse(Path(str(self.snapshot)+"-journal").exists())

    def test_same_backup_distinguishes_no_receipt_from_completed(self):
        result = inspect(self.snapshot,"case-interrupted",self.pin)
        self.assertEqual(result["status"],"REQUEST_RECORDED_WITHOUT_DELIVERY")
        self.assertEqual(result["snapshot_recorded_state"],"FAILED_NO_RESULT")
        self.assertIsNone(result["delivery"])
        self.assertEqual(inspect(self.snapshot,"case-absent",self.pin)["status"],
                         "NO_REQUEST_IN_SNAPSHOT")

    def test_optional_independent_pin_and_separate_plan_checked(self):
        out = inspect(self.snapshot,"case-delivered",self.pin,self.payload["delivery_sha256"])
        self.assertTrue(out["delivery_pin_matched"])
        with self.assertRaisesRegex(Refusal,"DELIVERY_PIN_MISMATCH"):
            inspect(self.snapshot,"case-delivered",self.pin,"0"*64)
        with self.assertRaisesRegex(Refusal,"SNAPSHOT_REQUEST_SCOPE"):
            inspect(self.snapshot,"case-delivered","0"*64)
        with self.assertRaisesRegex(Refusal,"DELIVERY_NOT_IN_SNAPSHOT"):
            inspect(self.snapshot,"case-interrupted",self.pin,self.payload["delivery_sha256"])

    def test_sidecar_is_not_silently_discarded(self):
        with TemporaryDirectory() as work:
            copy = Path(work)/"copy.sqlite"
            shutil.copyfile(self.snapshot,copy)
            Path(str(copy)+"-wal").touch()
            with self.assertRaisesRegex(Refusal,"SNAPSHOT_HAS_SIDECAR"):
                inspect(copy,"case-delivered",self.pin)

    @staticmethod
    def assertRaisesContext():
        # Missing synthetic repository is a possible input failure; the
        # producer stores its own normal FAILED_NO_RESULT state.
        return unittest.TestCase().assertRaises((Refusal,OSError))


if __name__ == "__main__":
    unittest.main()
