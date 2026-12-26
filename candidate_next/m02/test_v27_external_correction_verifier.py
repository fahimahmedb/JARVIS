"""Deterministic acceptance tests for the V27-M02 external correction verifier.

Run from the repository root exactly as the Controller does:

    python3 -m unittest discover -s candidate_next/m02 -p test_v27_external_correction_verifier.py

Local DEV candidate tests only: fixtures are synthetic, no I/O, no network,
no model, no authority.  Asserts the V27 acceptance contract: every factual
claim maps to a matching quote digest, source revision and reviewer family
distinct from the writer; machine-readable defect codes for missing citations,
mismatched digests and unsupported paraphrases; rejection of fabricated proof
digests, circular self-grading and empty citation sets; and partial coverage
flagging that never silently passes the overall record.
"""
from __future__ import annotations

import copy
import json
import unittest

from v27_external_correction_verifier import (
    CIRCULAR_SELF_REVIEW,
    COVERAGE_PARTIAL,
    DIGEST_MISMATCH,
    DIGEST_UNATTESTED,
    EMPTY_CITATION_SET,
    MISSING_CITATION,
    PARAPHRASE,
    QUOTE,
    REJECTED,
    REVISION_UNATTESTED,
    SOURCE_UNATTESTED,
    STALE_REVISION,
    UNSUPPORTED_PARAPHRASE,
    VERIFIED,
    InvalidRecord,
    verify,
)

DUPLICATE_IDENTITY = "DUPLICATE_IDENTITY"
DISCONNECTED_CITATION = "DISCONNECTED_CITATION"

DA = "a" * 64
DB = "b" * 64
DC = "c" * 64
DD = "d" * 64

WRITER = "fam:writer"
REVIEWER = "fam:reviewer"


def claim(cid, factual=True):
    return {"id": cid, "factual": factual}


def quote(cid, claim_id, source, revision, digest, reviewer=REVIEWER):
    return {"id": cid, "claim": claim_id, "source": source, "revision": revision,
            "kind": QUOTE, "digest": digest, "reviewer_family": reviewer}


def paraphrase(cid, claim_id, source, revision, backed_by, reviewer=REVIEWER):
    return {"id": cid, "claim": claim_id, "source": source, "revision": revision,
            "kind": PARAPHRASE, "backed_by": backed_by, "reviewer_family": reviewer}


def record(claims, citations, rid="rec:v27-1", writer=WRITER):
    return {"record": rid, "writer_family": writer, "claims": claims, "citations": citations}


def source(sid, current_revision=None, revisions=None):
    entry = {"source": sid}
    if current_revision is not None:
        entry["current_revision"] = current_revision
    if revisions is not None:
        entry["revisions"] = revisions
    return entry


def registry(*entries):
    return {"sources": list(entries)}


def _nominal():
    """Two factual claims, verified quotes, independent reviewer, current revisions."""
    rec = record(
        [claim("cl1"), claim("cl2")],
        [quote("q1", "cl1", "src:cfg", "r2", DA),
         quote("q2", "cl2", "src:log", "r1", DB)],
    )
    reg = registry(source("src:cfg", "r2", {"r1": DD, "r2": DA}),
                   source("src:log", "r1", {"r1": DB}))
    return rec, reg


def codes(report):
    return sorted({d["code"] for d in report["defects"]})


def defect(report, code):
    return [d for d in report["defects"] if d["code"] == code]


class NominalPassTests(unittest.TestCase):
    def test_every_claim_maps_to_matching_digest_revision_and_independent_reviewer(self):
        rec, reg = _nominal()
        report = verify(rec, reg)
        self.assertEqual(report["status"], VERIFIED)
        self.assertEqual(report["defects"], [])
        self.assertEqual(report["verified_citations"], ["q1", "q2"])
        self.assertEqual(report["factual_claims"], 2)
        self.assertEqual(report["cited_factual_claims"], 2)
        self.assertTrue(report["coverage_complete"])
        self.assertFalse(report["authority_granted"])
        self.assertEqual(report["record"], "rec:v27-1")
        self.assertEqual(report["writer_family"], WRITER)

    def test_non_factual_claims_need_no_citation(self):
        rec = record([claim("cl1"), claim("op1", factual=False)],
                     [quote("q1", "cl1", "src:a", "r1", DA)])
        report = verify(rec, registry(source("src:a", "r1", {"r1": DA})))
        self.assertEqual(report["status"], VERIFIED)
        self.assertEqual(report["factual_claims"], 1)

    def test_record_without_factual_claims_passes_vacuously(self):
        rec = record([claim("op1", factual=False)], [])
        report = verify(rec, registry())
        self.assertEqual(report["status"], VERIFIED)
        self.assertEqual(report["factual_claims"], 0)
        self.assertTrue(report["coverage_complete"])

    def test_paraphrase_backed_by_verified_quote_passes(self):
        rec = record([claim("cl1")],
                     [quote("q1", "cl1", "src:a", "r1", DA),
                      paraphrase("p1", "cl1", "src:a", "r1", "q1")])
        report = verify(rec, registry(source("src:a", "r1", {"r1": DA})))
        self.assertEqual(report["status"], VERIFIED)
        self.assertEqual(report["verified_citations"], ["p1", "q1"])

    def test_multiple_quotes_on_one_claim_pass(self):
        rec = record([claim("cl1")],
                     [quote("q1", "cl1", "src:a", "r1", DA),
                      quote("q2", "cl1", "src:b", "r1", DB)])
        report = verify(rec, registry(source("src:a", "r1", {"r1": DA}),
                                      source("src:b", "r1", {"r1": DB})))
        self.assertEqual(report["status"], VERIFIED)

    def test_citation_on_non_factual_claim_is_verified_but_not_counted(self):
        rec = record([claim("op1", factual=False)],
                     [quote("q1", "op1", "src:a", "r1", DA)])
        report = verify(rec, registry(source("src:a", "r1", {"r1": DA})))
        self.assertEqual(report["status"], VERIFIED)
        self.assertEqual(report["verified_citations"], ["q1"])
        self.assertEqual(report["cited_factual_claims"], 0)

    def test_source_without_current_revision_skips_staleness_check(self):
        rec = record([claim("cl1")], [quote("q1", "cl1", "src:a", "r1", DA)])
        report = verify(rec, registry(source("src:a", revisions={"r1": DA})))
        self.assertEqual(report["status"], VERIFIED)

    def test_report_shape_is_fixed_and_json_serializable(self):
        rec, reg = _nominal()
        report = verify(rec, reg)
        self.assertEqual(set(report), {"status", "record", "writer_family", "factual_claims",
                                       "cited_factual_claims", "coverage_complete", "defects",
                                       "verified_citations", "authority_granted"})
        self.assertEqual(json.loads(json.dumps(report)), report)


class BoundaryTests(unittest.TestCase):
    def test_single_claim_single_quote_minimal_pass(self):
        rec = record([claim("cl1")], [quote("q1", "cl1", "src:a", "r1", DA)])
        report = verify(rec, registry(source("src:a", "r1", {"r1": DA})))
        self.assertEqual(report["status"], VERIFIED)

    def test_unattested_digest_is_flagged_not_silently_passed(self):
        rec = record([claim("cl1")], [quote("q1", "cl1", "src:a", "r1", DA)])
        report = verify(rec, registry(source("src:a", "r1", {"r1": None})))
        self.assertEqual(report["status"], REJECTED)
        self.assertEqual(codes(report), [DIGEST_UNATTESTED])
        self.assertEqual(report["verified_citations"], [])

    def test_stale_current_revision_is_flagged(self):
        rec = record([claim("cl1")], [quote("q1", "cl1", "src:a", "r1", DA)])
        report = verify(rec, registry(source("src:a", "r2", {"r1": DA, "r2": DB})))
        self.assertEqual(report["status"], REJECTED)
        self.assertEqual(codes(report), [STALE_REVISION])
        entry = defect(report, STALE_REVISION)[0]
        self.assertEqual(entry["citation"], "q1")
        self.assertEqual(entry["revision"], "r1")

    def test_paraphrase_inherits_stale_backing(self):
        rec = record([claim("cl1")],
                     [quote("q1", "cl1", "src:a", "r1", DA),
                      paraphrase("p1", "cl1", "src:a", "r1", "q1")])
        report = verify(rec, registry(source("src:a", "r2", {"r1": DA, "r2": DB})))
        self.assertEqual(codes(report), [STALE_REVISION])
        self.assertEqual(sorted(d["citation"] for d in defect(report, STALE_REVISION)), ["p1", "q1"])

    def test_circular_and_stale_defects_coexist_and_are_sorted(self):
        rec = record([claim("cl1")],
                     [quote("q1", "cl1", "src:a", "r2", DB, reviewer=WRITER),
                      quote("q2", "cl1", "src:a", "r1", DA, reviewer=REVIEWER)])
        report = verify(rec, registry(source("src:a", "r2", {"r1": DA, "r2": DB})))
        self.assertEqual(report["status"], REJECTED)
        self.assertEqual(report["verified_citations"], [])
        listed = [d["code"] for d in report["defects"]]
        self.assertEqual(listed, sorted(listed))
        self.assertEqual(codes(report), sorted({CIRCULAR_SELF_REVIEW, STALE_REVISION}))
        self.assertEqual({d["citation"] for d in defect(report, CIRCULAR_SELF_REVIEW)}, {"q1"})
        self.assertEqual({d["citation"] for d in defect(report, STALE_REVISION)}, {"q2"})

    def test_input_record_is_not_mutated(self):
        rec, reg = _nominal()
        before_rec, before_reg = copy.deepcopy(rec), copy.deepcopy(reg)
        verify(rec, reg)
        self.assertEqual(rec, before_rec)
        self.assertEqual(reg, before_reg)

    def test_verify_is_deterministic(self):
        rec, reg = _nominal()
        first = verify(rec, reg)
        second = verify(rec, reg)
        self.assertEqual(json.dumps(first, sort_keys=True), json.dumps(second, sort_keys=True))


class CoverageTests(unittest.TestCase):
    def test_partial_coverage_is_flagged_and_never_passes(self):
        rec = record([claim("cl1"), claim("cl2"), claim("op", factual=False)],
                     [quote("q1", "cl1", "src:a", "r1", DA)])
        report = verify(rec, registry(source("src:a", "r1", {"r1": DA})))
        self.assertEqual(report["status"], REJECTED)
        self.assertEqual(codes(report), sorted({MISSING_CITATION, COVERAGE_PARTIAL}))
        self.assertEqual(report["factual_claims"], 2)
        self.assertEqual(report["cited_factual_claims"], 1)
        self.assertFalse(report["coverage_complete"])
        self.assertEqual([d["claim"] for d in defect(report, MISSING_CITATION)], ["cl2"])
        partial = defect(report, COVERAGE_PARTIAL)[0]
        self.assertEqual(partial["level"], "record")
        self.assertIn("1 of 2", partial["detail"])

    def test_zero_coverage_with_citations_still_flagged(self):
        rec = record([claim("cl1"), claim("op", factual=False)],
                     [quote("q1", "op", "src:a", "r1", DA)])
        report = verify(rec, registry(source("src:a", "r1", {"r1": DA})))
        self.assertEqual(report["status"], REJECTED)
        self.assertEqual(codes(report), sorted({MISSING_CITATION, COVERAGE_PARTIAL}))

    def test_empty_citation_set_with_factual_claims_is_rejected(self):
        rec = record([claim("cl1"), claim("cl2")], [])
        report = verify(rec, registry())
        self.assertEqual(report["status"], REJECTED)
        self.assertEqual(codes(report), [EMPTY_CITATION_SET])
        self.assertEqual(defect(report, EMPTY_CITATION_SET)[0]["level"], "record")
        self.assertFalse(report["coverage_complete"])

    def test_empty_citation_set_never_reports_verified_status(self):
        rec = record([claim("cl1")], [])
        report = verify(rec, registry())
        self.assertNotEqual(report["status"], VERIFIED)
        self.assertNotIn(VERIFIED, json.dumps(report))


class FabricatedProofTests(unittest.TestCase):
    def test_well_formed_but_unattested_digest_is_rejected(self):
        rec = record([claim("cl1")], [quote("q1", "cl1", "src:a", "r1", DC)])
        report = verify(rec, registry(source("src:a", "r1", {"r1": DA})))
        self.assertEqual(report["status"], REJECTED)
        self.assertEqual(codes(report), [DIGEST_MISMATCH])
        self.assertEqual(report["verified_citations"], [])

    def test_digest_from_another_attested_revision_is_rejected(self):
        # DB is genuinely attested, but for r2; quoting it against r1 is fabricated.
        rec = record([claim("cl1")], [quote("q1", "cl1", "src:a", "r1", DB)])
        report = verify(rec, registry(source("src:a", "r1", {"r1": DA, "r2": DB})))
        self.assertEqual(report["status"], REJECTED)
        self.assertEqual(codes(report), [DIGEST_MISMATCH])

    def test_citation_to_unknown_source_is_rejected(self):
        rec = record([claim("cl1")], [quote("q1", "cl1", "src:ghost", "r1", DA)])
        report = verify(rec, registry(source("src:a", "r1", {"r1": DA})))
        self.assertEqual(report["status"], REJECTED)
        self.assertEqual(codes(report), [SOURCE_UNATTESTED])

    def test_citation_to_unknown_revision_is_rejected(self):
        rec = record([claim("cl1")], [quote("q1", "cl1", "src:a", "r9", DA)])
        report = verify(rec, registry(source("src:a", "r1", {"r1": DA})))
        self.assertEqual(codes(report), [REVISION_UNATTESTED])
        self.assertEqual(report["status"], REJECTED)


class AntiSelfGradingTests(unittest.TestCase):
    def test_writer_equal_reviewer_family_is_rejected_even_with_valid_digest(self):
        rec = record([claim("cl1")], [quote("q1", "cl1", "src:a", "r1", DA, reviewer=WRITER)])
        report = verify(rec, registry(source("src:a", "r1", {"r1": DA})))
        self.assertEqual(report["status"], REJECTED)
        self.assertEqual(codes(report), [CIRCULAR_SELF_REVIEW])
        self.assertEqual(report["verified_citations"], [])

    def test_one_circular_among_independent_citations_still_fails_record(self):
        rec = record([claim("cl1"), claim("cl2")],
                     [quote("q1", "cl1", "src:a", "r1", DA, reviewer=REVIEWER),
                      quote("q2", "cl2", "src:b", "r1", DB, reviewer=WRITER)])
        report = verify(rec, registry(source("src:a", "r1", {"r1": DA}),
                                      source("src:b", "r1", {"r1": DB})))
        self.assertEqual(report["status"], REJECTED)
        self.assertEqual(codes(report), [CIRCULAR_SELF_REVIEW])
        self.assertEqual(report["verified_citations"], ["q1"])

    def test_distinct_writer_and_reviewer_families_are_required(self):
        rec, reg = _nominal()
        rec["citations"][0]["reviewer_family"] = "fam:writer-copy"
        self.assertEqual(verify(rec, reg)["status"], VERIFIED)


class UnsupportedParaphraseTests(unittest.TestCase):
    def _base(self, backed_by):
        rec = record([claim("cl1")],
                     [quote("q1", "cl1", "src:a", "r1", DA),
                      paraphrase("p1", "cl1", "src:a", "r1", backed_by)])
        reg = registry(source("src:a", "r1", {"r1": DA}))
        return rec, reg

    def test_dangling_backing_is_unsupported(self):
        rec, reg = self._base("q-ghost")
        report = verify(rec, reg)
        self.assertEqual(report["status"], REJECTED)
        self.assertEqual(codes(report), [UNSUPPORTED_PARAPHRASE])
        self.assertEqual(report["verified_citations"], ["q1"])

    def test_paraphrase_backing_another_paraphrase_is_unsupported(self):
        rec = record([claim("cl1")],
                     [quote("q1", "cl1", "src:a", "r1", DA),
                      paraphrase("p1", "cl1", "src:a", "r1", "q1"),
                      paraphrase("p2", "cl1", "src:a", "r1", "p1")])
        report = verify(rec, registry(source("src:a", "r1", {"r1": DA})))
        self.assertEqual(codes(report), [UNSUPPORTED_PARAPHRASE])
        self.assertEqual(defect(report, UNSUPPORTED_PARAPHRASE)[0]["citation"], "p2")

    def test_backing_on_different_claim_source_or_revision_is_unsupported(self):
        backing = quote("q0", "cl1", "src:a", "r1", DA)
        variants = {
            "different claim": paraphrase("p1", "cl1b", "src:a", "r1", "q0"),
            "different source": paraphrase("p1", "cl1", "src:b", "r1", "q0"),
            "different revision": paraphrase("p1", "cl1", "src:a", "r2", "q0"),
        }
        reg = registry(source("src:a", "r2", {"r1": DA, "r2": DA}),
                       source("src:b", "r1", {"r1": DA}))
        for label, para in variants.items():
            with self.subTest(case=label):
                rec = record([claim("cl1"), claim("cl1b")], [backing, para])
                report = verify(rec, reg)
                self.assertIn(UNSUPPORTED_PARAPHRASE, codes(report))
                self.assertEqual(report["status"], REJECTED)

    def test_paraphrase_inherits_failing_backing_quote(self):
        rec = record([claim("cl1")],
                     [quote("q1", "cl1", "src:a", "r1", DC),
                      paraphrase("p1", "cl1", "src:a", "r1", "q1")])
        report = verify(rec, registry(source("src:a", "r1", {"r1": DA})))
        self.assertEqual(codes(report), sorted({DIGEST_MISMATCH, UNSUPPORTED_PARAPHRASE}))
        self.assertEqual(report["verified_citations"], [])

    def test_paraphrase_backed_by_circularly_reviewed_quote_is_unsupported(self):
        # The backing quote digests and revisions all check out, but it was
        # self-graded by the writer family, so it is not independently
        # verified and cannot support the paraphrase contract.
        rec = record([claim("cl1")],
                     [quote("q1", "cl1", "src:a", "r1", DA, reviewer=WRITER),
                      paraphrase("p1", "cl1", "src:a", "r1", "q1")])
        report = verify(rec, registry(source("src:a", "r1", {"r1": DA})))
        self.assertEqual(report["status"], REJECTED)
        self.assertEqual(codes(report), sorted({CIRCULAR_SELF_REVIEW, UNSUPPORTED_PARAPHRASE}))
        self.assertEqual({d["citation"] for d in defect(report, UNSUPPORTED_PARAPHRASE)}, {"p1"})
        self.assertEqual(report["verified_citations"], [])

    def test_every_paraphrase_on_a_circular_backing_quote_is_unsupported(self):
        rec = record([claim("cl1")],
                     [quote("q1", "cl1", "src:a", "r1", DA, reviewer=WRITER),
                      paraphrase("p1", "cl1", "src:a", "r1", "q1"),
                      paraphrase("p2", "cl1", "src:a", "r1", "q1"),
                      paraphrase("p3", "cl1", "src:a", "r1", "p1")])
        report = verify(rec, registry(source("src:a", "r1", {"r1": DA})))
        self.assertEqual(report["status"], REJECTED)
        self.assertEqual({d["citation"] for d in defect(report, UNSUPPORTED_PARAPHRASE)},
                         {"p1", "p2", "p3"})
        self.assertNotIn("p1", report["verified_citations"])
        self.assertNotIn("p2", report["verified_citations"])
        self.assertEqual(report["verified_citations"], [])


class StructuralAdmissionTests(unittest.TestCase):
    def _reason(self, rec, reg=None, exc=InvalidRecord):
        with self.assertRaises(exc) as ctx:
            verify(rec, reg if reg is not None else registry())
        return ctx.exception

    def test_envelope_must_have_exact_keys(self):
        for bad in (record([claim("c")], []) | {"extra": 1},
                    {"record": "rec:x", "claims": [], "citations": []}):
            self.assertEqual(self._reason(bad).reason, "MALFORMED_ENVELOPE")

    def test_envelope_identifiers_and_lists_are_validated(self):
        good = record([claim("c")], [])
        for key, value in (("record", ""), ("writer_family", "bad fam"),
                           ("claims", "nope"), ("citations", {"x": 1})):
            bad = dict(good, **{key: value})
            self.assertEqual(self._reason(bad).reason, "MALFORMED_ENVELOPE")

    def test_claim_list_bound_is_enforced(self):
        claims = [claim(f"c{i}") for i in range(65)]
        self.assertEqual(self._reason(record(claims, [])).reason, "MALFORMED_ENVELOPE")

    def test_citation_list_bound_is_enforced(self):
        rec = record([claim("cl1")],
                     [quote(f"q{i}", "cl1", "src:a", "r1", DA) for i in range(65)])
        self.assertEqual(self._reason(rec).reason, "MALFORMED_ENVELOPE")

    def test_claim_shape_is_validated(self):
        self.assertEqual(self._record_reason({"id": "c", "factual": "yes"}), "MALFORMED_CLAIM")
        self.assertEqual(self._record_reason({"id": "", "factual": True}), "MALFORMED_CLAIM")
        self.assertEqual(self._record_reason({"id": "c"}), "MALFORMED_CLAIM")

    def _record_reason(self, bad_claim):
        return self._reason(record([bad_claim], [])).reason

    def test_duplicate_identities_are_refused(self):
        self.assertEqual(self._reason(record([claim("c"), claim("c")], [])).reason,
                         DUPLICATE_IDENTITY)
        cites = [quote("q1", "cl1", "src:a", "r1", DA), quote("q1", "cl1", "src:a", "r1", DB)]
        self.assertEqual(self._reason(record([claim("cl1")], cites)).reason, DUPLICATE_IDENTITY)
        reg = registry(source("src:a", "r1", {"r1": DA}), source("src:a", "r1", {"r1": DB}))
        self.assertEqual(self._reason(record([claim("cl1")], []), reg).reason, DUPLICATE_IDENTITY)

    def test_citation_must_reference_a_known_claim(self):
        rec = record([claim("cl1")], [quote("q1", "ghost", "src:a", "r1", DA)])
        self.assertEqual(self._reason(rec).reason, DISCONNECTED_CITATION)

    def test_digest_format_is_strict_lowercase_sha256(self):
        for bad_digest in ("A" * 64, "abc", "z" * 64, DA + "0", 123, None):
            rec = record([claim("cl1")], [quote("q1", "cl1", "src:a", "r1", bad_digest)])
            self.assertEqual(self._reason(rec).reason, "MALFORMED_CITATION")

    def test_quote_and_paraphrase_key_sets_are_exclusive(self):
        bad_quote = quote("q1", "cl1", "src:a", "r1", DA) | {"backed_by": "q0"}
        self.assertEqual(self._reason(record([claim("cl1")], [bad_quote])).reason, "MALFORMED_CITATION")
        bad_para = paraphrase("p1", "cl1", "src:a", "r1", "q1") | {"digest": DA}
        self.assertEqual(self._reason(record([claim("cl1")], [bad_para])).reason, "MALFORMED_CITATION")

    def test_paraphrase_cannot_back_itself(self):
        self.assertEqual(self._reason(record([claim("cl1")], [paraphrase("p1", "cl1", "src:a", "r1", "p1")])).reason,
                         "MALFORMED_CITATION")

    def test_citation_kind_must_be_known(self):
        wild = dict(quote("q1", "cl1", "src:a", "r1", DA), kind="GUT_FEEL")
        self.assertEqual(self._reason(record([claim("cl1")], [wild])).reason,
                         "MALFORMED_CITATION")

    def test_unhashable_citation_kind_is_malformed_not_type_error(self):
        for kind in (["QUOTE"], {"QUOTE"}, {"QUOTE": QUOTE}, 7, 1.5, True, None, b"QUOTE"):
            with self.subTest(kind=repr(kind)):
                quote_bad = dict(quote("q1", "cl1", "src:a", "r1", DA), kind=kind)
                para_bad = dict(paraphrase("p1", "cl1", "src:a", "r1", "q1"), kind=kind)
                for bad in (quote_bad, para_bad):
                    self.assertEqual(self._reason(record([claim("cl1")], [bad])).reason,
                                     "MALFORMED_CITATION")

    def test_unhashable_citation_fields_are_malformed_not_type_errors(self):
        base = quote("q1", "cl1", "src:a", "r1", DA)
        for key in ("claim", "source", "revision", "reviewer_family"):
            bad = dict(base, **{key: [base[key]]})
            with self.subTest(key=key):
                self.assertEqual(self._reason(record([claim("cl1")], [bad])).reason,
                                 "MALFORMED_CITATION")
        bad_para = dict(paraphrase("p1", "cl1", "src:a", "r1", "q1"), backed_by=["q1"])
        self.assertEqual(self._reason(record([claim("cl1")], [bad_para])).reason,
                         "MALFORMED_CITATION")

    def test_registry_shape_is_validated(self):
        good_rec = record([claim("cl1")], [quote("q1", "cl1", "src:a", "r1", DA)])
        bad_registries = [
            {"entries": []},
            {"sources": "nope"},
            {"sources": [{"source": "src:a", "rights": "ACTIVE"}]},
            {"sources": [{"source": "bad fam"}]},
            {"sources": [{"source": "src:a", "current_revision": 5}]},
            {"sources": [{"source": "src:a", "revisions": []}]},
            {"sources": [{"source": "src:a", "revisions": {"r1": "nope"}}]},
            {"sources": [{"source": "src:a", "revisions": {"bad fam": DA}}]},
        ]
        for bad in bad_registries:
            with self.subTest(bad=bad):
                self.assertEqual(self._reason(good_rec, bad).reason, "MALFORMED_REGISTRY")

    def test_invalid_record_exposes_reason_and_detail(self):
        err = self._reason("not-a-dict")
        self.assertIsInstance(err, ValueError)
        self.assertEqual(err.reason, "MALFORMED_ENVELOPE")
        self.assertIn("MALFORMED_ENVELOPE", str(err))


class NoSilentPassTests(unittest.TestCase):
    def test_any_defect_always_rejects_the_record(self):
        cases = [
            (record([claim("cl1")], []), registry()),
            (record([claim("cl1")], [quote("q1", "cl1", "src:a", "r1", DC)]),
             registry(source("src:a", "r1", {"r1": DA}))),
            (record([claim("cl1")], [quote("q1", "cl1", "src:a", "r1", DA, reviewer=WRITER)]),
             registry(source("src:a", "r1", {"r1": DA}))),
        ]
        for rec, reg in cases:
            with self.subTest(citations=len(rec["citations"])):
                report = verify(rec, reg)
                self.assertEqual(report["status"], REJECTED)
                self.assertTrue(report["defects"])

    def test_defect_entries_have_fixed_machine_readable_keys(self):
        rec = record([claim("cl1"), claim("cl2")],
                     [quote("q1", "cl1", "src:a", "r9", DC, reviewer=WRITER)])
        report = verify(rec, registry(source("src:a", "r1", {"r1": DA})))
        self.assertTrue(report["defects"])
        for entry in report["defects"]:
            self.assertEqual(set(entry), {"code", "level", "claim", "citation", "source", "revision", "detail"})
            self.assertIsInstance(entry["code"], str)
            self.assertIn(entry["level"], ("record", "claim", "citation"))


if __name__ == "__main__":
    unittest.main()
