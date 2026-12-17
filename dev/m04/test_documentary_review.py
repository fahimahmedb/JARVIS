from pathlib import Path
import os
import unittest

from dev.m04.documentary_review import DocumentaryReview
from dev.m04.l06_review_answer import REPORT_PIN
from jarvis.core import Refusal, canonical

QUESTIONS = ("documents", "tests", "activation", "actuel")


def selection(keys, **tokens):
    return canonical({"choix": [{"question_id": k, "preuve": tokens.get(k)} for k in keys]}).encode()


@unittest.skipUnless(os.getenv("M04_L06_REVIEW") and os.getenv("M04_L06_RECEIPT"), "exact inputs needed")
class DocumentarySelection(unittest.TestCase):
    def setUp(self):
        self.args = dict(report=Path(os.environ["M04_L06_RECEIPT"]).read_bytes(), report_pin=REPORT_PIN,
                         note=Path(os.environ["M04_L06_REVIEW"]).read_bytes())
        self.view = DocumentaryReview(QUESTIONS, **self.args)

    def test_select_independent_sources_and_unknown(self):
        doc, review = [self.view.observe(k)["preuve"] for k in ("documents", "tests")]
        res = self.view.publish(selection(QUESTIONS, documents=doc, tests=review))
        self.assertEqual(["COMPTAGE_HISTORIQUE", "TEST_ARCHIVE", "NON_RESTITUE", "ACTUALITE_NON_VERIFIEE"],
                         [r["statut"] for r in res["reponses"]])
        self.assertNotIn(doc, canonical(res))
        self.assertNotIn(review, canonical(res))
        self.assertFalse(res["nouvelle_lecture"])

    def test_wrong_view_or_wrong_topic_cannot_borrow_citation(self):
        second = DocumentaryReview(QUESTIONS, **self.args)
        other = second.observe("tests")["preuve"]
        mine = self.view.observe("tests")["preuve"]
        self.view.observe("documents")
        for kwargs in ({"tests": other}, {"documents": mine}, {"actuel": mine}):
            with self.subTest(kwargs=kwargs), self.assertRaises(Refusal):
                self.view.publish(selection(QUESTIONS, **kwargs))

    def test_no_candidate_claims_or_ignored_keys(self):
        with self.assertRaises(Refusal):
            self.view.publish(b'{"choix":[{"question_id":"documents","preuve":null,"reponse":"En production"}]}')
        q = ["tests", "documents", "activation", "actuel"]
        with self.assertRaises(Refusal):
            self.view.publish(selection(q))
        with self.assertRaises(Refusal):
            self.view.publish(b'{"choix":[],"choix":[]}')
        with self.assertRaises(Refusal):
            self.view.publish(bytes([255]))

    def test_closed_view_and_second_publication_rejected(self):
        cold = DocumentaryReview(QUESTIONS, **self.args)
        cold.close()
        with self.assertRaises(Refusal):
            cold.observe("tests")
        self.view.publish(selection(QUESTIONS))
        with self.assertRaises(Refusal):
            self.view.publish(selection(QUESTIONS))

    def test_readback_without_note_does_not_make_test_claim(self):
        view = DocumentaryReview(("tests", "actuel"), **{**self.args, "note":None})
        self.assertIsNone(view.observe("tests")["preuve"])
        out = view.publish(selection(("tests", "actuel")))
        self.assertEqual("SOURCE_NON_FOURNIE", out["reponses"][0]["statut"])
