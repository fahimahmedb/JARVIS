import unittest
from test_worker import WorkerTests
from jarvis.core import Refusal, observe

class QuarantineConsumerTests(WorkerTests):
    def test_quarantined_task_not_replayed_by_scoped_worker(self):
        old=self.task(self.a,"old.txt")
        other=self.task(self.b,"other.txt")
        lease=self.s.claim("old-worker",allowed_projects=(self.a,))
        self.assertEqual(lease["id"],old)
        self.s.stop(self.a)
        self.assertEqual(self.worker(self.a).run_once()["status"],"IDLE_NO_SCOPED_WORK")
        self.assertEqual(self.worker(self.b).run_once()["task_id"],other)
        self.s.stop(self.a,False)
        self.assertEqual(self.worker(self.a).run_once()["status"],"IDLE_NO_SCOPED_WORK")
        with self.assertRaisesRegex(Refusal,"STALE_OR_STOPPED_LEASE"):
            self.s.finish(lease,observe(self.cache,lease["op"],lease["input"]))
        fresh=self.task(self.a,"fresh.txt")
        self.assertEqual(self.worker(self.a).run_once()["task_id"],fresh)
        snap=self.s.status()
        row=next(t for t in snap["tasks"] if t["id"]==old)
        self.assertEqual((row["status"],row["reason"],row["attempts"],row["owner"]),("BLOCK","STOP_EFFECT_OUTCOME_UNKNOWN",1,None))
        self.assertEqual({r["task_id"] for r in snap["receipts"]},{other,fresh})
        self.assertEqual(self.s.db.execute("PRAGMA integrity_check").fetchone()[0],"ok")
        self.assertEqual(self.s.db.execute("PRAGMA foreign_key_check").fetchall(),[])
