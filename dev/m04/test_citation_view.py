from copy import deepcopy
import json
import os
import unittest

from dev.m04 import test_evidence_cards as producer_fixture
from dev.m04.citation_view import CitationView
from dev.m04.l06_review_answer import read_bounded
from dev.m04.test_document_brief import seal
from jarvis.core import Refusal, canonical


class CitationViewTest(unittest.TestCase):
    def setUp(self):
        fixture=producer_fixture.EvidenceCardsTest()
        fixture.setUp()
        self.report=fixture.execute()
        self.raw,self.pin=seal(self.report)

    def test_same_alias_in_another_view_never_resolves(self):
        a=CitationView.from_report(self.raw,self.pin)
        other=deepcopy(self.report)
        other["project"]="other-private-project"
        b=CitationView.from_report(*seal(other))
        qa=a.display()["questions"][0]
        qb=b.display()["questions"][0]
        self.assertEqual(qa["question"],qb["question"])
        self.assertNotEqual(qa["selection"],qb["selection"])
        for label in (qa["selection"],qa["question"],"P01",None):
            with self.assertRaises(Refusal):
                b.private_locator(label)

    def test_two_views_of_same_receipt_are_isolated_and_fail_after_close(self):
        a=CitationView.from_report(self.raw,self.pin)
        b=CitationView.from_report(self.raw,self.pin)
        token=a.display()["questions"][1]["selection"]
        with self.assertRaises(Refusal):
            b.citation(token)
        a.close()
        for fn in (lambda:a.citation(token),lambda:a.private_locator(token),a.display):
            with self.assertRaises(Refusal):
                fn()
        btoken=b.display()["questions"][1]["selection"]
        self.assertEqual(b.citation(btoken)["source"]["ligne_LF"],2)

    def test_display_not_mutable_capability_and_unattested_has_no_selection(self):
        view=CitationView.from_report(self.raw,self.pin)
        out=view.display()
        token=out["questions"][1]["selection"]
        out["questions"][1]["source"]["ligne_LF"]=99
        ref=view.citation(token)
        self.assertEqual(ref["source"]["ligne_LF"],2)
        ref["source"]["ligne_LF"]=999
        self.assertEqual(view.citation(token)["source"]["ligne_LF"],2)
        self.assertNotIn("selection",out["questions"][-1])
        self.assertEqual(view.private_locator(token)["chemin_prive"],"log.txt")
        for value in (view.display(),view.citation(token)):
            text=canonical(value)
            for leak in ("log.txt","TEST-OK","source_sha256",self.pin,"chemin_prive"):
                self.assertNotIn(leak,text)

    @unittest.skipUnless(os.environ.get("M04_L06_REVIEW") and os.environ.get("M04_L06_RECEIPT"),
                        "requires the two checked historical derived artifacts")
    def test_real_reviewed_answer_selected_privately_without_path_in_ui(self):
        note=read_bounded(os.environ["M04_L06_REVIEW"])
        receipt=read_bounded(os.environ["M04_L06_RECEIPT"])
        v=CitationView.from_l06(note,receipt,"tests")
        row=v.display()["reponses"][0]
        self.assertEqual(v.citation(row["selection"]),{"reference":"R02"})
        where=v.private_locator(row["selection"])
        self.assertEqual(where["ligne_LF"],8)
        self.assertNotIn(where["note_de_relecture"],json.dumps(v.display()))
        with self.assertRaises(Refusal):
            v.private_locator("R02")
