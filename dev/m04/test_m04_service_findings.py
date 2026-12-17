"""DEV integration on the profiled M03 Store with M06 review and M05 renderer."""
from contextlib import contextmanager
from copy import deepcopy
import json
import secrets
import unittest
from unittest.mock import patch

from jarvis.core import canonical, digest, Refusal
from jarvis.dashboard import render_consultation
from jarvis.m04_findings import reviewed_brief
from jarvis.m04_mission import review_inputs
from jarvis.m06_review import review
import test_m04_profiled_service as fixtures

cases = fixtures.cases


def setUpModule():
    fixtures.setUpModule()


@contextmanager
def reviewed(queries=None):
    """The actual lease belongs to M03. Only the test attempt label is ephemeral."""
    with fixtures.subject(queries) as (f, bound, auth, event):
        attempt = secrets.token_hex(32)

        def state():
            bound.assert_current()
            selected, = f.events()
            env = json.loads(f.authorization.envelope)
            return dict(project=selected["project"], task_id=selected["id"],
                        request_digest=env["request_digest"], objective_version=env["objective_version"],
                        owner=selected["owner"], generation=selected["generation"],
                        profiled_fence_sha256=selected["profiled_fence_sha256"], attempt_id=attempt)

        expected = state()
        packet = fixtures.read(f, bound, auth, event)
        handoff, wires = review_inputs(packet)
        sources = dict(cases.SOURCES)  # independently held by the synthetic fixture
        with patch.object(f.memory, "read_document", side_effect=AssertionError("extra read")):
            receipt = review(handoff=handoff, wires=wires, sources=sources,
                             current=lambda: dict(state(), active=True, stop=False), expected=expected)
            anchor = digest(canonical({k: v for k, v in receipt.items() if k != "review_sha256"}).encode())
            keys = dict(expected_review_sha256=anchor, expected_attempt_id=attempt,
                        expected_profiled_fence=expected["profiled_fence_sha256"], minimum_contents=2)

            def render(path):
                selection = dict(project="alpha", task_id=f.ident, path=path,
                                 commit=json.loads(auth.envelope)["commit"],
                                 profiled_fence_sha256=expected["profiled_fence_sha256"])
                output = fixtures.select(packet, bound, auth, path)
                return render_consultation(output, selection=selection, handoff=handoff, review=receipt,
                                           expected_profiled_fence=keys["expected_profiled_fence"],
                                           expected_review_sha256=anchor, bound=bound)

            bound.assert_current()
            yield packet, receipt, keys, render
            bound.assert_current()


class ReviewedFindings(unittest.TestCase):
    def test_partial_coverage_does_not_convert_missing_to_zero(self):
        with reviewed() as (packet, receipt, keys, render):
            result = reviewed_brief(packet, receipt, **keys)
            self.assertEqual(result["review"], "DEV_TEXT_REVIEWED")
            self.assertEqual(len(result["path_reviews"]), 3)
            by_key = {r["query"]: r for r in result["findings"]}
            alpha = by_key["alpha"]
            self.assertEqual(alpha["matching_paths"], [cases.A, cases.B])
            self.assertEqual(alpha["not_requested_paths"], [cases.C])
            self.assertEqual((alpha["lower_bound"], alpha["upper_bound"], alpha["verdict"]),
                             (1, 2, "UNKNOWN"))
            negative = by_key["ABSENT_A"]
            self.assertEqual(negative["not_requested_paths"], [cases.B, cases.C])
            self.assertEqual(negative["absent_paths"], [cases.A])
            self.assertEqual((negative["lower_bound"], negative["upper_bound"], negative["verdict"]),
                             (0, 1, "BELOW"))
            self.assertNotIn("citation_sha256", alpha["references"][0])
            self.assertFalse(result["authority_granted"])
            self.assertEqual(result["task_finish"], "NOT_EXECUTED")
            self.assertIn("alpha shared proof", render(cases.A))

    def test_comparison_keeps_partial_alternative_open(self):
        from jarvis.m04_comparison import compare_fr
        queries = {cases.A: ["alpha", "ABSENT_A"], cases.B: ["alpha"], cases.C: ["gamma"]}
        with reviewed(queries) as (packet, receipt, keys, _):
            summary = compare_fr(reviewed_brief(packet, receipt, **keys))
            self.assertTrue(summary.startswith("Comparaison incomplète"))
            self.assertIn("Non interrogés : " + cases.C, summary)
            self.assertIn("seuil indéterminé", summary)
            self.assertIn("de 1 à 2 contenus", summary)
            self.assertNotIn("gamma unique proof", summary)

    def test_two_distinct_contents_but_only_one_path_shown(self):
        with reviewed({p: ["proof"] for p in cases.SOURCES}) as (packet, receipt, keys, render):
            finding, = reviewed_brief(packet, receipt, **keys)["findings"]
            self.assertEqual((finding["lower_bound"], finding["upper_bound"], finding["verdict"]),
                             (2, 2, "MET"))
            self.assertEqual(len(finding["references"]), 3)
            view = render(cases.C)
            self.assertIn("gamma unique proof", view)
            self.assertNotIn("alpha shared proof", view)

    def test_unqueried_and_verified_zero_have_different_meanings(self):
        for terms, status, marker in (([], "NOT_REQUESTED", "Aucune recherche demandée"),
                                      (["alpha"], "NO_LITERAL_MATCH", "0 ligne correspondante")):
            with self.subTest(status=status), reviewed({cases.C: terms}) as (packet, receipt, keys, render):
                report = reviewed_brief(packet, receipt, **keys)
                detail = report["path_reviews"][-1]
                self.assertEqual(detail["status"], status)
                self.assertIsNone(detail["citation_sha256"])
                self.assertEqual(report["findings"][0]["verdict"], "BELOW" if terms else "UNKNOWN")
                self.assertIn(marker, render(cases.C))

    def test_no_query_anywhere_returns_no_decision(self):
        with reviewed({p: [] for p in cases.SOURCES}) as (packet, receipt, keys, _):
            result = reviewed_brief(packet, receipt, **keys)
            self.assertEqual((result["status"], result["findings"]), ("NOT_REQUESTED", []))

    def test_same_wire_does_not_transfer_another_review_or_attempt(self):
        with reviewed() as (packet, receipt, keys, _):
            for name in ("expected_attempt_id", "expected_profiled_fence", "expected_review_sha256"):
                with self.subTest(anchor=name), self.assertRaises(Refusal):
                    reviewed_brief(packet, receipt, **dict(keys, **{name: "0" * 64}))
            changed = deepcopy(receipt)
            changed["paths"][0]["citation_sha256"] = receipt["paths"][1]["citation_sha256"]
            with self.assertRaises(Refusal):
                reviewed_brief(packet, changed, **keys)
            with self.assertRaises(Refusal):
                reviewed_brief(packet, receipt, **dict(keys, minimum_contents=True))


if __name__ == "__main__":
    unittest.main()
