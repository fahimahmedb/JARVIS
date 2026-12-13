"""L09A temporal reserve: a snapshot is evaluated at its attested read."""
import hashlib
import unittest
from unittest.mock import patch
from jarvis.dashboard import render
from test_dashboard_freshness import fixture, NOW

def page(snap, at, now):
    with patch("jarvis.dashboard.time.time",return_value=now):
        return render(snap,read_at=at)

class TemporalTests(unittest.TestCase):
    def test_delayed_render_cannot_age_or_expire_old_snapshot(self):
        snap=fixture({"phase":"RUNNING","observed_at":NOW-2},lease=NOW+20)
        early=page(snap,NOW,NOW)
        late=page(snap,NOW,NOW+600)
        print("TEMPORAL_SHA256",*(hashlib.sha256(p.encode()).hexdigest() for p in (early,late)))
        self.assertEqual(early,late)
        self.assertIn("Ancienneté à la lecture : 2 s",late)
        self.assertIn("non échu à la lecture",late)
        self.assertIn("Statut enregistré : LEASED",late)
        self.assertIn("Présence réelle du processus : UNKNOWN",late)

    def test_fresh_read_alone_changes_age_and_expiry(self):
        snap=fixture({"phase":"RUNNING","observed_at":NOW-2},lease=NOW+20)
        for at,age,state in ((NOW,2,"non échu à la lecture"),(NOW+20,22,"expiré à la lecture"),(NOW+600,602,"expiré à la lecture")):
            with self.subTest(at=at):
                body=page(snap,at,NOW+1000)
                self.assertIn(f"Ancienneté à la lecture : {age} s",body)
                self.assertIn(state,body)
                self.assertIn("Statut enregistré : LEASED",body)

    def test_no_valid_read_no_temporal_claim(self):
        snap=fixture({"phase":"RUNNING","observed_at":NOW-2},lease=NOW+20)
        snap["read_at"]=NOW
        for at in (None,True,"1800000000",float("nan"),float("inf"),-1,10**400,NOW+601):
            with self.subTest(at=at):
                body=page(snap,at,NOW+600)
                self.assertIn("Dernière lecture réussie : UNKNOWN",body)
                self.assertIn("Dernier observed_at : 2027-01-15T07:59:58+00:00",body)
                self.assertIn("Ancienneté à la lecture : UNKNOWN",body)
                self.assertIn("Échéance du bail : 2027-01-15T08:00:20+00:00 · UNKNOWN",body)
                self.assertNotIn("expiré à la lecture",body)
                self.assertNotIn("non échu à la lecture",body)
                self.assertIn("Présence réelle du processus : UNKNOWN",body)

    def test_post_read_signal_stays_future_even_after_its_time(self):
        snap=fixture({"phase":"RUNNING","observed_at":NOW+1},lease=NOW+20)
        body=page(snap,NOW,NOW+600)
        self.assertIn("Dernier observed_at : 2027-01-15T08:00:01+00:00",body)
        self.assertIn("Ancienneté à la lecture : UNKNOWN (horodatage futur)",body)

    def test_bad_render_clock_and_clock_rollback(self):
        snap=fixture({"phase":"RUNNING","observed_at":NOW-2},lease=NOW+20)
        for now in (NOW-1,float("nan"),float("inf"),None):
            with self.subTest(now=now):
                body=page(snap,NOW,now)
                self.assertIn("Dernière lecture réussie : UNKNOWN",body)
                self.assertIn("Ancienneté à la lecture : UNKNOWN",body)
                self.assertIn("Échéance du bail : 2027-01-15T08:00:20+00:00 · UNKNOWN",body)

if __name__=="__main__":unittest.main(verbosity=2)
