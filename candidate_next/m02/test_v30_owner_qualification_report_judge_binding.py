"""Synthetic acceptance tests for strict judge/report binding.

The integration test uses the real pinned ``evaluate_skill``, ``workshop`` and
``skills_runtime`` implementations with a synthetic plan and reference answer.
No model, network, credential, user data, registry, deployment or promotion is
used.  Every case executes; there are no skips or expected failures.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
CONVERSATION = ROOT / "deploy" / "conversation"
sys.path.insert(0, str(CONVERSATION))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import evaluate_skill
import skills_runtime as runtime
import workshop

from v30_owner_qualification_report_judge_binding import (
    LOCAL_EVIDENCE,
    ReportRefusal,
    canonical_json,
    judge_identity,
    plan_fingerprint,
    text_sha256,
    validate_qualify_report,
    validate_verify_report,
)

JUDGE_PATH = CONVERSATION / "evaluate_skill.py"


class JudgeBindingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = {
            "target": "bilan",
            "blocks": ["acquis", "reste", "action", "source"],
            "verb": "Vérifier",
        }
        cls.reference = "Exemple de référence synthétique."
        cls.candidate_output = runtime.run(
            cls.plan, "M05", runtime.frozen_docs("M05")
        )
        docs = runtime.frozen_docs("M05")
        _, _, observed, remaining, _ = [
            part.strip() for part in docs[1]["text"].splitlines()[0].split("|")
        ]
        cls.expected_fragments = (remaining, observed)
        cls.expected_version = runtime.release_id()
        cls.expected_judge = judge_identity(JUDGE_PATH.read_bytes())
        # Actual isolated evaluate -> workshop.qualify execution.  The direct
        # call provides an independent comparison with the subprocess return.
        cls.evaluated = evaluate_skill.evaluate(cls.plan, cls.reference)
        cls.qualified = workshop.qualify(cls.plan, cls.reference)
        cls.example, cls.stage_hash = workshop.preview(cls.plan)
        if cls.example != cls.candidate_output:
            raise AssertionError("Pinned preview and comparison output diverge")

    def qualify_context(self):
        return {
            "plan": self.plan,
            "reference": self.reference,
            "candidate_output": self.candidate_output,
            "expected_fragments": self.expected_fragments,
            "expected_version": self.expected_version,
            "expected_judge": self.expected_judge,
        }

    def verify_context(self):
        return {**self.qualify_context(), "expected_stage_hash": self.stage_hash}

    def full_report(self, **changes):
        report = copy.deepcopy(self.qualified)
        report.update(
            reference_evidence=LOCAL_EVIDENCE,
            reference_seconds=0.125,
            reference_tokens=13,
            example=self.example,
            stage_hash=self.stage_hash,
            commit="a" * 40,
            evidence=LOCAL_EVIDENCE,
            seconds=0.25,
            tokens=12,
        )
        report.update(changes)
        return report

    def row(self, report=None):
        return {
            "build": self.expected_version,
            "plan": runtime.encode(self.plan),
            "report": runtime.encode(self.full_report() if report is None else report),
            "target": self.plan["target"],
            "status": "ready",
        }

    def assert_refusal(self, code, function, *args, **kwargs):
        with self.assertRaises(ReportRefusal) as caught:
            function(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)
        return caught.exception

    def test_real_evaluate_qualify_verify_round_trip_without_promotion(self):
        self.assertEqual(self.qualified, self.evaluated)
        self.assertEqual(self.qualified["valid"], 6)
        self.assertEqual(self.qualified["refused"], 24)

        original = copy.deepcopy(self.qualified)
        returned = validate_qualify_report(
            self.qualified, **self.qualify_context()
        )
        self.assertIs(returned, self.qualified)
        self.assertEqual(self.qualified, original)

        full = self.full_report()
        self.assertIs(
            validate_verify_report(full, **self.verify_context()),
            full,
        )
        row = self.row(full)
        before = copy.deepcopy(row)
        # Composition with the real verifier proves interface compatibility;
        # unlike promote(), both validators leave a ready row ready.
        verified_plan, verified_report = workshop.verify(row)
        self.assertEqual(verified_plan, self.plan)
        self.assertEqual(verified_report, full)
        self.assertEqual(row, before)
        self.assertEqual(row["status"], "ready")

    def test_nominal_report_binds_judge_plan_version_and_both_digests(self):
        comparison = self.qualified["comparison"]
        self.assertEqual(self.qualified["judge"], self.expected_judge)
        self.assertEqual(
            self.expected_judge,
            hashlib.sha256(JUDGE_PATH.read_bytes()).hexdigest(),
        )
        self.assertEqual(
            self.qualified["candidate"], runtime.fingerprint(self.plan)
        )
        self.assertEqual(self.qualified["candidate"], plan_fingerprint(self.plan))
        self.assertEqual(self.qualified["version"], self.expected_version)
        self.assertEqual(comparison["reference_digest"], text_sha256(self.reference))
        self.assertEqual(
            comparison["candidate_digest"], text_sha256(self.candidate_output)
        )
        self.assertEqual(comparison["expected_fields"], 2)
        self.assertEqual(comparison["candidate_fields"], 2)
        self.assertEqual(comparison["reference_fields"], 0)
        self.assertEqual(comparison["reference_calls"], 1)
        self.assertEqual(comparison["candidate_calls"], 0)
        self.assertEqual(canonical_json(self.plan), runtime.encode(self.plan))

    def test_missing_or_modified_judge_is_refused(self):
        missing = copy.deepcopy(self.qualified)
        del missing["judge"]
        self.assert_refusal(
            "FIELDS_MISSING",
            validate_qualify_report,
            missing,
            **self.qualify_context(),
        )
        modified = copy.deepcopy(self.qualified)
        modified["judge"] = ("0" if modified["judge"][0] != "0" else "1") + modified["judge"][1:]
        self.assert_refusal(
            "JUDGE_MISMATCH",
            validate_qualify_report,
            modified,
            **self.qualify_context(),
        )
        # A different pinned byte sequence cannot be used to authorize the
        # original report either; the report itself never chooses the path.
        context = self.qualify_context()
        context["expected_judge"] = judge_identity(b"different pinned judge")
        self.assert_refusal(
            "JUDGE_MISMATCH",
            validate_qualify_report,
            self.qualified,
            **context,
        )

    def test_report_for_other_plan_is_refused_despite_6_24_and_gain(self):
        other_plan = {
            **self.plan,
            "blocks": ["source", "action", "reste", "acquis"],
        }
        other_output = runtime.run(other_plan, "M05", runtime.frozen_docs("M05"))
        other = evaluate_skill.evaluate(other_plan, self.reference)
        self.assertEqual((other["valid"], other["refused"]), (6, 24))
        self.assertEqual(
            other["comparison"]["candidate_fields"],
            self.qualified["comparison"]["candidate_fields"],
        )
        self.assertNotEqual(other["candidate"], self.qualified["candidate"])
        self.assertNotEqual(
            other["comparison"]["candidate_digest"],
            self.qualified["comparison"]["candidate_digest"],
        )
        self.assertNotEqual(other_output, self.candidate_output)
        self.assert_refusal(
            "CANDIDATE_MISMATCH",
            validate_qualify_report,
            other,
            **self.qualify_context(),
        )

    def test_divergent_candidate_and_version_are_refused(self):
        for key, code in (("candidate", "CANDIDATE_MISMATCH"), ("version", "VERSION_MISMATCH")):
            with self.subTest(key=key):
                changed = copy.deepcopy(self.qualified)
                changed[key] = "0" * 64
                self.assert_refusal(
                    code,
                    validate_qualify_report,
                    changed,
                    **self.qualify_context(),
                )

    def test_other_reference_prior_is_refused_even_with_identical_scores(self):
        other_reference = "Une autre réponse de référence, sans les champs attendus."
        other = evaluate_skill.evaluate(self.plan, other_reference)
        for key in ("reference_fields", "candidate_fields", "expected_fields", "reference_calls", "candidate_calls"):
            self.assertEqual(
                other["comparison"][key], self.qualified["comparison"][key]
            )
        self.assertNotEqual(
            other["comparison"]["reference_digest"],
            self.qualified["comparison"]["reference_digest"],
        )
        self.assert_refusal(
            "REFERENCE_DIGEST_MISMATCH",
            validate_qualify_report,
            other,
            **self.qualify_context(),
        )

    def test_verify_requires_complete_trace_not_only_6_24_and_gain(self):
        self.assertTrue(workshop.improved(self.full_report()))
        self.assert_refusal(
            "TRACE_INCOMPLETE",
            validate_verify_report,
            self.qualified,
            **self.verify_context(),
        )
        for key in (
            "reference_evidence",
            "reference_seconds",
            "reference_tokens",
            "example",
            "stage_hash",
            "commit",
            "evidence",
            "seconds",
            "tokens",
        ):
            with self.subTest(missing=key):
                changed = self.full_report()
                del changed[key]
                self.assert_refusal(
                    "TRACE_INCOMPLETE",
                    validate_verify_report,
                    changed,
                    **self.verify_context(),
                )

    def test_strict_report_and_comparison_schema_rejects_extra_fields(self):
        changed = self.full_report()
        changed["promotion"] = "approved"
        self.assert_refusal(
            "FIELDS_UNEXPECTED",
            validate_verify_report,
            changed,
            **self.verify_context(),
        )
        changed = copy.deepcopy(self.qualified)
        changed["comparison"]["declared_gain"] = 999
        self.assert_refusal(
            "FIELDS_UNEXPECTED",
            validate_qualify_report,
            changed,
            **self.qualify_context(),
        )
        # A partially enriched report is not an alternative qualify schema.
        changed = copy.deepcopy(self.qualified)
        changed["evidence"] = LOCAL_EVIDENCE
        self.assert_refusal(
            "FIELDS_UNEXPECTED",
            validate_qualify_report,
            changed,
            **self.qualify_context(),
        )

    def test_every_integer_metric_rejects_booleans_floats_and_negatives(self):
        paths = [
            ("valid",),
            ("refused",),
            ("comparison", "reference_fields"),
            ("comparison", "candidate_fields"),
            ("comparison", "expected_fields"),
            ("comparison", "reference_calls"),
            ("comparison", "candidate_calls"),
        ]
        for path in paths:
            for bad in (True, 1.0, -1):
                with self.subTest(path=path, bad=repr(bad)):
                    changed = copy.deepcopy(self.qualified)
                    target = changed
                    for key in path[:-1]:
                        target = target[key]
                    target[path[-1]] = bad
                    with self.assertRaises(ReportRefusal) as caught:
                        validate_qualify_report(changed, **self.qualify_context())
                    self.assertIn(
                        caught.exception.code,
                        {
                            "INTEGER_INVALID",
                            "VALID_COUNT_OUT_OF_DOMAIN",
                            "REFUSED_COUNT_OUT_OF_DOMAIN",
                            "METRIC_OUT_OF_DOMAIN",
                        },
                    )

    def test_out_of_domain_and_incoherent_metrics_are_refused(self):
        cases = [
            (("valid",), 5),
            (("valid",), 7),
            (("refused",), 23),
            (("refused",), 25),
            (("comparison", "expected_fields"), 1),
            (("comparison", "expected_fields"), 3),
            (("comparison", "candidate_fields"), 1),
            (("comparison", "candidate_fields"), 3),
            (("comparison", "reference_fields"), 1),
            (("comparison", "reference_fields"), 3),
            (("comparison", "reference_calls"), 0),
            (("comparison", "reference_calls"), 2),
            (("comparison", "candidate_calls"), 1),
        ]
        for path, bad in cases:
            with self.subTest(path=path, bad=bad):
                changed = copy.deepcopy(self.qualified)
                target = changed
                for key in path[:-1]:
                    target = target[key]
                target[path[-1]] = bad
                with self.assertRaises(ReportRefusal):
                    validate_qualify_report(changed, **self.qualify_context())

    def test_digest_fields_and_expected_fragments_cannot_be_self_attested(self):
        for key in ("reference_digest", "candidate_digest"):
            for bad in ("0" * 64, "not-a-sha", 0):
                with self.subTest(key=key, bad=bad):
                    changed = copy.deepcopy(self.qualified)
                    changed["comparison"][key] = bad
                    with self.assertRaises(ReportRefusal):
                        validate_qualify_report(changed, **self.qualify_context())
        for fragments in ((), (self.expected_fragments[0],), [self.expected_fragments[0], 2]):
            with self.subTest(fragments=fragments):
                context = self.qualify_context()
                context["expected_fragments"] = fragments
                self.assert_refusal(
                    "EXPECTED_FRAGMENTS_INVALID",
                    validate_qualify_report,
                    self.qualified,
                    **context,
                )

    def test_verify_binds_example_stage_commit_and_evidence(self):
        cases = [
            ("example", self.example + " modified", "EXAMPLE_MISMATCH"),
            ("stage_hash", "0" * 64, "STAGE_HASH_MISMATCH"),
            ("commit", "not-a-commit", "COMMIT_INVALID"),
            ("evidence", "self_attested", "CANDIDATE_EVIDENCE_MISMATCH"),
            ("reference_evidence", "self_attested", "REFERENCE_EVIDENCE_MISMATCH"),
        ]
        for key, value, code in cases:
            with self.subTest(key=key):
                self.assert_refusal(
                    code,
                    validate_verify_report,
                    self.full_report(**{key: value}),
                    **self.verify_context(),
                )
        context = self.verify_context()
        context["expected_stage_hash"] = "0" * 64
        self.assert_refusal(
            "STAGE_HASH_MISMATCH",
            validate_verify_report,
            self.full_report(),
            **context,
        )

    def test_trace_numbers_are_strict_and_finite(self):
        for key in ("tokens", "reference_tokens"):
            for bad in (True, 1.5, -1, "12"):
                with self.subTest(key=key, bad=repr(bad)):
                    self.assert_refusal(
                        "TOKEN_COUNT_INVALID",
                        validate_verify_report,
                        self.full_report(**{key: bad}),
                        **self.verify_context(),
                    )
            # The native interface permits an unavailable token total.
            self.assertIs(
                validate_verify_report(
                    self.full_report(**{key: None}), **self.verify_context()
                )[key],
                None,
            )
        for key in ("seconds", "reference_seconds"):
            for bad in (True, -0.1, math.nan, math.inf, "0.1"):
                with self.subTest(key=key, bad=repr(bad)):
                    self.assert_refusal(
                        "DURATION_INVALID",
                        validate_verify_report,
                        self.full_report(**{key: bad}),
                        **self.verify_context(),
                    )

    def test_learning_envelope_is_strict_without_replacing_learning_verifier(self):
        self.assert_refusal(
            "LEARNING_ENVELOPE_INVALID",
            validate_verify_report,
            self.full_report(learning="self-attested"),
            **self.verify_context(),
        )
        # A dict is only an envelope check.  No learning verdict is invented;
        # workshop.verify(db=...) remains responsible for its verified packet.
        report = self.full_report(learning={"source_turn": "a" * 32})
        self.assertIs(
            validate_verify_report(report, **self.verify_context()), report
        )


if __name__ == "__main__":
    unittest.main()
