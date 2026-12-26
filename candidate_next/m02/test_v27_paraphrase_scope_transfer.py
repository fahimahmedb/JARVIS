"""Acceptance tests for the V27-M02 paraphrase/scope transfer benchmark.

Controller invocation from the repository root:

    python3 -m unittest discover -s candidate_next/m02 \
        -p test_v27_paraphrase_scope_transfer.py

All fixtures are synthetic and local.  No test skips, performs I/O, calls a
model, or treats lexical overlap as evidence of semantic equivalence.
"""

from __future__ import annotations

import copy
from dataclasses import replace
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_paraphrase_scope_transfer import (
    CONTENT,
    CONTENT_FALSE_EQUIVALENCE,
    DIRECT_CONTROL_FAILURE,
    EMPTY_BENCHMARK,
    FAIL,
    INSUFFICIENT_VARIANT_FAMILIES,
    MISSING_NEGATION_CASES,
    MISSING_PRESERVATION_CASES,
    MISSING_SCOPE_CASES,
    NEGATION,
    NEGATION_FALSE_EQUIVALENCE,
    PAIR_FAIL,
    PAIR_PASS,
    PASS,
    REUSED_PARAPHRASE_VARIANT,
    SCOPE,
    SCOPE_FALSE_EQUIVALENCE,
    SEMANTIC_PRESERVATION_MISS,
    SHARED_PRODUCER,
    SHARED_TEMPLATE,
    SURFACE_DUPLICATE,
    ClaimSemantics,
    InvalidBenchmark,
    ParaphrasePair,
    Variant,
    evaluate,
    evaluate_benchmark,
    evaluate_pair,
    lexical_overlap,
    score_pair,
    semantic_differences,
    semantic_equivalent,
)


def meaning(
    *,
    predicate="approve",
    arguments=("all:reviewers", "exists:report"),
    polarity=1,
    negation_scope=(),
    quantifier_scope=("all:reviewers", "exists:report"),
    modality="assertion",
):
    return ClaimSemantics(
        predicate=predicate,
        arguments=arguments,
        polarity=polarity,
        negation_scope=negation_scope,
        quantifier_scope=quantifier_scope,
        modality=modality,
    )


def make_pair(
    pair_id,
    source_meaning,
    paraphrase_meaning,
    predicted,
    *,
    source_text="Every reviewer approved a report.",
    paraphrase_text="A report received approval from every reviewer.",
    direct=True,
    source_template="tpl:source",
    paraphrase_template=None,
    source_producer="producer:source",
    paraphrase_producer=None,
):
    source = Variant(
        f"src:{pair_id}",
        source_text,
        source_meaning,
        source_template,
        source_producer,
    )
    paraphrase = Variant(
        f"para:{pair_id}",
        paraphrase_text,
        paraphrase_meaning,
        paraphrase_template or f"tpl:candidate-{pair_id}",
        paraphrase_producer or f"producer:candidate-{pair_id}",
    )
    return ParaphrasePair(pair_id, source, paraphrase, predicted, direct)


def nominal_pairs():
    base = meaning()
    negated = meaning(polarity=-1, negation_scope=("predicate:approve",))
    reversed_scope = meaning(
        quantifier_scope=("exists:report", "all:reviewers")
    )
    return [
        make_pair(
            "preserve-1",
            base,
            base,
            True,
            paraphrase_text="A report received approval from every reviewer.",
        ),
        make_pair(
            "preserve-2",
            base,
            base,
            True,
            source_text="The audit uncovered two errors.",
            paraphrase_text="Two mistakes were found during the review.",
        ),
        make_pair(
            "negation",
            base,
            negated,
            False,
            paraphrase_text="Not every reviewer approved a report.",
        ),
        make_pair(
            "scope",
            base,
            reversed_scope,
            False,
            paraphrase_text="There is a report that every reviewer approved.",
        ),
    ]


def codes(report):
    return sorted({entry["code"] for entry in report["defects"]})


class NominalBenchmarkTests(unittest.TestCase):
    def test_independent_preservation_negation_and_scope_cases_pass(self):
        report = evaluate_benchmark(nominal_pairs())
        self.assertEqual(report["status"], PASS)
        self.assertEqual(report["defects"], [])
        self.assertEqual(report["pair_count"], 4)
        self.assertTrue(all(p["status"] == PAIR_PASS for p in report["pairs"]))
        self.assertEqual(report["metrics"]["independent_variant_families"], 4)

    def test_semantic_preservation_and_scope_sensitivity_are_measured(self):
        metrics = evaluate_benchmark(nominal_pairs())["metrics"]
        self.assertEqual(metrics["semantic_preservation_recall"], 1.0)
        self.assertEqual(metrics["negation_sensitivity"], 1.0)
        self.assertEqual(metrics["scope_sensitivity"], 1.0)
        self.assertEqual(metrics["negation_scope_sensitivity"], 1.0)
        self.assertEqual(metrics["false_equivalence_rate"], 0.0)

    def test_transfer_overlap_and_surface_memorization_are_separate(self):
        metrics = evaluate_benchmark(nominal_pairs())["metrics"]
        self.assertEqual(metrics["direct_accuracy"], 1.0)
        self.assertEqual(metrics["paraphrase_accuracy"], 1.0)
        self.assertEqual(metrics["transfer_degradation"], 0.0)
        self.assertEqual(metrics["degraded_pair_count"], 0)
        self.assertEqual(set(metrics["lexical_overlap"]), {"mean_jaccard", "max_jaccard"})
        self.assertEqual(
            set(metrics["surface_form_memorization"]),
            {"exact_normalized_rate", "mean_similarity"},
        )
        self.assertEqual(
            metrics["surface_form_memorization"]["exact_normalized_rate"], 0.0
        )

    def test_low_lexical_overlap_does_not_reject_real_paraphrase(self):
        report = evaluate_pair(nominal_pairs()[1])
        self.assertLessEqual(report["lexical_overlap"], 0.2)
        self.assertTrue(report["gold_equivalent"])
        self.assertTrue(report["correct"])
        self.assertEqual(report["status"], PAIR_PASS)

    def test_report_is_deterministic_and_strictly_json_serializable(self):
        first = evaluate_benchmark(nominal_pairs())
        second = evaluate_benchmark(nominal_pairs())
        self.assertEqual(first, second)
        encoded = json.dumps(first, sort_keys=True, allow_nan=False)
        self.assertEqual(json.loads(encoded), first)

    def test_generator_input_uses_the_same_evaluation_path(self):
        self.assertEqual(evaluate(iter(nominal_pairs())), evaluate_benchmark(nominal_pairs()))
        self.assertIs(evaluate, evaluate_benchmark)
        self.assertIs(score_pair, evaluate_pair)


class NegationAndScopeAdversarialTests(unittest.TestCase):
    def test_high_overlap_negation_flip_cannot_be_scored_equivalent(self):
        pair = replace(nominal_pairs()[2], predicted_equivalent=True)
        report = evaluate_pair(pair)
        self.assertGreater(report["lexical_overlap"], 0.7)
        self.assertFalse(report["gold_equivalent"])
        self.assertFalse(report["correct"])
        self.assertEqual(report["semantic_differences"], [NEGATION])
        self.assertEqual(codes(report), [NEGATION_FALSE_EQUIVALENCE])
        self.assertEqual(report["status"], PAIR_FAIL)

    def test_negation_false_equivalence_fails_benchmark_and_degrades_transfer(self):
        pairs = nominal_pairs()
        pairs[2] = replace(pairs[2], predicted_equivalent=True)
        report = evaluate_benchmark(pairs)
        self.assertEqual(report["status"], FAIL)
        self.assertEqual(codes(report), [NEGATION_FALSE_EQUIVALENCE])
        metrics = report["metrics"]
        self.assertEqual(metrics["paraphrase_accuracy"], 0.75)
        self.assertEqual(metrics["transfer_degradation"], 0.25)
        self.assertEqual(metrics["degraded_pair_count"], 1)
        self.assertEqual(metrics["negation_sensitivity"], 0.0)
        self.assertEqual(metrics["negation_scope_sensitivity"], 0.5)
        self.assertEqual(metrics["false_equivalence_rate"], 0.5)

    def test_quantifier_scope_reversal_cannot_be_scored_equivalent(self):
        pair = replace(nominal_pairs()[3], predicted_equivalent=True)
        report = evaluate_pair(pair)
        self.assertEqual(report["semantic_differences"], [SCOPE])
        self.assertEqual(codes(report), [SCOPE_FALSE_EQUIVALENCE])
        self.assertFalse(report["correct"])

    def test_negation_scope_change_fails_even_when_polarity_is_unchanged(self):
        source = meaning(polarity=-1, negation_scope=("all:reviewers",))
        candidate = meaning(polarity=-1, negation_scope=("exists:report",))
        pair = make_pair(
            "negation-scope",
            source,
            candidate,
            True,
            source_text="Not every reviewer approved a report.",
            paraphrase_text="A report was not approved by every reviewer.",
        )
        report = evaluate_pair(pair)
        self.assertEqual(report["semantic_differences"], [NEGATION])
        self.assertEqual(codes(report), [NEGATION_FALSE_EQUIVALENCE])

    def test_simultaneous_content_negation_and_scope_changes_all_fail(self):
        changed = meaning(
            predicate="reject",
            polarity=-1,
            negation_scope=("predicate:reject",),
            quantifier_scope=("exists:report", "all:reviewers"),
        )
        pair = make_pair(
            "combined",
            meaning(),
            changed,
            True,
            paraphrase_text="A report was not rejected by every reviewer.",
        )
        report = evaluate_pair(pair)
        self.assertEqual(report["semantic_differences"], [CONTENT, NEGATION, SCOPE])
        self.assertEqual(
            codes(report),
            sorted(
                {
                    CONTENT_FALSE_EQUIVALENCE,
                    NEGATION_FALSE_EQUIVALENCE,
                    SCOPE_FALSE_EQUIVALENCE,
                }
            ),
        )

    def test_content_only_change_is_not_hidden_by_shared_scope(self):
        pair = make_pair(
            "content",
            meaning(),
            meaning(predicate="reject"),
            True,
            paraphrase_text="Every reviewer rejected a report.",
        )
        report = evaluate_pair(pair)
        self.assertEqual(report["semantic_differences"], [CONTENT])
        self.assertEqual(codes(report), [CONTENT_FALSE_EQUIVALENCE])

    def test_equivalent_paraphrase_rejection_is_a_preservation_miss(self):
        pair = replace(nominal_pairs()[0], predicted_equivalent=False)
        report = evaluate_pair(pair)
        self.assertTrue(report["gold_equivalent"])
        self.assertEqual(codes(report), [SEMANTIC_PRESERVATION_MISS])
        self.assertFalse(report["correct"])

    def test_semantic_annotation_order_is_significant(self):
        base = meaning()
        self.assertTrue(semantic_equivalent(base, meaning()))
        self.assertEqual(
            semantic_differences(base, meaning(arguments=("exists:report", "all:reviewers"))),
            (CONTENT,),
        )
        self.assertEqual(
            semantic_differences(
                base, meaning(quantifier_scope=("exists:report", "all:reviewers"))
            ),
            (SCOPE,),
        )
        self.assertEqual(
            semantic_differences(base, meaning(modality="possibility")), (CONTENT,)
        )


class ProvenanceAndSurfaceTests(unittest.TestCase):
    def test_same_template_pair_fails_even_with_correct_semantic_prediction(self):
        pair = make_pair(
            "templated",
            meaning(),
            meaning(),
            True,
            source_template="tpl:same",
            paraphrase_template="tpl:same",
        )
        report = evaluate_pair(pair)
        self.assertEqual(codes(report), [SHARED_TEMPLATE])
        self.assertFalse(report["independent_provenance"])
        self.assertEqual(report["status"], PAIR_FAIL)

    def test_same_producer_pair_fails_even_with_distinct_templates(self):
        pair = make_pair(
            "self-generated",
            meaning(),
            meaning(),
            True,
            source_producer="producer:same",
            paraphrase_producer="producer:same",
        )
        report = evaluate_pair(pair)
        self.assertEqual(codes(report), [SHARED_PRODUCER])
        self.assertFalse(report["independent_provenance"])

    def test_exact_normalized_duplicate_is_surface_memorization_not_transfer(self):
        pair = make_pair(
            "duplicate",
            meaning(),
            meaning(),
            True,
            paraphrase_text="every reviewer approved a report.",
        )
        report = evaluate_pair(pair)
        self.assertEqual(report["lexical_overlap"], 1.0)
        self.assertEqual(report["surface_similarity"], 1.0)
        self.assertTrue(report["surface_form_memorization"])
        self.assertEqual(codes(report), [SURFACE_DUPLICATE])
        self.assertTrue(report["correct"])

    def test_prediction_change_does_not_contaminate_surface_metrics(self):
        clean = evaluate_benchmark(nominal_pairs())
        pairs = nominal_pairs()
        pairs[2] = replace(pairs[2], predicted_equivalent=True)
        degraded = evaluate_benchmark(pairs)
        self.assertEqual(
            clean["metrics"]["lexical_overlap"], degraded["metrics"]["lexical_overlap"]
        )
        self.assertEqual(
            clean["metrics"]["surface_form_memorization"],
            degraded["metrics"]["surface_form_memorization"],
        )
        self.assertNotEqual(
            clean["metrics"]["transfer_degradation"],
            degraded["metrics"]["transfer_degradation"],
        )

    def test_direct_control_failure_is_not_hidden_by_correct_pair_answer(self):
        pair = replace(nominal_pairs()[0], direct_equivalent=False)
        report = evaluate_pair(pair)
        self.assertTrue(report["correct"])
        self.assertEqual(codes(report), [DIRECT_CONTROL_FAILURE])
        self.assertEqual(report["status"], PAIR_FAIL)

    def test_surface_duplicate_failure_is_reported_separately_in_aggregate(self):
        pairs = nominal_pairs()
        pairs[0] = make_pair(
            "preserve-1",
            meaning(),
            meaning(),
            True,
            paraphrase_text="every reviewer approved a report.",
        )
        report = evaluate_benchmark(pairs)
        self.assertEqual(codes(report), [SURFACE_DUPLICATE])
        self.assertEqual(
            report["metrics"]["surface_form_memorization"]["exact_normalized_rate"],
            0.25,
        )
        self.assertEqual(report["metrics"]["transfer_degradation"], 0.0)


class DatasetCoverageTests(unittest.TestCase):
    def test_empty_benchmark_fails_closed_with_null_rates(self):
        report = evaluate_benchmark([])
        self.assertEqual(report["status"], FAIL)
        self.assertEqual(codes(report), [EMPTY_BENCHMARK])
        self.assertEqual(report["pair_count"], 0)
        self.assertIsNone(report["metrics"]["transfer_degradation"])
        self.assertIsNone(report["metrics"]["semantic_preservation_recall"])
        self.assertIsNone(report["metrics"]["lexical_overlap"]["mean_jaccard"])
        json.dumps(report, allow_nan=False)

    def test_preservation_only_dataset_lacks_negation_and_scope_challenges(self):
        report = evaluate_benchmark(nominal_pairs()[:2])
        self.assertEqual(
            codes(report), sorted({MISSING_NEGATION_CASES, MISSING_SCOPE_CASES})
        )
        self.assertEqual(report["metrics"]["semantic_preservation_recall"], 1.0)
        self.assertIsNone(report["metrics"]["negation_sensitivity"])
        self.assertIsNone(report["metrics"]["scope_sensitivity"])
        self.assertIsNone(report["metrics"]["false_equivalence_rate"])

    def test_challenges_without_positive_paraphrase_fail_coverage(self):
        report = evaluate_benchmark(nominal_pairs()[2:])
        self.assertEqual(codes(report), [MISSING_PRESERVATION_CASES])
        self.assertIsNone(report["metrics"]["semantic_preservation_recall"])

    def test_single_pair_cannot_establish_deep_benchmark_coverage(self):
        pair_report = evaluate_pair(nominal_pairs()[0])
        self.assertEqual(pair_report["status"], PAIR_PASS)
        report = evaluate_benchmark(nominal_pairs()[:1])
        self.assertEqual(
            codes(report),
            sorted(
                {
                    INSUFFICIENT_VARIANT_FAMILIES,
                    MISSING_NEGATION_CASES,
                    MISSING_SCOPE_CASES,
                }
            ),
        )

    def test_one_candidate_template_family_is_not_independent_depth(self):
        pairs = [
            replace(
                pair,
                paraphrase=replace(pair.paraphrase, template_id="tpl:monoculture"),
            )
            for pair in nominal_pairs()
        ]
        report = evaluate_benchmark(pairs)
        self.assertEqual(codes(report), [INSUFFICIENT_VARIANT_FAMILIES])
        self.assertEqual(report["metrics"]["independent_variant_families"], 1)

    def test_reused_candidate_variant_fails_independence(self):
        pairs = nominal_pairs()
        pairs[1] = replace(pairs[1], paraphrase=pairs[0].paraphrase)
        report = evaluate_benchmark(pairs)
        self.assertEqual(codes(report), [REUSED_PARAPHRASE_VARIANT])

    def test_reusing_unchanged_source_variant_is_allowed(self):
        pairs = nominal_pairs()
        pairs[1] = replace(pairs[1], source=pairs[0].source)
        report = evaluate_benchmark(pairs)
        self.assertEqual(report["status"], PASS)

    def test_duplicate_pair_identity_is_refused(self):
        pairs = nominal_pairs()
        pairs[1] = replace(pairs[1], pair_id=pairs[0].pair_id)
        with self.assertRaises(InvalidBenchmark) as ctx:
            evaluate_benchmark(pairs)
        self.assertEqual(ctx.exception.reason, "DUPLICATE_PAIR_ID")

    def test_conflicting_redefinition_of_variant_identity_is_refused(self):
        pairs = nominal_pairs()
        pairs[1] = replace(
            pairs[1],
            paraphrase=replace(
                pairs[1].paraphrase, variant_id=pairs[0].paraphrase.variant_id
            ),
        )
        with self.assertRaises(InvalidBenchmark) as ctx:
            evaluate_benchmark(pairs)
        self.assertEqual(ctx.exception.reason, "CONFLICTING_VARIANT_IDENTITY")

    def test_aggregate_defects_have_stable_shape_and_order(self):
        pairs = nominal_pairs()
        pairs[2] = replace(pairs[2], predicted_equivalent=True)
        pairs[3] = replace(pairs[3], predicted_equivalent=True)
        report = evaluate_benchmark(pairs)
        listed = [entry["code"] for entry in report["defects"]]
        self.assertEqual(listed, sorted(listed))
        for entry in report["defects"]:
            self.assertEqual(set(entry), {"code", "pair_id", "detail"})


class StructuralAndBoundaryTests(unittest.TestCase):
    def test_semantic_label_iterables_are_canonicalized_to_tuples(self):
        sem = ClaimSemantics(
            "approve",
            ["all:reviewers", "exists:report"],
            quantifier_scope=(x for x in ("all:reviewers", "exists:report")),
        )
        self.assertIsInstance(sem.arguments, tuple)
        self.assertIsInstance(sem.quantifier_scope, tuple)
        self.assertEqual(sem, meaning())

    def test_polarity_and_negation_scope_must_be_consistent(self):
        for polarity in (0, 2, -2, True, 1.0, "-1", None):
            with self.subTest(polarity=repr(polarity)):
                with self.assertRaises((TypeError, ValueError)):
                    meaning(polarity=polarity)
        with self.assertRaises(ValueError):
            meaning(polarity=-1, negation_scope=())
        with self.assertRaises(ValueError):
            meaning(polarity=1, negation_scope=("predicate:approve",))

    def test_semantic_label_shape_and_bounds_are_enforced(self):
        with self.assertRaises(ValueError):
            ClaimSemantics("approve", ())
        with self.assertRaises(ValueError):
            ClaimSemantics("approve", [f"arg:{i}" for i in range(33)])
        with self.assertRaises(TypeError):
            ClaimSemantics("approve", "not-a-label-sequence")
        with self.assertRaises(TypeError):
            ClaimSemantics("approve", [1])
        with self.assertRaises(ValueError):
            ClaimSemantics(" bad ", ["arg"])

    def test_variant_text_is_nonempty_trimmed_bounded_and_lexical(self):
        base = nominal_pairs()[0]
        for bad in ("", " ", "!!!", " untrimmed", "untrimmed ", "x" * 4097):
            with self.subTest(text=repr(bad[:30])):
                with self.assertRaises((TypeError, ValueError)):
                    replace(base.source, text=bad)
        with self.assertRaises(TypeError):
            replace(base.source, text=None)

    def test_identifiers_and_prediction_types_are_strict(self):
        base = nominal_pairs()[0]
        for bad in ("", "bad id", "x" * 97, None, 4):
            with self.subTest(identifier=repr(bad)):
                with self.assertRaises((TypeError, ValueError)):
                    replace(base.source, variant_id=bad)
                with self.assertRaises((TypeError, ValueError)):
                    replace(base, pair_id=bad)
        for bad in (1, 0, "true", None, [], {}):
            with self.subTest(prediction=repr(bad)):
                with self.assertRaises(TypeError):
                    replace(base, predicted_equivalent=bad)
                with self.assertRaises(TypeError):
                    replace(base, direct_equivalent=bad)

    def test_source_and_candidate_must_have_distinct_identities(self):
        base = nominal_pairs()[0]
        candidate = replace(base.paraphrase, variant_id=base.source.variant_id)
        with self.assertRaises(ValueError):
            replace(base, paraphrase=candidate)

    def test_invalid_benchmark_containers_and_members_are_refused(self):
        for bad in (None, "pairs", b"pairs", {}, [object()], [nominal_pairs()[0], 3]):
            with self.subTest(container=repr(bad)[:80]):
                with self.assertRaises(TypeError):
                    evaluate_benchmark(bad)

    def test_benchmark_pair_count_is_bounded(self):
        pair = nominal_pairs()[0]
        with self.assertRaises(ValueError):
            evaluate_benchmark([pair] * 513)

    def test_lexical_overlap_is_deterministic_and_case_insensitive(self):
        self.assertEqual(lexical_overlap("A b c", "a B d"), 0.5)
        self.assertEqual(lexical_overlap("one two", "three four"), 0.0)
        self.assertEqual(lexical_overlap("same tokens", "same tokens"), 1.0)
        self.assertEqual(lexical_overlap("!!!", "???"), 0.0)

    def test_evaluation_does_not_mutate_inputs(self):
        pairs = nominal_pairs()
        before = copy.deepcopy(pairs)
        evaluate_benchmark(pairs)
        self.assertEqual(pairs, before)

    def test_public_semantic_predicates_reject_wrong_types(self):
        with self.assertRaises(TypeError):
            semantic_differences(meaning(), "not-semantics")
        with self.assertRaises(TypeError):
            semantic_equivalent("not-semantics", meaning())
        with self.assertRaises(TypeError):
            evaluate_pair("not-a-pair")


if __name__ == "__main__":
    unittest.main()
