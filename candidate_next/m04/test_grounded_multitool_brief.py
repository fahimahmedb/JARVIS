"""Nominal and negative tests for grounded_multitool_brief (DEV candidate).

Run: python3 -m unittest discover -s candidate_next/m04 -p test_grounded_multitool_brief.py
Scope: local bounded fixtures only, no model call, no tool call, no external effect.
"""
import hashlib
import inspect
import io
import json
import socket
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

import grounded_multitool_brief as gmb


def sha(name):
    return hashlib.sha256(name.encode("utf-8")).hexdigest()


def req(topics=(("deploy", "Quel etat de deploiement ?", True),
               ("cost", "Quel cout mensuel ?", False),
               ("audit", "Quelle trace d'audit ?", False)),
        minimum=1, all_topics=False, mission="mission-demo"):
    return {"schema": gmb.REQUEST, "mission": mission,
            "topics": [{"topic": t, "question": q, "decision_critical": c} for t, q, c in topics],
            "threshold": {"min_explicit_sources_per_topic": minimum,
                          "all_topics_required": all_topics}}


def claim(topic="deploy", statement="Le service est arrete.", value="stopped",
          basis="EXPLICIT", status="ADMITTED", citation=("run.log", 3, "Le service est arrete.")):
    return {"topic": topic, "statement": statement, "basis": basis, "value": value,
            "status": status,
            "citation": None if citation is None
            else {"path": citation[0], "line": citation[1], "quote": citation[2]}}


def source(name="S1", tool="F10", receipt=None, status="ADMITTED", claims=()):
    return {"source": name, "tool": tool, "receipt_sha256": receipt or sha(name),
            "status": status, "claims": list(claims)}


def nominal_request():
    return req(minimum=2)


def nominal_evidence():
    return [
        source("S1", "F10", claims=[claim("deploy", "Le service est arrete.", "stopped",
                                          citation=("run.log", 3, "Le service est arrete."))]),
        source("S2", "F12", claims=[claim("deploy", "Le service est arrete cote calcul.", "stopped",
                                          citation=("ledger.csv", 7, "stopped"))]),
        source("S3", "F15", claims=[claim("cost", "Cout releve par l'outil metier.", 1200,
                                          citation=("mcp.json", 2, "1200 EUR/mois"))]),
    ]


def refusal_reasons(brief, topic):
    return sorted(entry["reason"] for entry in brief["refusals"] if entry["topic"] == topic)


def gap_of(brief, topic):
    return next(gap for gap in brief["gaps"] if gap["topic"] == topic)


def coverage_of(brief, topic):
    return next(row for row in brief["coverage"] if row["topic"] == topic)


class NominalTests(unittest.TestCase):
    def test_nominal_combines_distinct_tools_citations_and_partial_coverage(self):
        brief = gmb.compile_brief(nominal_request(), nominal_evidence())
        self.assertEqual(brief["schema"], gmb.OUTPUT)
        self.assertEqual(brief["mission"], "mission-demo")
        self.assertEqual([row["source"] for row in brief["sources"]], ["S1", "S2", "S3"])
        self.assertEqual([row["tool"] for row in brief["sources"]], ["F10", "F12", "F15"])
        self.assertEqual([row["receipt_sha256"] for row in brief["sources"]],
                         [sha("S1"), sha("S2"), sha("S3")])
        self.assertEqual([row["claims_used"] for row in brief["sources"]], [1, 1, 1])
        self.assertEqual([c["topic"] for c in brief["claims"]], ["deploy", "deploy", "cost"])
        # Citation per claim: coordinates plus the receipt SHA of its own source.
        self.assertEqual(brief["claims"][0]["citation"]["receipt_sha256"], sha("S1"))
        self.assertEqual(brief["claims"][1]["citation"]["receipt_sha256"], sha("S2"))
        self.assertEqual(brief["claims"][2]["citation"]["receipt_sha256"], sha("S3"))
        self.assertEqual(brief["claims"][0]["citation"]["path"], "run.log")
        self.assertEqual(brief["claims"][2]["citation"]["line"], 2)
        self.assertEqual(brief["claims"][0]["citation"]["quote_sha256"],
                         hashlib.sha256("Le service est arrete.".encode("utf-8")).hexdigest())
        deploy = coverage_of(brief, "deploy")
        self.assertEqual(deploy["state"], gmb.COVERED)
        self.assertEqual(deploy["explicit_sources"], 2)
        cost = coverage_of(brief, "cost")
        self.assertEqual(cost["state"], gmb.PARTIAL)
        self.assertEqual(cost["explicit_sources"], 1)
        audit = coverage_of(brief, "audit")
        self.assertEqual(audit["state"], gmb.ABSENT)
        self.assertEqual(brief["refusals"], [])
        self.assertEqual(brief["sufficiency"]["decision"], "BRIEF_USABLE")
        self.assertTrue(brief["sufficiency"]["met"])

    def test_gap_question_and_action_are_fixed_templates_not_generated(self):
        brief = gmb.compile_brief(nominal_request(), nominal_evidence())
        self.assertEqual([gap["topic"] for gap in brief["gaps"]], ["audit", "cost"])
        self.assertEqual(gap_of(brief, "cost")["question"], "Quel cout mensuel ?")
        self.assertEqual(gap_of(brief, "audit")["question"], "Quelle trace d'audit ?")
        self.assertEqual(gap_of(brief, "cost")["action"],
                         gmb.GAP_ACTIONS["BELOW_EXPLICIT_THRESHOLD"])
        self.assertEqual(gap_of(brief, "audit")["action"], gmb.GAP_ACTIONS["NO_EVIDENCE"])
        for gap in brief["gaps"]:
            self.assertIn(gap["action"], set(gmb.GAP_ACTIONS.values()))
            self.assertEqual(gap["options"], gmb.OPTIONS)
        # INT02: no invented probability, ROI, delay or score anywhere in the brief.
        blob = json.dumps(brief).lower()
        for forbidden in ("probability", "probabilite", '"roi"', "expected_roi", '"delay"',
                          '"eta"', '"score"', "confidence_score"):
            self.assertNotIn(forbidden, blob)

    def test_statements_and_questions_pass_through_verbatim(self):
        brief = gmb.compile_brief(nominal_request(), nominal_evidence())
        self.assertEqual([c["statement"] for c in brief["claims"]],
                         ["Le service est arrete.", "Le service est arrete cote calcul.",
                          "Cout releve par l'outil metier."])
        self.assertEqual(gap_of(brief, "audit")["question"], "Quelle trace d'audit ?")

    def test_same_value_from_two_sources_counts_two_explicit_sources(self):
        brief = gmb.compile_brief(nominal_request(), nominal_evidence())
        deploy = coverage_of(brief, "deploy")
        self.assertEqual(deploy["accepted_claims"], 2)
        self.assertEqual(deploy["explicit_sources"], 2)

    def test_inferred_only_topic_is_partial_and_stays_explicit(self):
        evidence = [source("S1", "F09", claims=[claim("deploy", "Indice de demarrage.", "starting",
                                                      basis="INFERRED",
                                                      citation=("crawl.json", 5, "starting"))])]
        brief = gmb.compile_brief(req(topics=(("deploy", "Quel etat de deploiement ?", True),)), evidence)
        deploy = coverage_of(brief, "deploy")
        self.assertEqual(deploy["state"], gmb.PARTIAL)
        self.assertEqual(deploy["explicit_sources"], 0)
        self.assertEqual(deploy["inferred_claims"], 1)
        self.assertEqual(brief["claims"][0]["basis"], "INFERRED")
        self.assertIn("ONLY_INFERRED", gap_of(brief, "deploy")["reasons"])
        self.assertEqual(gap_of(brief, "deploy")["action"],
                         gmb.GAP_ACTIONS["ONLY_INFERRED"])
        self.assertEqual(brief["sufficiency"]["decision"], "QUESTIONS_REQUIRED_BEFORE_DECISION")

    def test_decision_critical_gaps_come_first_and_block_decision(self):
        topics = (("deploy", "Quel etat de deploiement ?", True),
                  ("audit", "Quelle trace d'audit ?", False))
        brief = gmb.compile_brief(req(topics=topics), [])
        self.assertEqual([gap["topic"] for gap in brief["gaps"]], ["deploy", "audit"])
        self.assertEqual(gap_of(brief, "deploy")["priority"], "HIGH")
        self.assertEqual(gap_of(brief, "audit")["priority"], "NORMAL")
        self.assertFalse(brief["sufficiency"]["critical_topics_covered"])
        self.assertFalse(brief["sufficiency"]["met"])
        self.assertEqual(brief["sufficiency"]["decision"], "QUESTIONS_REQUIRED_BEFORE_DECISION")

    def test_all_topics_required_flag_blocks_otherwise_usable_brief(self):
        topics = (("deploy", "Quel etat de deploiement ?", True),
                  ("cost", "Quel cout mensuel ?", False))
        evidence = [source("S1", "F12", claims=[claim("deploy", "Le service est arrete.", "stopped",
                                                      citation=("ledger.csv", 7, "stopped"))])]
        brief = gmb.compile_brief(req(topics=topics, minimum=1, all_topics=True), evidence)
        self.assertTrue(brief["sufficiency"]["critical_topics_covered"])
        self.assertFalse(brief["sufficiency"]["met"])
        self.assertEqual(brief["sufficiency"]["threshold"]["all_topics_required"], True)
        self.assertEqual(brief["sufficiency"]["decision"], "QUESTIONS_REQUIRED_BEFORE_DECISION")

    def test_minimal_brief_with_full_coverage_is_usable(self):
        topics = (("deploy", "Quel etat de deploiement ?", True),)
        evidence = [source("S1", "F10", claims=[claim("deploy", "Le service est arrete.", "stopped",
                                                      citation=("run.log", 3, "arrete"))])]
        brief = gmb.compile_brief(req(topics=topics), evidence)
        self.assertEqual(brief["gaps"], [])
        self.assertEqual(brief["sufficiency"]["decision"], "BRIEF_USABLE")
        self.assertEqual(brief["limits"], gmb.LIMITS)

    def test_output_is_deterministic_across_key_order_and_reloads(self):
        brief = gmb.compile_brief(nominal_request(), nominal_evidence())
        rebuilt_request = json.loads(json.dumps(nominal_request(), sort_keys=True))
        rebuilt_evidence = json.loads(json.dumps(nominal_evidence(), sort_keys=True))
        again = gmb.compile_brief(rebuilt_request, rebuilt_evidence)
        self.assertEqual(gmb.canonical(brief), gmb.canonical(again))
        self.assertEqual(gmb.canonical(brief), gmb.canonical(json.loads(gmb.canonical(brief))))


class RefusalTests(unittest.TestCase):
    def test_revoked_source_claims_refused_and_gap_retained(self):
        evidence = [source("S1", "F10", status="REVOKED",
                           claims=[claim("deploy", "Le service est arrete.", "stopped",
                                         citation=("run.log", 3, "arrete"))])]
        brief = gmb.compile_brief(req(topics=(("deploy", "Quel etat de deploiement ?", True),)), evidence)
        self.assertEqual(brief["claims"], [])
        self.assertEqual(refusal_reasons(brief, "deploy"), ["REVOKED_SOURCE"])
        self.assertIn("REVOKED", gap_of(brief, "deploy")["reasons"])
        self.assertEqual(gap_of(brief, "deploy")["action"], gmb.GAP_ACTIONS["REVOKED"])
        self.assertEqual(brief["sources"][0]["status"], "REVOKED")

    def test_revoked_claim_refused_while_sibling_claim_kept(self):
        kept = claim("deploy", "Le service est arrete.", "stopped", citation=("run.log", 3, "arrete"))
        dropped = claim("deploy", "Ancienne relecture retiree.", "stopped", status="REVOKED",
                        citation=("old.log", 9, "ancien"))
        brief = gmb.compile_brief(req(topics=(("deploy", "Quel etat de deploiement ?", True),)),
                                  [source("S1", "F10", claims=[kept, dropped])])
        self.assertEqual(len(brief["claims"]), 1)
        self.assertEqual(brief["claims"][0]["statement"], "Le service est arrete.")
        self.assertEqual(refusal_reasons(brief, "deploy"), ["REVOKED_CLAIM"])

    def test_unknown_basis_claim_refused_as_unsupported(self):
        evidence = [source("S1", "F10", claims=[claim("deploy", "Rien d'etabli.", "unknown",
                                                      basis="UNKNOWN",
                                                      citation=("run.log", 3, "x"))])]
        brief = gmb.compile_brief(req(topics=(("deploy", "Quel etat de deploiement ?", True),)), evidence)
        self.assertEqual(brief["claims"], [])
        self.assertEqual(refusal_reasons(brief, "deploy"), ["UNKNOWN_BASIS"])
        self.assertIn("UNKNOWN_BASIS", gap_of(brief, "deploy")["reasons"])
        self.assertEqual(gap_of(brief, "deploy")["action"], gmb.GAP_ACTIONS["UNKNOWN_BASIS"])

    def test_claim_without_citation_refused(self):
        evidence = [source("S1", "F10", claims=[claim("deploy", "Affirmation sans citation.", "stopped",
                                                      citation=None)])]
        brief = gmb.compile_brief(req(topics=(("deploy", "Quel etat de deploiement ?", True),)), evidence)
        self.assertEqual(brief["claims"], [])
        self.assertEqual(refusal_reasons(brief, "deploy"), ["UNSUPPORTED_NO_CITATION"])
        self.assertIn("UNSUPPORTED", gap_of(brief, "deploy")["reasons"])

    def test_citation_with_absolute_or_traversal_path_refused(self):
        for path in ("/etc/passwd", "../outside.md", "docs/../../secret.md", "a\\b.md"):
            evidence = [source("S1", "F10", claims=[claim("deploy", "Citation douteuse.", "stopped",
                                                          citation=(path, 1, "x"))])]
            brief = gmb.compile_brief(req(topics=(("deploy", "Quel etat de deploiement ?", True),)), evidence)
            self.assertEqual(brief["claims"], [], path)
            self.assertEqual(refusal_reasons(brief, "deploy"), ["CITATION_REFUSED"], path)

    def test_contradictory_values_refused_regardless_of_majority(self):
        evidence = [
            source("S1", "F10", claims=[claim("deploy", "Service arrete.", "stopped",
                                              citation=("a.log", 1, "arrete"))]),
            source("S2", "F12", claims=[claim("deploy", "Service arrete.", "stopped",
                                              citation=("b.log", 2, "arrete"))]),
            source("S3", "F15", claims=[claim("deploy", "Service en marche.", "running",
                                              citation=("c.log", 3, "running"))]),
        ]
        brief = gmb.compile_brief(req(topics=(("deploy", "Quel etat de deploiement ?", True),),
                                     minimum=1), evidence)
        self.assertEqual(brief["claims"], [])
        self.assertEqual(refusal_reasons(brief, "deploy"), ["CONTRADICTORY_VALUE"] * 3)
        self.assertEqual(gap_of(brief, "deploy")["reasons"], ["CONTRADICTORY"])
        self.assertEqual(gap_of(brief, "deploy")["action"], gmb.GAP_ACTIONS["CONTRADICTORY"])
        self.assertEqual(coverage_of(brief, "deploy")["state"], gmb.ABSENT)

    def test_bool_and_int_lookalike_values_are_contradictory(self):
        evidence = [
            source("S1", "F12", claims=[claim("deploy", "Bascule vraie.", True,
                                              citation=("a.log", 1, "true"))]),
            source("S2", "F12", claims=[claim("deploy", "Bascule a un.", 1,
                                              citation=("b.log", 2, "1"))]),
        ]
        brief = gmb.compile_brief(req(topics=(("deploy", "Quel etat de deploiement ?", True),)), evidence)
        self.assertEqual(refusal_reasons(brief, "deploy"), ["CONTRADICTORY_VALUE"] * 2)

    def test_duplicate_mention_is_not_a_distinct_source(self):
        first = claim("deploy", "Le service est arrete.", "stopped", citation=("run.log", 3, "arrete"))
        second = claim("deploy", "Reformulation du meme passage.", "stopped",
                       citation=("run.log", 3, "arrete"))
        brief = gmb.compile_brief(req(topics=(("deploy", "Quel etat de deploiement ?", True),), minimum=1),
                                  [source("S1", "F10", claims=[first, second])])
        self.assertEqual(len(brief["claims"]), 1)
        self.assertEqual(refusal_reasons(brief, "deploy"), ["DUPLICATE_MENTION"])
        self.assertEqual(coverage_of(brief, "deploy")["explicit_sources"], 1)
        self.assertEqual(brief["sources"][0]["claims_used"], 1)

    def test_one_passage_can_support_two_topics_without_being_duplicated(self):
        evidence = [source("S1", "F10", claims=[
            claim("deploy", "Le service est arrete.", "stopped", citation=("run.log", 3, "arrete")),
            claim("audit", "La trace est conservee.", "kept", citation=("run.log", 3, "arrete")),
        ])]
        brief = gmb.compile_brief(req(topics=(("deploy", "Quel etat de deploiement ?", True),
                                              ("audit", "Quelle trace d'audit ?", False)), minimum=1),
                                  evidence)
        self.assertEqual(len(brief["claims"]), 2)
        self.assertEqual(brief["refusals"], [])

    def test_out_of_scope_topic_claim_refused(self):
        evidence = [source("S1", "F10", claims=[claim("hors_sujet", "Hors perimetre.", "x",
                                                      citation=("run.log", 1, "x"))])]
        brief = gmb.compile_brief(req(topics=(("deploy", "Quel etat de deploiement ?", True),)), evidence)
        self.assertEqual(brief["claims"], [])
        self.assertEqual(refusal_reasons(brief, "hors_sujet"), ["OUT_OF_SCOPE_TOPIC"])
        self.assertEqual(brief["gaps"][0]["topic"], "deploy")
        self.assertEqual(brief["gaps"][0]["reasons"], ["NO_EVIDENCE"])

    def test_unknown_tool_provenance_fails_closed(self):
        evidence = [source("S1", "F99", claims=[claim(citation=("run.log", 1, "x"))])]
        with self.assertRaisesRegex(gmb.Refusal, "TOOL_NOT_ADMITTED"):
            gmb.compile_brief(req(), evidence)

    def test_duplicate_source_identity_fails_closed(self):
        one = source("S1", "F10", claims=[claim(citation=("run.log", 1, "x"))])
        same_name = source("S1", "F12", receipt=sha("other"), claims=[])
        same_receipt = source("S2", "F10", receipt=sha("S1"), claims=[])
        with self.assertRaisesRegex(gmb.Refusal, "SOURCE_NOT_DISTINCT"):
            gmb.compile_brief(req(), [one, same_name])
        with self.assertRaisesRegex(gmb.Refusal, "SOURCE_NOT_DISTINCT"):
            gmb.compile_brief(req(), [one, same_receipt])

    def test_malformed_inputs_fail_closed(self):
        good_request = nominal_request()
        good_evidence = nominal_evidence()
        cases = []
        cases.append(({}, good_evidence))
        cases.append(({**good_request, "schema": "OTHER/9"}, good_evidence))
        cases.append(({**good_request, "extra": 1}, good_evidence))
        cases.append(({**good_request, "mission": "MissionDemo"}, good_evidence))
        cases.append(({**good_request, "topics": []}, good_evidence))
        cases.append(({**good_request, "topics": good_request["topics"][:1] * 2}, good_evidence))
        cases.append(({**good_request, "topics": [{"topic": "deploy", "question": "Q ?\n",
                                                   "decision_critical": True}]}, good_evidence))
        cases.append(({**good_request, "topics": [{"topic": "deploy", "question": "Q ?",
                                                   "decision_critical": "yes"}]}, good_evidence))
        cases.append(({**good_request, "threshold": {"min_explicit_sources_per_topic": 0,
                                                     "all_topics_required": False}}, good_evidence))
        cases.append(({**good_request, "threshold": {"min_explicit_sources_per_topic": 4,
                                                     "all_topics_required": False}}, good_evidence))
        cases.append((good_request, "not-a-list"))
        cases.append((good_request, good_evidence + [object()]))
        broken_claim = {**good_evidence[0]["claims"][0], "extra": 1}
        cases.append((good_request, [source("S9", "F10", claims=[broken_claim])]))
        cases.append((good_request, [source("S9", "F10", claims=[claim(value=1.5)])]))
        cases.append((good_request, [source("S9", "F10", claims=[claim(basis="MAYBE")])]))
        cases.append((good_request, [source("S9", "F10", claims=[claim(status="PENDING")])]))
        cases.append((good_request, [source("S9", "F10", claims=[claim(statement="")])]))
        cases.append((good_request, [source("S9", "F10", claims=[claim(citation=("run.log", 0, "x"))])]))
        cases.append((good_request, [source("S9", "F10", claims=[claim(citation=("run.log", 1, ""))])]))
        cases.append((good_request, [source("S9", "F10", receipt="ABC", claims=[])]))
        cases.append((good_request, [source("S9", "F10", receipt="z" * 64, claims=[])]))
        cases.append((good_request, [source("S9", "F10", status="STALE", claims=[])]))
        for request, evidence in cases:
            with self.assertRaises(gmb.Refusal, msg=repr(evidence)[:120]):
                gmb.compile_brief(request, evidence)


class IsolationTests(unittest.TestCase):
    def test_compile_never_reads_files_or_opens_connections(self):
        with patch("builtins.open", side_effect=AssertionError("file access")), \
                patch.object(socket.socket, "connect", side_effect=AssertionError("network")):
            brief = gmb.compile_brief(nominal_request(), nominal_evidence())
        self.assertEqual(brief["schema"], gmb.OUTPUT)

    def test_scope_distinct_from_b79_artifact_metadata_and_b81_extraction(self):
        source_text = inspect.getsource(gmb)
        for forbidden in ("open(", "urlopen", "subprocess", "os.system", "pickle", "eval(", "exec("):
            self.assertNotIn(forbidden, source_text)
        names = [name for name in dir(gmb) if not name.startswith("__")]
        self.assertFalse(any("artifact" in name or "extract" in name for name in names), names)
        self.assertEqual(gmb.TOOLS, {"F03", "F09", "F10", "F11", "F12", "F15"})
        # Grounding pins the declared quote; no document text or metadata is produced.
        brief = gmb.compile_brief(nominal_request(), nominal_evidence())
        for claim_row in brief["claims"]:
            self.assertEqual(set(claim_row["citation"]),
                             {"source", "tool", "receipt_sha256", "path", "line", "quote_sha256"})
            self.assertNotIn("text", claim_row["citation"])

    def test_limits_declared(self):
        brief = gmb.compile_brief(nominal_request(), nominal_evidence())
        self.assertEqual(brief["limits"], gmb.LIMITS)
        joined = " ".join(brief["limits"])
        self.assertIn("NO_MODEL_GENERATION", joined)
        self.assertIn("NO_TOOL_CALL", joined)


class CliTests(unittest.TestCase):
    def envelope(self):
        return json.dumps({"request": nominal_request(), "evidence": nominal_evidence()},
                          sort_keys=True).encode("utf-8")

    def test_cli_emits_canonical_brief(self):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = gmb.main([], source=io.BytesIO(self.envelope()))
        self.assertEqual(rc, 0)
        self.assertEqual(err.getvalue(), "")
        self.assertEqual(out.getvalue().strip(),
                         gmb.canonical(gmb.compile_brief(nominal_request(), nominal_evidence())))

    def test_cli_refused_input_emits_no_brief(self):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = gmb.main([], source=io.BytesIO(b'{"request": {}, "evidence": []}'))
        self.assertEqual(rc, 2)
        self.assertEqual(out.getvalue(), "")
        self.assertIn("refused", err.getvalue().lower())


if __name__ == "__main__":
    unittest.main()
