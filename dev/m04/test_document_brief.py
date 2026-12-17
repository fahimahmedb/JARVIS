"""Exercise the brief through actual M04/M03/M06 producers on synthetic bytes."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import BytesIO, StringIO
import json
import unittest

from dev.m04 import test_evidence_cards as producer_fixture
from dev.m04.document_brief import MAX, main, project
from jarvis.core import Refusal, canonical, digest


def encoded(obj):
    return canonical(obj).encode()


def seal(obj):
    body = {k:v for k,v in obj.items() if k != "report_sha256"}
    pin = digest(encoded(body))
    return encoded(dict(body,report_sha256=pin)),pin


class BriefCases(unittest.TestCase):
    def setUp(self):
        suite = producer_fixture.EvidenceCardsTest()
        suite.setUp()
        self.report = suite.execute()
        self.raw = encoded(self.report)
        self.pin = self.report["report_sha256"]

    def invoke(self, raw=None, pin=None, private=None):
        out, err = StringIO(),StringIO()
        argv = ["--expected-report-sha256",self.pin if pin is None else pin]
        if private is not None:
            argv += ["--private-reference",private]
        with redirect_stdout(out),redirect_stderr(err):
            code = main(argv,source=BytesIO(self.raw if raw is None else raw))
        return code,out.getvalue(),err.getvalue()

    def test_end_to_end_and_same_log(self):
        rc,out,err = self.invoke()
        self.assertEqual((rc,err),(0,""))
        d = json.loads(out)
        self.assertEqual(d["journaux_distincts_reperes"],1)
        self.assertEqual(d["questions"][1]["source"],{"piece":"P02","ligne_LF":2})
        self.assertEqual(d["questions"][1]["source"],d["questions"][2]["source"])
        self.assertEqual(d["questions"][0]["source"],{"piece":"P01","ligne_LF":1})
        self.assertTrue(d["executions_independantes"].startswith("Inconnu"))

    def test_no_private_content_or_identifiers_in_short_view(self):
        out = self.invoke()[1]
        for c in self.report["cards"]:
            if c["evidence"]:
                for k in ("path","query","blob","source_sha256"):
                    self.assertNotIn(c["evidence"][k],out)
        for k in ("commit","project","report_sha256","policy_sha256","plan_sha256"):
            self.assertNotIn(self.report[k],out)
        self.assertNotIn("spec_not_test",out)
        self.assertNotIn("TEST-OK fixture data",out)

    def test_evidence_tiers_and_distinct_negative_causes(self):
        cards = project(self.raw,self.pin)["questions"]
        for n in range(3,9):
            self.assertIsNone(cards[n]["source"])
        self.assertEqual(len({cards[i]["constat"] for i in [3,5,6,7,8]}),5)
        self.assertIn("reste à relire",cards[0]["constat"])
        self.assertIn("ne démontre pas",cards[-1]["constat"])

    def test_private_locator_links_correct_piece_at_pinned_commit(self):
        rc,out,_ = self.invoke(private="Q02")
        self.assertEqual(rc,0)
        ref = json.loads(out)
        self.assertEqual(ref,{"chemin_prive":"log.txt","ligne_LF":2,
                              "revision":self.report["commit"],"blob":self.report["cards"][1]["evidence"]["blob"]})
        self.assertNotIn("TEST-OK",out)

    def test_unmatched_and_unknown_questions_have_no_locator(self):
        for label in ("Q04","Q09","Q00","Q10","log.txt","../../not-an-input"):
            with self.subTest(label=label):
                self.assertEqual(self.invoke(private=label)[:2],(2,""))

    def test_tampering_and_cross_envelope_pin_refused(self):
        obj = deepcopy(self.report)
        obj["project"] += "_modified"
        altered, newpin = seal(obj)
        for raw,pin in [(self.raw,newpin),(altered,self.pin),(encoded(obj),self.pin)]:
            self.assertEqual(self.invoke(raw,pin)[:2],(2,""))

    def test_contradictions_are_refused_even_with_new_pin(self):
        for edit in (lambda d:d.update(live_activation="ACTIVE"),
                     lambda d:d.update(semantic_claim="PROVED"),
                     lambda d:d.update(model_used=0),
                     lambda d:d.update(distinct_matching_log_contents=True),
                     lambda d:d["cards"][0]["evidence"].update(line=True),
                     lambda d:d["cards"][0].update(status="NO_LITERAL_MATCH"),
                     lambda d:d["cards"][-1].update(status="NOT_REQUESTED"),
                     lambda d:d["cards"][2].update(id=d["cards"][0]["id"])):
            obj = deepcopy(self.report)
            edit(obj)
            self.assertEqual(self.invoke(*seal(obj))[:2],(2,""))

    def test_failures_have_no_input_bytes_in_output(self):
        for raw in (b'{"schema":"NEVER_ECHO","schema":"surplus"}',b'\xffNEVER_ECHO',b'['*2000,b'z'*(MAX+1)):
            code,out,err=self.invoke(raw=raw)
            self.assertEqual((code,out),(2,""))
            self.assertNotIn("NEVER_ECHO",err)

    def test_unrequested_public_fields_do_not_bypass_projection(self):
        obj = deepcopy(self.report)
        obj["source_text"] = "LEAK"
        self.assertEqual(self.invoke(*seal(obj))[:2],(2,""))
