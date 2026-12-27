"""Tests for the V27 M02-grounding -> M03 abstention contract (PRODUCT:F03).

Six dimensions matching the SFD acceptance exactly:

* N1 nominal   -- a real caller runs one journey: the real M02
                   ``run_grounding_check`` grounds the envelope, then the M03
                   gate admits the payload and records a deterministic
                   decision (``decision_sha256`` reproducible across
                   instances).
* N2 nominal   -- the full verdict family flows through the reused rubric:
                   ``ANSWER``, ``QUALIFIED_ANSWER`` and a genuine ``ABSTAIN``
                   verdict are recorded with their stable reason codes.
* R1 regression-- the current candidates (adaptive rubric, M01 health
                   integrator, ``deploy/conversation/chat.py``) contain no
                   M02-to-M03 contract at all; the new contract reuses the
                   real M02 interfaces (identity-checked) and the journey now
                   passes end-to-end.
* N3 negative  -- an ungrounded (UNKNOWN / PARTIAL / FAIL) or stale /
                   future-dated M02 payload is rejected **before** the
                   abstention rubric runs and before any record exists.
* N4 negative  -- a mismatched schema version (and every other tampered or
                   structurally broken payload) fails closed with no side
                   effects: unchanged ledger, rubric never invoked.
* B1 boundary  -- freshness bound is inclusive (age == stale_after_s admits,
                   age + 1s refuses), zero-window and clock edge cases, typed
                   configuration errors, JSON/hash reproducibility and ledger
                   copy semantics.

DEV_CANDIDATE_ONLY: local fixture tests, not product qualification.
Zero skips by design.
"""
from __future__ import annotations

import inspect
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))
_REPO_ROOT = _HERE.parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import v27_m02_m03_grounded_abstention_contract as gate  # noqa: E402
from candidate_next.m02 import v28_w2_grounding_check as m02_grounding  # noqa: E402
from candidate_next.m02 import v27_adaptive_abstention_rubric as rubric  # noqa: E402

SRC = "docs/oracle/status.md"
PROJECT = "JARVIS"
BASE_SHA = "b" * 40
PIN_SHA = "a" * 64
ERASED_SHA = "c" * 64
STUB_SHA = "d" * 64
UNKNOWN_SHA = "e" * 64

REF_TIME = "2026-12-27T00:00:00Z"
EVAL_OK = "2026-12-27T00:00:30Z"       # age 30s
EVAL_BOUNDARY = "2026-12-27T00:01:00Z"  # age 60s == stale_after_s (inclusive)
EVAL_STALE = "2026-12-27T00:01:01Z"     # age 61s > stale_after_s
EVAL_FUTURE = "2026-12-26T23:59:00Z"    # reference_time post-dates the clock

SUPPORTED_REF = {"source": SRC, "sha256": PIN_SHA}
TOMBSTONE = {
    "id": "ts:one",
    "source": SRC,
    "base_sha": BASE_SHA,
    "erased_sha256": ERASED_SHA,
    "retained_stub_sha256": STUB_SHA,
    "authority": "owner",
    "erased_at": "2026-12-26T00:00:00Z",
}
PIN = {"source": SRC, "project": PROJECT, "base_sha": BASE_SHA, "sha256": PIN_SHA}


def envelope(*, claims=None, tombstones=None):
    """A well-formed M02 grounding request envelope (single pinned source)."""
    if claims is None:
        claims = [{"id": "claim:alpha", "references": [dict(SUPPORTED_REF)]}]
    if tombstones is None:
        tombstones = [dict(TOMBSTONE)]
    return {
        "schema": "JARVIS-M02-V28-W2-GROUNDING-CHECK-REQUEST/1",
        "project": PROJECT,
        "base_sha": BASE_SHA,
        "reference_time": REF_TIME,
        "claims": claims,
        "tombstones": tombstones,
        "pins": [dict(PIN)],
    }


def ground(env=None):
    """A real, freshly produced M02 grounding result payload."""
    return m02_grounding.run_grounding_check(env if env is not None else envelope())


def reforged(payload, **changes):
    """Copy a payload with ``changes`` applied and the M02 digest recomputed."""
    payload = dict(payload, **changes)
    payload["result_sha256"] = m02_grounding.result_digest(payload)
    return payload


def candidate(confidence=0.95, coverage=0.95, evidence=None):
    items = (rubric.EvidenceItem(source_id="src:alpha"),) if evidence is None else evidence
    return rubric.CandidateAnswer(
        text="deterministic candidate answer",
        confidence=confidence,
        evidence_coverage=coverage,
        evidence=items,
    )


STRONG = candidate()                      # -> ANSWER under default thresholds
QUALIFIED = candidate(0.60, 0.70)         # -> QUALIFIED_ANSWER
ABSTAINED = candidate(0.40, 0.40)        # -> ABSTAIN (below qualified thresholds)


def contract(stale_after_s=gate.DEFAULT_STALE_AFTER_S, thresholds=None):
    kwargs = {"stale_after_s": stale_after_s}
    if thresholds is not None:
        kwargs["thresholds"] = thresholds
    return gate.GroundedAbstentionContract(**kwargs)


class TestNominalJourney(unittest.TestCase):
    """N1/N2: one real caller journey grounding -> abstention -> record."""

    def test_real_journey_records_deterministic_decision(self):
        c = contract()
        report = c.journey(envelope(), STRONG, eval_time=EVAL_OK)

        self.assertEqual(report["schema"], gate.SCHEMA)
        self.assertEqual(report["source_refs"], ["PRODUCT:F03"])
        self.assertEqual(report["verdict"], rubric.ANSWER)
        self.assertFalse(report["abstained"])
        self.assertTrue(report["answered"])
        self.assertEqual(report["grounding"]["decision"], m02_grounding.PASS)
        self.assertEqual(report["grounding"]["age_s"], 30.0)
        self.assertEqual(report["grounding"]["project"], PROJECT)
        self.assertEqual(report["grounding"]["claim_count"], 1)
        self.assertFalse(report["model_invoked"])
        self.assertFalse(report["external_effect"])
        self.assertFalse(report["executable"])
        self.assertEqual(c.ledger_size, 1)

        twin = contract()
        twin_report = twin.journey(envelope(), STRONG, eval_time=EVAL_OK)
        self.assertEqual(twin_report, report)
        self.assertEqual(twin_report["decision_sha256"], report["decision_sha256"])
        self.assertEqual(gate.decision_hash(report), report["decision_sha256"])

    def test_journey_records_abstain_verdict(self):
        c = contract()
        report = c.journey(envelope(), ABSTAINED, eval_time=EVAL_OK)

        self.assertEqual(report["verdict"], rubric.ABSTAIN)
        self.assertTrue(report["abstained"])
        self.assertFalse(report["answered"])
        self.assertIn("CONFIDENCE_BELOW_QUALIFIED_THRESHOLD", report["reasons"])
        self.assertIn("COVERAGE_BELOW_QUALIFIED_THRESHOLD", report["reasons"])
        self.assertEqual(c.ledger_size, 1)

    def test_journey_records_qualified_answer(self):
        c = contract()
        report = c.journey(envelope(), QUALIFIED, eval_time=EVAL_OK)

        self.assertEqual(report["verdict"], rubric.QUALIFIED_ANSWER)
        self.assertEqual(report["confidence"], 0.60)
        self.assertIn("MODERATE_CONFIDENCE", report["reasons"])
        self.assertIn("MODERATE_EVIDENCE_COVERAGE", report["reasons"])
        self.assertEqual(c.ledger_size, 1)

    def test_ledger_accumulates_independent_decisions(self):
        c = contract()
        first = c.journey(envelope(), STRONG, eval_time=EVAL_OK)
        second = c.journey(envelope(), ABSTAINED, eval_time=EVAL_OK)

        self.assertEqual(c.ledger_size, 2)
        self.assertEqual([r["verdict"] for r in c.records], [rubric.ANSWER, rubric.ABSTAIN])
        self.assertNotEqual(first["decision_sha256"], second["decision_sha256"])

    def test_custom_thresholds_flow_into_recorded_decision(self):
        thresholds = rubric.RubricThresholds(answer_confidence=0.99, answer_coverage=0.95)
        default_report = contract().journey(envelope(), STRONG, eval_time=EVAL_OK)
        tuned_report = contract(thresholds=thresholds).journey(envelope(), STRONG, eval_time=EVAL_OK)

        self.assertEqual(default_report["verdict"], rubric.ANSWER)
        self.assertEqual(tuned_report["verdict"], rubric.QUALIFIED_ANSWER)
        self.assertIn("MODERATE_CONFIDENCE", tuned_report["reasons"])

    def test_m02_envelope_refusal_propagates_without_record(self):
        c = contract()
        bad = envelope()
        bad["claims"] = [{"id": "claim:alpha", "references": [{"source": SRC, "sha256": UNKNOWN_SHA}]}]

        with self.assertRaises(m02_grounding.GroundingRefusal):
            c.journey(bad, STRONG, eval_time=EVAL_OK)

        self.assertEqual(c.ledger_size, 0)
        self.assertIsNone(c.last())
        self.assertIs(gate.GroundingRefusal, m02_grounding.GroundingRefusal)


class TestRegressionM02M03ContractGap(unittest.TestCase):
    """R1: the pre-integration candidates lack the contract; it now exists."""

    def test_current_candidates_lack_the_m02_to_m03_contract(self):
        reference_paths = (
            _HERE.parent / "m01" / "v27_context_health_abstention_integration.py",
            _REPO_ROOT / "deploy" / "conversation" / "chat.py",
            _HERE.parent / "m02" / "v27_adaptive_abstention_rubric.py",
        )
        for path in reference_paths:
            source = path.read_text(encoding="utf-8")
            for token in (
                "run_grounding_check",
                "JARVIS-M02-V28-W2-GROUNDING-CHECK-RESULT",
                "GroundedAbstention",
                "decision_sha256",  # none of them record a grounded decision
            ):
                if token == "decision_sha256" and "m01" in str(path):
                    continue  # the M01 health adapter has its own unrelated hash
                self.assertNotIn(token, source, f"{path} unexpectedly carries {token}")

        self.assertFalse(hasattr(rubric, "M02_GROUNDING_RESULT_SCHEMA"))
        self.assertFalse(hasattr(rubric, "journey"))
        self.assertFalse(hasattr(rubric, "GroundedAbstentionRefusal"))

    def test_rubric_alone_decides_without_any_grounding_gate(self):
        params = inspect.signature(rubric.evaluate_candidate_answer).parameters
        self.assertNotIn("grounding", params)
        self.assertNotIn("eval_time", params)

        # Behavioral gap this contract closes: without the gate, the rubric
        # answers a strong candidate with no grounding payload in scope at all.
        decision = rubric.evaluate_candidate_answer(STRONG)
        self.assertEqual(decision.verdict, rubric.ANSWER)

        # After integration, the same candidate is admitted only through a
        # grounded, fresh payload (stale payloads are refused: see N3).
        report = contract().journey(envelope(), STRONG, eval_time=EVAL_OK)
        self.assertEqual(report["grounding"]["result_sha256"], ground()["result_sha256"])

    def test_contract_reuses_real_m02_and_rubric_interfaces(self):
        self.assertIs(gate.run_grounding_check, m02_grounding.run_grounding_check)
        self.assertIs(gate.evaluate_candidate_answer, rubric.evaluate_candidate_answer)
        self.assertIs(gate.DEFAULT_THRESHOLDS, rubric.DEFAULT_THRESHOLDS)
        self.assertEqual(gate.M02_GROUNDING_RESULT_SCHEMA, m02_grounding.RESULT_SCHEMA)
        self.assertTrue(callable(gate.GroundedAbstentionContract.journey))
        self.assertIs(
            gate.GroundedAbstentionContract.run_journey,
            gate.GroundedAbstentionContract.journey,
        )

        report = gate.GroundedAbstentionContract().journey(envelope(), STRONG, eval_time=EVAL_OK)
        self.assertEqual(report["verdict"], rubric.ANSWER)


class TestNegativeUngroundedOrStale(unittest.TestCase):
    """N3: refused before the rubric runs, before any decision exists."""

    def _refuse(self, payload, reason, *, eval_time=EVAL_OK, stale_after_s=gate.DEFAULT_STALE_AFTER_S):
        c = contract(stale_after_s=stale_after_s)
        with mock.patch.object(
            gate, "evaluate_candidate_answer", side_effect=AssertionError("rubric invoked")
        ) as patched:
            with self.assertRaises(gate.GroundedAbstentionRefusal) as ctx:
                c.decide(payload, STRONG, eval_time=eval_time)
        self.assertEqual(ctx.exception.reason, reason)
        patched.assert_not_called()
        self.assertEqual(c.ledger_size, 0)
        self.assertIsNone(c.last())

    def test_stale_payload_rejected_before_abstention(self):
        self._refuse(ground(), gate.REASON_STALE, eval_time=EVAL_STALE)

    def test_age_exactly_stale_after_s_is_admitted(self):
        c = contract()
        report = c.decide(ground(), STRONG, eval_time=EVAL_BOUNDARY)
        self.assertEqual(report["grounding"]["age_s"], 60.0)
        self.assertEqual(c.ledger_size, 1)
        # one second older is already stale
        self._refuse(ground(), gate.REASON_STALE, eval_time=EVAL_STALE)

    def test_future_reference_time_rejected(self):
        self._refuse(ground(), gate.REASON_FUTURE, eval_time=EVAL_FUTURE)

    def test_missing_reference_time_rejected(self):
        payload = reforged(ground(), reference_time=None)
        self._refuse(payload, gate.REASON_MISSING_TIME)

    def test_ungrounded_unknown_payload_rejected(self):
        empty = envelope(claims=[], tombstones=[])
        payload = ground(empty)
        self.assertEqual(payload["decision"], m02_grounding.UNKNOWN)
        self._refuse(payload, gate.REASON_UNGROUNDED)

    def test_erased_grounding_payload_rejected(self):
        erased = envelope(
            claims=[{"id": "claim:alpha", "references": [{"source": SRC, "sha256": ERASED_SHA}]}]
        )
        payload = ground(erased)
        self.assertEqual(payload["decision"], m02_grounding.FAIL)
        self.assertTrue(payload["violations"])
        self._refuse(payload, gate.REASON_ERASED)

    def test_partial_grounding_payload_rejected(self):
        partial = envelope(
            claims=[
                {"id": "claim:alpha", "references": [dict(SUPPORTED_REF)]},
                {"id": "claim:beta", "references": []},
            ]
        )
        payload = ground(partial)
        self.assertEqual(payload["decision"], m02_grounding.PARTIAL)
        self._refuse(payload, gate.REASON_PARTIAL)

    def test_forged_pass_without_supported_claims_rejected(self):
        payload = reforged(ground(envelope(claims=[], tombstones=[])), decision=m02_grounding.PASS)
        self._refuse(payload, gate.REASON_UNGROUNDED)


class TestSchemaFailsClosed(unittest.TestCase):
    """N4: mismatched schema and tampered payloads fail closed, no effects."""

    def _refuse(self, payload, reason):
        c = contract()
        with mock.patch.object(
            gate, "evaluate_candidate_answer", side_effect=AssertionError("rubric invoked")
        ) as patched:
            with self.assertRaises(gate.GroundedAbstentionRefusal) as ctx:
                c.decide(payload, STRONG, eval_time=EVAL_OK)
        self.assertEqual(ctx.exception.reason, reason)
        patched.assert_not_called()
        self.assertEqual(c.ledger_size, 0)
        self.assertIsNone(c.last())
        self.assertEqual(c.records, ())

    def test_mismatched_schema_version_fails_closed(self):
        self._refuse(
            dict(ground(), schema="JARVIS-M02-V28-W2-GROUNDING-CHECK-RESULT/2"),
            gate.REASON_SCHEMA_MISMATCH,
        )

    def test_foreign_schema_token_fails_closed(self):
        self._refuse(
            dict(ground(), schema="jarvis.m01.context_health_abstention_integration/1"),
            gate.REASON_SCHEMA_MISMATCH,
        )

    def test_non_string_schema_fails_closed(self):
        self._refuse(dict(ground(), schema=1), gate.REASON_SCHEMA_MISMATCH)

    def test_missing_required_field_fails_closed(self):
        payload = ground()
        del payload["violations"]
        self._refuse(payload, gate.REASON_PAYLOAD_INVALID)

    def test_missing_digest_field_fails_closed(self):
        payload = ground()
        del payload["result_sha256"]
        self._refuse(payload, gate.REASON_PAYLOAD_INVALID)

    def test_non_mapping_payload_fails_closed(self):
        self._refuse("JARVIS-M02-V28-W2-GROUNDING-CHECK-RESULT/1", gate.REASON_PAYLOAD_INVALID)
        self._refuse([ground()], gate.REASON_PAYLOAD_INVALID)

    def test_non_string_keyed_payload_fails_closed(self):
        self._refuse({1: "x"}, gate.REASON_PAYLOAD_INVALID)

    def test_tampered_payload_fails_digest_check(self):
        tampered = dict(ground(), decision=m02_grounding.FAIL)
        self._refuse(tampered, gate.REASON_DIGEST_MISMATCH)

    def test_non_string_digest_fails_closed(self):
        self._refuse(dict(ground(), result_sha256=123), gate.REASON_PAYLOAD_INVALID)

    def test_forged_digest_with_unknown_decision_fails_closed(self):
        payload = reforged(ground(), decision="MAYBE")
        self._refuse(payload, gate.REASON_PAYLOAD_INVALID)

    def test_forged_digest_with_list_violations_fails_closed(self):
        payload = reforged(ground(), violations="none")
        self._refuse(payload, gate.REASON_PAYLOAD_INVALID)


class TestBoundaryAndDeterminism(unittest.TestCase):
    """B1: clock, configuration and ledger bounds are exact and typed."""

    def test_invalid_eval_time_rejected(self):
        c = contract()
        for bad in ("yesterday", "", None, 1766832000, "2026-12-27"):
            with self.assertRaises(gate.GroundedAbstentionRefusal) as ctx:
                c.decide(ground(), STRONG, eval_time=bad)
            self.assertEqual(ctx.exception.reason, gate.REASON_EVAL_TIME_INVALID)
        self.assertEqual(c.ledger_size, 0)

    def test_unparseable_reference_time_rejected(self):
        payload = reforged(ground(), reference_time="not-a-time")
        c = contract()
        with self.assertRaises(gate.GroundedAbstentionRefusal) as ctx:
            c.decide(payload, STRONG, eval_time=EVAL_OK)
        self.assertEqual(ctx.exception.reason, gate.REASON_TIME_INVALID)
        self.assertEqual(c.ledger_size, 0)

    def test_zero_stale_window_boundary(self):
        c = contract(stale_after_s=0.0)
        report = c.decide(ground(), STRONG, eval_time=REF_TIME)
        self.assertEqual(report["grounding"]["age_s"], 0.0)

        with self.assertRaises(gate.GroundedAbstentionRefusal) as ctx:
            c.decide(ground(), STRONG, eval_time=EVAL_OK)
        self.assertEqual(ctx.exception.reason, gate.REASON_STALE)
        self.assertEqual(c.ledger_size, 1)

    def test_invalid_stale_window_rejected_typed(self):
        for bad in (-1, -0.5, float("nan"), float("inf"), "60", None, True):
            with self.assertRaises(gate.GroundedAbstentionRefusal) as ctx:
                contract(stale_after_s=bad)
            self.assertEqual(ctx.exception.reason, gate.REASON_INVALID_STALE_AFTER)

    def test_thresholds_type_enforced(self):
        with self.assertRaises(TypeError):
            contract(thresholds="default")
        with self.assertRaises(TypeError):
            contract(thresholds=object())

    def test_non_candidate_rejected_before_record(self):
        c = contract()
        for bad in ("text", None, 42, {"text": "x"}):
            with self.assertRaises(gate.GroundedAbstentionRefusal) as ctx:
                c.decide(ground(), bad, eval_time=EVAL_OK)
            self.assertEqual(ctx.exception.reason, gate.REASON_CANDIDATE_INVALID)
        self.assertEqual(c.ledger_size, 0)

    def test_recorded_decision_is_json_and_hash_reproducible(self):
        c = contract()
        report = c.decide(ground(), STRONG, eval_time=EVAL_OK)

        round_tripped = json.loads(gate.export_json(report))
        self.assertEqual(round_tripped, report)
        self.assertEqual(gate.export_json(c.last()), gate.export_json(report))
        self.assertEqual(len(report["decision_sha256"]), 64)
        self.assertEqual(gate.decision_hash(c.last()), report["decision_sha256"])

        # Determinism: identical inputs, identical record, across instances.
        twin = contract()
        twin.decide(ground(), STRONG, eval_time=EVAL_OK)
        self.assertEqual(gate.export_json(twin.last()), gate.export_json(report))

    def test_records_return_copies_not_ledger_aliases(self):
        c = contract()
        report = c.decide(ground(), STRONG, eval_time=EVAL_OK)
        report["verdict"] = "HACKED"
        report["grounding"]["age_s"] = -1.0

        self.assertEqual(c.last()["verdict"], rubric.ANSWER)
        self.assertEqual(c.snapshot()[0]["grounding"]["age_s"], 30.0)
        first = c.records[0]
        first["verdict"] = "HACKED-TOO"
        self.assertEqual(c.last()["verdict"], rubric.ANSWER)
        self.assertEqual(c.ledger_size, 1)

    def test_empty_ledger_reports_no_decision(self):
        c = contract()
        self.assertIsNone(c.last())
        self.assertEqual(c.records, ())
        self.assertEqual(c.snapshot(), ())
        self.assertEqual(c.ledger_size, 0)


if __name__ == "__main__":
    unittest.main()
