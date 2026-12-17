from contextlib import closing
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest

from legacy_stop_snapshot_check import inspect_snapshot

class SnapshotTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.directory = Path(d.name).resolve()
        self.snapshot = self.directory/"copy.sqlite"
        with closing(sqlite3.connect(self.snapshot)) as db:
            db.executescript("create table control(id,stopped);insert into control values(1,1);"
                             "create table tasks(status, reason);")
    def add(self,status,reason):
        with closing(sqlite3.connect(self.snapshot)) as db:
            with db:
                db.execute("INSERT INTO tasks VALUES (?,?)",(status,reason))
    def test_clean_stopped_snapshot_is_not_authorization(self):
        self.add("PENDING", None)
        self.add("BLOCK", "STOP_EFFECT_OUTCOME_UNKNOWN")
        proof = inspect_snapshot(self.snapshot)
        self.assertEqual(proof["status"],"NO_LEGACY_STOP_AMBIGUITY_OBSERVED")
        self.assertFalse(proof["admit_upgrade"])
    def test_old_stop_is_blocked_without_mutating(self):
        self.add("PENDING", "STOP_REVOKED")
        before = self.snapshot.read_bytes()
        proof=inspect_snapshot(self.snapshot)
        self.assertEqual(proof["reason"],"LEGACY_STOP_AMBIGUITY_UNRECONCILED")
        self.assertEqual(self.snapshot.read_bytes(), before)
    def test_leases_are_blocked(self):
        self.add("LEASED", None)
        self.assertEqual(inspect_snapshot(self.snapshot)["reason"],"LEASES_NOT_QUIESCED")
    def test_stop_absent_is_blocked(self):
        with closing(sqlite3.connect(self.snapshot)) as db:
            with db:
                db.execute("UPDATE control SET stopped=0")
        self.assertEqual(inspect_snapshot(self.snapshot)["reason"],"DURABLE_STOP_REQUIRED")
    def test_sidecar_is_blocked(self):
        Path(str(self.snapshot)+"-wal").touch()
        self.assertEqual(inspect_snapshot(self.snapshot)["reason"],"SNAPSHOT_NOT_STANDALONE")
    def test_symbolic_link_is_blocked(self):
        alias=self.directory/"alias.sqlite"
        alias.symlink_to(self.snapshot)
        self.assertEqual(inspect_snapshot(alias)["reason"],"INVALID_SNAPSHOT_PATH")
    def test_group_read_directory_is_blocked(self):
        self.directory.chmod(0o750)
        self.assertEqual(inspect_snapshot(self.snapshot)["reason"],"SNAPSHOT_NOT_PRIVATE_REGULAR")
    def test_invalid_sqlite_is_blocked(self):
        self.snapshot.write_bytes(b"not a database")
        self.assertEqual(inspect_snapshot(self.snapshot)["reason"],"SNAPSHOT_INVALID")

if __name__ == "__main__":
    unittest.main()
