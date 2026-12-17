from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
import os
import unittest
from unittest.mock import patch

from dev.m04 import l06_review_answer as lot
from dev.m04.test_document_brief import seal
from dev.m04.document_brief import manual, project
from jarvis.core import Refusal


class LegacyReport(unittest.TestCase):
    def setUp(self):
        self.body = dict(schema="JARVIS-M03-MANUAL-READ-AND-REVIEW/1",
                         status="LITERAL_FIELDS_RECOMPUTED",mode="HISTORICAL_CAPTURE_ONLY",
                         commit="b"*40,project="PRIVATE-ID",plan_sha256="b"*64,
                         source_receipt_sha256="a"*64,handoff_sha256="c"*64,literal_review_sha256="d"*64,
                         semantic_claim="UNKNOWN",independent_authorship="UNKNOWN",
                         summary_fr_reviewed=False,profile_screen_reviewed=False,
                         remote_freshness="NOT_ESTABLISHED_BY_THIS_COMMAND",authority_granted=False,
                         mission_qualified=False,task_finish="NOT_EXECUTED",model_used=False,
                         counts={"paths":2,"distinct_contents":1,"queries":2,"references":3,
                                 "displayed_coordinates":5,"bytes":700})

    def test_counts_are_measures_not_claims(self):
        raw,pin = seal(self.body)
        out = project(raw,pin)
        self.assertEqual((out["documents_lus"],out["contenus_distincts"],out["references_relevees"]),(2,1,3))
        self.assertIn("ni une conclusion métier",out["limite"])
        with self.assertRaises(Refusal):
            project(raw,pin,"Q01")

    def test_inconsistent_counts_and_fabricated_promotion(self):
        for edit in (lambda d:d["counts"].update(distinct_contents=3),
                     lambda d:d["counts"].update(paths=True),
                     lambda d:d.update(mission_qualified=True),
                     lambda d:d.update(task_finish="DONE_VERIFIED"),
                     lambda d:d.update(summary_fr_reviewed=True)):
            obj=deepcopy(self.body)
            edit(obj)
            with self.assertRaises(Refusal):
                project(*seal(obj))

    def test_local_pin_cannot_make_fake_review_or_other_receipt_real(self):
        raw,_ = seal(self.body)
        with self.assertRaises(Refusal):
            lot.answer(b"une autre conclusion",raw)
        # With one expected review simulated, wrong receipt still fails.
        with patch.object(lot,"NOTE_PIN",lot.digest(b"unit-test-review")):
            with self.assertRaises(Refusal):
                lot.answer(b"unit-test-review",raw)


@unittest.skipUnless(os.environ.get("M04_L06_REVIEW") and os.environ.get("M04_L06_RECEIPT"),
                    "requires the two independently pinned historical derived artifacts")
class RealDerivedArtifacts(unittest.TestCase):
    def setUp(self):
        self.note=os.environ["M04_L06_REVIEW"]
        self.receipt=os.environ["M04_L06_RECEIPT"]

    def invoke(self, *args):
        stdout,stderr=StringIO(),StringIO()
        with redirect_stdout(stdout),redirect_stderr(stderr):
            code=lot.main(["--review",self.note,"--receipt",self.receipt,*args])
        return code,stdout.getvalue(),stderr.getvalue()

    def test_every_answer_resolves_to_its_reviewed_line(self):
        code,text,err=self.invoke()
        self.assertEqual((code,err),(0,""))
        d=json.loads(text)
        self.assertEqual(d["lecture_manuelle"],{"documents":7,"references":18})
        self.assertNotIn("github",text)
        self.assertNotIn(".md",text)
        self.assertNotIn(lot.REVISION,text)
        self.assertNotIn(lot.REPORT_PIN,text)
        lines=lot.read_bounded(self.note).decode().split("\n")
        for r,marker in zip(d["reponses"],["Quels outils","effectivement été vérifié","accès réels"]):
            code,s,_=self.invoke("--private-reference",r["reference"])
            self.assertEqual(code,0)
            ref=json.loads(s)
            self.assertIn(marker,lines[ref["ligne_LF"]-1])
            self.assertEqual(ref["revision_note"],lot.NOTE_REVISION)

    def test_question_returns_one_specific_answer_not_generic_status(self):
        code,text,_=self.invoke("--question","tests")
        self.assertEqual(code,0)
        rows=json.loads(text)["reponses"]
        self.assertEqual(len(rows),1)
        self.assertIn("cinq tests ciblés réussis",rows[0]["reponse"])
        self.assertIn("pas deux exécutions indépendantes",rows[0]["reponse"])

    def test_receipt_alone_or_stale_editorial_note_produces_nothing(self):
        raw=lot.read_bounded(self.receipt)
        note=lot.read_bounded(self.note)
        obj=json.loads(raw)
        obj["counts"]["paths"]+=1
        tampered,_=seal(obj)
        for a,b in ((note+b" ",raw),(b"",raw),(note,tampered),(raw,note)):
            with self.assertRaises(Refusal):
                lot.answer(a,b)
        with patch.object(lot,"read_bounded",side_effect=[b"PRIVATE",raw]):
            code,text,err=self.invoke()
            self.assertEqual((code,text),(2,""))
            self.assertNotIn("PRIVATE",err)
