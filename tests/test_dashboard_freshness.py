"""L09A: deterministic pure-render tests on fictitious snapshots, no services."""
import copy
import hashlib
import unittest
from unittest.mock import patch
from jarvis.dashboard import render

NOW = 1_800_000_000.0

def fixture(beat=None, status="LEASED", lease=NOW+60):
    return {
        "global_stop": True,
        "projects": [{"id": "synthetic-view", "stopped": True}],
        "tasks": [{"id": "t1", "project": "synthetic-view", "status": status,
                   "label": "<script>alert(1)</script>", "op": "line_count",
                   "generation": 2, "source_sha": "b"*64, "lease_until": lease}],
        "origins": {"t1": {"commit": "a"*40}},
        "receipts": [], "scheduler_last_observation": beat,
        "scheduler_liveness": "NOT_ASSERTED_FROM_HEARTBEAT",
    }

def view(snapshot, now=NOW):
    with patch("jarvis.dashboard.time.time", return_value=now):
        return render(snapshot,read_at=now)

class DashboardFreshnessTests(unittest.TestCase):
    def test_recent_and_old_same_recorded_phase(self):
        recent = fixture({"phase":"RUNNING", "reason":"fixture", "observed_at":NOW-2})
        old = fixture({"phase":"RUNNING", "reason":"fixture", "observed_at":NOW-86402})
        a, b = view(recent), view(old)
        print("WITNESS recent", hashlib.sha256(a.encode()).hexdigest(),
              "old", hashlib.sha256(b.encode()).hexdigest())
        self.assertNotEqual(a,b)
        for body in (a,b):
            self.assertIn("Statut scheduler enregistré : RUNNING / fixture",body)
            self.assertIn("Présence réelle du processus : UNKNOWN",body)
        self.assertIn("Ancienneté à la lecture : 2 s",a)
        self.assertIn("Ancienneté à la lecture : 86402 s",b)
        self.assertIn("Dernier observed_at : 2027-01-15T07:59:58+00:00",a)
    def test_absent_or_malformed_observation(self):
        for beat in (None, {}, [], "RUNNING", {"phase":"WAITING"}):
            with self.subTest(beat=beat):
                body=view(fixture(beat))
                self.assertIn("Dernier observed_at : UNKNOWN",body)
                self.assertIn("Ancienneté à la lecture : UNKNOWN",body)
                self.assertIn("Présence réelle du processus : UNKNOWN",body)
    def test_invalid_and_future_observation(self):
        for value in (True,False,"1800000000",{},[],float("nan"),float("inf"),float("-inf"),10**400,-1,NOW+0.001):
            with self.subTest(value=value):
                body=view(fixture({"phase":"RUNNING","observed_at":value}))
                self.assertIn("Ancienneté à la lecture : UNKNOWN",body)
                self.assertNotIn("Ancienneté à la lecture : 0 s",body)
                self.assertIn("Présence réelle du processus : UNKNOWN",body)
        body=view(fixture({"phase":"RUNNING","observed_at":NOW+1}))
        self.assertIn("futur",body)
    def test_epoch_zero_and_current_observation(self):
        for observed,age in ((0,1800000000),(NOW,0),(NOW-0.25,0)):
            with self.subTest(observed=observed):
                body=view(fixture({"phase":"RUNNING","observed_at":observed}))
                self.assertIn(f"Ancienneté à la lecture : {age} s",body)
                self.assertIn("Présence réelle du processus : UNKNOWN",body)
    def test_lease_boundary_and_recorded_status(self):
        for lease, expected in ((NOW-1,"expiré à la lecture"),(NOW,"expiré à la lecture"),(NOW+1,"non échu à la lecture")):
            with self.subTest(lease=lease):
                snap=fixture({"phase":"RUNNING","observed_at":NOW},lease=lease)
                body=view(snap)
                self.assertIn("Statut enregistré : LEASED",body)
                self.assertIn("Échéance du bail :",body)
                self.assertIn(expected,body)
                self.assertIn("Présence réelle du processus : UNKNOWN",body)
        self.assertIn("2027-01-15T08:00:00+00:00",view(fixture(lease=NOW)))
    def test_invalid_and_missing_lease(self):
        for lease in (None,True,"1800000000",float("nan"),float("inf"),10**400,-1,{}):
            with self.subTest(lease=lease):
                body=view(fixture(lease=lease))
                self.assertIn("Échéance du bail : UNKNOWN",body)
                self.assertNotIn("non échu à la lecture",body)
        snap=fixture(status="PENDING",lease=None)
        self.assertIn("aucun bail enregistré",view(snap))
        del snap["tasks"][0]["lease_until"]
        self.assertIn("aucun bail enregistré",view(snap))
        snap["tasks"][0]["status"]="LEASED"
        self.assertIn("Échéance du bail : UNKNOWN",view(snap))
    def test_read_only_and_escaped_recorded_fields(self):
        snap=fixture({"phase":"<script>RUNNING</script>","reason":"<img src=x>",
                      "observed_at":NOW,"pid":1,"alive":True},lease=NOW-1)
        snap["scheduler_liveness"]="LIVE"
        before=copy.deepcopy(snap)
        body=view(snap)
        self.assertEqual(snap,before)
        self.assertIn("STOP global : ACTIF",body)
        self.assertIn("STOP projet",body)
        self.assertIn("a"*40,body);self.assertIn("b"*64,body)
        self.assertIn("&lt;script&gt;RUNNING&lt;/script&gt;",body)
        self.assertIn("&lt;img src=x&gt;",body)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;",body)
        self.assertNotIn("<script>",body)
        self.assertIn("Présence réelle du processus : UNKNOWN",body)
        self.assertIn("présence du processus non affirmée",body)
    def test_one_clock_reference_per_render(self):
        snap=fixture({"phase":"RUNNING","observed_at":NOW},lease=NOW)
        with patch("jarvis.dashboard.time.time",side_effect=[NOW,NOW+100]) as clock:
            body=render(snap,read_at=NOW)
        self.assertEqual(clock.call_count,1)
        self.assertIn("Ancienneté à la lecture : 0 s",body)
        self.assertIn("expiré à la lecture",body)

if __name__=="__main__":
    unittest.main(verbosity=2)
