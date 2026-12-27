"""Deterministic acceptance tests for the V27-M02 F19 alert gate integration.

Run from the repository root exactly as the Controller does:

    python3 -m unittest discover -s candidate_next/m02 -p test_v27_f19_alert_gate_integration.py

Local DEV candidate tests only: fixtures are synthetic, no I/O, no network,
no model, no authority.  Asserts the V27 acceptance contract: the correction
verifier rejects stale or contradictory source evidence before an F19 alert is
actionable; the abstention rubric suppresses non-actionable diffs while
preserving a traceable limited signal; unverified corrections or ambiguous
sources cannot trigger an actionable alert; and a non-actionable diff cannot
create Owner pressure or an automatic purchase or reservation.
"""
from __future__ import annotations

import copy
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import unittest

from v27_adaptive_abstention_rubric import (
    ABSTAIN,
    ANSWER,
    CONFLICTING,
    QUALIFIED_ANSWER,
    RubricThresholds,
    STALE,
)
from v27_f19_alert_gate_integration import (
    ACTIONABLE,
    DUPLICATE,
    SIGNAL_ONLY,
    SUPPRESSED,
    GateError,
    evaluate_f19_alert,
    is_actionable,
)

DA = "a" * 64
DB = "b" * 64

WRITER = "fam:writer"
REVIEWER = "fam:reviewer"
SOURCE = "site:price-feed"
TARGET = "page:price-widget"

_HEX64 = re.compile(r"[0-9a-f]{64}\Z")


def claim(cid="c1", factual=True):
    return {"id": cid, "factual": factual}


def quote(cid="q1", claim_id="c1", revision="rev:2", digest=DB, reviewer=REVIEWER):
    return {"id": cid, "claim": claim_id, "source": SOURCE, "revision": revision,
            "kind": "QUOTE", "digest": digest, "reviewer_family": reviewer}


def correction(citations=None, claims=None, writer=WRITER):
    return {"record": "corr:1", "writer_family": writer,
            "claims": [claim()] if claims is None else claims,
            "citations": [quote()] if citations is None else citations}


def registry(revision="rev:2", digest=DB):
    return {"sources": [{"source": SOURCE, "current_revision": revision,
                         "revisions": {"rev:1": DA, "rev:2": digest}}]}


def evidence(source_id="src:feed", **changes):
    item = {"source_id": source_id}
    item.update(changes)
    return item


def alert(alert_id="alert:1", **changes):
    base = {"alert": alert_id, "target": TARGET, "confidence": 0.9,
            "evidence_coverage": 0.95, "evidence": [evidence()]}
    base.update(changes)
    return base


def run(base_alert=None, base_correction=None, base_registry=None, **kwargs):
    return evaluate_f19_alert(alert() if base_alert is None else base_alert,
                              correction() if base_correction is None else base_correction,
                              registry() if base_registry is None else base_registry,
                              **kwargs)


class NominalActionableTests(unittest.TestCase):
    def test_verified_correction_and_answer_is_actionable(self):
        report = run()
        self.assertEqual(report["status"], ACTIONABLE)
        self.assertTrue(report["actionable"])
        self.assertTrue(report["new_signal"])
        self.assertTrue(is_actionable(report))
        self.assertEqual(report["correction"]["verdict"], "RECORD_VERIFIED")
        self.assertEqual(report["correction"]["verified_citations"], ["q1"])
        self.assertEqual(report["rubric"]["verdict"], ANSWER)
        self.assertEqual(report["reasons"], [])
        self.assertIsNotNone(_HEX64.fullmatch(report["trace_id"]))

    def test_qualified_answer_is_actionable_and_traced(self):
        report = run(alert(confidence=0.6, evidence_coverage=0.7))
        self.assertEqual(report["status"], ACTIONABLE)
        self.assertEqual(report["rubric"]["verdict"], QUALIFIED_ANSWER)
        self.assertIn(QUALIFIED_ANSWER, report["reasons"])

    def test_threshold_boundary_is_inclusive(self):
        report = run(alert(confidence=0.8, evidence_coverage=0.9))
        self.assertEqual(report["rubric"]["verdict"], ANSWER)
        self.assertEqual(report["status"], ACTIONABLE)

    def test_custom_thresholds_are_applied(self):
        strict = RubricThresholds(answer_confidence=0.95, qualified_confidence=0.95,
                                  answer_coverage=0.99, qualified_coverage=0.98)
        report = run(thresholds=strict)
        self.assertEqual(report["status"], SIGNAL_ONLY)
        self.assertIn("CONFIDENCE_BELOW_QUALIFIED_THRESHOLD", report["reasons"])
        self.assertIn("COVERAGE_BELOW_QUALIFIED_THRESHOLD", report["reasons"])

    def test_report_is_deterministic_and_inputs_are_not_mutated(self):
        first_input = alert()
        correction_input = correction()
        registry_input = registry()
        first = evaluate_f19_alert(copy.deepcopy(first_input), copy.deepcopy(correction_input),
                                   copy.deepcopy(registry_input))
        second = evaluate_f19_alert(first_input, correction_input, registry_input)
        self.assertEqual(first, second)
        self.assertEqual(first_input, alert())
        self.assertEqual(correction_input, correction())
        self.assertEqual(registry_input, registry())


class CorrectionGateTests(unittest.TestCase):
    """Acceptance: stale or contradictory source evidence blocks actionability."""

    def _assert_suppressed(self, report, code):
        self.assertEqual(report["status"], SUPPRESSED)
        self.assertFalse(report["actionable"])
        self.assertFalse(is_actionable(report))
        self.assertIsNone(report["rubric"])
        self.assertIn(code, report["correction"]["defect_codes"])
        self.assertIn(code, report["reasons"])
        self.assertIsNotNone(_HEX64.fullmatch(report["trace_id"]))

    def test_stale_revision_is_suppressed_even_with_perfect_rubric(self):
        report = run(base_correction=correction(citations=[quote(revision="rev:1", digest=DA)]))
        self._assert_suppressed(report, "STALE_REVISION")

    def test_fabricated_digest_is_suppressed(self):
        report = run(base_correction=correction(citations=[quote(digest="f" * 64)]))
        self._assert_suppressed(report, "DIGEST_MISMATCH")

    def test_circular_self_review_is_suppressed(self):
        report = run(base_correction=correction(citations=[quote(reviewer=WRITER)]))
        self._assert_suppressed(report, "CIRCULAR_SELF_REVIEW")

    def test_missing_citation_is_suppressed(self):
        report = run(base_correction=correction(claims=[claim("c1"), claim("c2")]))
        self._assert_suppressed(report, "MISSING_CITATION")
        self._assert_suppressed(report, "COVERAGE_PARTIAL")

    def test_empty_citation_set_is_suppressed(self):
        report = run(base_correction=correction(citations=[]))
        self._assert_suppressed(report, "EMPTY_CITATION_SET")

    def test_unattested_source_is_suppressed(self):
        report = run(base_registry={"sources": []})
        self._assert_suppressed(report, "SOURCE_UNATTESTED")

    def test_unattested_revision_is_suppressed(self):
        report = run(base_correction=correction(citations=[quote(revision="rev:9")]))
        self._assert_suppressed(report, "REVISION_UNATTESTED")

    def test_unattested_digest_is_suppressed(self):
        report = run(base_registry=registry(digest=None))
        self._assert_suppressed(report, "DIGEST_UNATTESTED")

    def test_unsupported_paraphrase_is_suppressed(self):
        paraphrase = {"id": "p1", "claim": "c1", "source": SOURCE, "revision": "rev:2",
                      "kind": "PARAPHRASE", "backed_by": "missing", "reviewer_family": REVIEWER}
        report = run(base_correction=correction(citations=[quote(), paraphrase]))
        self._assert_suppressed(report, "UNSUPPORTED_PARAPHRASE")

    def test_structurally_invalid_correction_becomes_data_not_exception(self):
        report = run(base_correction={"record": "corr:1"})
        self.assertEqual(report["status"], SUPPRESSED)
        self.assertFalse(report["correction"]["admitted"])
        self.assertEqual(report["correction"]["reject_reason"], "MALFORMED_ENVELOPE")
        self.assertIn("CORRECTION_INVALID", report["reasons"])
        self.assertIn("MALFORMED_ENVELOPE", report["reasons"])
        self.assertFalse(is_actionable(report))

    def test_invalid_registry_becomes_data_not_exception(self):
        report = run(base_registry={"sources": "not-a-list"})
        self.assertEqual(report["status"], SUPPRESSED)
        self.assertEqual(report["correction"]["reject_reason"], "MALFORMED_REGISTRY")


class AbstentionGateTests(unittest.TestCase):
    """Acceptance: non-actionable diffs are suppressed as traceable signals."""

    def _assert_signal(self, report, reason):
        self.assertEqual(report["status"], SIGNAL_ONLY)
        self.assertFalse(report["actionable"])
        self.assertFalse(is_actionable(report))
        self.assertTrue(report["new_signal"], "the limited signal stays traceable")
        self.assertEqual(report["rubric"]["verdict"], ABSTAIN)
        self.assertIn(reason, report["rubric"]["reasons"])
        self.assertIn(reason, report["reasons"])
        self.assertEqual(report["correction"]["verdict"], "RECORD_VERIFIED")
        self.assertIsNotNone(_HEX64.fullmatch(report["trace_id"]))

    def test_low_confidence_becomes_limited_signal(self):
        report = run(alert(confidence=0.4))
        self._assert_signal(report, "CONFIDENCE_BELOW_QUALIFIED_THRESHOLD")

    def test_conflicting_evidence_becomes_limited_signal(self):
        report = run(alert(evidence=[evidence(status=CONFLICTING, supports_answer=False)]))
        self._assert_signal(report, "CONFLICTING_EVIDENCE")

    def test_critical_contradiction_becomes_limited_signal(self):
        report = run(alert(evidence=[evidence(critical=True, contradicts=True)]))
        self._assert_signal(report, "CRITICAL_SOURCE_CONTRADICTION")

    def test_stale_evidence_becomes_limited_signal(self):
        report = run(alert(evidence=[evidence(status=STALE)]))
        self._assert_signal(report, "EXPIRED_EVIDENCE")

    def test_empty_evidence_becomes_limited_signal(self):
        report = run(alert(evidence=[]))
        self._assert_signal(report, "MISSING_EVIDENCE")

    def test_confidence_above_justified_support_is_limited(self):
        report = run(alert(confidence=0.9, evidence_coverage=0.5))
        self._assert_signal(report, "CONFIDENCE_EXCEEDS_JUSTIFIED_SUPPORT")

    def test_limited_signal_trace_is_stable_and_alert_bound(self):
        first = run(alert("alert:1", confidence=0.4))
        again = run(alert("alert:1", confidence=0.4))
        other = run(alert("alert:2", confidence=0.4))
        self.assertEqual(first["trace_id"], again["trace_id"])
        self.assertNotEqual(first["trace_id"], other["trace_id"])

    def test_actionable_and_signal_traces_differ_for_same_alert(self):
        good = run(alert("alert:9"))
        weak = run(alert("alert:9", confidence=0.4))
        self.assertNotEqual(good["trace_id"], weak["trace_id"])


class DuplicateTests(unittest.TestCase):
    """F19 forbids duplicate alerts: a seen id yields no new signal."""

    def test_seen_alert_is_duplicate_without_reopening_gates(self):
        report = run(seen_alert_ids=["alert:1"])
        self.assertEqual(report["status"], DUPLICATE)
        self.assertFalse(report["actionable"])
        self.assertFalse(report["new_signal"])
        self.assertIn("DUPLICATE_ALERT", report["reasons"])
        self.assertIsNone(report["correction"]["admitted"])
        self.assertIsNone(report["rubric"])

    def test_duplicate_of_garbage_never_becomes_actionable(self):
        report = run(base_alert=alert(), base_correction={"broken": True},
                     base_registry={"sources": []}, seen_alert_ids=("alert:1",))
        self.assertEqual(report["status"], DUPLICATE)
        self.assertFalse(is_actionable(report))

    def test_other_seen_ids_do_not_block_a_new_alert(self):
        report = run(seen_alert_ids=["alert:0"])
        self.assertEqual(report["status"], ACTIONABLE)

    def test_seen_ids_accept_any_iterable_of_identifiers(self):
        report = run(seen_alert_ids=frozenset({"alert:1"}))
        self.assertEqual(report["status"], DUPLICATE)


class NoExternalEffectsTests(unittest.TestCase):
    """Acceptance: no path creates Owner pressure, purchase or reservation."""

    ALL_FALSE = {"owner_pressure": False, "purchase": False, "reservation": False}

    def reports(self):
        return [
            run(),
            run(base_correction=correction(citations=[quote(revision="rev:1", digest=DA)])),
            run(base_correction={"record": "corr:1"}),
            run(alert(confidence=0.4)),
            run(alert(evidence=[evidence(status="MAYBE")])),
            run(seen_alert_ids=["alert:1"]),
            run(alert(confidence=0.6, evidence_coverage=0.7)),
        ]

    def test_every_report_path_has_zero_external_effects(self):
        for report in self.reports():
            self.assertEqual(report["external_effects"], self.ALL_FALSE)
            self.assertFalse(report["authority_granted"])

    def test_report_effect_dict_is_a_fresh_copy(self):
        first = run()
        first["external_effects"]["purchase"] = True
        second = run()
        self.assertFalse(second["external_effects"]["purchase"])

    def test_injected_escalation_fields_are_refused(self):
        for injected in ("actionable", "owner_pressure", "purchase", "reservation"):
            poisoned = alert()
            poisoned[injected] = True
            with self.assertRaises(GateError) as caught:
                run(base_alert=poisoned)
            self.assertEqual(caught.exception.reason, "MALFORMED_ALERT")


class EnvelopeRejectionTests(unittest.TestCase):
    def _reject(self, mutated, reason="MALFORMED_ALERT"):
        with self.assertRaises(GateError) as caught:
            run(base_alert=mutated)
        self.assertEqual(caught.exception.reason, reason)
        return caught.exception

    def test_missing_key_is_rejected(self):
        broken = alert()
        del broken["confidence"]
        self._reject(broken)

    def test_bad_identifier_is_rejected(self):
        exc = self._reject(alert(alert="bad id!"))
        self.assertIn("alert must be an identifier", exc.detail)

    def test_non_numeric_probability_is_rejected(self):
        self._reject(alert(confidence="0.9"))

    def test_boolean_probability_is_rejected(self):
        self._reject(alert(confidence=True))

    def test_non_finite_probability_is_rejected(self):
        self._reject(alert(confidence=float("nan")))
        self._reject(alert(evidence_coverage=float("inf")))

    def test_out_of_range_probability_is_rejected(self):
        self._reject(alert(confidence=1.5))
        self._reject(alert(evidence_coverage=-0.1))

    def test_evidence_must_be_a_list_of_bounded_objects(self):
        self._reject(alert(evidence={"source_id": "src:feed"}))
        self._reject(alert(evidence=["src:feed"]))
        self._reject(alert(evidence=[{"source_id": "s", "bogus": 1}]))
        self._reject(alert(evidence=[{"status": "CURRENT"}]))

    def test_duplicate_or_bad_source_ids_are_rejected(self):
        self._reject(alert(evidence=[evidence("src:a"), evidence("src:a")]))
        self._reject(alert(evidence=[evidence("src a")]))

    def test_seen_alert_ids_must_be_identifiers(self):
        with self.assertRaises(GateError) as caught:
            run(seen_alert_ids="alert:1")
        self.assertEqual(caught.exception.reason, "MALFORMED_ALERT")
        with self.assertRaises(GateError) as caught:
            run(seen_alert_ids=["not an id"])
        self.assertEqual(caught.exception.reason, "MALFORMED_ALERT")

    def test_thresholds_must_be_rubric_thresholds(self):
        with self.assertRaises(GateError) as caught:
            run(thresholds={"answer_confidence": 0.5})
        self.assertEqual(caught.exception.reason, "MALFORMED_ALERT")

    def test_gate_error_is_a_value_error_with_reason(self):
        exc = GateError("MALFORMED_ALERT", "detail")
        self.assertIsInstance(exc, ValueError)
        self.assertEqual(exc.reason, "MALFORMED_ALERT")
        self.assertEqual(str(exc), "MALFORMED_ALERT: detail")


class AmbiguousSupportTests(unittest.TestCase):
    """Acceptance: ambiguous or invalid support can never be actionable."""

    def _assert_support_suppressed(self, mutated_alert):
        report = run(base_alert=mutated_alert)
        self.assertEqual(report["status"], SUPPRESSED)
        self.assertFalse(report["actionable"])
        self.assertFalse(is_actionable(report))
        self.assertIn("MALFORMED_SUPPORT", report["reasons"])
        self.assertIn("AMBIGUOUS_SUPPORT", report["reasons"])
        self.assertIsNone(report["rubric"])

    def test_unknown_evidence_status_is_suppressed(self):
        self._assert_support_suppressed(alert(evidence=[evidence(status="MAYBE")]))

    def test_non_boolean_flags_are_suppressed(self):
        self._assert_support_suppressed(alert(evidence=[evidence(critical=1)]))
        self._assert_support_suppressed(alert(evidence=[evidence(supports_answer="yes")]))

    def test_conflicting_and_unverified_combination_never_escapes_actionable(self):
        report = run(base_correction=correction(citations=[quote(revision="rev:1", digest=DA)]),
                     base_alert=alert(evidence=[evidence(status=CONFLICTING,
                                                         supports_answer=False)]))
        self.assertFalse(is_actionable(report))
        self.assertNotEqual(report["status"], ACTIONABLE)


class IsActionableGuardTests(unittest.TestCase):
    def test_strict_boolean_check(self):
        self.assertTrue(is_actionable({"actionable": True}))
        self.assertFalse(is_actionable({"actionable": 1}))
        self.assertFalse(is_actionable({"actionable": "true"}))
        self.assertFalse(is_actionable({"actionable": False}))
        self.assertFalse(is_actionable({}))
        self.assertFalse(is_actionable(None))
        self.assertFalse(is_actionable("ACTIONABLE"))


if __name__ == "__main__":
    unittest.main()
