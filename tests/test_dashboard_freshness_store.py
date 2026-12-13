"""L09A read-only integration with the existing Store/Workspace, no HTTP/network."""
import ast
import copy
import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from jarvis.core import Store, digest
from jarvis.dashboard import render
from jarvis.pilot import Workspace

ROOT=Path(__file__).resolve().parents[1]
NOW=1_800_000_000.0

class FreshnessStoreTests(unittest.TestCase):
    def test_persisted_lease_and_observation_are_not_rewritten(self):
        with tempfile.TemporaryDirectory(prefix="l09a-",dir=ROOT) as td:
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
                store.submit("synthetic-view","line_count","fixture.txt",1,digest(data),label="<script>fixture</script>")
                lease=store.claim("fixture-owner",seconds=30,now=NOW-10)
                self.assertEqual(lease["lease_until"],NOW+20)
                hb.write_text(json.dumps({"phase":"EXITED","reason":"WAKE_LIMIT","pid":1,"observed_at":NOW-2,"alive":True}))
                before=w.status(store)
                frozen=copy.deepcopy(before)
                dbhash=digest(w.db.read_bytes())
                hhash=digest(hb.read_bytes())
                for instant,age,word in ((NOW,2,"non échu à la lecture"),(NOW+20,22,"expiré à la lecture"),(NOW+21,23,"expiré à la lecture")):
                    with self.subTest(instant=instant),patch("jarvis.dashboard.time.time",return_value=instant):
                        body=render(w.status(store),read_at=instant)
                        self.assertIn("Statut enregistré : LEASED",body)
                        self.assertIn(word,body)
                        self.assertIn(f"Ancienneté à la lecture : {age} s",body)
                        self.assertIn("Statut scheduler enregistré : EXITED / WAKE_LIMIT",body)
                        self.assertIn("Présence réelle du processus : UNKNOWN",body)
                        self.assertIn("&lt;script&gt;fixture&lt;/script&gt;",body)
                        self.assertEqual(w.status(store),frozen)
                        self.assertEqual(digest(w.db.read_bytes()),dbhash)
                        self.assertEqual(digest(hb.read_bytes()),hhash)
                self.assertEqual(before,frozen)
                hb.unlink() # test fixture only, not a render side-effect
                with patch("jarvis.dashboard.time.time",return_value=NOW):
                    self.assertIn("Dernier observed_at : UNKNOWN",render(w.status(store),read_at=NOW))
                self.assertFalse(hb.exists())
                hb.write_text(json.dumps({"phase":"RUNNING","observed_at":NOW+1}))
                with patch("jarvis.dashboard.time.time",return_value=NOW):
                    body=render(w.status(store),read_at=NOW)
                    self.assertIn("Ancienneté à la lecture : UNKNOWN (horodatage futur)",body)
                    self.assertIn("Présence réelle du processus : UNKNOWN",body)
                self.assertEqual(digest(w.db.read_bytes()),dbhash)
                print("FIXTURE_DB_UNCHANGED",dbhash,"ORIGINAL_OBSERVATION_SHA256",hhash)

if __name__=="__main__":unittest.main(verbosity=2)
