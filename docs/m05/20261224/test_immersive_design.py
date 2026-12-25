"""Structural tests for a proposed presentation graph; no app, audio, network, or provider."""
import collections
import json
from pathlib import Path
import unittest

P = Path(__file__).with_name("M05-immersif-delta-S44-S51.json")
if not P.exists():
    P = Path(__file__).with_name("immersive-delta.json")
J = json.loads(P.read_text())
V = {x["id"] for x in J["screens_delta"]}
E = J["transitions_delta"]
I = {x["id"]: x for x in E}

class DesignTest(unittest.TestCase):
    def test_baseline(self):
        self.assertEqual(J["baseline_unchanged"], {"sfd":44,"views":184,"transitions":769,"requirements":628})
    def test_counts(self):
        self.assertEqual((len(J["sfd_delta"]),len(V),len(E),len(J["owner_requirements"])), (8,16,66,10))
    def test_distinct_origins(self):
        self.assertEqual(V, {f"V{i:02}" for i in range(16)})
        self.assertEqual({x["id"] for x in J["sfd_delta"]},{f"S{i:02}" for i in range(44,52)})
    def test_no_duplicates(self):
        self.assertEqual(len(E),len(I))
        self.assertEqual(len(E),len({(x["source"],x["target"],x["gesture_or_event"]) for x in E}))
    def test_reachability(self):
        seen={"H01","H02","C16","A08"}
        queue=collections.deque(seen)
        while queue:
            s=queue.popleft()
            for e in E:
                if e["source"]==s and e["target"] not in seen:
                    seen.add(e["target"])
                    queue.append(e["target"])
        self.assertTrue(V<=seen)
    def test_req_covered(self):
        ids={x["id"] for x in J["sfd_delta"]}
        self.assertEqual(ids,set.union(*(set(x["sfd"].split(",")) for x in J["owner_requirements"])))
        self.assertTrue(all(set(x["sfd"].split(","))<=ids for x in J["screens_delta"]))
    def test_only_admission(self):
        actual=[x for x in E if x["class"]=="ADMISSION"]
        self.assertEqual([(x["id"],x["source"],x["target"]) for x in actual],[("IMT022","V06","V07")])
        self.assertIn("engine explicite",actual[0]["guard"])
    def test_unknown_ack_not_replay(self):
        self.assertEqual(I["IMT026"]["target"],"C19")
        self.assertEqual(I["IMT027"]["target"],"C21")
        self.assertIn("ne pas renvoyer",I["IMT064"]["guard"])
    def test_stop_label(self):
        self.assertEqual(I["IMT031"]["target"],"G01")
        self.assertIn("global",I["IMT031"]["gesture_or_event"])
        self.assertNotEqual(I["IMT031"]["class"],"ADMISSION")
    def test_resume_not_replay(self):
        for eid in ["IMT062","IMT063","IMT064","IMT065"]:
            self.assertEqual(I[eid]["source"],"A08")
            self.assertEqual(I[eid]["class"],"LOOKUP")
        self.assertEqual(I["IMT063"]["target"],"V08")
    def test_restore_audio_never_automatic(self):
        self.assertIn("ne reprendre ni micro ni parole automatiquement",I["IMT063"]["guard"])
    def test_voice_readback(self):
        self.assertEqual(I["IMT034"]["source"],"V08")
        self.assertIn("original",I["IMT034"]["guard"])
        self.assertIn("aucune inférence",I["IMT043"]["guard"])
    def test_rights_global_precedence(self):
        g=J["universal_precedence"]
        self.assertEqual([x["priority"] for x in g],[1,2,3])
        self.assertEqual(g[0]["target"],"A06")
        self.assertTrue(all(x["from"]=="ALL_V_STATES" for x in g))
        self.assertIn("No send",g[0]["effects"])
    def test_neutral_draft_no_rights(self):
        self.assertEqual(I["IMT051"]["class"],"LOCAL")
        self.assertIn("aucun contenu projet",I["IMT051"]["guard"])
        self.assertIn("aucun envoi",I["IMT051"]["guard"])
    def test_exit_keeps_mission(self):
        self.assertEqual(I["IMT032"]["target"],"V14")
        self.assertIn("sans arrêter mission",I["IMT032"]["gesture_or_event"])
        self.assertIn("aucun STOP mission implicite",I["IMT053"]["guard"])
    def test_mic_permission(self):
        self.assertIn("au geste explicite",I["IMT008"]["guard"])
        self.assertEqual(I["IMT010"]["target"],"V12")
    def test_status_not_qualification(self):
        self.assertEqual(J["status"],"PROPOSED_DESIGN_UNAPPROVED_NO_AUDIO_NO_POST_NO_BUILD")
        self.assertTrue(J["checks"]["no_qualification_claim"])
    def test_voice_contracts(self):
        self.assertEqual({x["id"] for x in J["voice_contracts"]},
                         {"VOICE_CAPABILITY","VOICE_SESSION","VOICE_DRAFT","VOICE_PLAYBACK"})
if __name__=="__main__":unittest.main(verbosity=2)
