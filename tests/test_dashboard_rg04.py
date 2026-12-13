"""RG04: actual read witness vs rendering time; no HTTP or real projects."""
import hashlib
import unittest
from unittest.mock import MagicMock,patch
from jarvis import dashboard

T=1_800_000_000.0

def fixture():
    return {"projects":[],"tasks":[],"receipts":[],"origins":{},
            "global_stop":False,"scheduler_last_observation":None,
            "scheduler_liveness":"NOT_ASSERTED_FROM_HEARTBEAT"}

class ReadWitnessTests(unittest.TestCase):
    def test_r03_same_fixture_two_successful_reads(self):
        snap=fixture()
        w=MagicMock()
        w.status.return_value=snap
        store=MagicMock()
        with patch.object(dashboard,"Store",return_value=store):
            pages=[]
            for instant,stamp in ((T,"2027-01-15T08:00:00+00:00"),
                                  (T+600,"2027-01-15T08:10:00+00:00")):
                with patch.object(dashboard.time,"time",return_value=instant):
                    # On the original candidate, reproduce the old read/render path.
                    if hasattr(dashboard,"_read_snapshot"):
                        read,at=dashboard._read_snapshot(w)
                        body=dashboard.render(read,read_at=at)
                    else:
                        with dashboard.Store(w.db,w.cache) as s:read=w.status(s)
                        body=dashboard.render(read)
                    pages.append(body)
            hashes=[hashlib.sha256(p.encode()).hexdigest() for p in pages]
            print("R03_SHA256",*hashes)
            self.assertNotEqual(*pages)
            for body,stamp in zip(pages,("2027-01-15T08:00:00+00:00","2027-01-15T08:10:00+00:00")):
                self.assertIn("Dernière lecture réussie : "+stamp,body)
                self.assertIn("Dernier observed_at : UNKNOWN",body)
                self.assertIn("Présence réelle du processus : UNKNOWN",body)
        self.assertEqual(w.status.call_count,2)

    def test_unattested_render_does_not_invent_read(self):
        snap=fixture()
        snap["read_at"]=T
        snap["last_successful_read_at"]=T
        for instant in (T,T+600):
            with patch.object(dashboard.time,"time",return_value=instant):
                body=dashboard.render(snap)
            self.assertIn("Dernière lecture réussie : UNKNOWN",body)
            self.assertIn("Dernier observed_at : UNKNOWN",body)

    def test_signal_distinct_from_read(self):
        snap=fixture()
        snap["scheduler_last_observation"]={"phase":"RUNNING","observed_at":T-600}
        with patch.object(dashboard.time,"time",return_value=T):
            body=dashboard.render(snap,read_at=T-2)
        self.assertIn("Dernière lecture réussie : 2027-01-15T07:59:58+00:00",body)
        self.assertIn("Dernier observed_at : 2027-01-15T07:50:00+00:00",body)

    def test_failed_read_never_captures_success_timestamp(self):
        for where in ("constructor","enter","status","exit"):
            with self.subTest(where=where):
                w=MagicMock(); w.status.return_value=fixture()
                store=MagicMock()
                err=RuntimeError("fixture failure")
                if where=="enter":store.__enter__.side_effect=err
                if where=="status":w.status.side_effect=err
                if where=="exit":store.__exit__.side_effect=err
                with patch.object(dashboard,"Store",return_value=store,
                                  side_effect=err if where=="constructor" else None), \
                     patch.object(dashboard.time,"time") as clock:
                    with self.assertRaisesRegex(RuntimeError,"fixture failure"):
                        dashboard._read_snapshot(w)
                    clock.assert_not_called()

    def test_invalid_or_future_witness(self):
        for at in (None,True,"1800000000",float("nan"),float("inf"),-1,10**400,T+1):
            with self.subTest(at=at),patch.object(dashboard.time,"time",return_value=T):
                body=dashboard.render(fixture(),read_at=at)
                self.assertIn("Dernière lecture réussie : UNKNOWN",body)
                self.assertIn("Présence réelle du processus : UNKNOWN",body)

if __name__=="__main__":unittest.main(verbosity=2)
