"""M02 next-observation tests on bounded synthetic D04 exports."""
from copy import deepcopy
import hashlib
import itertools
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import m02_d04_next_observation as m02


def h(data):
    return hashlib.sha256(data).hexdigest()


def oid(data):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False,
                      allow_nan=False, separators=(",", ":")).encode()


def ref(path, data, count):
    return dict(path=path, matching_lines=count, blob=oid(data), source_sha256=h(data))


def fixture(b=b"beta seed\n"):
    """Two distinct contents, one duplicate. 'seed' pins both identities."""
    a = b"alpha gamma seed\n"
    paths = ["docs/a.txt", "duplicate.txt", "docs/b.txt"]
    p, copy, q = paths
    rows = {
        "seed": (paths, [], [], [ref(p, a, 1), ref(copy, a, 1), ref(q, b, 1)], (2, 2, "MET")),
        "alpha": ([p, copy], [], [q], [ref(p, a, 1), ref(copy, a, 1)], (1, 2, "UNKNOWN")),
        "gamma": ([p], [q], [copy], [ref(p, a, 1)], (1, 1, "BELOW")),
        "delta": ([], [p, q], [copy], [], (0, 0, "BELOW")),
    }
    version = dict(project="synthetic-demo", commit="a" * 40, objective_version=2,
                   task_id="b" * 64, request_digest="2" * 64, attempt_id="3" * 64,
                   profiled_fence_sha256="4" * 64, review_sha256="5" * 64,
                   authority_granted=False)
    brief = dict(version, paths=3, distinct_contents=2, minimum_distinct_contents=2,
                 status="LITERAL_SUPPORT_ONLY", review="DEV_TEXT_REVIEWED",
                 task_finish="NOT_EXECUTED", current_authority="NOT_ESTABLISHED",
                 independence="UNKNOWN", semantic_claim="UNKNOWN",
                 semantics="CASE_SENSITIVE_LITERAL_WITHIN_LF_LINE",
                 path_reviews=[dict(path=x, status="BOUND_TEXT_ONLY", citation_sha256=h(x.encode()))
                               for x in paths], findings=[])
    for q, (present, absent, unasked, refs, (lo, hi, verdict)) in rows.items():
        brief["findings"].append(dict(query=q, matching_paths=present, absent_paths=absent,
                                      not_requested_paths=unasked, references=refs, lower_bound=lo,
                                      upper_bound=hi, verdict=verdict,
                                      next_check="Untrusted hint that the consumer never follows."))
    archive = dict(archive_sha256="6" * 64, html_sha256="7" * 64, attempt_id=version["attempt_id"],
                   authority_granted=False, review_sha256=version["review_sha256"])
    return dict(brief=brief, source_commit=brief["commit"],
                events=["SUBMITTED", "LEASED", "D04_FIXTURE_ATTEMPT", "D04_FIXTURE_BUNDLE_BOUND",
                        "D04_FIXTURE_REVIEWED", "D04_FIXTURE_RENDERED", "DONE_VERIFIED"],
                local_check=dict(reason="D04_DEV_LOCAL_CHECK_ONLY", status="DONE_VERIFIED",
                                 task_id=version["task_id"]),
                service=dict(version, **{k: archive[k] for k in ("archive_sha256", "html_sha256")},
                             status="DEV_REVIEWED_PREVIEW_RENDERED", compare_all=True,
                             minimum_contents=2, path_count=3, generation=1,
                             live_mission_finish="NOT_EXECUTED", brief_sha256=h(canonical(brief))),
                readback=dict(archive, status="DEV_ARCHIVE_MATCH_ONLY",
                              replay_allowed=False, resume_allowed=False))


def wire(row):
    row["service"]["brief_sha256"] = h(canonical(row["brief"]))
    return canonical(row)


def assess(row, query=None):
    raw = wire(deepcopy(row))
    return m02.advise(raw, expected_report_sha256=h(raw), query=query)


class NextObservationTests(unittest.TestCase):
    def assert_no_authority(self, value):
        self.assertIs(value["execution_authorized"], False)
        self.assertIs(value["authority_granted"], False)
        self.assertEqual(value["task_finish"], "NOT_EXECUTED")
        self.assertEqual(value["semantic_claim"], "UNKNOWN")

    def test_consumable_next_check_once_and_no_duplicate_reads(self):
        plan = assess(fixture())
        self.assert_no_authority(plan)
        self.assertEqual(plan["status"], "D04_OFFLINE_ADVICE_ONLY")
        rows = {r["query"]: r for r in plan["literal_checks"]}
        self.assertIsNone(rows["seed"]["next_check"])
        self.assertEqual(rows["alpha"]["next_check"]["path"], "docs/b.txt")
        self.assertIs(rows["alpha"]["next_check"]["always_decisive"], True)
        for q in ("gamma", "delta"):
            self.assertEqual(rows[q]["not_requested_paths_already_represented"], ["duplicate.txt"])
            self.assertIsNone(rows[q]["next_check"])
        self.assertNotIn("Untrusted hint", json.dumps(plan))

    def test_selected_literal_is_not_replaced_by_another_candidate(self):
        self.assertEqual(assess(fixture(), "unasked")["reason"], "QUERY_NOT_IN_REVIEWED_REPORT")
        result = assess(fixture(), "gamma")
        self.assertEqual([x["query"] for x in result["literal_checks"]], ["gamma"])
        self.assertIsNone(result["literal_checks"][0]["next_check"])
        self.assertEqual(assess(fixture(), "alpha\nBeta")["reason"], "INVALID_REQUESTED_QUERY")

    def test_digest_must_match_known_exact_wire_bytes(self):
        data = wire(fixture())
        expected = h(data)
        self.assertEqual(m02.advise(data + b"\n", expected_report_sha256=expected)["reason"],
                         "REPORT_BYTES_CHANGED")
        self.assertEqual(m02.advise(data, expected_report_sha256="")["reason"],
                         "EXPECTED_REPORT_SHA_REQUIRED")
        self.assertEqual(m02.advise(b"x" * (m02.MAX_BYTES + 1), expected_report_sha256=expected)["status"],
                         "UNKNOWN")

    def test_malformed_wire_refused_even_when_exact_digest_supplied(self):
        for raw, reason in ((b'{"brief":1,"brief":2}', "DUPLICATE_KEY"),
                            (b'{"brief":NaN}', "NONFINITE_VALUE"),
                            (b'\xff', "INVALID_D04_EXPORT"),
                            (b'[]', "INVALID_D04_EXPORT")):
            result = m02.advise(raw, expected_report_sha256=h(raw))
            self.assertEqual(result["reason"], reason)
            self.assert_no_authority(result)

    def test_durable_preview_is_not_live_completion_or_replay_authority(self):
        for section, key, bad in (("readback", "resume_allowed", True),
                                  ("readback", "replay_allowed", True),
                                  ("service", "compare_all", False),
                                  ("service", "live_mission_finish", "DONE"),
                                  ("brief", "current_authority", "VERIFIED"),
                                  ("brief", "task_finish", "DONE")):
            row = fixture()
            row[section][key] = bad
            answer = assess(row)
            self.assertEqual(answer["status"], "UNKNOWN")
            self.assert_no_authority(answer)

    def test_receipt_identity_and_canonical_brief_must_match(self):
        for key in ("attempt_id", "review_sha256", "archive_sha256", "html_sha256"):
            row = fixture()
            row["readback"][key] = "f" * 64
            self.assertEqual(assess(row)["reason"], "D04_SUBJECT_MISMATCH")
        row = fixture()
        row["brief"]["findings"][0]["summary_fr"] = "post-seal change"
        raw = canonical(row)
        self.assertEqual(m02.advise(raw, expected_report_sha256=h(raw))["reason"], "D04_SUBJECT_MISMATCH")

    def test_incomplete_mapping_does_not_invent_new_content_identity(self):
        row = fixture()
        q = row["brief"]["findings"][0]
        q["matching_paths"].remove("docs/b.txt")
        q["not_requested_paths"].append("docs/b.txt")
        q["references"] = [r for r in q["references"] if r["path"] != "docs/b.txt"]
        self.assertEqual(assess(row)["reason"], "DISTINCT_CONTENT_MAPPING_INCOMPLETE")

    def test_unproven_positive_count_or_duplicate_content_conflict(self):
        row = fixture()
        row["brief"]["path_reviews"][0]["citation_sha256"] = None
        self.assertEqual(assess(row)["status"], "UNKNOWN")
        row = fixture()
        row["brief"]["findings"][2]["not_requested_paths"] = []
        row["brief"]["findings"][2]["absent_paths"].append("duplicate.txt")
        self.assertEqual(assess(row)["reason"], "IDENTICAL_CONTENT_OBSERVATIONS_CONFLICT")
        row = fixture()
        row["brief"]["findings"][1]["upper_bound"] = 1
        self.assertEqual(assess(row)["reason"], "D04_LITERAL_BOUNDS_MISMATCH")

    def test_observe_only_supplied_matching_bytes_and_return_no_command(self):
        for data, verdict, count in ((b"beta seed\n", "BELOW", 0),
                                     (b"secret demo text alpha alpha seed\n", "MET", 1)):
            raw = wire(fixture(data))
            result = m02.observe_supplied(raw, expected_report_sha256=h(raw), query="alpha",
                                          fixture_bytes=data)
            self.assertEqual(result["status"], "D04_SYNTHETIC_LITERAL_OBSERVED")
            self.assert_no_authority(result)
            obs = result["local_observation"]
            self.assertEqual((obs["matching_lines"], obs["literal_verdict"]), (count, verdict))
            self.assertEqual(obs["new_min"], obs["new_max"])
            self.assertEqual(obs["review"], "NOT_REVIEWED_ADDENDUM")
            self.assertIsNone(result["literal_checks"][0]["next_check"])
            self.assertNotIn("secret demo text", json.dumps(result))
            self.assertEqual(m02.observe_supplied(raw, expected_report_sha256=h(raw), query="alpha",
                                                  fixture_bytes=data + b"x")["reason"],
                             "SUPPLIED_BYTES_MISMATCH")

    def test_supplied_bytes_with_wrong_git_blob_are_not_consumed(self):
        row = fixture()
        for finding in row["brief"]["findings"]:
            for citation in finding["references"]:
                if citation["path"] == "docs/b.txt":
                    citation["blob"] = "f" * 40
        raw = wire(row)
        result = m02.observe_supplied(raw, expected_report_sha256=h(raw), query="alpha",
                                      fixture_bytes=b"beta seed\n")
        self.assertEqual(result["reason"], "SUPPLIED_BYTES_MISMATCH")

    def test_no_observation_of_resolved_unrequested_or_unselected_literal(self):
        raw = wire(fixture())
        for q, status in (("gamma", "D04_NO_ADDITIONAL_CHECK_NEEDED"),
                          ("unasked", "UNKNOWN"), (None, "UNKNOWN")):
            result = m02.observe_supplied(raw, expected_report_sha256=h(raw), query=q,
                                          fixture_bytes=b"beta seed\n")
            self.assertEqual(result["status"], status)
            self.assertNotIn("local_observation", result)
            self.assert_no_authority(result)

    def test_exhaustive_small_counts_against_materialized_completions(self):
        # Independent oracle enumerates every unknown bit, rather than counting
        # the same way as production. Duplicate paths carry no extra bit.
        for flags in itertools.product((True, False, None), repeat=3):
            missing = flags.count(None)
            completions = []
            for replacement in itertools.product((False, True), repeat=missing):
                add = iter(replacement)
                completions.append(sum(next(add) if bit is None else bit for bit in flags))
            expected_low, expected_high = min(completions), max(completions)
            for threshold in (1, 2, 3):
                statuses = {value >= threshold for value in completions}
                verdict = "MET" if statuses == {True} else "BELOW" if statuses == {False} else "UNKNOWN"
                paths = dict(zip(("a", "b", "c"), flags))
                paths["duplicate-a"] = flags[0]
                ids = {p: ("a" if p == "duplicate-a" else p) for p in paths}
                got = {p: 1 for p in paths if paths[p] is True}
                absent = {p for p in paths if paths[p] is False}
                unasked = {p for p in paths if paths[p] is None}
                # Exact private helper: complete contract and fixture types are
                # exercised separately at the public entry points.
                ids = {k: (v * 40, v * 64) for k, v in ids.items()}
                row = m02._next(dict(query="q", lower_bound=expected_low, upper_bound=expected_high,
                                     verdict=verdict), got, absent, unasked, ids, threshold)
                self.assertEqual((row["matching_contents_min"], row["matching_contents_max"]),
                                 (expected_low, expected_high))
                self.assertEqual(row["literal_verdict"], verdict)
                if verdict == "UNKNOWN":
                    self.assertIn(row["next_check"]["path"], unasked)
                    self.assertEqual(row["next_check"]["always_decisive"], missing == 1)
                else:
                    self.assertIsNone(row["next_check"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
