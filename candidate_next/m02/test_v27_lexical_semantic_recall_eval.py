"""Synthetic, deterministic tests for the V27 project-scoped recall comparator.

Fixtures are locally built synthetic documents and queries only: no product
data, no network, no external service.  Every test is nominal, boundary or
adversarial; nothing is skipped.
"""

from __future__ import annotations

from dataclasses import FrozenInstanceError, replace
from fractions import Fraction
import unittest

try:
    from v27_lexical_semantic_recall_eval import (
        DEV,
        GENESIS_DIGEST,
        HELD_OUT,
        MAX_DOCS_PER_PROJECT,
        MAX_PROJECTS,
        NO_SUPERIORITY_CLAIM,
        AdapterContractError,
        BenchmarkConfig,
        CrossProjectLeakageError,
        Document,
        DuplicateDocumentError,
        ErasedRecordError,
        ErasureVerificationError,
        EvalQuery,
        Hit,
        InvalidInputError,
        OverlapHashRanker,
        ProjectScopedRecall,
        RecallResult,
        SemanticScore,
        Tombstone,
        UnknownDocumentError,
        audit_recall_result,
        benchmark_recall,
        compute_tombstone_digest,
        generate_corpus,
        make_tombstone,
        verify_tombstone_chain,
    )
except ImportError:  # alternate import root (package-qualified discovery)
    from candidate_next.m02.v27_lexical_semantic_recall_eval import (
        DEV,
        GENESIS_DIGEST,
        HELD_OUT,
        MAX_DOCS_PER_PROJECT,
        MAX_PROJECTS,
        NO_SUPERIORITY_CLAIM,
        AdapterContractError,
        BenchmarkConfig,
        CrossProjectLeakageError,
        Document,
        DuplicateDocumentError,
        ErasedRecordError,
        ErasureVerificationError,
        EvalQuery,
        Hit,
        InvalidInputError,
        OverlapHashRanker,
        ProjectScopedRecall,
        RecallResult,
        SemanticScore,
        Tombstone,
        UnknownDocumentError,
        audit_recall_result,
        benchmark_recall,
        compute_tombstone_digest,
        generate_corpus,
        make_tombstone,
        verify_tombstone_chain,
    )


class ScriptedRanker:
    """Deterministic test adapter: fixed score per doc_id, default 0.0."""

    name = "scripted-v1"

    def __init__(self, scores):
        self.scores = dict(scores)
        self.calls = 0

    def rescore(self, *, project_id, query, candidates):
        self.calls += 1
        return tuple(
            SemanticScore(c.project_id, c.doc_id, float(self.scores.get(c.doc_id, 0.0)))
            for c in candidates
        )


class FunctionRanker:
    """Adapter whose rescore body is supplied by the test."""

    name = "function-v1"

    def __init__(self, fn):
        self._fn = fn

    def rescore(self, **kwargs):
        return self._fn(**kwargs)


def cover(candidates, mutate=None):
    """Complete, valid score list; ``mutate`` may corrupt one entry."""

    items = [SemanticScore(c.project_id, c.doc_id, 1.0) for c in candidates]
    return tuple(items) if mutate is None else mutate(tuple(items))


def hit(project_id, doc_id, rank=1):
    return Hit(
        project_id=project_id,
        doc_id=doc_id,
        rank=rank,
        lexical_score=1.0,
        semantic_score=None,
        ranker="lexical",
    )


def result(project_id, hits, adapter=None):
    return RecallResult(
        project_id=project_id,
        query_digest="0" * 64,
        adapter=adapter,
        hits=tuple(hits),
    )


class CorpusGenerationTests(unittest.TestCase):
    def test_generation_is_deterministic_for_a_fixed_seed(self):
        self.assertEqual(generate_corpus(seed=7), generate_corpus(seed=7))

    def test_generation_changes_with_the_seed(self):
        self.assertNotEqual(generate_corpus(seed=7), generate_corpus(seed=8))

    def test_generated_shape_splits_and_labels(self):
        corpus = generate_corpus(seed=11, project_count=2, docs_per_project=6, queries_per_project=3)
        self.assertEqual(corpus.seed, 11)
        self.assertEqual(corpus.projects, ("proj-00", "proj-01"))
        self.assertEqual(len(corpus.documents), 12)
        self.assertEqual(len(corpus.queries), 6)
        self.assertEqual(
            sorted({query.split for query in corpus.queries}), [DEV, HELD_OUT]
        )
        indexed = {(doc.project_id, doc.doc_id) for doc in corpus.documents}
        for query in corpus.queries:
            self.assertEqual(len(query.relevant), 1)
            for doc_id in query.relevant:
                self.assertIn((query.project_id, doc_id), indexed)

    def test_generated_local_doc_ids_repeat_across_projects(self):
        corpus = generate_corpus(seed=3, project_count=2, docs_per_project=4, queries_per_project=1)
        ids_per_project = {}
        for doc in corpus.documents:
            ids_per_project.setdefault(doc.project_id, set()).add(doc.doc_id)
        self.assertEqual(ids_per_project["proj-00"], ids_per_project["proj-01"])

    def test_generation_rejects_out_of_bounds_parameters(self):
        for kwargs in (
            {"seed": True},
            {"seed": "7"},
            {"project_count": 0},
            {"project_count": MAX_PROJECTS + 1},
            {"project_count": 1.5},
            {"docs_per_project": 1},
            {"docs_per_project": MAX_DOCS_PER_PROJECT + 1},
            {"docs_per_project": "6"},
            {"queries_per_project": 0},
            {"queries_per_project": 7, "docs_per_project": 6},
            {"queries_per_project": 2.5},
        ):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(InvalidInputError):
                    generate_corpus(**kwargs)


class LexicalRecallTests(unittest.TestCase):
    def setUp(self):
        self.engine = ProjectScopedRecall(
            [
                Document("proj-a", "target", "zebra qux"),
                Document("proj-a", "distr", "qux qux qux qux norway"),
                Document("proj-a", "easy", "alpha beta gamma"),
            ]
        )

    def test_nominal_recall_ranks_the_relevant_document_first(self):
        result_ = self.engine.recall("proj-a", "alpha beta")
        self.assertEqual([hit_.doc_id for hit_ in result_.hits], ["easy"])
        self.assertEqual(result_.hits[0].rank, 1)
        self.assertEqual(result_.hits[0].ranker, "lexical")
        self.assertIsNone(result_.hits[0].semantic_score)
        self.assertEqual(result_.project_id, "proj-a")
        self.assertEqual(len(result_.query_digest), 64)

    def test_tf_distractor_wins_lexically_on_the_hard_query(self):
        # Sanity anchor for the benchmark fixtures: pure lexical prefers the
        # term-frequency distractor over the relevant document here.
        result_ = self.engine.recall("proj-a", "qux norway", k=1)
        self.assertEqual([hit_.doc_id for hit_ in result_.hits], ["distr"])

    def test_recall_is_deterministic_across_calls_and_engines(self):
        twin = ProjectScopedRecall(
            [
                Document("proj-a", "target", "zebra qux"),
                Document("proj-a", "distr", "qux qux qux qux norway"),
                Document("proj-a", "easy", "alpha beta gamma"),
            ]
        )
        first = self.engine.recall("proj-a", "qux norway", k=2)
        self.assertEqual(first, self.engine.recall("proj-a", "qux norway", k=2))
        self.assertEqual(first, twin.recall("proj-a", "qux norway", k=2))

    def test_k_boundaries(self):
        self.assertEqual(len(self.engine.recall("proj-a", "qux", k=1).hits), 1)
        self.assertEqual(len(self.engine.recall("proj-a", "qux", k=10).hits), 2)
        self.assertEqual([hit_.rank for hit_ in self.engine.recall("proj-a", "qux", k=10).hits], [1, 2])

    def test_unknown_project_unmatched_or_empty_query_return_empty(self):
        self.assertEqual(self.engine.recall("proj-z", "alpha").hits, ())
        self.assertEqual(self.engine.recall("proj-a", "unmatchableterm").hits, ())
        self.assertEqual(self.engine.recall("proj-a", "   ").hits, ())

    def test_recall_rejects_invalid_query_k_or_weight(self):
        for kwargs in (
            {"k": 0},
            {"k": -1},
            {"k": 33},
            {"k": 1.0},
            {"k": True},
            {"weight": -0.1},
            {"weight": 1.1},
            {"weight": float("nan")},
            {"weight": True},
        ):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(InvalidInputError):
                    self.engine.recall("proj-a", "alpha", **kwargs)
        for bad_query in (None, 5, "", "x" * 600):
            with self.subTest(query=type(bad_query)):
                with self.assertRaises(InvalidInputError):
                    self.engine.recall("proj-a", bad_query)
        with self.assertRaises(InvalidInputError):
            self.engine.recall(" padded ", "alpha")
        with self.assertRaises(InvalidInputError):
            self.engine.recall("", "alpha")

    def test_add_rejects_duplicates_and_invalid_documents(self):
        with self.assertRaises(DuplicateDocumentError):
            self.engine.add(Document("proj-a", "target", "other text"))
        for bad in (None, "doc", ("proj-a", "x", "y")):
            with self.subTest(document=type(bad)):
                with self.assertRaises(InvalidInputError):
                    self.engine.add(bad)
        with self.assertRaises(InvalidInputError):
            Document("proj-a", "spaced id", "text")
        with self.assertRaises(InvalidInputError):
            Document("proj-a", "doc", "")
        with self.assertRaises(InvalidInputError):
            Document("proj-a", "doc", "x" * 5000)
        with self.assertRaises(InvalidInputError):
            self.engine.add(Document("proj-a", "empty", "   ,,,   "))
        self.assertEqual(self.engine.live_count("proj-a"), 3)


class ProjectIsolationTests(unittest.TestCase):
    def test_shared_tokens_never_cross_the_project_boundary(self):
        engine = ProjectScopedRecall(
            [
                Document("proj-a", "doc-000", "sharedterm onlya"),
                Document("proj-b", "doc-000", "sharedterm onlyb"),
            ]
        )
        from_a = engine.recall("proj-a", "sharedterm")
        from_b = engine.recall("proj-b", "sharedterm")
        self.assertEqual([(hit_.project_id, hit_.doc_id) for hit_ in from_a.hits], [("proj-a", "doc-000")])
        self.assertEqual([(hit_.project_id, hit_.doc_id) for hit_ in from_b.hits], [("proj-b", "doc-000")])

    def test_same_local_doc_id_in_two_projects_stays_isolated(self):
        engine = ProjectScopedRecall(
            [
                Document("proj-a", "doc-001", "alpha one"),
                Document("proj-b", "doc-001", "alpha two"),
            ]
        )
        hit_a = engine.recall("proj-a", "one").hits[0]
        hit_b = engine.recall("proj-b", "two").hits[0]
        self.assertEqual(hit_a.doc_id, "doc-001")
        self.assertEqual(hit_b.doc_id, "doc-001")
        self.assertEqual(hit_a.project_id, "proj-a")
        self.assertEqual(hit_b.project_id, "proj-b")

    def test_forged_cross_project_hit_is_rejected_by_audit(self):
        forged = result("proj-a", [hit("proj-b", "doc-001")])
        with self.assertRaises(CrossProjectLeakageError):
            audit_recall_result(forged, project_id="proj-a")

    def test_forged_result_of_another_project_is_rejected(self):
        forged = result("proj-b", [hit("proj-b", "doc-001")])
        with self.assertRaises(CrossProjectLeakageError):
            audit_recall_result(forged, project_id="proj-a")

    def test_adapter_cannot_inject_a_cross_project_document(self):
        engine = ProjectScopedRecall(
            [
                Document("proj-a", "doc-000", "sharedterm onlya"),
                Document("proj-b", "doc-000", "sharedterm onlyb"),
            ]
        )

        def inject(*, project_id, query, candidates):
            return cover(candidates)[:-1] + (SemanticScore("proj-b", "doc-000", 99.0),)

        with self.assertRaises(CrossProjectLeakageError):
            engine.recall("proj-a", "sharedterm", adapter=FunctionRanker(inject))

    def test_audit_rejects_duplicate_hits_and_broken_ranks(self):
        good = [hit("proj-a", "doc-000", 1), hit("proj-a", "doc-001", 2)]
        with self.assertRaises(AdapterContractError):
            audit_recall_result(
                result("proj-a", [good[0], hit("proj-a", "doc-000", 2)]),
                project_id="proj-a",
            )
        with self.assertRaises(AdapterContractError):
            audit_recall_result(
                result("proj-a", [hit("proj-a", "doc-000", 5)]), project_id="proj-a"
            )
        self.assertTrue(audit_recall_result(result("proj-a", good), project_id="proj-a"))

    def test_audit_rejects_non_hit_entries_and_bad_adapter_labels(self):
        with self.assertRaises(AdapterContractError):
            audit_recall_result(
                result("proj-a", ["not-a-hit"]), project_id="proj-a"
            )
        with self.assertRaises(AdapterContractError):
            audit_recall_result(
                result("proj-a", [hit("proj-a", "doc-000")], adapter=7),
                project_id="proj-a",
            )
        with self.assertRaises(InvalidInputError):
            audit_recall_result("not-a-result", project_id="proj-a")


class AdapterContractTests(unittest.TestCase):
    def setUp(self):
        self.engine = ProjectScopedRecall(
            [
                Document("proj-a", "target", "zebra qux"),
                Document("proj-a", "distr", "qux qux qux qux norway"),
            ]
        )
        self.query = "qux norway"

    def test_valid_adapter_reranks_deterministically(self):
        ranked = ScriptedRanker({"target": 1.0, "distr": 0.0})
        out = self.engine.recall("proj-a", self.query, adapter=ranked, weight=0.6)
        self.assertEqual([hit_.doc_id for hit_ in out.hits], ["target", "distr"])
        self.assertEqual(out.adapter, "scripted-v1")
        self.assertEqual(out.hits[0].ranker, "scripted-v1")
        self.assertEqual(out.hits[0].semantic_score, 1.0)
        self.assertEqual(
            out, self.engine.recall("proj-a", self.query, adapter=ScriptedRanker({"target": 1.0, "distr": 0.0}), weight=0.6)
        )

    def test_weight_boundaries_select_lexical_or_semantic_order(self):
        adapter = ScriptedRanker({"target": 1.0, "distr": 0.0})
        pure_lexical = self.engine.recall("proj-a", self.query, adapter=adapter, weight=0.0)
        pure_semantic = self.engine.recall("proj-a", self.query, adapter=adapter, weight=1.0)
        self.assertEqual([hit_.doc_id for hit_ in pure_lexical.hits], ["distr", "target"])
        self.assertEqual([hit_.doc_id for hit_ in pure_semantic.hits], ["target", "distr"])

    def test_lexical_only_recall_never_consults_the_adapter(self):
        adapter = ScriptedRanker({})
        self.engine.recall("proj-a", self.query)
        self.assertEqual(adapter.calls, 0)

    def test_adapter_must_cover_every_candidate(self):
        def incomplete(*, project_id, query, candidates):
            return cover(candidates)[:-1]

        with self.assertRaises(AdapterContractError):
            self.engine.recall("proj-a", self.query, adapter=FunctionRanker(incomplete))

    def test_adapter_must_not_return_unknown_candidates(self):
        def unknown(*, project_id, query, candidates):
            return cover(candidates)[:-1] + (SemanticScore("proj-a", "doc-absent", 1.0),)

        with self.assertRaises(AdapterContractError):
            self.engine.recall("proj-a", self.query, adapter=FunctionRanker(unknown))

    def test_adapter_must_not_duplicate_scores(self):
        def duplicated(*, project_id, query, candidates):
            return cover(candidates)[:1] * 2

        with self.assertRaises(AdapterContractError):
            self.engine.recall("proj-a", self.query, adapter=FunctionRanker(duplicated))

    def test_adapter_scores_must_be_finite_numbers(self):
        for bad_score in (float("nan"), float("inf"), float("-inf"), "1.0", None, True):
            with self.subTest(score=bad_score):

                def corrupt(*, project_id, query, candidates, bad_score=bad_score):
                    items = list(cover(candidates))
                    items[0] = SemanticScore(
                        items[0].project_id, items[0].doc_id, bad_score
                    )
                    return tuple(items)

                with self.assertRaises(AdapterContractError):
                    self.engine.recall(
                        "proj-a", self.query, adapter=FunctionRanker(corrupt)
                    )

    def test_adapter_output_must_be_semantic_scores(self):
        for factory in (
            lambda *, project_id, query, candidates: (1.0 for _ in candidates),
            lambda *, project_id, query, candidates: (
                (c.doc_id, 1.0) for c in candidates
            ),
            lambda *, project_id, query, candidates: None,
        ):
            with self.subTest(factory=factory):
                with self.assertRaises(AdapterContractError):
                    self.engine.recall(
                        "proj-a", self.query, adapter=FunctionRanker(factory)
                    )

    def test_adapter_exception_is_wrapped(self):
        def boom(**kwargs):
            raise ValueError("adapter bug")

        with self.assertRaises(AdapterContractError) as caught:
            self.engine.recall("proj-a", self.query, adapter=FunctionRanker(boom))
        self.assertIsInstance(caught.exception.__cause__, ValueError)

    def test_adapter_needs_a_name_and_a_rescore_method(self):
        class NoName:
            def rescore(self, **kwargs):
                return ()

        class BadName:
            name = 7

            def rescore(self, **kwargs):
                return ()

        class NoRescore:
            name = "no-rescore"

        for adapter in (NoName(), BadName(), NoRescore(), object()):
            with self.subTest(adapter=adapter):
                with self.assertRaises(AdapterContractError):
                    self.engine.recall("proj-a", self.query, adapter=adapter)

    def test_empty_candidate_pool_still_enforces_the_contract(self):
        def sneaky(*, project_id, query, candidates):
            self.assertEqual(tuple(candidates), ())
            return (SemanticScore("proj-a", "doc-phantom", 1.0),)

        with self.assertRaises(AdapterContractError):
            self.engine.recall("proj-a", "unmatchableterm", adapter=FunctionRanker(sneaky))

    def test_reference_adapter_is_deterministic_and_scoped(self):
        adapter = OverlapHashRanker()
        first = self.engine.recall("proj-a", self.query, adapter=adapter, weight=0.5)
        second = self.engine.recall("proj-a", self.query, adapter=OverlapHashRanker(), weight=0.5)
        self.assertEqual(first, second)
        self.assertEqual(first.adapter, "overlap-hash-v1")
        for hit_ in first.hits:
            self.assertEqual(hit_.project_id, "proj-a")
            self.assertIsNotNone(hit_.semantic_score)


class ErasureTests(unittest.TestCase):
    def setUp(self):
        self.engine = ProjectScopedRecall(
            [
                Document("proj-a", "target", "zebra qux"),
                Document("proj-a", "distr", "qux qux qux qux norway"),
                Document("proj-b", "target", "zebra qux"),
            ]
        )

    def test_forget_removes_the_document_from_future_queries(self):
        tombstone = self.engine.forget("proj-a", "target", reason="owner erasure request")
        self.assertEqual((tombstone.project_id, tombstone.doc_id), ("proj-a", "target"))
        self.assertEqual(self.engine.recall("proj-a", "zebra").hits, ())
        self.assertEqual(
            [hit_.doc_id for hit_ in self.engine.recall("proj-a", "qux").hits], ["distr"]
        )
        self.assertTrue(self.engine.is_erased("proj-a", "target"))
        self.assertFalse(self.engine.is_indexed("proj-a", "target"))
        self.assertEqual(self.engine.live_count("proj-a"), 1)

    def test_tombstones_are_chained_and_recomputable(self):
        first = self.engine.forget("proj-a", "target", reason="first request")
        second = self.engine.forget("proj-a", "distr", reason="second request")
        self.assertEqual(first.sequence, 0)
        self.assertEqual(first.prev_digest, GENESIS_DIGEST)
        self.assertEqual(second.sequence, 1)
        self.assertEqual(second.prev_digest, first.digest)
        for tombstone in (first, second):
            self.assertEqual(
                tombstone.digest,
                compute_tombstone_digest(
                    tombstone.project_id,
                    tombstone.doc_id,
                    tombstone.reason,
                    tombstone.sequence,
                    tombstone.prev_digest,
                ),
            )
        self.assertEqual(verify_tombstone_chain(self.engine.tombstones), second.digest)

    def test_verify_erasure_reports_a_clean_ledger(self):
        self.engine.forget("proj-a", "target", reason="owner erasure request")
        audit = self.engine.verify_erasure()
        self.assertTrue(audit.verified)
        self.assertTrue(audit.live_index_clean)
        self.assertEqual(audit.tombstones, 1)
        self.assertEqual(audit.chain_digest, self.engine.tombstones[-1].digest)

    def test_erasure_is_project_scoped_for_reused_local_ids(self):
        self.engine.forget("proj-a", "target", reason="owner erasure request")
        self.assertEqual(
            [hit_.doc_id for hit_ in self.engine.recall("proj-b", "zebra").hits],
            ["target"],
        )
        self.assertFalse(self.engine.is_erased("proj-b", "target"))

    def test_erased_key_cannot_be_re_added(self):
        self.engine.forget("proj-a", "target", reason="owner erasure request")
        with self.assertRaises(ErasedRecordError):
            self.engine.add(Document("proj-a", "target", "zebra qux"))
        with self.assertRaises(ErasedRecordError):
            self.engine.add(Document("proj-a", "target", "entirely new text"))
        self.assertEqual(self.engine.recall("proj-a", "zebra").hits, ())
        self.assertTrue(self.engine.verify_erasure().verified)

    def test_erased_key_cannot_resurrect_through_an_adapter(self):
        self.engine.forget("proj-a", "target", reason="owner erasure request")

        def resurrect(*, project_id, query, candidates):
            return cover(candidates)[:-1] + (SemanticScore("proj-a", "target", 99.0),)

        with self.assertRaises(ErasedRecordError):
            self.engine.recall("proj-a", "qux", adapter=FunctionRanker(resurrect))

    def test_erased_key_cannot_resurrect_through_a_forged_result(self):
        self.engine.forget("proj-a", "target", reason="owner erasure request")
        forged = result("proj-a", [hit("proj-a", "target")])
        with self.assertRaises(ErasedRecordError):
            audit_recall_result(
                forged, project_id="proj-a", erased_keys=[("proj-a", "target")]
            )

    def test_double_forget_and_unknown_forget_are_rejected(self):
        self.engine.forget("proj-a", "target", reason="owner erasure request")
        with self.assertRaises(ErasedRecordError):
            self.engine.forget("proj-a", "target", reason="again")
        with self.assertRaises(UnknownDocumentError):
            self.engine.forget("proj-a", "ghost", reason="never indexed")
        with self.assertRaises(UnknownDocumentError):
            self.engine.forget("proj-b", "distr", reason="wrong project")

    def test_forget_validates_identifiers_and_reason(self):
        for kwargs in (
            {"reason": ""},
            {"reason": " padded"},
            {"reason": "x" * 200},
            {"reason": 5},
        ):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(InvalidInputError):
                    self.engine.forget("proj-a", "target", **kwargs)
        with self.assertRaises(InvalidInputError):
            self.engine.forget("proj-a", "no such id", reason="ok")
        with self.assertRaises(InvalidInputError):
            self.engine.forget("", "target", reason="ok")

    def test_tampered_tombstone_is_detected(self):
        self.engine.forget("proj-a", "target", reason="owner erasure request")
        original = self.engine.tombstones[0]
        for tampered in (
            replace(original, digest="0" * 64),
            replace(original, reason="forged reason"),
            replace(original, doc_id="distr"),
            replace(original, sequence=9),
        ):
            with self.subTest(tampered=tampered):
                with self.assertRaises(ErasureVerificationError):
                    verify_tombstone_chain([tampered])

    def test_broken_chain_link_duplicate_or_reorder_is_detected(self):
        first = make_tombstone("proj-a", "target", "r", 0, GENESIS_DIGEST)
        second = make_tombstone("proj-a", "distr", "r", 1, first.digest)
        with self.assertRaises(ErasureVerificationError):
            verify_tombstone_chain(
                [first, make_tombstone("proj-a", "distr", "r", 1, "1" * 64)]
            )
        with self.assertRaises(ErasureVerificationError):
            verify_tombstone_chain([second, first])
        with self.assertRaises(ErasureVerificationError):
            verify_tombstone_chain([first, first])
        with self.assertRaises(ErasureVerificationError):
            verify_tombstone_chain([first, "not-a-tombstone"])
        self.assertEqual(verify_tombstone_chain([]), GENESIS_DIGEST)

    def test_compute_tombstone_digest_is_deterministic_and_bounded(self):
        digest = compute_tombstone_digest("proj-a", "target", "r", 0, GENESIS_DIGEST)
        self.assertEqual(
            digest, compute_tombstone_digest("proj-a", "target", "r", 0, GENESIS_DIGEST)
        )
        self.assertNotEqual(
            digest, compute_tombstone_digest("proj-b", "target", "r", 0, GENESIS_DIGEST)
        )
        for args in (
            ("proj-a", "target", "r", -1, GENESIS_DIGEST),
            ("proj-a", "target", "r", "0", GENESIS_DIGEST),
            ("proj-a", "target", "r", 0, "nothex"),
            ("proj-a", "target", "", 0, GENESIS_DIGEST),
            ("proj-a", "", "r", 0, GENESIS_DIGEST),
        ):
            with self.subTest(args=args):
                with self.assertRaises(InvalidInputError):
                    compute_tombstone_digest(*args)

    def test_tombstone_records_are_frozen(self):
        tombstone = Tombstone("proj-a", "target", "r", 0, GENESIS_DIGEST, "d" * 64)
        with self.assertRaises(FrozenInstanceError):
            tombstone.digest = "e" * 64


class BenchmarkFixtureTests(unittest.TestCase):
    """Two labelled queries: one hard (lexical loses), one easy."""

    def setUp(self):
        self.engine = ProjectScopedRecall(
            [
                Document("proj-a", "target", "zebra qux"),
                Document("proj-a", "distr", "qux qux qux qux norway"),
                Document("proj-a", "easy", "alpha beta gamma"),
            ]
        )
        self.ranker_scores = {"target": 1.0, "distr": 0.0, "easy": 1.0}

    def queries(self, split=HELD_OUT):
        return (
            EvalQuery("q-hard", "proj-a", "qux norway", frozenset({"target"}), split),
            EvalQuery("q-easy", "proj-a", "alpha beta", frozenset({"easy"}), split),
        )

    def test_strong_adapter_on_held_out_exceeds_margin_and_claims(self):
        report = benchmark_recall(
            self.engine,
            self.queries()[:1],
            config=BenchmarkConfig(noise_margin=0.25, k=1, semantic_weight=0.6),
            adapter=ScriptedRanker(self.ranker_scores),
        )
        self.assertEqual(report.lexical_recall_at_k, Fraction(0))
        self.assertEqual(report.semantic_recall_at_k, Fraction(1))
        self.assertEqual(report.delta, Fraction(1))
        self.assertTrue(report.semantic_superiority_claimed)
        self.assertIn("claimed", report.claim_statement())
        self.assertNotEqual(report.claim_statement(), NO_SUPERIORITY_CLAIM)

    def test_delta_exactly_at_the_noise_margin_does_not_claim(self):
        report = benchmark_recall(
            self.engine,
            self.queries(),
            config=BenchmarkConfig(noise_margin=Fraction(1, 2), k=1, semantic_weight=0.6),
            adapter=ScriptedRanker(self.ranker_scores),
        )
        self.assertEqual(report.lexical_recall_at_k, Fraction(1, 2))
        self.assertEqual(report.semantic_recall_at_k, Fraction(1))
        self.assertEqual(report.delta, Fraction(1, 2))
        self.assertFalse(report.semantic_superiority_claimed)
        self.assertEqual(report.claim_statement(), NO_SUPERIORITY_CLAIM)

    def test_delta_just_above_the_noise_margin_claims(self):
        report = benchmark_recall(
            self.engine,
            self.queries(),
            config=BenchmarkConfig(noise_margin=0.49, k=1, semantic_weight=0.6),
            adapter=ScriptedRanker(self.ranker_scores),
        )
        self.assertEqual(report.delta, Fraction(1, 2))
        self.assertTrue(report.semantic_superiority_claimed)

    def test_dev_split_never_claims_even_with_a_large_delta(self):
        report = benchmark_recall(
            self.engine,
            self.queries(split=DEV),
            config=BenchmarkConfig(noise_margin=0.05, k=1, semantic_weight=0.6),
            adapter=ScriptedRanker(self.ranker_scores),
            split=DEV,
        )
        self.assertEqual(report.delta, Fraction(1, 2))
        self.assertGreater(report.delta, report.noise_margin)
        self.assertFalse(report.semantic_superiority_claimed)
        self.assertEqual(report.claim_statement(), NO_SUPERIORITY_CLAIM)

    def test_lexical_only_benchmark_never_claims(self):
        report = benchmark_recall(
            self.engine,
            self.queries(),
            config=BenchmarkConfig(noise_margin=0.0, k=1),
        )
        self.assertIsNone(report.adapter_name)
        self.assertEqual(report.delta, Fraction(0))
        self.assertFalse(report.semantic_superiority_claimed)

    def test_weak_adapter_at_zero_gain_does_not_claim(self):
        report = benchmark_recall(
            self.engine,
            self.queries(),
            config=BenchmarkConfig(noise_margin=0.0, k=1),
            adapter=ScriptedRanker({}),
        )
        self.assertEqual(report.delta, Fraction(0))
        self.assertFalse(report.semantic_superiority_claimed)

    def test_benchmark_requires_queries_in_the_requested_split(self):
        with self.assertRaises(InvalidInputError):
            benchmark_recall(
                self.engine,
                self.queries(split=DEV),
                config=BenchmarkConfig(noise_margin=0.1, k=1),
                split=HELD_OUT,
            )
        with self.assertRaises(InvalidInputError):
            benchmark_recall(
                self.engine,
                (),
                config=BenchmarkConfig(noise_margin=0.1, k=1),
            )

    def test_benchmark_rejects_invalid_config_split_and_inputs(self):
        for margin in (-0.1, float("nan"), float("inf"), "x", True):
            with self.subTest(margin=margin):
                with self.assertRaises(InvalidInputError):
                    BenchmarkConfig(noise_margin=margin)
        for kwargs in ({"k": 0}, {"k": 33}, {"semantic_weight": 1.5}, {"semantic_weight": -0.01}):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(InvalidInputError):
                    BenchmarkConfig(noise_margin=0.1, **kwargs)
        with self.assertRaises(InvalidInputError):
            benchmark_recall(
                self.engine,
                self.queries(),
                config="not-a-config",
            )
        with self.assertRaises(InvalidInputError):
            benchmark_recall(
                self.engine,
                self.queries(),
                config=BenchmarkConfig(noise_margin=0.1, k=1),
                split="test",
            )
        with self.assertRaises(InvalidInputError):
            benchmark_recall(
                self.engine,
                ["not-a-query"],
                config=BenchmarkConfig(noise_margin=0.1, k=1),
            )
        with self.assertRaises(AdapterContractError):
            benchmark_recall(
                self.engine,
                self.queries(),
                config=BenchmarkConfig(noise_margin=0.1, k=1),
                adapter=object(),
            )

    def test_benchmark_propagates_leakage_and_resurrection_rejections(self):
        def leak(*, project_id, query, candidates):
            return cover(candidates)[:-1] + (SemanticScore("proj-intruder", "x", 1.0),)

        with self.assertRaises(CrossProjectLeakageError):
            benchmark_recall(
                self.engine,
                self.queries(),
                config=BenchmarkConfig(noise_margin=0.1, k=1),
                adapter=FunctionRanker(leak),
            )
        self.engine.forget("proj-a", "target", reason="owner erasure request")

        def resurrect(*, project_id, query, candidates):
            return cover(candidates)[:-1] + (SemanticScore("proj-a", "target", 5.0),)

        with self.assertRaises(ErasedRecordError):
            benchmark_recall(
                self.engine,
                self.queries(),
                config=BenchmarkConfig(noise_margin=0.1, k=1),
                adapter=FunctionRanker(resurrect),
            )


class EndToEndTests(unittest.TestCase):
    def test_generated_corpus_benchmarks_are_reproducible(self):
        corpus = generate_corpus(seed=5, project_count=2, docs_per_project=6, queries_per_project=3)
        engine = ProjectScopedRecall(corpus.documents)
        config = BenchmarkConfig(noise_margin=0.1, k=3)
        runs = [
            benchmark_recall(
                engine,
                corpus.queries,
                config=config,
                adapter=OverlapHashRanker(),
                split=split,
            )
            for split in (DEV, HELD_OUT)
        ]
        engine_twin = ProjectScopedRecall(corpus.documents)
        reruns = [
            benchmark_recall(
                engine_twin,
                corpus.queries,
                config=config,
                adapter=OverlapHashRanker(),
                split=split,
            )
            for split in (DEV, HELD_OUT)
        ]
        self.assertEqual(runs, reruns)
        for report in runs:
            self.assertGreaterEqual(report.lexical_recall_at_k, Fraction(0))
            self.assertLessEqual(report.lexical_recall_at_k, Fraction(1))
            self.assertGreaterEqual(report.semantic_recall_at_k, Fraction(0))
            self.assertLessEqual(report.semantic_recall_at_k, Fraction(1))

    def test_recall_audit_and_erasure_over_the_whole_corpus(self):
        corpus = generate_corpus(seed=9, project_count=2, docs_per_project=4, queries_per_project=2)
        engine = ProjectScopedRecall(corpus.documents)
        adapter = OverlapHashRanker()
        for query in corpus.queries:
            result_ = engine.recall(query.project_id, query.text, k=4, adapter=adapter)
            self.assertTrue(
                audit_recall_result(
                    result_, project_id=query.project_id, erased_keys=()
                )
            )
        victim = corpus.documents[0]
        engine.forget(victim.project_id, victim.doc_id, reason="owner forget request")
        for query in corpus.queries:
            result_ = engine.recall(query.project_id, query.text, k=4, adapter=adapter)
            self.assertTrue(
                audit_recall_result(
                    result_,
                    project_id=query.project_id,
                    erased_keys=[(victim.project_id, victim.doc_id)],
                )
            )
            self.assertNotIn(
                (victim.project_id, victim.doc_id),
                {(hit_.project_id, hit_.doc_id) for hit_ in result_.hits},
            )
        with self.assertRaises(ErasedRecordError):
            engine.add(Document(victim.project_id, victim.doc_id, "back again"))
        audit = engine.verify_erasure()
        self.assertTrue(audit.verified)
        self.assertEqual(audit.tombstones, 1)


if __name__ == "__main__":
    unittest.main()
