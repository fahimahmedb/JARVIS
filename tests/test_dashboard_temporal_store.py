"""L09A: temporal claims across actual native read failure and recovery."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from jarvis import dashboard
from jarvis.core import Store, digest
from jarvis.pilot import Workspace

T=1_800_000_000.0
ROOT=Path(__file__).resolve().parents[1]

class TemporalStoreTests(unittest.TestCase):
    def test_failed_read_cannot_advance_age_or_lease(self):
        with tempfile.TemporaryDirectory(prefix="temporal-",dir=ROOT) as td:
            base=Path(td)
            root=base/"synthetic-view"
            root.mkdir()
            (root/"repos").mkdir()
            (root/"cache").mkdir()
            (root/"catalog.json").write_text(json.dumps({"projects":[{"repo":"synthetic-view","project":"synthetic-view"}]}))
            data=b"fixture\n"
            (root/"cache"/"fixture.txt").write_bytes(data)
            w=Workspace("synthetic-view",base=base)
            hb=w.db.with_suffix(".scheduler.json")
            with Store(w.db,w.cache,create=True) as store:
                store.submit("synthetic-view","line_count","fixture.txt",1,digest(data),label="fixture")
                self.assertEqual(store.claim("fixture-owner",seconds=30,now=T-10)["lease_until"],T+20)
            hb.write_text(json.dumps({"phase":"RUNNING","observed_at":T-2}))
            signal=hb.read_bytes()
            db_hash=digest(w.db.read_bytes())
            with patch.object(dashboard.time,"time",return_value=T):
                snap,at=dashboard._read_snapshot(w)
                before=dashboard.render(snap,read_at=at)
            self.assertEqual(at,T)
            self.assertIn("Ancienneté à la lecture : 2 s",before)
            self.assertIn("non échu à la lecture",before)
            self.assertEqual(hb.read_bytes(),signal)
            self.assertEqual(digest(w.db.read_bytes()),db_hash)
            hb.write_bytes(b'{"phase":')
            broken=hb.read_bytes()
            with patch.object(dashboard.time,"time") as clock:
                with self.assertRaises((ValueError,RuntimeError)):
                    dashboard._read_snapshot(w)
                clock.assert_not_called()
            with patch.object(dashboard.time,"time",return_value=T+600):
                self.assertEqual(dashboard.render(snap,read_at=at),before)
                unknown=dashboard.render(snap)
                self.assertIn("Ancienneté à la lecture : UNKNOWN",unknown)
                self.assertIn("Échéance du bail : 2027-01-15T08:00:20+00:00 · UNKNOWN",unknown)
            self.assertEqual(hb.read_bytes(),broken)
            self.assertEqual(digest(w.db.read_bytes()),db_hash)
            hb.write_bytes(signal)
            with patch.object(dashboard.time,"time",return_value=T+600):
                recovered,at2=dashboard._read_snapshot(w)
                after=dashboard.render(recovered,read_at=at2)
            self.assertEqual(snap,recovered)
            self.assertEqual(at2,T+600)
            self.assertIn("Ancienneté à la lecture : 602 s",after)
            self.assertIn("expiré à la lecture",after)
            self.assertIn("Statut enregistré : LEASED",after)
            self.assertIn("Présence réelle du processus : UNKNOWN",after)
            self.assertEqual(digest(w.db.read_bytes()),db_hash)
            self.assertEqual(hb.read_bytes(),signal)
            print("PASS_NATIVE_FAILED_READ_TEMPORAL_FENCE",db_hash,digest(signal))

if __name__=="__main__":unittest.main(verbosity=2)
