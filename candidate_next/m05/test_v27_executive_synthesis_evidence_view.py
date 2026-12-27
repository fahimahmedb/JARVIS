"""Nominal, boundary and adversarial tests for the F05 evidence view."""
from __future__ import annotations

import copy
import inspect
import json
import pathlib
import random
import sys
import unittest

# unittest discover imports this file as a top-level module: make the sibling
# candidate importable explicitly, then add the two read-only upstream fixtures.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
_ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_ROOT / "candidate_next" / "m01"))
sys.path.insert(0, str(_ROOT / "candidate_next" / "m02"))

import v27_context_budget_frontier as frontier
import v27_executive_synthesis_evidence_view as view
import v27_external_correction_verifier as correction

NOW = 1_766_700_000
SOURCE_DIGEST = "a" * 64
OTHER_DIGEST = "b" * 64


def correction_record(claim_id="claim-1", citation_id="citation-1", record_id="correction-1"):
    return {
        "record": record_id,
        "writer_family": "writer-family",
        "claims": [{"id": claim_id, "factual": True}],
        "citations": [{
            "id": citation_id,
            "claim": claim_id,
            "source": "roadmap-source",
            "revision": "revision-2026-12-27",
            "kind": "QUOTE",
            "reviewer_family": "independent-reviewer",
            "digest": SOURCE_DIGEST,
        }],
    }


def registry():
    return {"sources": [{
        "source": "roadmap-source",
        "current_revision": "revision-2026-12-27",
        "revisions": {"revision-2026-12-27": SOURCE_DIGEST},
    }]}


def correction_evidence(claim_id="claim-1", record_id="correction-1"):
    record = correction_record(claim_id=claim_id, record_id=record_id)
    return {
        "source_ref": f"candidate_next/m02/v27_external_correction_verifier.py#{record_id}",
        "record": record,
        "report": correction.verify(record, registry()),
    }


def context_report(config_id="ctx-balanced"):
    return frontier.evaluate_frontier([{
        "config_id": config_id,
        "context_tokens": 4096,
        "quality_score": 0.875,
        "peak_ram_mib": 2048.0,
        "latency_ms": 125.0,
    }], {
        "ram_ceiling_mib": 8192.0,
        "min_memory_headroom_mib": 512.0,
        "max_latency_ms": 500.0,
    })


def context_evidence(config_id="ctx-balanced", observed_at=NOW - 60):
    report = context_report(config_id)
    return {
        "source_ref": "candidate_next/m01/v27_context_budget_frontier.py#"
                      + report["frontier_sha256"],
        "observed_at": observed_at,
        "config_id": config_id,
        "report": report,
    }


def valid_claim(claim_id="claim-1", text="Le raccord de correction est vérifié."):
    return {
        "claim_id": claim_id,
        "text": text,
        "correction": correction_evidence(claim_id=claim_id, record_id="correction-" + claim_id),
        "context": context_evidence(),
    }


_DEFAULT_CLAIMS = object()


def build(claims=_DEFAULT_CLAIMS, **kwargs):
    return view.build_view(valid_claims() if claims is _DEFAULT_CLAIMS else claims, now=NOW, **kwargs)


def valid_claims():
    return [valid_claim()]


def reason_codes(result, claim_id="claim-1"):
    claim = next(item for item in result["unsupported_claims"] if item["claim_id"] == claim_id)
    return [reason["code"] for reason in claim["reasons"]]


class TestNominalEvidenceProjection(unittest.TestCase):
    def test_real_upstream_reports_are_admitted(self):
        claim = valid_claim()
        self.assertEqual(claim["correction"]["report"]["status"], correction.VERIFIED)
        self.assertEqual(claim["context"]["report"]["status"], frontier.STATUS_ADMISSIBLE)
        result = build([claim])
        self.assertEqual(result["status"], view.STATUS_READY)
        self.assertEqual(result["counts"], {"submitted": 1, "summarized": 1, "unsupported": 0})
        self.assertEqual(result["unsupported_claims"], [])
        self.assertFalse(result["authority_granted"])

    def test_each_summary_cites_correction_and_context_evidence(self):
        result = build()
        claim = result["claims"][0]
        correction_evidence_out = claim["correction_evidence"]
        context_evidence_out = claim["context_evidence"]
        self.assertEqual(correction_evidence_out["record"], "correction-claim-1")
        self.assertEqual(correction_evidence_out["report_status"], "RECORD_VERIFIED")
        self.assertTrue(correction_evidence_out["coverage_complete"])
        self.assertEqual(context_evidence_out["config_id"], "ctx-balanced")
        self.assertTrue(context_evidence_out["current"])
        self.assertEqual(context_evidence_out["age_seconds"], 60)
        self.assertEqual(context_evidence_out["observed_at"], NOW - 60)
        self.assertEqual(context_evidence_out["frontier_sha256"],
                         context_report()["frontier_sha256"])

    def test_full_source_revisions_digests_and_receipt_references_survive(self):
        result = build()
        claim = result["claims"][0]
        citation = claim["correction_evidence"]["citations"][0]
        self.assertEqual(citation["citation_id"], "citation-1")
        self.assertEqual(citation["source"], "roadmap-source")
        self.assertEqual(citation["revision"], "revision-2026-12-27")
        self.assertEqual(citation["digest"], SOURCE_DIGEST)
        self.assertEqual(citation["reviewer_family"], "independent-reviewer")
        self.assertEqual(len(citation["digest"]), 64)
        self.assertIn("candidate_next/m02/v27_external_correction_verifier.py#correction-claim-1",
                      claim["source_refs"])
        self.assertIn(context_evidence()["source_ref"], claim["source_refs"])
        self.assertEqual(result["source_refs"], claim["source_refs"])

    def test_context_measurements_are_preserved_for_executive_inspection(self):
        context = build()["claims"][0]["context_evidence"]
        self.assertEqual(context["rank"], 1)
        self.assertEqual(context["context_tokens"], 4096)
        self.assertEqual(context["quality_score"], 0.875)
        self.assertEqual(context["peak_ram_mib"], 2048.0)
        self.assertEqual(context["latency_ms"], 125.0)
        self.assertEqual(context["memory_headroom_mib"], 6144.0)

    def test_plain_text_view_contains_both_traceability_chains(self):
        result = build()
        text = view.render_text(result)
        self.assertIn("Le raccord de correction est vérifié.", text)
        self.assertIn("RECORD_VERIFIED", text)
        self.assertIn("roadmap-source@revision-2026-12-27", text)
        self.assertIn(SOURCE_DIGEST, text)
        self.assertIn("contexte · courant", text)
        self.assertIn(context_report()["frontier_sha256"], text)
        self.assertIn("Affirmations non étayées\n  aucune", text)

    def test_paraphrase_retains_its_verified_quote_binding(self):
        claim = valid_claim()
        record = claim["correction"]["record"]
        quote = record["citations"][0]
        record["citations"].append({
            "id": "citation-2",
            "claim": "claim-1",
            "source": quote["source"],
            "revision": quote["revision"],
            "kind": "PARAPHRASE",
            "reviewer_family": "independent-reviewer",
            "backed_by": quote["id"],
        })
        claim["correction"]["report"] = correction.verify(record, registry())
        result = build([claim])
        citations = result["claims"][0]["correction_evidence"]["citations"]
        self.assertEqual([entry["kind"] for entry in citations], ["QUOTE", "PARAPHRASE"])
        self.assertEqual(citations[1]["backed_by"], "citation-1")
        self.assertIn("backed_by citation-1", view.render_text(result))

    def test_export_is_canonical_and_json_serializable(self):
        result = build()
        encoded = view.export_json(result)
        self.assertEqual(json.loads(encoded), result)
        self.assertEqual(encoded, view.export_json(result))
        self.assertNotIn(": ", encoded)

    def test_empty_input_is_explicit_not_a_fabricated_success(self):
        result = build([])
        self.assertEqual(result["status"], view.STATUS_EMPTY)
        self.assertEqual(result["claims"], [])
        self.assertEqual(result["counts"]["submitted"], 0)
        self.assertIn("Affirmations étayées\n  aucune", view.render_text(result))


class TestReplayAndDeterminism(unittest.TestCase):
    def test_same_evidence_replay_is_byte_stable(self):
        claims = [valid_claim("claim-b", "Beta"), valid_claim("claim-a", "Alpha")]
        frozen = copy.deepcopy(claims)
        first = build(claims)
        second = build(copy.deepcopy(claims))
        self.assertEqual(view.export_json(first), view.export_json(second))
        self.assertEqual(first["view_sha256"], second["view_sha256"])
        self.assertEqual(claims, frozen)

    def test_claim_and_citation_order_do_not_change_the_view(self):
        claims = [valid_claim(f"claim-{index}", f"Texte {index}") for index in range(5)]
        baseline = build(claims)
        rng = random.Random(27)
        for _ in range(8):
            replay = copy.deepcopy(claims)
            rng.shuffle(replay)
            for claim in replay:
                rng.shuffle(claim["correction"]["record"]["citations"])
                rng.shuffle(claim["correction"]["report"]["verified_citations"])
            self.assertEqual(view.export_json(build(replay)), view.export_json(baseline))

    def test_claim_ids_define_stable_output_order(self):
        result = build([
            valid_claim("claim-z", "Z"),
            valid_claim("claim-a", "A"),
            valid_claim("claim-m", "M"),
        ])
        self.assertEqual([entry["claim_id"] for entry in result["claims"]],
                         ["claim-a", "claim-m", "claim-z"])

    def test_view_digest_binds_visible_content(self):
        first = build()
        changed = build([valid_claim(text="Une autre synthèse.")])
        self.assertNotEqual(first["view_sha256"], changed["view_sha256"])
        self.assertNotEqual(first["as_of"], NOW + 1)
        later = view.build_view(valid_claims(), now=NOW + 1)
        self.assertNotEqual(first["view_sha256"], later["view_sha256"])

    def test_project_compatibility_entry_point_is_identical(self):
        self.assertEqual(view.project(valid_claims(), NOW), build())


class TestFreshnessBoundaries(unittest.TestCase):
    def test_exact_freshness_boundary_is_current(self):
        claim = valid_claim()
        claim["context"]["observed_at"] = NOW - 3600
        result = build([claim], max_context_age_seconds=3600)
        self.assertEqual(result["status"], view.STATUS_READY)
        context = result["claims"][0]["context_evidence"]
        self.assertEqual(context["age_seconds"], 3600)
        self.assertTrue(context["current"])

    def test_zero_age_bound_admits_only_same_instant_evidence(self):
        claim = valid_claim()
        claim["context"]["observed_at"] = NOW
        self.assertEqual(build([claim], max_context_age_seconds=0)["status"], view.STATUS_READY)
        claim["context"]["observed_at"] = NOW - 1
        result = build([claim], max_context_age_seconds=0)
        self.assertIn(view.STALE_CONTEXT_EVIDENCE, reason_codes(result))

    def test_one_second_past_boundary_is_stale_and_unsupported(self):
        claim = valid_claim()
        claim["context"]["observed_at"] = NOW - 3601
        result = build([claim], max_context_age_seconds=3600)
        self.assertEqual(result["status"], view.STATUS_UNSUPPORTED)
        self.assertEqual(result["claims"], [])
        self.assertIn(view.STALE_CONTEXT_EVIDENCE, reason_codes(result))
        unsupported = result["unsupported_claims"][0]
        self.assertNotIn("context_evidence", unsupported)
        text = view.render_text(result)
        self.assertIn("NON ÉTAYÉE", text)
        self.assertIn(view.STALE_CONTEXT_EVIDENCE, text)
        self.assertNotIn("contexte · courant", text)

    def test_future_context_cannot_be_current(self):
        claim = valid_claim()
        claim["context"]["observed_at"] = NOW + 1
        result = build([claim])
        self.assertIn(view.CONTEXT_TIMESTAMP_IN_FUTURE, reason_codes(result))
        self.assertEqual(result["claims"], [])

    def test_missing_or_non_integer_observation_is_not_fresh_by_default(self):
        for bad in (None, "2026-12-27", True, -1, 1.5, 2 ** 53):
            with self.subTest(bad=bad):
                claim = valid_claim()
                claim["context"]["observed_at"] = bad
                result = build([claim])
                self.assertIn(view.CONTEXT_TIMESTAMP_MISSING, reason_codes(result))
                self.assertEqual(result["claims"], [])


class TestNegativeEvidence(unittest.TestCase):
    def test_missing_correction_evidence_marks_claim_unsupported(self):
        claim = valid_claim()
        del claim["correction"]
        result = build([claim])
        self.assertEqual(result["claims"], [])
        self.assertIn(view.MISSING_CORRECTION_EVIDENCE, reason_codes(result))
        # Valid context evidence is retained for diagnosis, not used to promote.
        self.assertIn("context_evidence", result["unsupported_claims"][0])

    def test_missing_context_evidence_marks_claim_unsupported(self):
        claim = valid_claim()
        del claim["context"]
        result = build([claim])
        self.assertEqual(result["claims"], [])
        self.assertIn(view.MISSING_CONTEXT_EVIDENCE, reason_codes(result))
        self.assertIn("correction_evidence", result["unsupported_claims"][0])

    def test_both_missing_evidence_reports_both_reasons(self):
        result = build([{"claim_id": "claim-1", "text": "Sans preuve"}])
        self.assertEqual(reason_codes(result), [
            view.MISSING_CONTEXT_EVIDENCE,
            view.MISSING_CORRECTION_EVIDENCE,
        ])

    def test_rejected_correction_report_cannot_be_relabelled_verified(self):
        claim = valid_claim()
        claim["correction"]["report"]["status"] = correction.REJECTED
        result = build([claim])
        self.assertIn(view.CORRECTION_NOT_VERIFIED, reason_codes(result))
        self.assertEqual(result["claims"], [])

    def test_nonempty_defects_are_negative_even_with_forged_status(self):
        claim = valid_claim()
        claim["correction"]["report"]["defects"] = [{"code": "DIGEST_MISMATCH"}]
        result = build([claim])
        self.assertIn(view.CORRECTION_NOT_VERIFIED, reason_codes(result))

    def test_unverified_citation_cannot_support_the_claim(self):
        claim = valid_claim()
        claim["correction"]["report"]["verified_citations"] = []
        result = build([claim])
        self.assertIn(view.CORRECTION_NOT_VERIFIED, reason_codes(result))

    def test_correction_report_for_another_record_is_rejected(self):
        claim = valid_claim()
        claim["correction"]["report"]["record"] = "another-record"
        result = build([claim])
        self.assertIn(view.CORRECTION_RECORD_MISMATCH, reason_codes(result))

    def test_correction_record_must_cover_exact_claim_id(self):
        claim = valid_claim()
        claim["correction"]["record"]["claims"][0]["id"] = "other-claim"
        claim["correction"]["record"]["citations"][0]["claim"] = "other-claim"
        result = build([claim])
        self.assertIn(view.CORRECTION_CLAIM_NOT_COVERED, reason_codes(result))

    def test_factual_false_claim_is_not_covered(self):
        claim = valid_claim()
        claim["correction"]["record"]["claims"][0]["factual"] = False
        result = build([claim])
        self.assertIn(view.CORRECTION_NOT_VERIFIED, reason_codes(result))

    def test_unadmitted_context_report_is_negative(self):
        claim = valid_claim()
        claim["context"]["report"] = frontier.evaluate_frontier([])
        result = build([claim])
        self.assertIn(view.CONTEXT_NOT_ADMISSIBLE, reason_codes(result))

    def test_tampered_context_frontier_fails_digest_verification(self):
        claim = valid_claim()
        claim["context"]["report"]["frontier"][0]["quality_score"] = 1.0
        result = build([claim])
        self.assertIn(view.CONTEXT_DIGEST_MISMATCH, reason_codes(result))
        self.assertEqual(result["claims"], [])

    def test_unrelated_context_configuration_is_not_evidence(self):
        claim = valid_claim()
        claim["context"]["config_id"] = "ctx-unrelated"
        result = build([claim])
        self.assertIn(view.CONTEXT_CONFIG_NOT_ON_FRONTIER, reason_codes(result))

    def test_malformed_source_reference_cannot_be_silently_omitted(self):
        for kind in ("correction", "context"):
            with self.subTest(kind=kind):
                claim = valid_claim()
                claim[kind]["source_ref"] = ""
                result = build([claim])
                expected = (view.MALFORMED_CORRECTION_EVIDENCE if kind == "correction"
                            else view.MALFORMED_CONTEXT_EVIDENCE)
                self.assertIn(expected, reason_codes(result))

    def test_partial_view_never_hides_failed_claim(self):
        good = valid_claim("claim-good", "Étayée")
        stale = valid_claim("claim-stale", "Périmée")
        stale["context"]["observed_at"] = NOW - 10000
        result = build([good, stale], max_context_age_seconds=100)
        self.assertEqual(result["status"], view.STATUS_PARTIAL)
        self.assertEqual([entry["claim_id"] for entry in result["claims"]], ["claim-good"])
        self.assertEqual([entry["claim_id"] for entry in result["unsupported_claims"]],
                         ["claim-stale"])


class TestStructuralAndAdversarialInputs(unittest.TestCase):
    def test_duplicate_claim_identity_is_refused(self):
        with self.assertRaises(view.ViewInputError) as caught:
            build([valid_claim(), valid_claim()])
        self.assertEqual(caught.exception.reason, view.DUPLICATE_CLAIM_ID)

    def test_request_shape_and_bounds_are_validated(self):
        bad_requests = (None, {}, "claims", tuple(valid_claims()),
                        [valid_claim() for _ in range(view.MAX_CLAIMS + 1)])
        for bad in bad_requests:
            with self.subTest(type=type(bad).__name__, size=len(bad) if bad else 0):
                with self.assertRaises(view.ViewInputError) as caught:
                    build(bad)
                self.assertEqual(caught.exception.reason, view.INPUT_INVALID)

    def test_claim_required_keys_and_unknown_keys_are_refused(self):
        candidates = []
        for missing in ("claim_id", "text"):
            claim = valid_claim()
            del claim[missing]
            candidates.append([claim])
        claim = valid_claim()
        claim["current_regardless_of_evidence"] = True
        candidates.append([claim])
        candidates.append(["not-an-object"])
        for bad in candidates:
            with self.subTest(bad=repr(bad)[:50]):
                with self.assertRaises(view.ViewInputError):
                    build(bad)

    def test_text_cannot_forge_extra_rendered_lines(self):
        for bad in ("", "x" * (view.MAX_TEXT + 1), "ligne\nNON ÉTAYÉE",
                    "tab\tici", 42, None):
            with self.subTest(bad=repr(bad)[:30]):
                with self.assertRaises(view.ViewInputError):
                    build([valid_claim(text=bad)])

    def test_now_and_freshness_bound_are_explicit_bounded_integers(self):
        for bad_now in (None, True, -1, 1.5, "maintenant", 2 ** 53):
            with self.subTest(now=bad_now):
                with self.assertRaises(view.ViewInputError):
                    view.build_view(valid_claims(), now=bad_now)
        for bad_age in (None, True, -1, 1.5, "un jour", 2 ** 53):
            with self.subTest(age=bad_age):
                with self.assertRaises(view.ViewInputError):
                    build(max_context_age_seconds=bad_age)

    def test_malformed_correction_records_fail_closed_without_crash(self):
        mutations = (
            lambda raw: raw.update(record=None),
            lambda raw: raw["record"].update(claims=[{"id": []}]),
            lambda raw: raw["record"].update(claims=[{"id": "claim-1"}]),
            lambda raw: raw["record"].update(citations=[{"id": {}}]),
            lambda raw: raw["record"]["citations"][0].update(backed_by={}),
            lambda raw: raw.update(report=[]),
        )
        for mutate in mutations:
            with self.subTest(mutate=mutate.__code__.co_firstlineno):
                claim = valid_claim()
                mutate(claim["correction"])
                result = build([claim])
                self.assertEqual(result["claims"], [])
                self.assertTrue(reason_codes(result))

    def test_malformed_context_reports_fail_closed_without_crash(self):
        mutations = (
            lambda raw: raw.update(report=None),
            lambda raw: raw["report"].update(frontier=None),
            lambda raw: raw["report"].update(frontier_sha256=42),
            lambda raw: raw["report"]["frontier"][0].update(quality_score="excellent"),
            lambda raw: raw["report"]["frontier"][0].update(quality_score=10 ** 10000),
            lambda raw: raw.update(config_id=[]),
        )
        for mutate in mutations:
            with self.subTest(mutate=mutate.__code__.co_firstlineno):
                claim = valid_claim()
                mutate(claim["context"])
                result = build([claim])
                self.assertEqual(result["claims"], [])
                self.assertTrue(reason_codes(result))

    def test_inputs_are_never_mutated_even_on_unsupported_output(self):
        claim = valid_claim()
        claim["context"]["observed_at"] = NOW - 100000
        claims = [claim]
        frozen = copy.deepcopy(claims)
        result = build(claims)
        self.assertEqual(claims, frozen)
        self.assertEqual(result["claims"], [])


class TestNoExternalEffects(unittest.TestCase):
    def test_module_has_no_io_network_runtime_or_production_imports(self):
        source = inspect.getsource(view)
        for banned in ("import os", "import socket", "import urllib", "import subprocess",
                       "import http", "import sqlite3", "open(", "requests", "deploy.conversation"):
            self.assertNotIn(banned, source)

    def test_only_local_candidate_functions_are_used_to_build_fixtures(self):
        # Discrimination: these are in-memory upstream reports, not product-Q proof.
        result = build()
        self.assertEqual(result["product_ref"], "PRODUCT:F05")
        self.assertFalse(result["authority_granted"])
        self.assertEqual(result["schema"], view.SCHEMA)


if __name__ == "__main__":
    unittest.main()
