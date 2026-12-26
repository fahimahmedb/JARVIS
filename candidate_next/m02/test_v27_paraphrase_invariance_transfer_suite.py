"""Acceptance tests for the V27-M02 paraphrase invariance/transfer suite.

Controller invocation from the repository root:

    python3 -m unittest discover -s candidate_next/m02 \
        -p test_v27_paraphrase_invariance_transfer_suite.py

All fixtures are synthetic and local.  No test is skipped, performs I/O,
calls a model, or treats lexical overlap as evidence of semantic
equivalence: the tests below actively prove the opposite.
"""

from __future__ import annotations

import copy
from dataclasses import FrozenInstanceError
from dataclasses import replace
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_paraphrase_invariance_transfer_suite import (
    ANSWER_INVARIANCE_VIOLATION,
    CONFLICTING_PROMPT_IDENTITY,
    DUPLICATE_PAIR_ID,
    EMPTY_SUITE,
    FAIL,
    InvariancePair,
    InvalidSuite,
    LEXICAL_ONLY_EQUIVALENCE,
    MISSING_REFERENCE_LABEL,
    ORIGINAL,
    PAIR_FAIL,
    PAIR_PASS,
    PARAPHRASE,
    PASS,
    PROMPT_SURFACE_DUPLICATE,
    PromptRecord,
    PromptSide,
    REFERENCE_LABEL_MISMATCH,
    REUSED_PARAPHRASE_PROMPT,
    SEMANTIC_DRIFT,
    SuiteCase,
    TRANSFER_DEGRADATION,
    UNPAIRED_PROMPT,
    UNEVALUABLE_ANSWER,
    evaluate,
    evaluate_pair,
    evaluate_suite,
    label_drift,
    lexical_overlap,
    score_pair,
    semantic_equivalent_labels,
)

REFERENCE = ("intent:approve", "scope:all-reviewers")


def make_side(
    prompt_id,
    text,
    answer_text,
    *,
    reference=REFERENCE,
    answer=None,
    method="semantic",
):
    labels = tuple(reference if answer is None else answer)
    return PromptSide(
        prompt_id, text, answer_text, tuple(reference), labels, method
    )


def make_pair(
    pair_id="pair-1",
    category="factual",
    *,
    original_text="Which policy approves access for every reviewer?",
    paraphrase_text="What rule grants each reviewer approved access?",
    original_answer_text="Access is approved for every reviewer.",
    paraphrase_answer_text="Each reviewer is granted approved access.",
    reference=REFERENCE,
    original_answer=None,
    paraphrase_answer=None,
    original_method="semantic",
    paraphrase_method="semantic",
    original_reference=None,
    paraphrase_reference=None,
    with_paraphrase=True,
):
    original_reference = (
        tuple(reference) if original_reference is None else tuple(original_reference)
    )
    paraphrase_reference = (
        tuple(reference)
        if paraphrase_reference is None
        else tuple(paraphrase_reference)
    )
    original = make_side(
        f"orig:{pair_id}",
        original_text,
        original_answer_text,
        reference=original_reference,
        answer=original_answer,
        method=original_method,
    )
    paraphrase = (
        make_side(
            f"para:{pair_id}",
            paraphrase_text,
            paraphrase_answer_text,
            reference=paraphrase_reference,
            answer=paraphrase_answer,
            method=paraphrase_method,
        )
        if with_paraphrase
        else None
    )
    return InvariancePair(pair_id, category, original, paraphrase)


def nominal_pairs():
    return [
        make_pair("pair-1", "factual"),
        make_pair(
            "pair-2",
            "policy",
            paraphrase_text="Say which rule grants each reviewer approved access.",
        ),
        make_pair(
            "pair-3",
            "math",
            original_text="Which numbers divide twelve?",
            paraphrase_text="What values divide the number twelve?",
            original_answer_text="One, two, three, four, six and twelve divide it.",
            paraphrase_answer_text="Twelve is divisible by one, two, three, four, six.",
            reference=("math:divisors", "value:twelve"),
        ),
        make_pair("pair-4", "factual"),
    ]


class NominalEvaluationTests(unittest.TestCase):
    def test_perfect_suite_passes_with_full_report(self):
        report = evaluate_suite(nominal_pairs())
        self.assertEqual(report["status"], PASS)
        self.assertEqual(report["pair_count"], 4)
        self.assertEqual(report["defects"], [])
        self.assertEqual(
            [entry["category"] for entry in report["per_category"]],
            ["factual", "math", "policy"],
        )
        for entry in report["per_category"]:
            self.assertEqual(entry["passed"], entry["pair_count"])
            self.assertEqual(entry["pass_rate"], 1.0)
            self.assertEqual(entry["transfer_delta"], 0.0)
        metrics = report["metrics"]
        self.assertEqual(metrics["invariance_rate"], 1.0)
        self.assertEqual(metrics["original_answer_accuracy"], 1.0)
        self.assertEqual(metrics["paraphrase_answer_accuracy"], 1.0)
        self.assertEqual(metrics["transfer_delta"], 0.0)
        self.assertEqual(metrics["degraded_pair_count"], 0)
        self.assertEqual(metrics["improved_pair_count"], 0)
        self.assertEqual(metrics["drift_rate"], 0.0)
        self.assertTrue(
            all(pair["status"] == PAIR_PASS for pair in report["pairs"])
        )

    def test_evaluate_pair_reports_invariance_and_transfer(self):
        pair = nominal_pairs()[0]
        report = evaluate_pair(pair)
        self.assertEqual(report["pair_id"], "pair-1")
        self.assertEqual(report["category"], "factual")
        self.assertEqual(report["status"], PAIR_PASS)
        self.assertTrue(report["answer_invariant"])
        self.assertEqual(report["transfer_delta"], 0)
        self.assertEqual(report["drift_flags"], [])
        self.assertEqual(report["defects"], [])
        self.assertEqual(report["original"]["prompt_id"], "orig:pair-1")
        self.assertEqual(report["paraphrase"]["prompt_id"], "para:pair-1")
        self.assertTrue(report["original"]["answer_correct"])
        self.assertTrue(report["paraphrase"]["answer_correct"])
        self.assertEqual(
            report["original"]["reference_labels"],
            ["intent:approve", "scope:all-reviewers"],
        )
        overlap = report["lexical_overlap"]
        self.assertGreaterEqual(overlap["prompt_jaccard"], 0.0)
        self.assertLess(overlap["prompt_jaccard"], 1.0)
        self.assertLessEqual(overlap["answer_jaccard"], 1.0)
        self.assertEqual(score_pair(pair)["status"], PAIR_PASS)

    def test_per_category_pass_rates_and_transfer_deltas(self):
        pairs = [
            make_pair("p1", "alpha"),
            make_pair("p2", "alpha", paraphrase_answer=("intent:reject",)),
            make_pair("p3", "beta", original_answer=("intent:reject",)),
            make_pair("p4", "gamma"),
        ]
        report = evaluate_suite(pairs)
        self.assertEqual(report["status"], FAIL)
        per_category = {
            entry["category"]: entry for entry in report["per_category"]
        }
        self.assertEqual(list(per_category), ["alpha", "beta", "gamma"])
        self.assertEqual(
            per_category["alpha"],
            {
                "category": "alpha",
                "pair_count": 2,
                "passed": 1,
                "pass_rate": 0.5,
                "transfer_delta": -0.5,
            },
        )
        self.assertEqual(
            per_category["beta"],
            {
                "category": "beta",
                "pair_count": 1,
                "passed": 0,
                "pass_rate": 0.0,
                "transfer_delta": 1.0,
            },
        )
        self.assertEqual(
            per_category["gamma"],
            {
                "category": "gamma",
                "pair_count": 1,
                "passed": 1,
                "pass_rate": 1.0,
                "transfer_delta": 0.0,
            },
        )
        metrics = report["metrics"]
        self.assertEqual(metrics["transfer_delta"], 0.0)
        self.assertEqual(metrics["degraded_pair_count"], 1)
        self.assertEqual(metrics["improved_pair_count"], 1)
        self.assertEqual(metrics["invariance_rate"], 0.5)
        self.assertEqual(metrics["original_answer_accuracy"], 0.75)
        self.assertEqual(metrics["paraphrase_answer_accuracy"], 0.75)
        self.assertEqual(metrics["drift_rate"], 0.5)

    def test_transfer_degradation_is_flagged_and_measured(self):
        pairs = [
            make_pair("pair-1", "factual"),
            make_pair("pair-2", "factual", paraphrase_answer=("intent:reject",)),
        ]
        report = evaluate_suite(pairs)
        self.assertEqual(report["status"], FAIL)
        codes = {entry["code"] for entry in report["defects"]}
        self.assertIn(TRANSFER_DEGRADATION, codes)
        self.assertIn(SEMANTIC_DRIFT, codes)
        self.assertIn(ANSWER_INVARIANCE_VIOLATION, codes)
        metrics = report["metrics"]
        self.assertEqual(metrics["transfer_delta"], -0.5)
        self.assertEqual(metrics["degraded_pair_count"], 1)
        self.assertEqual(metrics["improved_pair_count"], 0)
        self.assertEqual(metrics["original_answer_accuracy"], 1.0)
        self.assertEqual(metrics["paraphrase_answer_accuracy"], 0.5)
        self.assertEqual(metrics["invariance_rate"], 0.5)
        failed = report["pairs"][1]
        self.assertEqual(failed["status"], PAIR_FAIL)
        self.assertFalse(failed["answer_invariant"])
        self.assertEqual(failed["transfer_delta"], -1)
        category = report["per_category"][0]
        self.assertEqual(category["pass_rate"], 0.5)
        self.assertEqual(category["transfer_delta"], -0.5)

    def test_semantic_drift_flags_carry_label_details(self):
        pair = make_pair(
            "pair-2", "policy", paraphrase_answer=("intent:reject", "scope:one")
        )
        report = evaluate_pair(pair)
        self.assertEqual(len(report["drift_flags"]), 1)
        flag = report["drift_flags"][0]
        self.assertEqual(flag["side"], PARAPHRASE)
        self.assertEqual(flag["prompt_id"], "para:pair-2")
        self.assertEqual(flag["reference"], ["intent:approve", "scope:all-reviewers"])
        self.assertEqual(flag["observed"], ["intent:reject", "scope:one"])
        self.assertEqual(flag["missing"], ["intent:approve", "scope:all-reviewers"])
        self.assertEqual(flag["extra"], ["intent:reject", "scope:one"])
        self.assertEqual(report["status"], PAIR_FAIL)
        self.assertEqual(
            {entry["code"] for entry in report["defects"]},
            {SEMANTIC_DRIFT, ANSWER_INVARIANCE_VIOLATION, TRANSFER_DEGRADATION},
        )

    def test_consistent_wrong_answers_are_invariant_but_drifted(self):
        pair = make_pair(
            "pair-1",
            "factual",
            original_answer=("intent:reject",),
            paraphrase_answer=("intent:reject",),
        )
        report = evaluate_suite([pair])
        self.assertEqual(report["status"], FAIL)
        codes = [entry["code"] for entry in report["defects"]]
        self.assertEqual(codes.count(SEMANTIC_DRIFT), 2)
        self.assertNotIn(ANSWER_INVARIANCE_VIOLATION, codes)
        self.assertNotIn(TRANSFER_DEGRADATION, codes)
        pair_report = report["pairs"][0]
        self.assertTrue(pair_report["answer_invariant"])
        self.assertEqual(pair_report["status"], PAIR_FAIL)
        self.assertEqual(pair_report["transfer_delta"], 0)
        metrics = report["metrics"]
        self.assertEqual(metrics["invariance_rate"], 1.0)
        self.assertEqual(metrics["drift_rate"], 1.0)
        self.assertEqual(metrics["transfer_delta"], 0.0)
        self.assertEqual(metrics["degraded_pair_count"], 0)
        self.assertEqual(metrics["improved_pair_count"], 0)
        self.assertEqual(metrics["original_answer_accuracy"], 0.0)
        self.assertEqual(metrics["paraphrase_answer_accuracy"], 0.0)

    def test_improvement_is_reported_without_degradation_flag(self):
        pair = make_pair("pair-1", "factual", original_answer=("intent:reject",))
        report = evaluate_suite([pair])
        codes = {entry["code"] for entry in report["defects"]}
        self.assertIn(SEMANTIC_DRIFT, codes)
        self.assertIn(ANSWER_INVARIANCE_VIOLATION, codes)
        self.assertNotIn(TRANSFER_DEGRADATION, codes)
        metrics = report["metrics"]
        self.assertEqual(metrics["improved_pair_count"], 1)
        self.assertEqual(metrics["degraded_pair_count"], 0)
        self.assertEqual(metrics["transfer_delta"], 1.0)


class LexicalSeparationTests(unittest.TestCase):
    """Lexical overlap is a diagnostic; it can never decide a verdict."""

    def test_high_answer_overlap_cannot_rescue_wrong_labels(self):
        pair = make_pair(
            "pair-1",
            "factual",
            paraphrase_answer_text="Access is approved for every reviewer.",
            paraphrase_answer=("intent:reject",),
        )
        report = evaluate_pair(pair)
        self.assertEqual(report["lexical_overlap"]["answer_jaccard"], 1.0)
        self.assertEqual(report["status"], PAIR_FAIL)
        self.assertEqual(
            {entry["code"] for entry in report["defects"]},
            {SEMANTIC_DRIFT, ANSWER_INVARIANCE_VIOLATION, TRANSFER_DEGRADATION},
        )

    def test_disjoint_answer_surfaces_pass_on_label_equivalence(self):
        pair = make_pair(
            "pair-1",
            "factual",
            original_answer_text="yes for all reviewers here",
            paraphrase_answer_text="each one of the auditors obtains clearance",
        )
        report = evaluate_pair(pair)
        self.assertEqual(report["lexical_overlap"]["answer_jaccard"], 0.0)
        self.assertEqual(report["status"], PAIR_PASS)
        self.assertTrue(report["answer_invariant"])

    def test_identical_answers_are_legitimate_invariance(self):
        pair = make_pair(
            "pair-1",
            "factual",
            paraphrase_answer_text="Access is approved for every reviewer.",
        )
        report = evaluate_pair(pair)
        self.assertEqual(report["lexical_overlap"]["answer_jaccard"], 1.0)
        self.assertEqual(report["status"], PAIR_PASS)
        self.assertTrue(report["answer_invariant"])


class StructuralRefusalTests(unittest.TestCase):
    def test_invalid_suite_carries_reason_and_detail(self):
        exception = InvalidSuite("SOME_REASON", "some-detail")
        self.assertIsInstance(exception, ValueError)
        self.assertEqual(exception.reason, "SOME_REASON")
        self.assertEqual(exception.detail, "some-detail")
        self.assertIn("some-detail", str(exception))

    def test_unpaired_paraphrase_is_refused(self):
        pair = make_pair("pair-1", "factual", with_paraphrase=False)
        with self.assertRaises(InvalidSuite) as ctx:
            evaluate_pair(pair)
        self.assertEqual(ctx.exception.reason, UNPAIRED_PROMPT)
        self.assertEqual(ctx.exception.detail, "pair-1")
        with self.assertRaises(InvalidSuite) as suite_ctx:
            evaluate_suite([pair])
        self.assertEqual(suite_ctx.exception.reason, UNPAIRED_PROMPT)

    def test_missing_reference_labels_are_refused(self):
        both = make_pair(
            "pair-1", "factual", original_reference=(), paraphrase_reference=()
        )
        with self.assertRaises(InvalidSuite) as ctx:
            evaluate_suite([both])
        self.assertEqual(ctx.exception.reason, MISSING_REFERENCE_LABEL)
        self.assertEqual(ctx.exception.detail, "pair-1:original")

        original_only = make_pair("pair-2", "factual", original_reference=())
        with self.assertRaises(InvalidSuite) as second_ctx:
            evaluate_suite([original_only])
        self.assertEqual(second_ctx.exception.reason, MISSING_REFERENCE_LABEL)
        self.assertIn("original", second_ctx.exception.detail)

        paraphrase_only = make_pair("pair-3", "factual", paraphrase_reference=())
        with self.assertRaises(InvalidSuite) as third_ctx:
            evaluate_pair(paraphrase_only)
        self.assertEqual(third_ctx.exception.reason, MISSING_REFERENCE_LABEL)
        self.assertIn("paraphrase", third_ctx.exception.detail)

    def test_lexical_only_equivalence_methods_are_refused(self):
        for method in (
            "lexical",
            "Lexical_Overlap",
            "LEXICAL-ONLY",
            "TOKEN-JACCARD",
            "surface-form",
            "exact_match",
            "bag_of_words",
            "edit_distance",
            "string-similarity",
            "word-overlap",
            "levenshtein",
            "bow-overlap",
        ):
            with self.subTest(method=method):
                pair = make_pair("pair-1", "factual", paraphrase_method=method)
                with self.assertRaises(InvalidSuite) as ctx:
                    evaluate_suite([pair])
                self.assertEqual(ctx.exception.reason, LEXICAL_ONLY_EQUIVALENCE)
                self.assertIn("paraphrase", ctx.exception.detail)
                self.assertIn(method, ctx.exception.detail)

    def test_lexical_only_method_on_original_side_is_refused(self):
        pair = make_pair("pair-1", "factual", original_method="lexical")
        with self.assertRaises(InvalidSuite) as ctx:
            evaluate_pair(pair)
        self.assertEqual(ctx.exception.reason, LEXICAL_ONLY_EQUIVALENCE)
        self.assertIn("original", ctx.exception.detail)

    def test_semantic_equivalence_methods_are_accepted(self):
        for method in (
            "semantic",
            "SEMANTIC",
            "entailment",
            "nli",
            "semantic-role-labeling",
            "reference_label_match",
            "llm-judge",
        ):
            with self.subTest(method=method):
                report = evaluate_suite(
                    [make_pair("pair-1", "factual", paraphrase_method=method)]
                )
                self.assertEqual(report["status"], PASS)

    def test_reference_label_mismatch_between_sides_is_refused(self):
        pair = make_pair("pair-1", "factual", paraphrase_reference=("intent:reject",))
        with self.assertRaises(InvalidSuite) as ctx:
            evaluate_suite([pair])
        self.assertEqual(ctx.exception.reason, REFERENCE_LABEL_MISMATCH)
        self.assertEqual(ctx.exception.detail, "pair-1")

    def test_duplicate_pair_id_is_refused(self):
        pairs = [make_pair("pair-1", "factual"), make_pair("pair-1", "policy")]
        with self.assertRaises(InvalidSuite) as ctx:
            evaluate_suite(pairs)
        self.assertEqual(ctx.exception.reason, DUPLICATE_PAIR_ID)

    def test_conflicting_prompt_identity_is_refused(self):
        first = make_pair("pair-1", "factual")
        second = InvariancePair(
            "pair-2",
            "policy",
            PromptSide(
                "orig:pair-1",
                "A different prompt sharing the identity.",
                "An answer.",
                REFERENCE,
                REFERENCE,
                "semantic",
            ),
            make_side(
                "para:pair-2", "Paraphrase of the second prompt here?", "Another."
            ),
        )
        with self.assertRaises(InvalidSuite) as ctx:
            evaluate_suite([first, second])
        self.assertEqual(ctx.exception.reason, CONFLICTING_PROMPT_IDENTITY)
        self.assertEqual(ctx.exception.detail, "orig:pair-1")


class DatasetDefectTests(unittest.TestCase):
    def test_empty_suite_fails_with_defect_not_exception(self):
        report = evaluate_suite([])
        self.assertEqual(report["status"], FAIL)
        self.assertEqual(report["pair_count"], 0)
        self.assertEqual(
            [entry["code"] for entry in report["defects"]], [EMPTY_SUITE]
        )
        self.assertEqual(report["per_category"], [])
        self.assertEqual(report["pairs"], [])
        metrics = report["metrics"]
        self.assertIsNone(metrics["invariance_rate"])
        self.assertIsNone(metrics["original_answer_accuracy"])
        self.assertIsNone(metrics["paraphrase_answer_accuracy"])
        self.assertIsNone(metrics["transfer_delta"])
        self.assertEqual(metrics["degraded_pair_count"], 0)
        self.assertEqual(metrics["improved_pair_count"], 0)
        self.assertIsNone(metrics["drift_rate"])
        overlap = metrics["lexical_overlap"]
        self.assertIsNone(overlap["mean_prompt_jaccard"])
        self.assertIsNone(overlap["max_prompt_jaccard"])
        self.assertIsNone(overlap["mean_answer_jaccard"])
        self.assertIsNone(overlap["max_answer_jaccard"])

    def test_reused_paraphrase_prompt_is_flagged(self):
        shared = make_side(
            "para:shared", "Shared paraphrase prompt text?", "A shared answer."
        )
        first = InvariancePair(
            "pair-1",
            "factual",
            make_side("orig:pair-1", "Original one prompt text?", "Answer one."),
            shared,
        )
        second = InvariancePair(
            "pair-2",
            "policy",
            make_side("orig:pair-2", "Original two prompt text?", "Answer two."),
            shared,
        )
        report = evaluate_suite([first, second])
        self.assertEqual(report["status"], FAIL)
        self.assertEqual(
            [entry["code"] for entry in report["defects"]],
            [REUSED_PARAPHRASE_PROMPT],
        )
        self.assertIn("para:shared", report["defects"][0]["detail"])
        self.assertEqual(report["pairs"][0]["status"], PAIR_PASS)
        self.assertEqual(report["per_category"][0]["pass_rate"], 1.0)

    def test_prompt_surface_duplicate_is_flagged(self):
        pair = make_pair(
            "pair-1",
            "factual",
            paraphrase_text="WHICH policy approves access for every reviewer?",
        )
        report = evaluate_pair(pair)
        self.assertEqual(
            [entry["code"] for entry in report["defects"]],
            [PROMPT_SURFACE_DUPLICATE],
        )
        self.assertEqual(report["lexical_overlap"]["prompt_jaccard"], 1.0)
        self.assertEqual(report["status"], PAIR_FAIL)
        suite = evaluate_suite([pair])
        self.assertEqual(suite["status"], FAIL)

    def test_unevaluable_answer_is_flagged_not_treated_as_invariant(self):
        pair = make_pair("pair-1", "factual", paraphrase_answer=())
        report = evaluate_pair(pair)
        self.assertEqual(
            [entry["code"] for entry in report["defects"]], [UNEVALUABLE_ANSWER]
        )
        self.assertFalse(report["answer_invariant"])
        self.assertIsNone(report["transfer_delta"])
        self.assertEqual(report["drift_flags"], [])
        self.assertTrue(report["original"]["answer_correct"])
        self.assertFalse(report["paraphrase"]["answer_correct"])
        self.assertEqual(report["status"], PAIR_FAIL)

        suite = evaluate_suite([pair])
        self.assertEqual(suite["status"], FAIL)
        self.assertEqual(suite["metrics"]["invariance_rate"], 0.0)
        self.assertIsNone(suite["metrics"]["transfer_delta"])
        self.assertEqual(suite["metrics"]["degraded_pair_count"], 0)
        self.assertIsNone(suite["per_category"][0]["transfer_delta"])

    def test_both_unevaluable_answers_are_not_invariant(self):
        pair = make_pair(
            "pair-1", "factual", original_answer=(), paraphrase_answer=()
        )
        report = evaluate_pair(pair)
        codes = [entry["code"] for entry in report["defects"]]
        self.assertEqual(codes.count(UNEVALUABLE_ANSWER), 2)
        self.assertFalse(report["answer_invariant"])
        self.assertIsNone(report["transfer_delta"])
        self.assertEqual(report["drift_flags"], [])

    def test_empty_answer_text_is_observed_not_rejected(self):
        pair = make_pair(
            "pair-1",
            "factual",
            paraphrase_answer_text="",
            paraphrase_answer=(),
        )
        report = evaluate_pair(pair)
        self.assertEqual(report["status"], PAIR_FAIL)
        self.assertEqual(
            [entry["code"] for entry in report["defects"]], [UNEVALUABLE_ANSWER]
        )
        self.assertEqual(report["lexical_overlap"]["answer_jaccard"], 0.0)
        with self.assertRaises(ValueError):
            make_side("orig:x", "Prompt text here?", " not trimmed ")

    def test_aggregate_defects_have_stable_shape_and_order(self):
        pairs = [
            make_pair("pair-1", "factual"),
            make_pair("pair-2", "factual", paraphrase_answer=("intent:reject",)),
            make_pair("pair-3", "policy", original_answer=("intent:reject",)),
        ]
        report = evaluate_suite(pairs)
        listed = [entry["code"] for entry in report["defects"]]
        self.assertEqual(listed, sorted(listed))
        self.assertEqual(
            listed,
            [
                ANSWER_INVARIANCE_VIOLATION,
                ANSWER_INVARIANCE_VIOLATION,
                SEMANTIC_DRIFT,
                SEMANTIC_DRIFT,
                TRANSFER_DEGRADATION,
            ],
        )
        for entry in report["defects"]:
            self.assertEqual(set(entry), {"code", "pair_id", "detail"})


class BoundaryAndTypeTests(unittest.TestCase):
    def test_prompt_side_construction_is_strict(self):
        base = make_side("orig:pair-1", "Prompt text here?", "An answer.")
        for bad in ("", "bad id", "x" * 97, None, 4):
            with self.subTest(prompt_id=repr(bad)):
                with self.assertRaises((TypeError, ValueError)):
                    replace(base, prompt_id=bad)
        for bad in ("", " ", "!!!", " untrimmed", "untrimmed ", "x" * 4097, None, 5):
            with self.subTest(text=repr(bad)[:40]):
                with self.assertRaises((TypeError, ValueError)):
                    replace(base, text=bad)
        for bad in (None, 5, " untrimmed", "x" * 4097):
            with self.subTest(answer_text=repr(bad)[:40]):
                with self.assertRaises((TypeError, ValueError)):
                    replace(base, answer_text=bad)
        for bad in (
            [f"tag:{index}" for index in range(33)],
            [""],
            [" bad "],
            [5],
            "tag",
            {"tag": 1},
            5,
        ):
            with self.subTest(answer_labels=repr(bad)[:40]):
                with self.assertRaises((TypeError, ValueError)):
                    replace(base, answer_labels=bad)
        for bad in ("", "bad method", "x" * 97, None, 4):
            with self.subTest(method=repr(bad)):
                with self.assertRaises((TypeError, ValueError)):
                    replace(base, equivalence_method=bad)

    def test_pair_construction_is_strict(self):
        base = make_pair("pair-1", "factual")
        for bad in ("", "bad id", "x" * 97, None, 4):
            with self.subTest(pair_id=repr(bad)):
                with self.assertRaises((TypeError, ValueError)):
                    replace(base, pair_id=bad)
        for bad in ("", " ", " untrimmed", "x" * 129):
            with self.subTest(category=repr(bad)[:40]):
                with self.assertRaises(ValueError):
                    replace(base, category=bad)
        for bad in ("not a side", None, 5):
            with self.subTest(original=repr(bad)):
                with self.assertRaises(TypeError):
                    replace(base, original=bad)
        for bad in ("not a side", 5):
            with self.subTest(paraphrase=repr(bad)):
                with self.assertRaises(TypeError):
                    replace(base, paraphrase=bad)
        same_id = make_side(
            "orig:pair-1", "A different prompt sharing the identity?", "Answer."
        )
        with self.assertRaises(ValueError):
            replace(base, paraphrase=same_id)

    def test_invalid_containers_and_members_are_refused(self):
        pair = make_pair("pair-1", "factual")
        for bad in (None, "pairs", b"pairs", {}, [object()], [pair, 3]):
            with self.subTest(container=repr(bad)[:60]):
                with self.assertRaises(TypeError):
                    evaluate_suite(bad)

    def test_suite_pair_count_is_bounded(self):
        pairs = [make_pair(f"pair-{index}", "bulk") for index in range(512)]
        report = evaluate_suite(pairs)
        self.assertEqual(report["pair_count"], 512)
        self.assertEqual(report["status"], PASS)
        with self.assertRaises(ValueError):
            evaluate_suite(pairs + [make_pair("pair-extra", "bulk")])

    def test_lexical_overlap_helper_is_deterministic_and_validated(self):
        self.assertEqual(lexical_overlap("A b c", "a B d"), 0.5)
        self.assertEqual(lexical_overlap("one two", "three four"), 0.0)
        self.assertEqual(lexical_overlap("same tokens", "same tokens"), 1.0)
        with self.assertRaises(ValueError):
            lexical_overlap("", "target")
        with self.assertRaises(ValueError):
            lexical_overlap(" left", "target")
        with self.assertRaises(TypeError):
            lexical_overlap(None, "target")
        with self.assertRaises(ValueError):
            lexical_overlap("x" * 4097, "target")

    def test_semantic_equivalent_labels_helper(self):
        self.assertIs(semantic_equivalent_labels(("a", "b"), ("b", "a")), True)
        self.assertIs(semantic_equivalent_labels(("a",), ("a", "a")), True)
        self.assertIs(semantic_equivalent_labels(("a",), ("b",)), False)
        with self.assertRaises(ValueError):
            semantic_equivalent_labels((), ("a",))
        with self.assertRaises(ValueError):
            semantic_equivalent_labels(("a",), ())
        with self.assertRaises(TypeError):
            semantic_equivalent_labels("ab", ("a",))
        with self.assertRaises(TypeError):
            semantic_equivalent_labels(("a",), 5)

    def test_label_drift_helper_decomposes_against_reference(self):
        drift = label_drift(("b", "a"), ("a", "c"))
        self.assertEqual(drift["reference"], ["a", "b"])
        self.assertEqual(drift["observed"], ["a", "c"])
        self.assertEqual(drift["missing"], ["b"])
        self.assertEqual(drift["extra"], ["c"])
        empty_answer = label_drift(("a",), ())
        self.assertEqual(empty_answer["missing"], ["a"])
        self.assertEqual(empty_answer["extra"], [])
        with self.assertRaises(ValueError):
            label_drift((), ("a",))
        with self.assertRaises(TypeError):
            label_drift("abc", ("a",))
        with self.assertRaises(TypeError):
            label_drift(("a",), 5)

    def test_records_are_frozen(self):
        pair = make_pair("pair-1", "factual")
        with self.assertRaises(FrozenInstanceError):
            pair.pair_id = "other"
        with self.assertRaises(FrozenInstanceError):
            pair.original.answer_text = "other"

    def test_evaluation_is_deterministic_and_does_not_mutate_inputs(self):
        pairs = nominal_pairs()
        before = copy.deepcopy(pairs)
        first = evaluate_suite(pairs)
        self.assertEqual(pairs, before)
        second = evaluate_suite(list(pairs))
        self.assertEqual(first, second)
        third = evaluate_suite(pair for pair in pairs)
        self.assertEqual(first, third)

    def test_module_exports_resolve(self):
        import v27_paraphrase_invariance_transfer_suite as module

        for name in module.__all__:
            self.assertTrue(hasattr(module, name), name)
        self.assertIs(evaluate, evaluate_suite)
        self.assertIs(score_pair, evaluate_pair)
        self.assertIs(SuiteCase, InvariancePair)
        self.assertIs(PromptRecord, PromptSide)
        self.assertEqual(ORIGINAL, "original")
        self.assertEqual(PARAPHRASE, "paraphrase")


if __name__ == "__main__":
    unittest.main()
