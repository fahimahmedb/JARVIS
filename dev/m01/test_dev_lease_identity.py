from pathlib import Path
import time
import tempfile
import unittest

from jarvis.core import Store, Refusal, digest
from dev_lease_identity import establish, issue_fixture_lease_identity, CONTROLLER

class Counts(unittest.TestCase):
    def make(self):
        manager=tempfile.TemporaryDirectory()
        self.addCleanup(manager.cleanup)
        home=Path(manager.name).resolve()
        fixtures=home/"inputs";fixtures.mkdir(mode=0o700)
        content=b"identical non-mission fixture"
        (fixtures/"test.txt").write_bytes(content)
        sha=digest(content)
        with Store(home/"proof.sqlite",fixtures,create=True) as db:
            task=db.submit("LeaseDEV",op="sha256",name="test.txt",expected=sha,source_sha=sha)
            lease=db.claim("native-mock-dev-worker")
        self.assertEqual(task["task_id"],lease["id"])
        return home,lease

    def test_equal_db_operation_is_not_equal_controller_or_lease(self):
        a,la=self.make()
        b,lb=self.make()
        self.assertEqual((la["id"],la["generation"]),(lb["id"],lb["generation"]))
        establish(a);establish(b)
        one=issue_fixture_lease_identity(a,la)
        two=issue_fixture_lease_identity(b,lb)
        self.assertNotEqual(one["store_instance_id"],two["store_instance_id"])
        self.assertNotEqual(one["lease_instance_id"],two["lease_instance_id"])

    def test_copied_context_does_not_authorize_another_db(self):
        a,la=self.make()
        b,lb=self.make()
        establish(a)
        dest=b/CONTROLLER
        dest.write_bytes((a/CONTROLLER).read_bytes());dest.chmod(0o600)
        with self.assertRaises(Refusal):
            issue_fixture_lease_identity(b,lb)

    def test_same_context_read_returns_same_identity(self):
        a,la=self.make()
        original=establish(a)
        one=issue_fixture_lease_identity(a,la)
        self.assertEqual(one,issue_fixture_lease_identity(a,la))
        self.assertEqual(original,one["store_instance_id"])
        with self.assertRaises(FileExistsError): establish(a)

    def test_unleased_or_wrong_owner_are_denied(self):
        a,la=self.make();establish(a)
        with self.assertRaises(Refusal): issue_fixture_lease_identity(a,{**la,"owner":"foreign"})
        with self.assertRaises(Refusal): issue_fixture_lease_identity(a,{**la,"status":"PENDING"})

    def test_a_real_other_store_lease_is_denied(self):
        a,la=self.make()
        time.sleep(0.01)
        b,lb=self.make()
        establish(a);establish(b)
        self.assertEqual((la["id"],la["generation"]),(lb["id"],lb["generation"]))
        self.assertNotEqual(la["lease_until"],lb["lease_until"])
        with self.assertRaises(Refusal): issue_fixture_lease_identity(b,la)

    def test_stop_after_the_claim_revokes_the_context(self):
        a,la=self.make();establish(a)
        with Store(a/"proof.sqlite",a/"inputs") as store: store.stop()
        with self.assertRaises(Refusal): issue_fixture_lease_identity(a,la)

    def test_public_context_file_is_denied(self):
        a,la=self.make();establish(a);(a/CONTROLLER).chmod(0o644)
        with self.assertRaises(Refusal): issue_fixture_lease_identity(a,la)

if __name__=="__main__":
    unittest.main()
