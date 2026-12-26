"""Deterministic fixture tests for the M04 B120 evidence gap handoff.

Every case is a pure local fixture: no network, no file write, no tool call, no
agent, no clock and no randomness. The seven acceptance cases come first, then
the boundary and contract-refusal checks.
"""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from evidence_gap_handoff import (  # noqa: E402
    BOUNDARIES,
    CONSUMERS,
    KIND,
    NO_AUTHORIZED_SOURCE,
    REQUEST_KIND,
    SCHEMA,
    Refusal,
    handoff,
)

QUESTION = dict(id="Q1", text="Quel est l'etat exact de la preuve F10 ?")


def source(name, source_type="LOCAL_ARCHIVE", rights="AUTHORIZED"):
    return dict(id=name, type=source_type, rights=rights)


def slot(fact, source_type="LOCAL_ARCHIVE", material=True):
    return dict(fact=fact, source_type=source_type, material=material)


def claim(fact, name, state="COMPLETE", value="fait lu"):
    if state in ("COMPLETE", "PARTIAL_OCR"):
        return dict(fact=fact, source=name, state=state, value=value)
    return dict(fact=fact, source=name, state=state, value=None)


class EvidenceGapHandoffTests(unittest.TestCase):
    maxDiff = None

    def build(self, **overrides):
        params = dict(question=QUESTION,
                      slots=(slot("f10.besoin"),),
                      sources=(source("s1"),),
                      coverage=(claim("f10.besoin", "s1", value="fait lu"),))
        params.update(overrides)
        return handoff(**params)

    # 1. sufficient evidence: existing readable claims win, nothing is requested.
    def test_sufficient_evidence_produces_no_new_request(self):
        out = handoff(
            question=QUESTION,
            slots=(slot("f10.besoin"), slot("f15.preuve", source_type="REMOTE_INDEX")),
            sources=(source("s1"), source("s2", "REMOTE_INDEX")),
            # f15 is already readable in another provided source type: reuse it.
            coverage=(claim("f10.besoin", "s1", value="fait lu"),
                      claim("f15.preuve", "s1", value="preuve lue")),
        )
        self.assertEqual(out["status"], "SUFFICIENT")
        self.assertEqual(out["requests"], ())
        self.assertEqual(out["groups"], ())
        self.assertEqual(out["conflicts"], ())
        self.assertEqual([row["state"] for row in out["slots"]], ["COVERED", "COVERED"])
        self.assertTrue(all(row["satisfied"] for row in out["slots"]))
        self.assertEqual(out["slots"][1]["evidence"][0]["source_type"], "LOCAL_ARCHIVE")
        self.assertEqual(out["slots"][1]["evidence"][0]["value"], "preuve lue")

    # 2. missing one material fact: one narrow request for that fact only.
    def test_missing_one_material_fact_yields_one_narrow_request(self):
        out = self.build(
            slots=(slot("f03.etat"), slot("f07.preuve")),
            coverage=(claim("f03.etat", "s1", value="etat lu"),),
        )
        self.assertEqual(out["status"], "GAP")
        self.assertEqual([row["state"] for row in out["slots"]], ["COVERED", "MISSING"])
        self.assertEqual(len(out["requests"]), 1)
        request = out["requests"][0]
        self.assertEqual(
            set(request), {"kind", "source_type", "items", "route", "action"})
        self.assertEqual(request["kind"], REQUEST_KIND)
        self.assertEqual(request["source_type"], "LOCAL_ARCHIVE")
        self.assertEqual(request["route"], CONSUMERS)
        self.assertIsNone(request["action"])
        self.assertEqual([item["fact"] for item in request["items"]], ["f07.preuve"])
        item = request["items"][0]
        self.assertEqual(set(item), {"fact", "state", "reasons", "residual", "existing"})
        self.assertEqual(item["state"], "MISSING")
        self.assertEqual(item["reasons"], ())
        self.assertEqual(item["existing"], ())
        self.assertFalse(item["residual"])

    # 3. partial OCR: keep the readable fragment, request only the residual.
    def test_partial_ocr_keeps_readable_evidence_and_requests_residual(self):
        out = self.build(
            slots=(slot("f23.montant"),),
            coverage=(claim("f23.montant", "s1", "PARTIAL_OCR", "montant : 1"),),
        )
        self.assertEqual(out["status"], "GAP")
        row = out["slots"][0]
        self.assertEqual(row["state"], "PARTIAL")
        self.assertEqual(row["reasons"], ("PARTIAL_OCR",))
        self.assertFalse(row["satisfied"])
        self.assertEqual(row["evidence"][0]["value"], "montant : 1")
        self.assertEqual(row["evidence"][0]["reasons"], ("PARTIAL_OCR",))
        item = out["requests"][0]["items"][0]
        self.assertEqual(item["fact"], "f23.montant")
        self.assertEqual(item["state"], "PARTIAL")
        self.assertEqual(item["reasons"], ("PARTIAL_OCR",))
        self.assertTrue(item["residual"])
        self.assertEqual(item["existing"], (
            dict(source="s1", source_type="LOCAL_ARCHIVE", rights="AUTHORIZED",
                 state="PARTIAL_OCR", reasons=("PARTIAL_OCR",)),))
        # the fragment stays in the slot evidence, the request only references it
        self.assertNotIn("value", item["existing"][0])

    # 4. duplicate coverage: preserved as such and still sufficient.
    def test_duplicate_coverage_is_preserved_and_sufficient(self):
        out = self.build(
            sources=(source("s1"), source("s2")),
            coverage=(claim("f10.besoin", "s1", value="meme fait"),
                      claim("f10.besoin", "s2", value="meme fait")),
        )
        self.assertEqual(out["status"], "SUFFICIENT")
        self.assertEqual(out["requests"], ())
        row = out["slots"][0]
        self.assertEqual(row["state"], "DUPLICATE")
        self.assertEqual(row["reasons"], ("DUPLICATE",))
        self.assertTrue(row["satisfied"])
        self.assertEqual([record["source"] for record in row["evidence"]], ["s1", "s2"])
        self.assertEqual([record["reasons"] for record in row["evidence"]],
                         [("DUPLICATE",), ("DUPLICATE",)])

    # 5. revoked source: provenance and rights preserved, evidence never used.
    def test_revoked_source_is_preserved_but_never_used(self):
        out = self.build(
            sources=(source("s1", rights="REVOKED"), source("s2")),
            coverage=(claim("f10.besoin", "s1", value="preuve perdue"),),
        )
        self.assertEqual(out["status"], "GAP")
        row = out["slots"][0]
        self.assertEqual(row["state"], "RIGHTS_REVOKED")
        self.assertEqual(row["reasons"], ("RIGHTS_REVOKED",))
        self.assertFalse(row["satisfied"])
        self.assertEqual(row["evidence"][0]["source"], "s1")
        self.assertEqual(row["evidence"][0]["rights"], "REVOKED")
        self.assertEqual(row["evidence"][0]["value"], "preuve perdue")
        self.assertEqual(row["evidence"][0]["reasons"], ("RIGHTS_REVOKED",))
        # a source of that type still holds rights, so the residual is requestable
        item = out["requests"][0]["items"][0]
        self.assertEqual(item["existing"], (
            dict(source="s1", source_type="LOCAL_ARCHIVE", rights="REVOKED",
                 state="COMPLETE", reasons=("RIGHTS_REVOKED",)),))
        # no authorized source of that type: no request is invented
        closed = self.build(
            slots=(slot("f10.besoin", source_type="SEALED_ARCHIVE"),),
            sources=(source("s3", "SEALED_ARCHIVE", rights="REVOKED"),),
            coverage=(claim("f10.besoin", "s3", value="preuve perdue"),),
        )
        self.assertEqual(closed["requests"], ())
        self.assertEqual(closed["status"], "GAP")
        self.assertEqual(closed["groups"][0]["requestable"], False)
        self.assertEqual(closed["groups"][0]["blocked_reason"], NO_AUTHORIZED_SOURCE)
        self.assertEqual(closed["groups"][0]["request"], None)
        # a revoked claim never conflicts with readable evidence
        mixed = self.build(
            sources=(source("s1", rights="REVOKED"), source("s2")),
            coverage=(claim("f10.besoin", "s1", value="preuve perdue"),
                      claim("f10.besoin", "s2", value="fait lu")),
        )
        self.assertEqual(mixed["status"], "SUFFICIENT")
        self.assertEqual(mixed["slots"][0]["state"], "COVERED")
        self.assertEqual(mixed["slots"][0]["reasons"], ("RIGHTS_REVOKED",))
        self.assertEqual(mixed["requests"], ())
        self.assertEqual(mixed["conflicts"], ())

    # 6. unrelated gap: preserved as unrelated, never turned into a request.
    def test_unrelated_gap_is_preserved_without_request(self):
        out = self.build(
            coverage=(claim("f10.besoin", "s1", value="fait lu"),
                      claim("f99.autre", "s1", "UNAVAILABLE")),
        )
        self.assertEqual(out["status"], "SUFFICIENT")
        self.assertEqual(out["requests"], ())
        self.assertEqual(out["groups"], ())
        self.assertEqual([row["fact"] for row in out["slots"]], ["f10.besoin"])
        self.assertEqual([entry["fact"] for entry in out["unrelated"]], ["f99.autre"])
        self.assertEqual(out["unrelated"][0]["reasons"], ("UNAVAILABLE", "UNRELATED"))
        self.assertEqual(out["unrelated"][0]["source"], "s1")

    # 7. conflict: both claims exist, so it is not missing input.
    def test_conflict_is_preserved_without_missing_input_request(self):
        out = self.build(
            sources=(source("s1"), source("s2")),
            coverage=(claim("f10.besoin", "s1", value="ouvert"),
                      claim("f10.besoin", "s2", value="clos")),
        )
        self.assertEqual(out["status"], "CONFLICT")
        self.assertEqual(out["requests"], ())
        self.assertEqual(out["groups"], ())
        row = out["slots"][0]
        self.assertEqual(row["state"], "CONFLICT")
        self.assertEqual(row["reasons"], ("CONFLICT",))
        self.assertFalse(row["satisfied"])
        self.assertEqual([record["source"] for record in row["evidence"]], ["s1", "s2"])
        self.assertEqual([record["reasons"] for record in row["evidence"]],
                         [("CONFLICT",), ("CONFLICT",)])
        self.assertEqual([entry["fact"] for entry in out["conflicts"]], ["f10.besoin"])
        alternatives = out["conflicts"][0]["alternatives"]
        self.assertEqual([item["value"] for item in alternatives], ["ouvert", "clos"])
        self.assertEqual(alternatives[0]["sources"], ("s1",))
        self.assertEqual(alternatives[1]["sources"], ("s2",))

    def test_missing_facts_are_grouped_by_provided_source_type(self):
        out = handoff(
            question=QUESTION,
            slots=(slot("a1"), slot("b1", "REMOTE_INDEX"), slot("a2")),
            sources=(source("s1"), source("s2", "REMOTE_INDEX")),
            coverage=(),
        )
        self.assertEqual(out["status"], "GAP")
        self.assertEqual([group["source_type"] for group in out["groups"]],
                         ["LOCAL_ARCHIVE", "REMOTE_INDEX"])
        self.assertEqual(out["groups"][0]["facts"], ("a1", "a2"))
        self.assertEqual(out["groups"][1]["facts"], ("b1",))
        self.assertEqual([request["source_type"] for request in out["requests"]],
                         ["LOCAL_ARCHIVE", "REMOTE_INDEX"])
        self.assertEqual([item["fact"] for item in out["requests"][0]["items"]],
                         ["a1", "a2"])
        self.assertEqual([row["state"] for row in out["slots"]], ["MISSING"] * 3)

    def test_immaterial_gap_stays_visible_without_request(self):
        out = self.build(slots=(slot("f10.besoin"), slot("f23.option", material=False)))
        self.assertEqual(out["status"], "SUFFICIENT")
        self.assertEqual(out["requests"], ())
        self.assertEqual(out["groups"], ())
        optional = out["slots"][1]
        self.assertFalse(optional["material"])
        self.assertFalse(optional["satisfied"])
        self.assertEqual(optional["state"], "MISSING")

    def test_descriptor_carries_no_action_and_stays_pure(self):
        out = self.build()
        self.assertEqual(
            set(out), {"schema", "kind", "scope", "question", "question_state",
                       "consumers", "boundaries", "action", "tool_plan", "summary",
                       "strategy", "slots", "groups", "requests", "conflicts",
                       "unrelated", "status"})
        self.assertEqual(out["schema"], SCHEMA)
        self.assertEqual(out["kind"], KIND)
        self.assertEqual(out["consumers"], CONSUMERS)
        self.assertEqual(out["boundaries"], BOUNDARIES)
        self.assertEqual(out["question_state"], "UNRESOLVED")
        # B94 tool plan, B92 summary, B108 strategy and any action stay out
        self.assertIsNone(out["action"])
        self.assertIsNone(out["tool_plan"])
        self.assertIsNone(out["summary"])
        self.assertIsNone(out["strategy"])
        # no browse, no tool call, no file submission, no agent launch
        with patch("socket.socket.connect",
                   side_effect=AssertionError("network forbidden")), \
                patch("builtins.open", side_effect=AssertionError("file access forbidden")), \
                patch("subprocess.Popen",
                      side_effect=AssertionError("agent launch forbidden")):
            again = self.build(
                slots=(slot("f10.besoin"), slot("f07.preuve")),
                coverage=(claim("f10.besoin", "s1", value="fait lu"),))
        self.assertEqual(len(again["requests"]), 1)
        request = again["requests"][0]
        self.assertEqual(
            set(request), {"kind", "source_type", "items", "route", "action"})
        item = request["items"][0]
        self.assertEqual(set(item), {"fact", "state", "reasons", "residual", "existing"})
        self.assertEqual(item["existing"], ())
        self.assertEqual(again, self.build(
            slots=(slot("f10.besoin"), slot("f07.preuve")),
            coverage=(claim("f10.besoin", "s1", value="fait lu"),)))

    def test_contract_violations_are_refused(self):
        cases = [
            ("BAD_QUESTION", dict(question=dict(id="Q1", text=""))),
            ("BAD_QUESTION", dict(question=dict(id="../Q1", text="x"))),
            ("BAD_SOURCE", dict(sources=())),
            ("DUPLICATE_SOURCE", dict(sources=(source("s1"), source("s1")))),
            ("BAD_SOURCE_TYPE", dict(sources=(source("s1", "https://evidence.example"),))),
            ("BAD_SLOT", dict(slots=())),
            ("BAD_SLOT", dict(slots=(slot("f10.besoin"), slot("f10.autre", material=1)))),
            ("DUPLICATE_FACT", dict(slots=(slot("f10.besoin"), slot("f10.besoin")))),
            ("BAD_SLOT", dict(slots=(slot("../outside"),))),
            ("NO_SUCH_SOURCE_TYPE", dict(slots=(slot("f10.besoin", "REMOTE_INDEX"),))),
            ("NO_SUCH_SOURCE_TYPE", dict(slots=(slot("f10.besoin", "https://evil"),))),
            ("LIMIT_EXCEEDED", dict(slots=tuple(slot("f%02d" % i) for i in range(25)))),
            ("UNKNOWN_SOURCE", dict(coverage=(claim("f10.besoin", "sX"),))),
            ("BAD_COVERAGE", dict(coverage=(
                dict(fact="f10.besoin", source="s1", state="UNKNOWN", value="x"),))),
            ("BAD_COVERAGE", dict(coverage=(
                dict(fact="f10.besoin", source="s1", state="COMPLETE", value=None),))),
            ("BAD_COVERAGE", dict(coverage=(claim("../outside", "s1"),))),
        ]
        for code, overrides in cases:
            with self.subTest(code=code, overrides=overrides):
                with self.assertRaisesRegex(Refusal, code):
                    self.build(**overrides)

    def test_open_unknown_and_unavailable_are_preserved_reasons(self):
        out = self.build(
            slots=(slot("f10.besoin"), slot("f23.montant")),
            coverage=(claim("f10.besoin", "s1", value="fait lu"),
                      claim("f23.montant", "s1", "UNKNOWN")),
        )
        self.assertEqual(out["slots"][1]["state"], "UNKNOWN")
        self.assertEqual(out["slots"][1]["reasons"], ("UNKNOWN",))
        self.assertEqual(out["status"], "GAP")
        self.assertEqual(out["requests"][0]["items"][0]["state"], "UNKNOWN")
        self.assertEqual(out["requests"][0]["items"][0]["reasons"], ("UNKNOWN",))
        unavailable = self.build(
            slots=(slot("f10.besoin"),),
            coverage=(claim("f10.besoin", "s1", "UNAVAILABLE"),),
        )
        self.assertEqual(unavailable["slots"][0]["state"], "UNAVAILABLE")
        self.assertEqual(unavailable["slots"][0]["reasons"], ("UNAVAILABLE",))
        self.assertEqual(unavailable["requests"][0]["items"][0]["reasons"],
                         ("UNAVAILABLE",))


if __name__ == "__main__":
    unittest.main()
