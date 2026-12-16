import json
from unittest.mock import patch
from test_daemon import DaemonTests
from jarvis.core import Store, Refusal, digest, observe
from jarvis.daemon import serve

class InFlightStopConsumerTests(DaemonTests):
    def test_project_stop_during_observe_characterization(self):
        data=b"x\n"
        (self.fixtures/"a.txt").write_bytes(data)
        (self.fixtures/"b.txt").write_bytes(data)
        with Store(self.db,self.fixtures) as s:
            a=s.submit("p","line_count","a.txt",1,digest(data),priority=100)["task_id"]
            b=s.submit("q","line_count","b.txt",1,digest(data))["task_id"]
        observed=[]
        def stop_in_observe(fixtures,op,name):
            observed.append(name)
            if name=="a.txt":
                with Store(self.db,self.fixtures) as s:
                    self.assertEqual(next(t for t in s.status()["tasks"] if t["id"]==a)["status"],"LEASED")
                    s.stop("p")
            return observe(fixtures,op,name)
        with patch("jarvis.core.observe",side_effect=stop_in_observe):
            with self.assertRaisesRegex(Refusal,"STALE_OR_STOPPED_LEASE"):
                serve(self.db,self.fixtures,.1,2,1)
        snap=self.snapshot()
        rows={t["id"]:t for t in snap["tasks"]}
        self.assertEqual(observed,["a.txt"])
        self.assertEqual((rows[a]["status"],rows[a]["reason"],rows[a]["attempts"]),("BLOCK","STOP_EFFECT_OUTCOME_UNKNOWN",1))
        self.assertEqual(rows[b]["status"],"PENDING")
        self.assertEqual(snap["receipts"],[])
        self.assertFalse(snap["global_stop"])
        self.assertEqual((self.state()["phase"],self.state()["reason"]),("ERROR","Refusal"))
        print("OBSERVED_PROJECT_STOP_IN_FLIGHT: A=BLOCK B=PENDING receipts=0 daemon=ERROR global_stop=false")
        # A separate bounded invocation on the same synthetic DB can recover B;
        # this is not automatic continuation within the failed invocation.
        state=serve(self.db,self.fixtures,.1,2,1)
        self.assertEqual(state["verified"],1)
        rows={t["id"]:t for t in self.snapshot()["tasks"]}
        self.assertEqual((rows[a]["status"],rows[b]["status"]),("BLOCK","DONE_VERIFIED"))
        self.assertEqual({r["task_id"] for r in self.snapshot()["receipts"]},{b})
        print("OBSERVED_SEPARATE_FIXTURE_INVOCATION: A=BLOCK B=DONE_VERIFIED")
