import copy
import unittest
from jarvis.dashboard import render


class DashboardQuarantineReasonTests(unittest.TestCase):
    def snapshot(self):
        def task(ident, project, status, reason):
            return dict(id=ident, project=project, status=status, reason=reason,
                        label=ident, op="line_count", generation=2,
                        lease_until=None, source_sha="synthetic")
        return dict(projects=[dict(id="a", stopped=True), dict(id="b", stopped=False)],
                    tasks=[task("a-task", "a", "BLOCK", "STOP_EFFECT_OUTCOME_UNKNOWN"),
                           task("b-task", "b", "PENDING", None)],
                    origins={}, receipts=[], global_stop=False)

    def test_quarantine_reason_survives_resume_without_claiming_completion(self):
        snap = self.snapshot()
        for stopped in (True, False):
            snap["projects"][0]["stopped"] = stopped
            body = render(snap, read_at=1)
            self.assertIn("Motif enregistré : STOP_EFFECT_OUTCOME_UNKNOWN", body)
            self.assertIn("issue de l'effet non établie".replace("'", "&#x27;"), body)
            self.assertIn('Blocages/PARK<div class="num">1</div>', body)
            self.assertIn('Tâches vérifiées<div class="num">0</div>', body)
            self.assertEqual("STOP projet" in body, stopped)

    def test_unknown_missing_and_untrusted_reasons_are_not_disclosed(self):
        for reason in (None, "", "UNRELATED_BLOCK", "<script>PRIVATE_SENTINEL</script>", {}, []):
            with self.subTest(reason=reason):
                snap = self.snapshot()
                snap["tasks"][0]["reason"] = reason
                body = render(snap, read_at=1)
                self.assertIn("Motif enregistré : UNKNOWN (motif absent ou non reconnu)", body)
                self.assertNotIn("STOP_EFFECT_OUTCOME_UNKNOWN", body)
                self.assertNotIn("PRIVATE_SENTINEL", body)
        snap = self.snapshot()
        del snap["tasks"][0]["reason"]
        self.assertIn("Motif enregistré : UNKNOWN", render(snap, read_at=1))

    def test_park_unknown_and_non_blocked_task_do_not_claim_quarantine(self):
        snap = self.snapshot()
        snap["tasks"][0]["status"] = "PARK"
        snap["tasks"][1]["reason"] = "STOP_EFFECT_OUTCOME_UNKNOWN"
        body = render(snap, read_at=1)
        self.assertIn("Motif enregistré : UNKNOWN", body)
        self.assertNotIn("STOP_EFFECT_OUTCOME_UNKNOWN", body)
        self.assertEqual(body.count("Motif enregistré :"), 1)

    def test_render_preserves_snapshot_and_independent_project(self):
        snap = self.snapshot()
        before = copy.deepcopy(snap)
        body = render(snap, read_at=1)
        self.assertEqual(snap, before)
        self.assertIn("Statut enregistré : PENDING", body)
        self.assertEqual(body.count("Motif enregistré : STOP_EFFECT_OUTCOME_UNKNOWN"), 1)
        self.assertNotIn("Motif enregistré :", body.split("<h2>b</h2>", 1)[1])

    def test_existing_escaping_unchanged(self):
        snap = self.snapshot()
        snap["tasks"][0]["label"] = "<script>label</script>"
        body = render(snap, read_at=1)
        self.assertIn("&lt;script&gt;label&lt;/script&gt;", body)
        self.assertNotIn("<script>label</script>", body)


if __name__ == "__main__":
    unittest.main()
