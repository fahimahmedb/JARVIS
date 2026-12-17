"""Compare a quarantined copy against transitions in a separate DEV ledger."""
from contextlib import contextmanager
from pathlib import Path
from shutil import copyfile
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from dev.m06.epoch_custody import EPOCHS, SCHEMA, scope_to_epoch
from jarvis.core import Store, canonical, digest
from jarvis.m06_archive import ARCHIVE_FIELDS, compare_quarantined_copy
from jarvis.m06_review import ReviewError
from jarvis.model import strict_json
from tools.m03_document_cycle_dev import Scenario


CONTROLLER = digest(b"synthetic-M06-epoch-authority")


@contextmanager
def opened(path, readonly=False):
    # All legitimate events are appended in a separate fixture ledger. This is
    # not a durable authority service and the exercise holds no private keys.
    connection = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) if readonly else sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def grant_baseline(file, project, task):
    with opened(file) as db:
        db.execute("""CREATE TABLE observations(seq INTEGER PRIMARY KEY AUTOINCREMENT,
                   project TEXT NOT NULL, kind TEXT NOT NULL, task TEXT)""")
        db.executemany("INSERT INTO observations(project,kind,task) VALUES (?,?,?)", (
            (project, "GRANTED", task), (project, "RECONCILED", task),
            (project, "LEASE_INVALIDATED", task), (project, "COPY_QUARANTINED", task)))


def transitions(file, p, *kinds, task=None):
    with opened(file) as db:
        db.executemany("INSERT INTO observations(project,kind,task) VALUES (?,?,?)",
                       [(p, ticket, task) for ticket in kinds])


def observe(file, fixture, project, task_id):
    # Read a new coherent snapshot from the independent simulated controller.
    with opened(file, readonly=True) as db:
        records = db.execute("""SELECT project,kind,task FROM observations
             WHERE (project='*' OR project=?) AND (task IS NULL OR task=?) ORDER BY seq""",
             (project, task_id)).fetchall()
    stops = {"*": False, project: False}
    epochs = {k: 0 for k in EPOCHS}
    gates = dict(authority_current=False, quarantined=False, lease_invalidated=False,
                 post_snapshot_effects="UNKNOWN")
    for record in records:
        scope, kind = record["project"], record["kind"]
        if kind in ("STOP", "RESUME"):
            stops[scope] = kind == "STOP"
            epochs["global_stop_epoch" if scope == "*" else "project_stop_epoch"] += 1
        elif kind in ("GRANTED", "REVOKED"):
            epochs["authority_epoch"] += 1
            gates["authority_current"] = kind == "GRANTED"
        elif kind == "RECONCILED":
            gates["post_snapshot_effects"] = "RECONCILED"
        elif kind == "LEASE_INVALIDATED":
            gates["lease_invalidated"] = True
        elif kind == "COPY_QUARANTINED":
            gates["quarantined"] = True
    return dict(custodian=fixture, project=project, task_id=task_id, epochs=epochs,
                stop=any(stops.values()), **gates)


class EpochCases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory(prefix="m06-epoch-suite-")
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        cls.archive = cls.root / "backup.sqlite"
        cls.original_ledger = cls.root / "authority.sqlite"
        with TemporaryDirectory(prefix="m06-epoch-origin-") as work:
            scenario = Scenario(Path(work))
            with scenario.store:
                outcome = scenario.call()
                returned = outcome["document_observation"]
                if returned["status"] != "DEV_REVIEWED_PREVIEW_RENDERED":
                    raise ValueError("M06_EPOCH_FIXTURE")
                cls.anchor = {k: returned[k] for k in ARCHIVE_FIELDS}
                cls.project, cls.task = cls.anchor["project"], cls.anchor["task_id"]
                grant_baseline(cls.original_ledger, cls.project, cls.task)
                stamped = observe(cls.original_ledger, CONTROLLER, cls.project, cls.task)
                record = dict(schema=SCHEMA, custodian=CONTROLLER,
                              anchor=cls.anchor, epochs=stamped["epochs"])
                cls.serialized = canonical(record).encode()
                cls.pin = digest(cls.serialized)
                scenario.store.backup(cls.archive)
        if Path(work).exists():
            raise ValueError("M06_EPOCH_ORIGIN_STILL_PRESENT")

    def setUp(self):
        path = self.root / (self._testMethodName + "-copy.sqlite")
        self.ledger = self.root / (self._testMethodName + "-custody.sqlite")
        copyfile(self.archive, path)
        copyfile(self.original_ledger, self.ledger)
        self.copy = Store(path, self.root / "no-fixtures")
        self.addCleanup(self.copy.close)
        self.before = digest(path.read_bytes())

    def tearDown(self):
        self.assertEqual(digest(self.copy.path.read_bytes()), self.before)

    def fresh(self, scope, p, t):
        self.assertEqual((scope, p, t), (CONTROLLER, self.project, self.task))
        return observe(self.ledger, CONTROLLER, p, t)

    def adapted(self, callback=None):
        return scope_to_epoch(project=self.project, task_id=self.task,
                              sealed_record=self.serialized, expected_sha256=self.pin,
                              observe=self.fresh if callback is None else callback)

    def compare(self, callback=None):
        return compare_quarantined_copy(self.copy, project=self.project, task_id=self.task,
                                        current=self.adapted(callback))

    def test_exact_custody_epoch_just_matches_archive(self):
        self.assertEqual(self.compare(), dict(status="DEV_ARCHIVE_MATCH_ONLY", authority_granted=False,
                                             resume_allowed=False, replay_allowed=False))

    def test_project_stop_then_resume_outside_copy_invalidates_old_reference(self):
        transitions(self.ledger, self.project, "STOP", "RESUME")
        self.assertIs(self.fresh(CONTROLLER, self.project, self.task)["stop"], False)
        with self.assertRaisesRegex(ReviewError, "M06_EPOCH_CHANGED"):
            self.adapted()(self.project, self.task)
        with self.assertRaises(ReviewError):
            self.compare()

    def test_global_stop_then_resume_outside_copy_invalidates_every_old_reference(self):
        transitions(self.ledger, "*", "STOP", "RESUME")
        with self.assertRaisesRegex(ReviewError, "M06_EPOCH_CHANGED"):
            self.adapted()(self.project, self.task)

    def test_other_project_stop_does_not_invalidate_this_scope(self):
        transitions(self.ledger, "beta", "STOP", "RESUME")
        self.assertFalse(self.compare()["resume_allowed"])

    def test_revocation_then_same_apparent_grant_is_a_new_epoch(self):
        transitions(self.ledger, self.project, "REVOKED", "GRANTED", task=self.task)
        self.assertIs(self.fresh(CONTROLLER, self.project, self.task)["authority_current"], True)
        with self.assertRaisesRegex(ReviewError, "M06_EPOCH_CHANGED"):
            self.adapted()(self.project, self.task)

    def test_authority_changes_during_archive_readback(self):
        calls = 0

        def toggled(*args):
            nonlocal calls
            calls += 1
            if calls == 3:
                transitions(self.ledger, self.project, "REVOKED", task=self.task)
            return self.fresh(*args)
        with self.assertRaises(ReviewError):
            self.compare(toggled)
        self.assertEqual(calls, 3)

    def test_other_custodian_or_boolean_epoch_refused(self):
        for changed in (dict(custodian="1"*64),
                        dict(epochs=dict(zip(EPOCHS, (0, 0, True), strict=True)))):
            now = lambda *a: dict(self.fresh(*a), **changed)
            with self.assertRaisesRegex(ReviewError, "M06_EPOCH_OBSERVATION"):
                self.adapted(now)(self.project, self.task)

    def test_reissued_packet_must_not_replace_the_separate_reference_pin(self):
        bogus = strict_json(self.serialized.decode())
        bogus["epochs"]["authority_epoch"] += 1
        with self.assertRaisesRegex(ReviewError, "M06_EPOCH_EXTERNAL_PIN"):
            scope_to_epoch(project=self.project, task_id=self.task,
                           sealed_record=canonical(bogus).encode(),
                           expected_sha256=self.pin, observe=self.fresh)

    def test_scope_and_current_gate_are_mandatory(self):
        with self.assertRaisesRegex(ReviewError, "M06_EPOCH_SCOPE"):
            self.adapted()("beta", self.task)
        callback = lambda *a: dict(self.fresh(*a), post_snapshot_effects="UNKNOWN")
        with self.assertRaisesRegex(ReviewError, "M06_EPOCH_CURRENT_GATE"):
            self.adapted(callback)(self.project, self.task)


if __name__ == "__main__":
    unittest.main()
