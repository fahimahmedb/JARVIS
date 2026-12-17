"""Actual M04 → M03 → M06 code on a purely synthetic, in-memory reader."""
from __future__ import annotations

from contextlib import redirect_stdout, redirect_stderr
from hashlib import sha1
from io import StringIO
import json
import unittest
from unittest.mock import patch

from jarvis.core import canonical, digest, Refusal
from jarvis.m04_dossier import inspect_dossier
from jarvis.m04_evidence_cards import main, run, SCHEMA
from jarvis.memory import pinned_document_from_bytes
from jarvis.m06_literal_review import review


def encoded(o):
    return canonical(o).encode("utf-8")


class Reader:
    commit = "a" * 40
    documents = {
        "spec.md": "REQUIREMENT review input\nMust check access\n".encode(),
        "log.txt": "Initialisation\nTEST-OK fixture data\nRésultat\n".encode(),
        "delivery.md": "TEST-OK refers to the same log, not an independent run\n".encode(),
        "optional.md": "OPTIONAL not searched for TEST-OK\n".encode(),
    }
    queries = {
        "spec.md": ["REQUIREMENT", "ABSENT"],
        "log.txt": ["TEST-OK"],
        "delivery.md": ["TEST-OK"],
        "optional.md": ["OPTIONAL"],
    }

    def head(self):
        return self.commit

    def read_document(self, grant, path):
        return pinned_document_from_bytes(grant, path, dict(grant.sources)[path], self.documents[path])

    def plan(self):
        sources = []
        for path, data in self.documents.items():
            oid = sha1(b"blob " + str(len(data)).encode() + b"\x00" + data).hexdigest()
            sources.append(dict(path=path, blob_oid=oid, sha256=digest(data), queries=self.queries[path]))
        return encoded(dict(schema="JARVIS-M04-DOSSIER/1", repository="fahimahmedb/JARVIS",
                            mode="HISTORICAL_CAPTURE_ONLY", commit=self.commit, objective="Synthetic",
                            sources=sources, primary_queries=["REQUIREMENT", "TEST-OK"], minimum_contents=1))


def card(key, kind, path=None, q=None, line=None):
    return dict(id=key, kind=kind, anchor=None if path is None else dict(path=path, query=q, line=line))


class EvidenceCardsTest(unittest.TestCase):
    def setUp(self):
        self.reader = Reader()
        self.plan = self.reader.plan()
        self.pin = digest(self.plan)
        self.mode = "HISTORICAL_CAPTURE_ONLY"
        self.policy = dict(schema=SCHEMA, plan_sha256=self.pin,
                           roles={"spec.md":"SPECIFICATION","log.txt":"TEST_LOG",
                                  "delivery.md":"DELIVERY_INDEX","optional.md":"TEST_LOG"},
                           cards=[
                               card("req","REQUIREMENT","spec.md","REQUIREMENT",1),
                               card("log","ARCHIVED_TEST","log.txt","TEST-OK",2),
                               card("same","ARCHIVED_TEST","log.txt","TEST-OK",2),
                               card("delivery","ARCHIVED_TEST","delivery.md","TEST-OK",1),
                               card("spec_not_test","ARCHIVED_TEST","spec.md","REQUIREMENT",1),
                               card("unasked","ARCHIVED_TEST","optional.md","TEST-OK",1),
                               card("absent","REQUIREMENT","spec.md","ABSENT",1),
                               card("not_retained","ARCHIVED_TEST","log.txt","TEST-OK",3),
                               card("live","LIVE_OPERATION"),
                           ])

    def execute(self, policy=None, *, pin=None):
        data = encoded(self.policy if policy is None else policy)
        with (patch("jarvis.m04_dossier._read", return_value=self.reader),
              patch("jarvis.m06_literal_review._read", return_value=self.reader)):
            return run(self.plan, self.pin, data, pin or digest(data), root="synthetic", mode=self.mode)

    def test_tiers_basis_absence_and_no_live_promotion(self):
        report = self.execute()
        valid = "LITERAL_ANCHOR_VERIFIED_SEMANTIC_REVIEW_NEEDED"
        self.assertEqual({r["id"]:r["status"] for r in report["cards"]},
                         dict(req=valid, log=valid, same=valid,
                              delivery="SOURCE_KIND_MISMATCH", spec_not_test="SOURCE_KIND_MISMATCH",
                              unasked="NOT_REQUESTED", absent="NO_LITERAL_MATCH",
                              not_retained="LINE_NOT_RETAINED", live="NOT_ESTABLISHED_BY_OFFLINE_EVIDENCE"))
        self.assertEqual(report["distinct_matching_log_contents"], 1)
        self.assertEqual(report["independent_test_executions"], "UNKNOWN")
        self.assertEqual(report["semantic_claim"], "UNKNOWN")
        self.assertEqual(report["task_finish"], "NOT_EXECUTED")
        self.assertEqual(report["cards"][1]["evidence"]["line"], 2)

    def test_no_operational_anchor(self):
        self.policy["cards"][-1] = card("live","LIVE_OPERATION","log.txt","TEST-OK",2)
        with self.assertRaisesRegex(Refusal, "OFFLINE_CANNOT_PROVE_LIVE"):
            self.execute()

    def test_wrong_policy_pin(self):
        with self.assertRaisesRegex(Refusal, "POLICY_PIN"):
            self.execute(pin="f"*64)

    def test_policy_must_name_this_exact_plan(self):
        self.policy["plan_sha256"] = "b" * 64
        with self.assertRaisesRegex(Refusal, "POLICY_PLAN"):
            self.execute()

    def test_identical_bytes_cannot_be_retyped(self):
        self.reader.documents = {**Reader.documents, "delivery.md": Reader.documents["log.txt"]}
        self.plan = self.reader.plan()
        self.pin = digest(self.plan)
        self.policy["plan_sha256"] = self.pin
        with self.assertRaisesRegex(Refusal, "SOURCE_ROLE_CONFLICT"):
            self.execute()

    def test_no_cross_receipt_join(self):
        def review_other(*a, **k):
            return {**review(*a,**k), "source_receipt_sha256": "c" * 64}
        with patch("jarvis.m04_evidence_cards.review", side_effect=review_other):
            with self.assertRaisesRegex(Refusal, "REVIEW_BINDING_MISMATCH"):
                self.execute()

    def test_forged_line_shape_passes_binding_but_review_refuses(self):
        def forged(*a, **k):
            r = inspect_dossier(*a, **k)
            f = next(f for f in r["comparison"]["findings"] if f["query"] == "TEST-OK")
            f["references"][0]["lines_shown"] = [3]
            r["result_sha256"] = digest(encoded({k:v for k,v in r.items() if k != "result_sha256"}))
            return r
        with patch("jarvis.m04_evidence_cards.inspect_dossier", side_effect=forged):
            with self.assertRaisesRegex(Refusal, "M06_LITERAL_REVIEW_MISMATCH"):
                self.execute()

    def test_cli_outputs_json_or_nothing(self):
        policy = encoded(self.policy)
        common = ["--dossier","plan","--expected-plan-sha256",self.pin,
                  "--policy","policy","--capture","synthetic"]
        for pin, code in ((digest(policy),0), ("f"*64,2)):
            with self.subTest(code=code):
                stdout, stderr = StringIO(), StringIO()
                with (patch("jarvis.m04_evidence_cards._read_plan", side_effect=[self.plan,policy]),
                      patch("jarvis.m04_dossier._read", return_value=self.reader),
                      patch("jarvis.m06_literal_review._read", return_value=self.reader),
                      redirect_stdout(stdout), redirect_stderr(stderr)):
                    self.assertEqual(main(common+["--expected-policy-sha256",pin]), code)
                if code == 0:
                    out = json.loads(stdout.getvalue())
                    self.assertEqual(out["status"], "EVIDENCE_ROUTED")
                else:
                    self.assertEqual(stdout.getvalue(),"")
                    self.assertIn("no evidence cards issued", stderr.getvalue())
