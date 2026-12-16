from test_daemon import DaemonTests
from jarvis.core import Store, Refusal, observe

class CombinedDaemonTests(DaemonTests):
    def test_quarantined_lease_never_reclaimed_by_daemon(self):
        old = self.submit("p","a.txt")["task_id"]
        with Store(self.db,self.fixtures) as s:
            lease=s.claim("scope-worker",seconds=60,allowed_projects=("p",))
            self.assertEqual(lease["id"],old)
            scope=s.scope_for_lease(lease,"p")
            self.assertTrue(scope.is_running())
            s.stop("p")
            self.assertFalse(scope.is_running())
        other=self.submit("q","b.txt")["task_id"]
        p=self.start(wakes=100,batch=2)
        self.wait(lambda:len(self.snapshot()["receipts"])==1)
        self.assertEqual(self.snapshot()["receipts"][0]["task_id"],other)
        with Store(self.db,self.fixtures) as s:
            s.stop("p",value=False)
            with self.assertRaisesRegex(Refusal,"STALE"):
                s.finish(lease,observe(self.fixtures,lease["op"],lease["input"]))
        fresh=self.submit("p","c.txt")["task_id"]
        self.assertNotEqual(fresh,old)
        self.wait(lambda:len(self.snapshot()["receipts"])==2)
        p.terminate()
        p.communicate(timeout=10)
        self.assertEqual(p.returncode,0)
        self.assertEqual(self.state()["reason"],"SIGNAL")
        with Store(self.db,self.fixtures) as s:
            tasks={t["id"]:t for t in s.status()["tasks"]}
            self.assertEqual(tasks[old]["status"],"BLOCK")
            self.assertEqual(tasks[old]["reason"],"STOP_EFFECT_OUTCOME_UNKNOWN")
            self.assertEqual(tasks[old]["attempts"],1)
            self.assertIsNone(tasks[old]["owner"])
            self.assertEqual(tasks[fresh]["status"],"DONE_VERIFIED")
            self.assertEqual(tasks[other]["status"],"DONE_VERIFIED")
            self.assertEqual({r["task_id"] for r in s.status()["receipts"]},{fresh,other})
            self.assertEqual(s.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED' AND task_id=?",(old,)).fetchone()[0],1)
            self.assertEqual(s.db.execute("PRAGMA integrity_check").fetchone()[0],"ok")
            self.assertEqual(s.db.execute("PRAGMA foreign_key_check").fetchall(),[])
