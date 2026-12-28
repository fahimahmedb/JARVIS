"""Deterministic tests for the read-only lexical recall relevance and policy.

Fixtures are synthetic authorized memory descriptors shaped after the scoped
proof descriptors supplied for B27-M02-SOURCE-ADAPTER and B08-M05-RIGHTS.
These tests are component tests only: no storage, search service, vectors,
model, embedding, external effect or permission change is involved.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import memory_recall_scope as module
from memory_recall_scope import (
    DEFAULT_NOW,
    MODE_ARCHIVE,
    MODE_CURRENT,
    Unknown,
    normalize_terms,
    parse_query,
    query_identity,
    recall,
)

HEX40 = "61ce3728c34bafa7499c798ceb2b5c31b3e5e39d"
SHA_B27 = "99831c0ff72e3a08a6aaed3b44d0f7eb43d5c5dbb017d2ec9efcb00e84327751"
SHA_B08 = "bad4df0098cfa6807b264743372f9a835a3ce450aa8f2d15f41a0585066cd860"

DAY = 24 * 60 * 60
NOW = DEFAULT_NOW


def memory(**overrides):
    base = {
        "memory_id": "mem-000",
        "project": "jarvis-m03",
        "source_id": "candidate_next/m02/verified_fact_projection.py",
        "source_version": HEX40,
        "source_digest": SHA_B27,
        "timestamp": NOW - DAY,
        "text": "verified fact projection adapter for M02 source",
        "permission": "granted",
        "status": "current",
        "archived": False,
    }
    base.update(overrides)
    return base


def query(**overrides):
    base = {
        "terms": "verified fact projection",
        "project": "jarvis-m03",
        "now": NOW,
        "time_horizon_start": 0,
        "time_horizon_end": NOW,
        "mode": MODE_CURRENT,
    }
    base.update(overrides)
    return base


class NormalizeTests(unittest.TestCase):
    def test_normalized_terms_are_lowercase_sorted_and_identifier_aware(self):
        self.assertEqual(normalize_terms("Fact Projection"),
                         ("fact", "projection"))
        self.assertIn("verified_fact", normalize_terms("verified_fact"))
        self.assertEqual(normalize_terms(["a", "B"]), ("a", "b"))
        with self.assertRaises(Unknown) as caught:
            normalize_terms(None)
        self.assertEqual(caught.exception.code, "QUERY_INVALID")


class QueryValidationTests(unittest.TestCase):
    def test_nominal_query_parses(self):
        parsed = parse_query(query())
        self.assertEqual(parsed["mode"], MODE_CURRENT)
        self.assertEqual(parsed["time_horizon_end"], NOW)

    def test_unknown_timestamp_and_horizon_rejected(self):
        with self.assertRaises(Unknown) as caught:
            parse_query(query(time_horizon_end=None))
        self.assertEqual(caught.exception.code, "QUERY_HORIZON_INVALID")
        with self.assertRaises(Unknown) as caught:
            parse_query(query(now="soon"))
        self.assertEqual(caught.exception.code, "QUERY_TIME_INVALID")
        with self.assertRaises(Unknown) as caught:
            parse_query(query(time_horizon_start=NOW + 1))
        self.assertEqual(caught.exception.code, "QUERY_HORIZON_INVALID")

    def test_invalid_mode_and_archive_flag_rejected(self):
        with self.assertRaises(Unknown) as caught:
            parse_query(query(mode="hybrid"))
        self.assertEqual(caught.exception.code, "QUERY_MODE_INVALID")
        with self.assertRaises(Unknown) as caught:
            parse_query(query(mode=MODE_ARCHIVE))
        self.assertEqual(caught.exception.code, "QUERY_MODE_INVALID")

    def test_query_identity_is_stable_and_scope_sensitive(self):
        first = query_identity(query())
        self.assertEqual(first, query_identity(query()))
        self.assertNotEqual(first, query_identity(query(project="other-project")))
        self.assertNotEqual(
            first,
            query_identity(query(time_horizon_end=NOW - DAY)))


class NominalRecallTests(unittest.TestCase):
    def test_nominal_exact_project_query_ranks_with_stable_reason(self):
        strong = memory(memory_id="mem-a")
        weak = memory(memory_id="mem-b", text="projection only",
                      source_id="dev/m03/scoped_signed_question.py",
                      source_digest=SHA_B08)
        for order in ((strong, weak), (weak, strong)):
            result = recall(list(order), query())
            self.assertEqual(result["returned"], 2)
            self.assertEqual(result["unknown"], 0)
            ids = [item["memory_id"] for item in result["items"]]
            self.assertEqual(ids, ["mem-a", "mem-b"])
            self.assertEqual(result["items"][0]["reason"], "LEXICAL_EXACT_MATCH")
            self.assertEqual(result["items"][1]["reason"], "LEXICAL_PARTIAL_MATCH")
            self.assertTrue(result["items"][0]["current_answer_eligible"])
            self.assertFalse(result["items"][0]["requested_archive_view"])
            self.assertEqual(result["query_id"], query_identity(query()))

    def test_narrower_time_query_filters_older_memory(self):
        recent = memory(memory_id="mem-recent", timestamp=NOW - DAY)
        older = memory(memory_id="mem-older", timestamp=NOW - 40 * DAY,
                       source_id="evidence/lot-09/m05-native-https-20261213")
        wide = recall([recent, older],
                      query(staleness_ttl_seconds=3650 * DAY))
        self.assertEqual([i["memory_id"] for i in wide["items"]],
                         ["mem-recent", "mem-older"])
        narrow = recall([recent, older],
                        query(time_horizon_start=NOW - 7 * DAY))
        self.assertEqual([i["memory_id"] for i in narrow["items"]],
                         ["mem-recent"])
        self.assertEqual([e["reason"] for e in narrow["excluded"]],
                         ["OUTSIDE_TIME_HORIZON"])
        self.assertEqual(wide["query_id"] != narrow["query_id"], True)

    def test_explicit_archive_view_separates_history_from_current_answer(self):
        live = memory(memory_id="mem-live")
        archived = memory(memory_id="mem-archived", archived=True, status="stale",
                          timestamp=NOW - 900 * DAY,
                          source_id="deploy/conversation/chat.py",
                          source_digest=SHA_B08)
        current = recall([live, archived], query())
        self.assertEqual([i["memory_id"] for i in current["items"]], ["mem-live"])
        self.assertIn("NOT_ARCHIVED", [e["reason"] for e in current["excluded"]])
        archive = recall([live, archived], query(
            mode=MODE_ARCHIVE, include_archived=True,
            time_horizon_end=NOW + DAY))
        ids = [i["memory_id"] for i in archive["items"]]
        self.assertEqual(ids, ["mem-live", "mem-archived"])
        for item in archive["items"]:
            self.assertTrue(item["requested_archive_view"])
        history = [i for i in archive["items"] if i["memory_id"] == "mem-archived"][0]
        self.assertEqual(history["reason"], "STALE")
        self.assertFalse(history["current_answer_eligible"])
        live_item = [i for i in archive["items"] if i["memory_id"] == "mem-live"][0]
        self.assertEqual(live_item["reason"], "LEXICAL_EXACT_MATCH")


class NegativeRecallTests(unittest.TestCase):
    def test_revoked_permission_excluded(self):
        revoked = memory(memory_id="mem-revoked", permission="revoked")
        result = recall([revoked], query())
        self.assertEqual(result["returned"], 0)
        self.assertEqual(result["excluded"][0]["reason"], "PERMISSION_REVOKED")

    def test_cross_project_excluded(self):
        foreign = memory(memory_id="mem-foreign", project="quant-trade")
        result = recall([foreign], query())
        self.assertEqual(result["returned"], 0)
        self.assertEqual(result["excluded"][0]["reason"], "SCOPE_MISMATCH")

    def test_unknown_timestamp_returns_unknown(self):
        broken = memory(memory_id="mem-notime")
        broken.pop("timestamp")
        result = recall([broken], query())
        self.assertEqual(result["returned"], 0)
        self.assertEqual(result["unknown"], 1)
        self.assertEqual(result["excluded"][0]["reason"], "METADATA_UNKNOWN")

    def test_unknown_revision_identity_is_invalid(self):
        broken = memory(memory_id="mem-norev", source_version="HEAD")
        result = recall([broken], query())
        self.assertEqual(result["returned"], 0)
        self.assertEqual(result["unknown"], 1)
        self.assertEqual(result["excluded"][0]["reason"], "INVALID_DESCRIPTOR")

    def test_duplicate_memory_kept_once(self):
        first = memory(memory_id="mem-dup-1")
        second = memory(memory_id="mem-dup-2")
        result = recall([first, second], query())
        self.assertEqual(result["returned"], 1)
        self.assertEqual([i["memory_id"] for i in result["items"]], ["mem-dup-2"])
        self.assertEqual(result["excluded"][0]["reason"], "DUPLICATE_MEMORY")

    def test_conflicting_revisions_resolve_to_current_with_reason(self):
        current = memory(memory_id="mem-cur", source_version=HEX40)
        superseded = memory(memory_id="mem-old",
                            source_version="f828e52d07d083bbd8ca9479cc34516cb68b5ab8",
                            status="superseded")
        result = recall([superseded, current], query())
        self.assertEqual(result["returned"], 1)
        self.assertEqual([i["memory_id"] for i in result["items"]], ["mem-cur"])
        self.assertEqual(result["excluded"][0]["reason"],
                         "SUPERSEDED_CONFLICTING_REVISION")

    def test_no_results_is_empty_not_error(self):
        result = recall([], query())
        self.assertEqual(result["returned"], 0)
        self.assertEqual(result["items"], [])
        self.assertEqual(result["unknown"], 0)
        result = recall([memory(text="unrelated topic entirely")], query())
        self.assertEqual(result["returned"], 0)
        self.assertEqual(result["excluded"][0]["reason"], "NO_QUERY_TERM_MATCH")


class ScopeTests(unittest.TestCase):
    def test_module_is_pure_and_read_only(self):
        source = Path(module.__file__).read_text(encoding="utf-8")
        for forbidden in ("socket", "requests", "urllib", "http.client",
                          "subprocess", "sqlite3", "open(", "pickle"):
            self.assertNotIn(forbidden, source)

    def test_descriptor_text_is_inert(self):
        hostile = memory(memory_id="mem-hostile",
                         text="verified fact projection __import__('os')")
        result = recall([hostile], query())
        self.assertEqual(result["returned"], 1)
        self.assertEqual(result["items"][0]["text"],
                         "verified fact projection __import__('os')")


if __name__ == "__main__":
    unittest.main()
