from __future__ import annotations

import io
import json
import re
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for entry in (str(ROOT), str(HERE)):
    if entry not in sys.path:
        sys.path.insert(0, entry)

import owner_1227h_github_tree_size_metadata_discard_report as candidate
from jarvis.core import MAX_BYTES
from jarvis.github_document import GitHubDocumentReader

ENDPOINT_PATTERN = re.compile(
    r"repos/acme/jarvis-fixture/git/(?:ref/heads/main|"
    r"(?:commits|trees|blobs)/[0-9a-f]{40})\Z")


def scenario(report, scenario_id):
    return next(s for s in report["scenarios"] if s["id"] == scenario_id)


def only_event(report, scenario_id):
    events = scenario(report, scenario_id)["discard_events"]
    if len(events) != 1:
        raise AssertionError("expected one discard event, got %d" % len(events))
    return events[0]


def by_path(event):
    return {entry["path"]: entry for entry in event["entries"]}


def all_report_entries(report):
    entries = []
    for s in report["scenarios"]:
        for event in s["discard_events"]:
            entries.extend(event["entries"])
    for probe in report["contract_probes"]:
        entries.extend(probe["event"]["entries"])
    return entries


def probe_by_label(report, label):
    return next(p for p in report["contract_probes"] if p["probe"] == label)


class TreeSizeDiscardReportTests(unittest.TestCase):
    """Positive and negative acceptance for the size metadata discard report."""

    @classmethod
    def setUpClass(cls):
        cls.report = candidate.build_report()

    # ------------------------------------------------------------------ positives

    def test_report_targets_the_real_versioned_contract(self):
        self.assertEqual(candidate.CONTRACT,
                         "jarvis.github_document.GitHubDocumentReader._discard_size_metadata")
        self.assertIs(candidate.CONTRACT_FUNCTION,
                      GitHubDocumentReader._discard_size_metadata)
        self.assertEqual(candidate.CONTRACT_FUNCTION.__qualname__,
                         "GitHubDocumentReader._discard_size_metadata")
        self.assertEqual(candidate.CONTRACT_FUNCTION.__module__, "jarvis.github_document")
        self.assertEqual(self.report["contract_source_file"], "jarvis/github_document.py")
        self.assertEqual(len(self.report["scenarios"]), 6)
        self.assertEqual(len(self.report["contract_probes"]), 4)

    def test_report_separates_examined_metadata_from_verified_blob_size(self):
        definitions = self.report["definitions"]
        self.assertIn("examined_metadata", definitions)
        self.assertIn("verified_blob_size", definitions)
        self.assertIn("tree hash does not bind", definitions["examined_metadata"])
        self.assertIn("never derived from", definitions["verified_blob_size"])
        self.assertEqual(definitions["tree_hash_binding"],
                         "TREE_HASH_BINDS_NAME_MODE_TYPE_OID_ONLY")

    def test_oversized_tree_size_is_examined_but_never_verified(self):
        built = scenario(self.report, "tree_size_over_limit")
        self.assertEqual(built["reads"][0]["outcome"], "REFUSAL:GIT_BLOB_TOO_LARGE")
        event = only_event(self.report, "tree_size_over_limit")
        entry = by_path(event)["huge.bin"]
        metadata = entry["examined_metadata"]
        verified = entry["verified_blob"]
        self.assertEqual(metadata["served_in_tree"], MAX_BYTES + 1)
        self.assertIsNone(metadata["examined_in_mapping"])
        self.assertIsNone(metadata["usable_size"])
        self.assertEqual(metadata["state"], "NOT_USABLE_BY_READER")
        self.assertIsNone(verified["size"])
        self.assertEqual(verified["state"], "NOT_VERIFIED")
        self.assertFalse(verified["evidence_recorded"])
        self.assertIn("cannot verify a size", verified["evidence"])

    def test_blob_object_contradicts_tree_size_and_is_the_verified_one(self):
        built = scenario(self.report, "tree_size_contradicted_by_blob")
        self.assertEqual(built["reads"][0]["outcome"], "REFUSAL:GITHUB_BLOB_INVALID")
        entry = by_path(only_event(self.report, "tree_size_contradicted_by_blob"))["doc.txt"]
        metadata = entry["examined_metadata"]
        verified = entry["verified_blob"]
        self.assertEqual(metadata["served_in_tree"], 10)
        self.assertEqual(metadata["examined_in_mapping"], 10)
        self.assertEqual(metadata["usable_size"], 10)
        self.assertEqual(metadata["state"], "EXAMINED_UNTRUSTED")
        self.assertEqual(verified["size"], 6)
        self.assertEqual(verified["state"], "VERIFIED_FROM_BLOB_OBJECT")
        self.assertTrue(verified["evidence_recorded"])
        self.assertIs(verified["matches_examined_metadata"], False)
        self.assertIn("decoded length 6 equals served size 6", verified["evidence"])

    def test_fetched_but_inconsistent_blob_never_yields_a_verified_size(self):
        built = scenario(self.report, "blob_content_length_contradicts_size")
        self.assertEqual(built["reads"][0]["outcome"], "REFUSAL:GITHUB_BLOB_INVALID")
        entry = by_path(only_event(self.report, "blob_content_length_contradicts_size"))["doc.txt"]
        verified = entry["verified_blob"]
        self.assertEqual(entry["examined_metadata"]["usable_size"], 6)
        self.assertTrue(verified["evidence_recorded"])
        self.assertIsNone(verified["size"])
        self.assertEqual(verified["state"], "NOT_VERIFIED")
        self.assertIn("not self-consistent", verified["evidence"])
        self.assertIn("served_size=6 decoded_length=5", verified["evidence"])

    def test_verified_sibling_entry_survives_the_discard(self):
        built = scenario(self.report, "verified_sibling_then_discard")
        self.assertEqual(built["reads"][0]["outcome"], "DOCUMENT_READ")
        self.assertEqual(built["reads"][0]["size"], 5)
        self.assertEqual(len(built["reads"][0]["discard_events"]), 0)
        self.assertEqual(built["reads"][1]["outcome"], "REFUSAL:GIT_BLOB_TOO_LARGE")
        self.assertEqual(len(built["reads"][1]["discard_events"]), 1)
        entries = by_path(only_event(self.report, "verified_sibling_then_discard"))
        self.assertEqual(sorted(entries), ["good.txt", "huge.bin"])
        good = entries["good.txt"]
        self.assertEqual(good["examined_metadata"]["usable_size"], 5)
        self.assertEqual(good["verified_blob"]["size"], 5)
        self.assertIs(good["verified_blob"]["matches_examined_metadata"], True)
        huge = entries["huge.bin"]
        self.assertIsNone(huge["verified_blob"]["size"])
        self.assertEqual(huge["verified_blob"]["state"], "NOT_VERIFIED")

    def test_discard_removes_the_observed_cached_mapping_with_accounting(self):
        event = only_event(self.report, "verified_sibling_then_discard")
        self.assertTrue(event["cache_verified_trees"])
        self.assertEqual(event["mapping_identity"], "OBSERVED_CACHED_MAPPING")
        self.assertTrue(event["mapping_discarded"])
        self.assertEqual(event["cache_trees_delta"], -1)
        self.assertEqual(event["cache_entries_delta"], -2)
        self.assertEqual(event["recorded_entry_count"], 2)
        self.assertEqual(event["cache_bytes_delta"], -event["recorded_bytes"])
        built = scenario(self.report, "verified_sibling_then_discard")
        self.assertEqual(built["cache_after"], {"trees": [], "entries": 0, "bytes": 0})

    def test_nested_read_discards_only_the_parent_tree(self):
        built = scenario(self.report, "nested_parent_tree_only")
        self.assertEqual(built["reads"][0]["outcome"], "REFUSAL:GIT_BLOB_TOO_LARGE")
        event = only_event(self.report, "nested_parent_tree_only")
        self.assertTrue(event["mapping_discarded"])
        self.assertNotIn(event["tree_oid"], built["cache_after"]["trees"])
        self.assertEqual(len(built["cache_after"]["trees"]), 1)
        self.assertNotEqual(built["cache_after"]["trees"][0], event["tree_oid"])
        self.assertEqual(built["cache_after"]["entries"], 1)

    def test_cache_disabled_is_invoked_but_discards_nothing(self):
        built = scenario(self.report, "cache_disabled_no_discard")
        self.assertFalse(built["cache_verified_trees"])
        self.assertEqual(built["reads"][0]["outcome"], "REFUSAL:GIT_BLOB_TOO_LARGE")
        event = only_event(self.report, "cache_disabled_no_discard")
        self.assertFalse(event["cache_verified_trees"])
        self.assertFalse(event["mapping_discarded"])
        self.assertEqual(event["mapping_identity"], "STALE_OR_ABSENT_MAPPING")
        self.assertEqual((event["cache_trees_delta"], event["cache_entries_delta"],
                          event["cache_bytes_delta"]), (0, 0, 0))
        self.assertEqual(built["cache_after"], {"trees": [], "entries": 0, "bytes": 0})
        entry = by_path(event)["huge.bin"]
        self.assertEqual(entry["examined_metadata"]["served_in_tree"], MAX_BYTES + 1)
        self.assertEqual(entry["examined_metadata"]["examined_in_mapping"], MAX_BYTES + 1)
        self.assertIsNone(entry["examined_metadata"]["usable_size"])
        self.assertIsNone(entry["verified_blob"]["size"])

    def test_contract_probes_cover_identity_guard_unknown_oid_and_noop(self):
        stale = probe_by_label(self.report, "stale_mapping_copy_is_not_discarded")
        self.assertFalse(stale["event"]["mapping_discarded"])
        self.assertEqual(stale["event"]["mapping_identity"], "STALE_OR_ABSENT_MAPPING")
        self.assertEqual(stale["cache_after"]["entries"], 1)

        unknown = probe_by_label(self.report, "unknown_tree_oid_is_not_discarded")
        self.assertFalse(unknown["event"]["mapping_discarded"])
        self.assertEqual(unknown["event"]["mapping_identity"], "STALE_OR_ABSENT_MAPPING")
        self.assertEqual(unknown["cache_after"]["entries"], 1)

        popped = probe_by_label(self.report, "observed_cached_mapping_is_discarded")
        self.assertTrue(popped["event"]["mapping_discarded"])
        self.assertEqual(popped["event"]["mapping_identity"], "OBSERVED_CACHED_MAPPING")
        self.assertEqual(popped["event"]["cache_entries_delta"], -1)
        self.assertEqual(popped["event"]["cache_bytes_delta"],
                         -popped["event"]["recorded_bytes"])
        self.assertEqual(popped["cache_after"], {"trees": [], "entries": 0, "bytes": 0})

        noop = probe_by_label(self.report, "cache_disabled_is_a_noop")
        self.assertFalse(noop["event"]["cache_verified_trees"])
        self.assertFalse(noop["event"]["mapping_discarded"])
        self.assertEqual((noop["event"]["cache_entries_delta"],
                          noop["event"]["cache_bytes_delta"]), (0, 0))

    def test_probe_entries_are_never_verified_without_a_blob_fetch(self):
        for probe in self.report["contract_probes"]:
            entry = probe["event"]["entries"][0]
            self.assertEqual(entry["examined_metadata"]["usable_size"], 5)
            self.assertFalse(entry["verified_blob"]["evidence_recorded"])
            self.assertIsNone(entry["verified_blob"]["size"])
            self.assertEqual(entry["verified_blob"]["state"], "NOT_VERIFIED")

    def test_observer_does_not_change_reader_behaviour(self):
        transport = candidate.SyntheticGitTransport()
        grant, reads = candidate.scenario_verified_sibling_then_discard(transport)
        reader = GitHubDocumentReader(candidate.DEFAULT_REPO, candidate.PROJECT, transport,
                                       cache_verified_trees=True)
        outcomes = []
        for path in reads:
            try:
                document = reader.read_document(grant, path)
                outcomes.append(("DOCUMENT_READ", document.size))
            except candidate.Refusal as exc:
                outcomes.append(("REFUSAL:" + str(exc), None))
        self.assertEqual(outcomes, [("DOCUMENT_READ", 5), ("REFUSAL:GIT_BLOB_TOO_LARGE", None)])
        self.assertEqual(reader._tree_cache, {})
        self.assertEqual((reader._cached_entries, reader._cached_bytes), (0, 0))

    def test_refusal_codes_come_from_the_real_reader(self):
        codes = {read["outcome"]
                 for s in self.report["scenarios"] for read in s["reads"]}
        self.assertEqual(codes, {"DOCUMENT_READ",
                                 "REFUSAL:GIT_BLOB_TOO_LARGE",
                                 "REFUSAL:GITHUB_BLOB_INVALID"})

    def test_totals_are_exact(self):
        self.assertEqual(self.report["totals"], {
            "scenarios": 6,
            "reads": 7,
            "scenario_discard_events": 6,
            "contract_probes": 4,
            "contract_invocations": 10,
            "mappings_actually_discarded": 6,
            "entries_reported": 11,
            "entries_with_verified_blob_size": 2,
            "entries_tree_only_never_verified": 9,
        })

    def test_every_dropped_event_reports_consistent_cache_accounting(self):
        events = [event for s in self.report["scenarios"] for event in s["discard_events"]]
        events += [probe["event"] for probe in self.report["contract_probes"]]
        self.assertEqual(len(events), 10)
        for event in events:
            if event["mapping_discarded"]:
                self.assertEqual(event["cache_trees_delta"], -1)
                self.assertEqual(event["cache_entries_delta"],
                                 -event["recorded_entry_count"])
                self.assertEqual(event["cache_bytes_delta"], -event["recorded_bytes"])
            else:
                self.assertEqual((event["cache_trees_delta"], event["cache_entries_delta"],
                                  event["cache_bytes_delta"]), (0, 0, 0))
                self.assertEqual(event["recorded_entry_count"], 0)

    # ------------------------------------------------------------------ negatives

    def test_report_builds_without_network_or_file_access(self):
        with patch("socket.socket.connect", side_effect=AssertionError("network forbidden")), \
                patch("builtins.open", side_effect=AssertionError("file access forbidden")):
            rebuilt = candidate.build_report()
        self.assertEqual(rebuilt, self.report)
        self.assertEqual(rebuilt["invariants"]["network_calls"], 0)
        self.assertEqual(rebuilt["invariants"]["real_repository_calls"], 0)

    def test_transport_only_serves_the_synthetic_repository(self):
        self.assertEqual(self.report["transport"]["network"], "NONE")
        self.assertEqual(self.report["transport"]["kind"], "in_memory_synthetic_git_data")
        endpoints = self.report["transport"]["endpoints"]
        self.assertTrue(endpoints)
        for endpoint in endpoints:
            self.assertIsNotNone(ENDPOINT_PATTERN.fullmatch(endpoint), endpoint)
        for built in self.report["scenarios"]:
            self.assertGreater(built["transport_calls"], 0)
            for endpoint in built["unique_endpoints"]:
                self.assertIsNotNone(ENDPOINT_PATTERN.fullmatch(endpoint), endpoint)

    def test_no_verified_size_without_blob_evidence(self):
        for entry in all_report_entries(self.report):
            verified = entry["verified_blob"]
            if verified["size"] is not None:
                self.assertTrue(verified["evidence_recorded"], entry["path"])
                self.assertEqual(verified["state"], "VERIFIED_FROM_BLOB_OBJECT")
                self.assertIsInstance(verified["size"], int)
            else:
                self.assertEqual(verified["state"], "NOT_VERIFIED")

    def test_tree_only_size_never_becomes_a_verified_size(self):
        for entry in all_report_entries(self.report):
            metadata = entry["examined_metadata"]
            if not entry["verified_blob"]["evidence_recorded"]:
                self.assertIsNone(entry["verified_blob"]["size"], entry["path"])
                self.assertIn(metadata["binding"],
                              ("TREE_HASH_BINDS_NAME_MODE_TYPE_OID_ONLY",))
        invariants = self.report["invariants"]
        self.assertFalse(invariants["tree_only_size_became_verified"])
        self.assertEqual(invariants["verified_size_without_blob_evidence"], 0)
        self.assertFalse(invariants["tree_hash_binds_size"])

    def test_discarded_metadata_never_carries_a_verified_size_from_the_tree_alone(self):
        oversized = by_path(only_event(self.report, "tree_size_over_limit"))["huge.bin"]
        self.assertGreater(oversized["examined_metadata"]["served_in_tree"], MAX_BYTES)
        self.assertIsNone(oversized["verified_blob"]["size"])
        probe_entry = probe_by_label(
            self.report, "observed_cached_mapping_is_discarded")["event"]["entries"][0]
        self.assertEqual(probe_entry["examined_metadata"]["usable_size"], 5)
        self.assertIsNone(probe_entry["verified_blob"]["size"])

    def test_main_prints_a_json_report_and_returns_success(self):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = candidate.main()
        self.assertEqual(code, 0)
        printed = json.loads(buffer.getvalue())
        self.assertEqual(printed["contract"], candidate.CONTRACT)
        self.assertEqual(printed["totals"], self.report["totals"])
        self.assertFalse(printed["invariants"]["tree_only_size_became_verified"])

    def test_module_runs_as_a_script_end_to_end(self):
        script = HERE / "owner_1227h_github_tree_size_metadata_discard_report.py"
        process = subprocess.run([sys.executable, str(script)], cwd=str(ROOT),
                                  capture_output=True, text=True, timeout=120)
        self.assertEqual(process.returncode, 0, process.stderr)
        printed = json.loads(process.stdout)
        self.assertEqual(printed["totals"], self.report["totals"])
        self.assertEqual(printed["scope"],
                         "synthetic Git tree fixtures only; no GitHub, no network, no real file")


if __name__ == "__main__":
    unittest.main()
