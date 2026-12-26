"""Deterministic tests for the public synthetic long-context corpus.

Everything runs on synthetic fixtures written to a temporary directory only:
no repository artifact path is created, no model or retrieval call is made.
"""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from long_context_public_corpus import (  # noqa: E402
    CorpusError,
    Document,
    DuplicateSourceError,
    MissingRevisionError,
    MissingSourceError,
    TokenCountUnknown,
    b109_grounding_ablation,
    b188_proposal,
    build_corpus,
    controlled_pair,
    count_units,
    describe_units,
    late_third_case,
    sha256_hex,
    tokenize_count,
)


def docs():
    return [
        Document("src-alpha", "r1", "PUBLIC_SYNTHETIC", "harbour",
                 "The harbour ledger records 42 crates on 2026-03-04.",
                 relevant=True),
        Document("src-beta", "r2", "CC0_SYNTHETIC", "harbour",
                 "Topic repetition note about the harbour with no figure at all.",
                 relevant=False),
        Document("src-gamma", "r3", "PUBLIC_SYNTHETIC", "foundry",
                 "The foundry shipped 17 castings on 2026-03-09.",
                 relevant=True),
        Document("src-delta", "r1", "PUBLIC_SYNTHETIC", "harbour",
                 "The harbour ledger records 58 crates on 2026-04-01.",
                 relevant=True),
    ]


class UnitLabelTests(unittest.TestCase):
    def test_unit_labels_are_exact_bytes_characters_words(self):
        text = "one two\nthree\n"
        counts = count_units(text)
        self.assertEqual(sorted(counts), ["byte", "character", "word"])
        self.assertEqual(counts["word"], 3)
        self.assertEqual(counts["character"], len(text))
        self.assertEqual(counts["byte"], len(text.encode("utf-8")))

    def test_unit_counts_are_utf8_stable(self):
        text = "café — 42"
        counts = count_units(text)
        self.assertEqual(counts["byte"], len(text.encode("utf-8")))
        self.assertGreater(counts["byte"], counts["character"])

    def test_describe_units_digest_and_unknown_tokens(self):
        text = "stable body\n"
        info = describe_units(text)
        self.assertEqual(info["sha256"], sha256_hex(text.encode("utf-8")))
        self.assertIs(info["token_count"], TokenCountUnknown)
        self.assertIn("UNKNOWN", info["token_count_status"])


class TokenCountTests(unittest.TestCase):
    def test_no_pinned_tokenizer_reports_unknown_not_fake_length(self):
        corpus = build_corpus(docs(), distractor_repeat=1)
        self.assertIs(corpus["token_count"], TokenCountUnknown)
        self.assertIn("UNKNOWN", corpus["token_count_status"])
        self.assertNotIsInstance(corpus["token_count"], int)

    def test_tokenize_count_without_tokenizer_is_unknown(self):
        self.assertIsNone(tokenize_count("some text", None))

    def test_pinned_tokenizer_reports_real_count(self):
        class FakePinnedTokenizer:
            @staticmethod
            def encode(text):
                return text.split()

        count = tokenize_count("a b c d", FakePinnedTokenizer())
        self.assertEqual(count, 4)

    def test_word_count_never_used_as_token_count(self):
        corpus = build_corpus(docs(), distractor_repeat=0)
        self.assertIs(corpus["token_count"], None)
        self.assertIsInstance(corpus["units"]["word"], int)


class DeterminismTests(unittest.TestCase):
    def test_exact_content_and_digest_are_reproducible(self):
        first = build_corpus(docs(), distractor_repeat=2)
        second = build_corpus(docs(), distractor_repeat=2)
        self.assertEqual(first["body"], second["body"])
        self.assertEqual(first["body_sha256"], second["body_sha256"])
        self.assertEqual(first["units"], second["units"])
        self.assertEqual(
            first["body_sha256"],
            hashlib.sha256(first["body"].encode("utf-8")).hexdigest(),
        )

    def test_fixed_reference_digest(self):
        corpus = build_corpus(docs()[:1], distractor_repeat=0, corpus_id="ref")
        self.assertEqual(corpus["body"], docs()[0].text() + "\n")
        self.assertEqual(
            corpus["body_sha256"],
            hashlib.sha256(corpus["body"].encode("utf-8")).hexdigest(),
        )

    def test_temp_only_no_repo_artifact(self):
        repo_root = Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory(prefix="corpus-fixtures-") as tmp:
            target = Path(tmp) / "corpus.json"
            corpus = build_corpus(docs(), distractor_repeat=1)
            target.write_text(json.dumps({"sha": corpus["body_sha256"]}))
            self.assertTrue(target.exists())
            self.assertTrue(str(target).startswith(tmp))
        self.assertFalse(target.exists())
        self.assertFalse((repo_root / "corpus.json").exists())
        self.assertFalse((repo_root / "var" / "corpus.json").exists())


class RightsTests(unittest.TestCase):
    def test_non_public_rights_are_not_emitted(self):
        data = docs()
        data.append(Document("src-internal", "r1", "INTERNAL_SYNTHETIC", "foundry",
                             "Internal figure 999 is not public.", relevant=True))
        corpus = build_corpus(data, distractor_repeat=0)
        self.assertIn("src-internal", corpus["hidden_sources"])
        self.assertNotIn("Internal figure 999", corpus["body"])
        self.assertNotIn("src-internal", corpus["emitted_sources"])

    def test_every_emitted_source_declares_public_rights(self):
        corpus = build_corpus(docs(), distractor_repeat=1)
        for rights in corpus["manifest"]["rights"]:
            self.assertIn(rights, ("PUBLIC_SYNTHETIC", "CC0_SYNTHETIC"))

    def test_rights_current_matches_descriptor(self):
        corpus = build_corpus(docs(), distractor_repeat=0)
        current = corpus["manifest"]["rights"]
        self.assertEqual(current, ["PUBLIC_SYNTHETIC", "CC0_SYNTHETIC",
                                   "PUBLIC_SYNTHETIC", "PUBLIC_SYNTHETIC"])

    def test_unknown_rights_refused(self):
        with self.assertRaises(CorpusError):
            build_corpus([Document("s", "r1", "COPYRIGHTED", "t", "f")])

    def test_body_carries_rights_label_textually(self):
        corpus = build_corpus(docs()[:1], distractor_repeat=0)
        self.assertIn("RIGHTS PUBLIC_SYNTHETIC", corpus["body"])


class OrderingTests(unittest.TestCase):
    def test_controlled_ordering_is_exact(self):
        order = ["src-delta", "src-gamma", "src-beta", "src-alpha"]
        corpus = build_corpus(docs(), order, distractor_repeat=0)
        self.assertEqual(corpus["manifest"]["order"], order)
        self.assertEqual(
            [m["source_id"] for m in corpus["manifest"]["documents"]], order
        )
        positions = [corpus["body"].find(f"SOURCE {s} ") for s in order]
        self.assertEqual(positions, sorted(positions))
        self.assertNotIn(-1, positions)

    def test_order_change_changes_digest_but_not_rights(self):
        forward = build_corpus(docs(), distractor_repeat=0)
        backward_order = [d.source_id for d in docs()][::-1]
        backward = build_corpus(docs(), backward_order, distractor_repeat=0)
        self.assertNotEqual(forward["body_sha256"], backward["body_sha256"])
        self.assertEqual(
            sorted(forward["manifest"]["rights"]),
            sorted(backward["manifest"]["rights"]),
        )

    def test_repeated_topic_distractors_present(self):
        corpus = build_corpus(docs(), distractor_repeat=3)
        topics = corpus["distractor_topics"]
        self.assertTrue(topics)
        self.assertEqual(len(topics), 3 * (len(docs()) - 1))
        self.assertEqual(topics.count("harbour") + topics.count("foundry"), len(topics))
        self.assertIn("repeated distractor", corpus["body"])

    def test_distractors_never_carry_answerable_facts(self):
        corpus = build_corpus(docs(), distractor_repeat=2)
        for doc in docs():
            if not doc.relevant:
                continue
            # the fact is present exactly once: the document, not a distractor
            self.assertEqual(corpus["body"].count(doc.fact), 1)


class PlacementTests(unittest.TestCase):
    def test_middle_versus_edge_placement(self):
        data = [
            Document("e1", "r1", "PUBLIC_SYNTHETIC", "t1", "Edge fact one 111.",
                     relevant=True, placement="edge"),
            Document("m1", "r1", "PUBLIC_SYNTHETIC", "t2", "Middle fact two 222.",
                     relevant=True, placement="middle"),
            Document("e2", "r1", "PUBLIC_SYNTHETIC", "t3", "Edge fact three 333.",
                     relevant=True, placement="edge"),
        ]
        corpus = build_corpus(data, distractor_repeat=0)
        thirds = {k: v["third"] for k, v in corpus["placements"].items()}
        self.assertIn(thirds["e1"], ("edge_start",))
        self.assertIn(thirds["m1"], ("middle",))
        self.assertIn(thirds["e2"], ("edge_end",))

    def test_placements_are_measured_on_rendered_body(self):
        corpus = build_corpus(docs(), distractor_repeat=1)
        for source_id, info in corpus["placements"].items():
            self.assertIsNotNone(info["fact_offset"])
            self.assertIn(info["third"],
                          ("edge_start", "middle", "edge_end"))


class ControlledPairTests(unittest.TestCase):
    def test_same_corpus_manifest_order_and_rights(self):
        pair = controlled_pair(docs(), distractor_repeat=1)
        self.assertEqual(pair["shared"]["manifest_sha256"],
                         pair["left"]["manifest_sha256"])
        self.assertEqual(pair["left"]["manifest_sha256"],
                         pair["right"]["manifest_sha256"])
        self.assertEqual(pair["shared"]["order"], pair["left"]["manifest"]["order"])
        self.assertEqual(pair["shared"]["order"], pair["right"]["manifest"]["order"])
        self.assertEqual(pair["shared"]["rights"], pair["left"]["manifest"]["rights"])
        self.assertEqual(pair["shared"]["rights"], pair["right"]["manifest"]["rights"])

    def test_pair_differs_only_by_layout(self):
        pair = controlled_pair(docs(), distractor_repeat=1)
        self.assertNotEqual(pair["left"]["body_sha256"], pair["right"]["body_sha256"])
        self.assertEqual(pair["left"]["emitted_sources"], pair["right"]["emitted_sources"])
        self.assertEqual(pair["left"]["hidden_sources"], pair["right"]["hidden_sources"])

    def test_pair_manifest_digest_is_stable(self):
        one = controlled_pair(docs(), distractor_repeat=2)
        two = controlled_pair(docs(), distractor_repeat=2)
        self.assertEqual(one["shared"]["manifest_sha256"],
                         two["shared"]["manifest_sha256"])


class AdmissionRefusalTests(unittest.TestCase):
    def test_duplicate_source_denied(self):
        dup = docs() + [Document("src-alpha", "r2", "PUBLIC_SYNTHETIC", "t", "f")]
        with self.assertRaises(DuplicateSourceError):
            build_corpus(dup)

    def test_duplicate_source_in_order_denied(self):
        with self.assertRaises(DuplicateSourceError):
            build_corpus(docs(), ["src-alpha", "src-alpha", "src-beta",
                                  "src-gamma", "src-delta"])

    def test_missing_source_denied(self):
        with self.assertRaises(MissingSourceError):
            build_corpus(docs(), ["src-alpha", "src-nope", "src-beta",
                                  "src-gamma", "src-delta"])

    def test_missing_source_in_order_denied(self):
        with self.assertRaises(MissingSourceError):
            build_corpus(docs(), ["src-alpha", "src-beta", "src-gamma"])

    def test_missing_revision_denied(self):
        bad = [Document("s1", "", "PUBLIC_SYNTHETIC", "t", "f")]
        with self.assertRaises(MissingRevisionError):
            build_corpus(bad)

    def test_missing_revision_on_descriptor_without_revision(self):
        bad = [Document("s1", "r1", "PUBLIC_SYNTHETIC", "t", "f"),
               Document("s2", None, "PUBLIC_SYNTHETIC", "t", "f")]
        with self.assertRaises(MissingRevisionError):
            build_corpus(bad)

    def test_refusal_produces_no_body(self):
        with self.assertRaises(DuplicateSourceError):
            build_corpus(docs() + [Document("src-alpha", "r1", "PUBLIC_SYNTHETIC",
                                            "t", "f")])


class E16LateThirdTests(unittest.TestCase):
    def test_exactly_one_relevant_fact_in_late_third(self):
        result = late_third_case()
        self.assertEqual(result["case"], "E16")
        self.assertEqual(result["late_third_count"], 1)
        self.assertTrue(result["assert_exactly_one"])
        self.assertEqual(len(result["late_third_relevant"]), 1)

    def test_late_third_is_the_last_third(self):
        result = late_third_case()
        late_id = result["late_third_relevant"][0]
        info = result["corpus"]["placements"][late_id]
        self.assertEqual(info["third"], "edge_end")

    def test_other_relevant_facts_are_not_in_the_late_third(self):
        result = late_third_case()
        late_id = result["late_third_relevant"][0]
        placements = result["corpus"]["placements"]
        for source_id, info in placements.items():
            if source_id == late_id:
                continue
            if info["third"] == "MISSING_FACT":
                continue
            self.assertIn(info["third"], ("edge_start", "middle"))

    def test_e16_is_deterministic(self):
        self.assertEqual(late_third_case()["corpus"]["body_sha256"],
                         late_third_case()["corpus"]["body_sha256"])

    def test_e16_requires_at_least_one_relevant_fact(self):
        data = [Document("n1", "r1", "PUBLIC_SYNTHETIC", "t", "no fact here",
                         relevant=False)]
        with self.assertRaises(CorpusError):
            late_third_case(data)


class B188ProposalTests(unittest.TestCase):
    def test_proposal_is_ordered_source_revision_fact_digests(self):
        result = b188_proposal()
        proposal = result["proposal"]
        self.assertEqual(proposal["kind"], "B188_PROPOSAL")
        self.assertFalse(proposal["executed"])
        self.assertFalse(proposal["model_call"])
        self.assertEqual([e["source_id"] for e in proposal["entries"]],
                         result["corpus"]["manifest"]["order"])
        for entry in proposal["entries"]:
            self.assertTrue(entry["revision"])
            self.assertEqual(len(entry["fact_sha256"]), 64)
            self.assertEqual(len(entry["text_sha256"]), 64)

    def test_proposal_digest_is_stable(self):
        self.assertEqual(b188_proposal()["proposal"]["proposal_sha256"],
                         b188_proposal()["proposal"]["proposal_sha256"])

    def test_proposal_revision_mismatch_is_flagged_not_invented(self):
        result = b188_proposal(revision_of={"src-alpha": "r9"})
        entry = next(e for e in result["proposal"]["entries"]
                     if e["source_id"] == "src-alpha")
        self.assertEqual(entry["revision"], "r9")
        self.assertFalse(entry["revision_matches_descriptor"])

    def test_proposal_missing_revision_denied(self):
        with self.assertRaises(MissingRevisionError):
            b188_proposal(revision_of={"src-alpha": ""})

    def test_proposal_missing_source_denied(self):
        with self.assertRaises(MissingSourceError):
            b188_proposal(order=["src-alpha", "src-nope", "src-beta",
                                 "src-gamma", "src-delta"])

    def test_proposal_fact_digest_matches_document(self):
        result = b188_proposal()
        entry = next(e for e in result["proposal"]["entries"]
                     if e["source_id"] == "src-gamma")
        expected = hashlib.sha256(
            "The foundry shipped 17 castings on 2026-03-09.".encode("utf-8")
        ).hexdigest()
        self.assertEqual(entry["fact_sha256"], expected)


class B109GroundingAblationTests(unittest.TestCase):
    def test_ablation_removes_answerable_facts(self):
        result = b109_grounding_ablation()
        self.assertEqual(result["case"], "B109")
        self.assertTrue(result["full_has_fact"])
        self.assertFalse(result["ablated_has_fact"])
        for source_id in result["removed_facts"]:
            doc = next(d for d in docs() if d.source_id == source_id)
            self.assertNotIn(doc.fact, result["ablated"]["body"])

    def test_ablation_keeps_manifest_order_and_rights(self):
        result = b109_grounding_ablation()
        self.assertEqual(result["full"]["manifest"]["order"],
                         result["ablated"]["manifest"]["order"])
        self.assertEqual(result["full"]["manifest"]["rights"],
                         result["ablated"]["manifest"]["rights"])

    def test_ablation_keeps_distractors(self):
        result = b109_grounding_ablation()
        self.assertTrue(result["kept_distractors"])
        self.assertEqual(result["full"]["distractor_topics"],
                         result["ablated"]["distractor_topics"])

    def test_ablation_digest_differs_from_full(self):
        result = b109_grounding_ablation()
        self.assertNotEqual(result["full"]["body_sha256"],
                            result["ablated"]["body_sha256"])

    def test_ablation_is_deterministic(self):
        self.assertEqual(b109_grounding_ablation()["ablated"]["body_sha256"],
                         b109_grounding_ablation()["ablated"]["body_sha256"])


class NoOracleTests(unittest.TestCase):
    def test_no_hidden_label_key_in_corpus(self):
        corpus = build_corpus(docs(), distractor_repeat=1)
        self.assertEqual(corpus["labels"], {})

    def test_answers_are_verifiable_from_the_text_itself(self):
        corpus = build_corpus(docs(), distractor_repeat=1)
        self.assertIn("42 crates", corpus["body"])
        self.assertIn("17 castings", corpus["body"])
        self.assertIn("58 crates", corpus["body"])


if __name__ == "__main__":
    unittest.main()
