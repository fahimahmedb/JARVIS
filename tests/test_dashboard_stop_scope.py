import copy
import unittest
from jarvis.dashboard import render

class DashboardStopScopeTests(unittest.TestCase):
    def test_four_registered_stop_combinations(self):
        for global_stop in (False, True):
            for project_stop in (0, 1):
                with self.subTest(global_stop=global_stop, project_stop=project_stop):
                    snapshot={"global_stop":global_stop,"projects":[{"id":"fixture-p","stopped":project_stop}],"tasks":[],"receipts":[],"origins":{}}
                    before=copy.deepcopy(snapshot)
                    body=render(snapshot)
                    local="STOP projet enregistré" if project_stop else "aucun arrêt propre au projet enregistré"
                    scope=("STOP global applicable · " if global_stop else "")+local
                    self.assertIn(f"<h2>fixture-p</h2><p>{scope} · 0 tâche(s)</p>",body)
                    self.assertIn("STOP global : "+("ACTIF" if global_stop else "INACTIF")+" · état enregistré, quiescence non attestée",body)
                    self.assertNotIn("Non arrêté",body)
                    self.assertEqual(snapshot,before)

    def test_global_stop_applies_to_both_projects_without_changing_local_flags(self):
        snapshot={"global_stop":True,"projects":[{"id":"p1","stopped":0},{"id":"p2","stopped":1}],"tasks":[],"receipts":[],"origins":{}}
        before=copy.deepcopy(snapshot)
        body=render(snapshot)
        self.assertIn("<h2>p1</h2><p>STOP global applicable · aucun arrêt propre au projet enregistré",body)
        self.assertIn("<h2>p2</h2><p>STOP global applicable · STOP projet enregistré",body)
        self.assertEqual(snapshot,before)
