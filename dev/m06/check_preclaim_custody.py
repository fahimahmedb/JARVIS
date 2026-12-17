"""M06 · DEV: a copy captured before claim cannot borrow a later receipt."""
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from dev.m06.check_epoch_custody import CONTROLLER, grant_baseline, observe, transitions
from dev.m06.epoch_custody import SCHEMA, scope_to_epoch
from jarvis.core import Store, canonical, digest
from jarvis.m06_archive import ARCHIVE_FIELDS, compare_quarantined_copy
from jarvis.m06_review import ReviewError
from jarvis.model import strict_json
from tools.m03_autonomy_dev import Scenario


class HaltBeforeLease(RuntimeError):
    pass


def require(condition):
    if not condition:
        raise ValueError("M06_PRECLAIM_FIXTURE")


def cultivate(earlier, later):
    with TemporaryDirectory(prefix="m06-enrolled-broken-") as root:
        pending = Scenario(Path(root))
        with pending.store:
            group = pending.batch()
            with patch.object(pending.supervisor, "cycle", side_effect=HaltBeforeLease):
                try:
                    group.advance()
                except HaltBeforeLease:
                    pass
                else:
                    raise ValueError("M06_PRECLAIM_FIXTURE_NOT_STOPPED")
            choice, = pending.store.status()["tasks"]
            project, tid = choice["project"], choice["id"]
            early = [r[0] for r in pending.store.db.execute(
                "SELECT kind FROM events WHERE task_id=? ORDER BY seq", (tid,))]
            catalog = [r[0] for r in pending.store.db.execute(
                "SELECT kind FROM events WHERE task_id IS NULL ORDER BY seq")]
            require(choice["status"] == "PENDING" and not pending.store.status()["receipts"]
                    and "LEASED" not in early and "D04_FIXTURE_QUEUE_ENROLLED" in early
                    and "D04_FIXTURE_CATALOG_ENROLLED" in catalog)
            pending.store.backup(earlier)
    require(not Path(root).exists())
    with TemporaryDirectory(prefix="m06-enrolled-finished-") as root:
        complete = Scenario(Path(root))
        with complete.store:
            group = complete.batch()
            result = group.advance(limit=1)
            step, = result["steps"]
            require((step["project"], step["task_id"], step["status"]) ==
                    (project, tid, "DONE_VERIFIED"))
            anchor = group.retain_archive_anchor(project=project, task_id=tid,
                                                  expected_archive_sha256=step["archive_sha256"])
            observed = [r[0] for r in complete.store.db.execute(
                "SELECT kind FROM events WHERE task_id=? ORDER BY seq", (tid,))]
            require(observed.count("LEASED") == 1
                    and observed.index("D04_FIXTURE_QUEUE_ENROLLED") < observed.index("LEASED")
                    and observed[-1] == "DONE_VERIFIED")
            complete.store.backup(later)
    require(not Path(root).exists())
    return dict(anchor, quarantined=True, authority_current=True, stop=False,
                lease_invalidated=True, post_snapshot_effects="RECONCILED")


class PreclaimCases(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory(prefix="m06-enrolled-suite-")
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        cls.pending, cls.complete = (cls.root / "early.sqlite", cls.root / "late.sqlite")
        cls.anchor = cultivate(cls.pending, cls.complete)

    def verify(self, copy):
        def scoped(p, t):
            require((p, t) == (self.anchor["project"], self.anchor["task_id"]))
            return self.anchor.copy()
        return compare_quarantined_copy(copy, project=self.anchor["project"], task_id=self.anchor["task_id"],
                                        current=scoped)

    def test_enrolled_then_completed_copy_recognized_without_authority(self):
        before = digest(self.complete.read_bytes())
        with Store(self.complete, self.root / "absent") as copy:
            self.assertEqual(self.verify(copy), dict(status="DEV_ARCHIVE_MATCH_ONLY",
                                                     authority_granted=False, resume_allowed=False,
                                                     replay_allowed=False))
        self.assertEqual(digest(self.complete.read_bytes()), before)

    def test_older_admission_without_lease_cannot_use_same_tasks_anchor(self):
        before = digest(self.pending.read_bytes())
        with Store(self.pending, self.root / "absent") as copy:
            with self.assertRaisesRegex(ReviewError, "M06_PENDING_COPY"):
                self.verify(copy)
            self.assertEqual(copy.db.execute(
                "SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0], 0)
        self.assertEqual(digest(self.pending.read_bytes()), before)

    def test_new_enrollment_archive_also_requires_current_external_epoch(self):
        ledger = self.root / "preclaim-custody.sqlite"
        project, task = (self.anchor[k] for k in ("project", "task_id"))
        grant_baseline(ledger, project, task)
        stamp = observe(ledger, CONTROLLER, project, task)
        seal = canonical(dict(schema=SCHEMA, custodian=CONTROLLER,
                              anchor={k: self.anchor[k] for k in ARCHIVE_FIELDS},
                              epochs=stamp["epochs"])).encode()
        reader = scope_to_epoch(project=project, task_id=task, sealed_record=seal,
                                expected_sha256=digest(seal),
                                observe=lambda custodian, p, t: observe(ledger, custodian, p, t))
        before = digest(self.complete.read_bytes())
        with Store(self.complete, self.root / "absent") as copy:
            first = compare_quarantined_copy(copy, project=project, task_id=task, current=reader)
            self.assertFalse(first["resume_allowed"])
            transitions(ledger, project, "STOP", "RESUME")
            with self.assertRaises(ReviewError):
                compare_quarantined_copy(copy, project=project, task_id=task, current=reader)
        self.assertEqual(digest(self.complete.read_bytes()), before)

    def test_both_enrollment_records_must_remain_the_original_values(self):
        for kind in ("D04_FIXTURE_QUEUE_ENROLLED", "D04_FIXTURE_CATALOG_ENROLLED"):
            with self.subTest(event=kind):
                path = self.root / (kind + "-torn.sqlite")
                copyfile(self.complete, path)
                with Store(path, self.root / "absent") as copy:
                    item, = copy.db.execute("SELECT seq,detail FROM events WHERE kind=?", (kind,))
                    # Edit only this disposable negative fixture after reopen.
                    copy.db.execute("UPDATE events SET detail=? WHERE seq=?",
                                    (canonical(dict(strict_json(item["detail"]), altered=True)), item["seq"]))
                    self.assertEqual(copy.db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
                    with self.assertRaises(ReviewError):
                        self.verify(copy)


if __name__ == "__main__":
    unittest.main()
