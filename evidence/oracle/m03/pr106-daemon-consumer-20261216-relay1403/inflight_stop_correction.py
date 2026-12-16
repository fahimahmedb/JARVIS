from unittest.mock import patch
from test_daemon import DaemonTests
from jarvis.core import Store, Refusal, digest, observe
from jarvis.daemon import serve

class InFlightStopCorrectionTests(DaemonTests):
    def pair(self):
        data=b"x\n"
        (self.fixtures/"a.txt").write_bytes(data)
        (self.fixtures/"b.txt").write_bytes(data)
        with Store(self.db,self.fixtures) as s:
            a=s.submit("p","line_count","a.txt",1,digest(data),priority=100)["task_id"]
            b=s.submit("q","line_count","b.txt",1,digest(data))["task_id"]
        return a,b

    def stop_during_observe(self, project, *, resume_fixture=False, wrong_generation=False):
        a,b=self.pair()
        observed=[]
        def trigger(fixtures,op,name):
            observed.append(name)
            if name=="a.txt":
                with Store(self.db,self.fixtures) as s:
                    self.assertEqual(next(t for t in s.status()["tasks"] if t["id"]==a)["status"],"LEASED")
                    s.stop(project)
                    if resume_fixture:
                        s.stop(project,False)
                    if wrong_generation:
                        with s.tx():
                            s.db.execute("UPDATE tasks SET generation=generation+1 WHERE id=?",(a,))
            return observe(fixtures,op,name)
        return a,b,observed,trigger

    def check_rows(self,a,b,b_status):
        snap=self.snapshot()
        rows={t["id"]:t for t in snap["tasks"]}
        self.assertEqual((rows[a]["status"],rows[a]["reason"],rows[a]["attempts"],rows[a]["owner"],rows[a]["lease_until"]),
                         ("BLOCK","STOP_EFFECT_OUTCOME_UNKNOWN",1,None,None))
        self.assertEqual(rows[b]["status"],b_status)
        return snap

    def test_project_stop_continues_same_bounded_invocation(self):
        a,b,observed,trigger=self.stop_during_observe("p")
        with patch("jarvis.core.observe",side_effect=trigger):
            state=serve(self.db,self.fixtures,.1,2,1)
        self.assertEqual((state["phase"],state["reason"],state["blocked"],state["verified"]),("EXITED","WAKE_LIMIT",1,1))
        self.assertEqual(observed,["a.txt","b.txt","b.txt"])
        snap=self.check_rows(a,b,"DONE_VERIFIED")
        self.assertEqual({r["task_id"] for r in snap["receipts"]},{b})
        self.assertFalse(snap["global_stop"])

    def test_global_stop_never_continues(self):
        a,b,observed,trigger=self.stop_during_observe(None)
        with patch("jarvis.core.observe",side_effect=trigger):
            state=serve(self.db,self.fixtures,.1,2,1)
        self.assertEqual((state["phase"],state["reason"],state["last_result"],state["verified"]),("EXITED","GLOBAL_STOP","STOP",0))
        self.assertEqual(observed,["a.txt"])
        snap=self.check_rows(a,b,"PENDING")
        self.assertTrue(snap["global_stop"])
        self.assertEqual(snap["receipts"],[])

    def test_fixture_resume_does_not_readmit_quarantined_task(self):
        a,b,observed,trigger=self.stop_during_observe("p",resume_fixture=True)
        with patch("jarvis.core.observe",side_effect=trigger):
            state=serve(self.db,self.fixtures,.1,2,1)
        self.assertEqual((state["blocked"],state["verified"]),(1,1))
        snap=self.check_rows(a,b,"DONE_VERIFIED")
        self.assertEqual({r["task_id"] for r in snap["receipts"]},{b})
        self.assertEqual(observed.count("a.txt"),1)

    def test_stale_refusal_without_persisted_quarantine_remains_error(self):
        a,b=self.pair()
        with patch.object(Store,"finish",side_effect=Refusal("STALE_OR_STOPPED_LEASE")):
            with self.assertRaisesRegex(Refusal,"STALE_OR_STOPPED_LEASE"):
                serve(self.db,self.fixtures,.1,2,1)
        rows={t["id"]:t for t in self.snapshot()["tasks"]}
        self.assertEqual((rows[a]["status"],rows[b]["status"]),("LEASED","PENDING"))
        self.assertEqual(self.state()["phase"],"ERROR")

    def test_wrong_quarantine_generation_remains_error(self):
        a,b,observed,trigger=self.stop_during_observe("p",wrong_generation=True)
        with patch("jarvis.core.observe",side_effect=trigger):
            with self.assertRaisesRegex(Refusal,"STALE_OR_STOPPED_LEASE"):
                serve(self.db,self.fixtures,.1,2,1)
        self.check_rows(a,b,"PENDING")
        self.assertEqual(self.state()["phase"],"ERROR")
        self.assertEqual(self.snapshot()["receipts"],[])

    def test_unrelated_refusal_remains_error(self):
        self.pair()
        with patch.object(Store,"finish",side_effect=Refusal("OTHER_REFUSAL")):
            with self.assertRaisesRegex(Refusal,"OTHER_REFUSAL"):
                serve(self.db,self.fixtures,.1,2,1)
        self.assertEqual(self.state()["phase"],"ERROR")
        self.assertEqual(self.snapshot()["receipts"],[])
