"""Observer test only. Does not install a runtime callback or deliver a response."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from dev.m05 import r3_document
from jarvis import dashboard, m04_mission
from jarvis.core import Refusal, digest
from jarvis.model import strict_json
from tools.m03_document_cycle_dev import Scenario, A, B, C


QUERIES = {A: ["proof", "alpha", "gamma", "delta"],
           B: ["proof", "alpha"], C: ["proof", "gamma", "delta"]}
PINS = {
    A: "978b121f737a056f5ec31de0e59815d2c53b088db35b3d56267af9fc21ee41d3",
    B: "69901e5b6f696ae75f68d1924e0c141faf3aff57990cc3de935268f940ed4af7",
    C: "f8851af61ec498286e985a081990b585c4d39fc6d40f56e3f4417e89e539d1ce",
}


class ServiceRead(unittest.TestCase):
    def exercise(self, path, *, stop=False):
        with tempfile.TemporaryDirectory(prefix="m05-observer-") as root:
            s = Scenario(Path(root))
            with s.store:
                s.auth = s.authorize(queries=QUERIES)
                order = s.order(path)
                selection, html = m04_mission.select_current_projection, dashboard.render_consultation
                captured = {}
                observed = []

                def inspect(packet, bound, auth, **options):
                    chosen = selection(packet, bound, auth, **options)
                    self.assertEqual(options["selection"]["path"], order.selected_path)
                    self.assertEqual(auth, order.resolve(order.project, order.task_id))
                    captured.update(packet=packet, bound=bound, authorization=auth, **options)
                    return chosen

                def preview(selected, **options):
                    self.assertIs(captured["bound"], options["bound"])
                    self.assertEqual(captured["selection"], options["selection"])
                    self.assertEqual(captured["expected_profiled_fence"], options["expected_profiled_fence"])
                    # Test-only observation of the controller's already committed
                    # attempt. Never infer the expected ID from the projection.
                    row, = s.store.db.execute(
                        "SELECT detail FROM events WHERE task_id=? AND kind='D04_FIXTURE_ATTEMPT'",
                        (order.task_id,)).fetchall()
                    ident = strict_json(row["detail"])["attempt_id"]
                    captured.update(expected_attempt_id=ident, review=options["review"],
                                    expected_review_sha256=options["expected_review_sha256"])

                    def decode(raw):
                        value = strict_json(raw)
                        if stop:
                            s.store.stop(order.project)
                            observed.append("STOP_COMMITTED")
                        return value

                    with patch.object(r3_document, "strict_json", side_effect=decode):
                        pair = r3_document.read_r3_document(**captured)
                    self.assertEqual(pair["document_sha256"], PINS[path])
                    self.assertEqual(pair["document_sha256"], digest(selected["projection"].encode()))
                    self.assertEqual(pair["document"], strict_json(selected["projection"]))
                    observed.append(pair["document_sha256"])  # never release a document here
                    return html(selected, **options)

                with patch.object(m04_mission, "select_current_projection", side_effect=inspect), \
                        patch.object(dashboard, "render_consultation", side_effect=preview):
                    if stop:
                        try:
                            result = s.sup.cycle(fixture_mission=order)
                        except Refusal:
                            result = {}
                        self.assertEqual(observed, ["STOP_COMMITTED"])
                        self.assertTrue({"consultation","brief","brief_html"}.isdisjoint(result))
                        task, = s.store.status()["tasks"]
                        self.assertEqual((task["status"], task["reason"]),
                                         ("BLOCK", "STOP_EFFECT_OUTCOME_UNKNOWN"))
                        self.assertNotIn("D04_FIXTURE_RENDERED", s.events())
                        self.assertNotIn("DONE_VERIFIED", s.events())
                        self.assertEqual(s.events().count("LEASED"), 1)
                        return None
                    result = s.sup.cycle(fixture_mission=order)

                proof = result["document_observation"]
                self.assertEqual(result["execution"]["reason"], "D04_DEV_LOCAL_CHECK_ONLY")
                self.assertEqual(proof["attempt_id"], captured["expected_attempt_id"])
                self.assertEqual(proof["review_sha256"], captured["expected_review_sha256"])
                self.assertEqual(proof["selected_path"], path)
                self.assertEqual(proof["wire_sha256"], PINS[path])
                self.assertEqual(proof["observations"], 8)
                self.assertEqual(proof["live_mission_finish"], "NOT_EXECUTED")
                self.assertEqual(s.events().count("LEASED"), 1)
                self.assertEqual(observed, [PINS[path]])
                self.assertEqual(digest(result["consultation"].encode()), proof["html_sha256"])
                self.assertEqual(digest(result["brief_html"].encode()), proof["brief_html_sha256"])
                with self.assertRaisesRegex(Refusal, "^R3_DOCUMENT_UNAVAILABLE$"):
                    r3_document.read_r3_document(**captured)
                print("PREVIEW", path, proof["wire_sha256"], "POST_CLOSE_REFUSED", flush=True)
                return proof["attempt_id"]

    def test_one_independently_ordered_path_per_service_cycle(self):
        identities = [self.exercise(path) for path in (A, B, C)]
        self.assertEqual(len(set(identities)), 3)

    def test_stop_after_decode_withholds_both_pages(self):
        self.exercise(A, stop=True)


if __name__ == "__main__":
    unittest.main()
