"""RG04: actual Store/Workspace read, error and recovery, without HTTP."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from jarvis import dashboard
from jarvis.core import Store, digest
from jarvis.pilot import Workspace

ROOT=Path(__file__).resolve().parents[1]
T=1_800_000_000.0

class ReadWitnessStoreTests(unittest.TestCase):
    def test_native_read_failure_does_not_refresh_witness(self):
        with tempfile.TemporaryDirectory(prefix="rg04-",dir=ROOT) as td:
            base=Path(td)
            root=base/"synthetic-view"
            root.mkdir()
            (root/"repos").mkdir()
            (root/"cache").mkdir()
            (root/"catalog.json").write_text(json.dumps({"projects":[{"repo":"synthetic-view","project":"synthetic-view"}]}))
            w=Workspace("synthetic-view",base=base)
            hb=w.db.with_suffix(".scheduler.json")
            with Store(w.db,w.cache,create=True):
                pass
            before=digest(w.db.read_bytes())
            with patch.object(dashboard.time,"time",return_value=T):
                snap,at=dashboard._read_snapshot(w)
                first=dashboard.render(snap,read_at=at)
            frozen=copy.deepcopy(snap)
            with patch.object(dashboard.time,"time",return_value=T+600):
                snap2,at2=dashboard._read_snapshot(w)
                second=dashboard.render(snap2,read_at=at2)
            self.assertEqual(snap,snap2)
            self.assertEqual((at,at2),(T,T+600))
            self.assertNotEqual(first,second)
            self.assertIn("Dernière lecture réussie : 2027-01-15T08:10:00+00:00",second)
            self.assertIn("Dernier observed_at : UNKNOWN",second)
            self.assertFalse(hb.exists())
            hb.write_bytes(b'{"phase":')
            broken=hb.read_bytes()
            # This clock is shared by the module but native read must not call it on failure.
            with patch.object(dashboard.time,"time") as clock:
                with self.assertRaises((ValueError,RuntimeError)):
                    dashboard._read_snapshot(w)
                clock.assert_not_called()
            self.assertEqual(hb.read_bytes(),broken)
            self.assertEqual(digest(w.db.read_bytes()),before)
            with patch.object(dashboard.time,"time",return_value=T+1200):
                self.assertEqual(dashboard.render(snap2,read_at=at2),second)
                self.assertIn("Dernière lecture réussie : UNKNOWN",dashboard.render(snap2))
            self.assertEqual(snap,frozen)
            hb.unlink() # only the fictitious test fixture changes
            with patch.object(dashboard.time,"time",return_value=T+1800):
                recovered,at3=dashboard._read_snapshot(w)
                third=dashboard.render(recovered,read_at=at3)
            self.assertEqual(recovered,frozen)
            self.assertEqual(at3,T+1800)
            self.assertIn("Dernière lecture réussie : 2027-01-15T08:30:00+00:00",third)
            self.assertIn("Présence réelle du processus : UNKNOWN",third)
            self.assertEqual(digest(w.db.read_bytes()),before)
            print("NATIVE_DB_UNCHANGED_SHA256",before)
            print("PASS_NATIVE_READ_ERROR_NO_TIMESTAMP_AND_RECOVERY")

if __name__=="__main__":unittest.main(verbosity=2)
