"""B22 project progress screen model tests (DEV_CANDIDATE_ONLY, local fixtures).

Nominal and negative coverage required by B46 acceptance:
mixed states / repeated receipt / unknown dependencies / revoked / zero totals,
plus voice separation (B22 screen vs B21 receipt projection) and the
no-fake-percentage rule. Synthetic fixtures only; no runtime, no network.
"""

from __future__ import annotations

import json
import unittest

from project_progress_model import (
    EVIDENCE_STATUSES,
    RECEIPT_VOICE,
    SCREEN_VOICE,
    ModelInputError,
    build_project_progress,
)

REV = {
    "revoked": False,
    "revision": "61ce3728c34bafa7499c798ceb2b5c31b3e5e39d",
    "required_revision": "61ce3728c34bafa7499c798ceb2b5c31b3e5e39d",
}


def milestone(mid, depends_on=()):
    return {"milestone_id": mid, "depends_on": list(depends_on)}


def receipt(rid, mid, status, ts=None):
    record = {"receipt_id": rid, "milestone_id": mid, "status": status}
    if ts is not None:
        record["ts"] = ts
    return record


class MixedStatesTests(unittest.TestCase):
    def setUp(self):
        self.roadmap = [
            milestone("L00"),
            milestone("L01", ["L00"]),
            milestone("L02", ["L01"]),
            milestone("L03", ["L01"]),
        ]
        self.receipts = [
            receipt("r1", "L00", "deployed", "2026-12-01T10:00:00"),
            receipt("r2", "L00", "qualified", "2026-11-20T09:00:00"),
            receipt("r3", "L01", "local_test", "2026-12-05T08:30:00"),
            receipt("r4", "L02", "received_scope", "2026-12-10T12:00:00"),
            # L03 has no receipt -> unknown
        ]
        self.view = build_project_progress(REV, self.roadmap, self.receipts)

    def test_grouped_by_exact_unique_milestone(self):
        ids = [m["milestone_id"] for m in self.view["milestones"]]
        self.assertEqual(ids, ["L00", "L01", "L02", "L03"])
        by_id = {m["milestone_id"]: m for m in self.view["milestones"]}
        self.assertEqual(by_id["L00"]["status"], "deployed")
        self.assertEqual(by_id["L00"]["observed_statuses"], ["qualified", "deployed"])
        self.assertEqual(by_id["L01"]["status"], "local_test")
        self.assertEqual(by_id["L03"]["status"], "unknown")
        self.assertEqual(by_id["L03"]["observed_statuses"], [])

    def test_counts_and_explicit_unknown_total(self):
        self.assertEqual(
            self.view["status_counts"],
            {"design": 0, "local_test": 1, "received_scope": 1,
             "qualified": 0, "deployed": 1},
        )
        self.assertEqual(self.view["unknown_total"], 1)
        self.assertEqual(self.view["total_milestones"], 4)

    def test_unknown_dependency_blocks_percentage(self):
        # L03 unresolved -> percentage must stay None (no fake percentage).
        self.assertIsNone(self.view["percent_complete"])
        self.assertIsNone(self.view["percent_basis"])

    def test_timeline_ordered_and_receipt_sourced(self):
        stamps = [e["ts"] for e in self.view["timeline"]]
        self.assertEqual(stamps, sorted(stamps))
        self.assertEqual([e["receipt_id"] for e in self.view["timeline"]],
                         ["r2", "r1", "r3", "r4"])

    def test_fully_resolved_gives_unique_milestone_percentage(self):
        roadmap = [milestone("L00"), milestone("L01")]
        receipts = [
            receipt("a", "L00", "design", "2026-12-01T00:00:00"),
            receipt("b", "L01", "local_test", "2026-12-02T00:00:00"),
            receipt("c", "L01", "qualified", "2026-12-03T00:00:00"),
        ]
        view = build_project_progress(REV, roadmap, receipts)
        self.assertEqual(view["unknown_total"], 0)
        self.assertEqual(view["percent_complete"], 100.0)
        self.assertEqual(view["percent_basis"],
                         "unique_milestones_with_observed_evidence")

    def test_status_vocabulary_is_exact(self):
        self.assertEqual(
            tuple(self.view["status_counts"]), tuple(EVIDENCE_STATUSES))


class RepeatedReceiptTests(unittest.TestCase):
    def test_exact_duplicate_inert_in_counts_and_timeline(self):
        roadmap = [milestone("L01")]
        base = receipt("r1", "L01", "local_test", "2026-12-05T08:30:00")
        view = build_project_progress(REV, roadmap, [base, dict(base), dict(base)])
        self.assertEqual(view["duplicate_receipts_ignored"], 2)
        self.assertEqual(len(view["timeline"]), 1)
        self.assertEqual(view["status_counts"]["local_test"], 1)
        self.assertEqual(view["unknown_total"], 0)
        # Duplicates must not inflate any percentage basis either.
        self.assertEqual(view["percent_complete"], 100.0)

    def test_conflicting_duplicate_forces_unknown_with_blocker(self):
        roadmap = [milestone("L01")]
        view = build_project_progress(REV, roadmap, [
            receipt("r1", "L01", "local_test"),
            receipt("r1", "L01", "deployed"),
        ])
        by_id = {m["milestone_id"]: m for m in view["milestones"]}
        self.assertEqual(by_id["L01"]["status"], "unknown")
        self.assertEqual(view["unknown_total"], 1)
        self.assertIsNone(view["percent_complete"])
        kinds = {b["kind"] for b in view["blockers"]}
        self.assertIn("conflicting_duplicate_receipt", kinds)

    def test_duplicate_roadmap_entry_counted_once(self):
        roadmap = [milestone("L01"), milestone("L01"), milestone("L02")]
        view = build_project_progress(REV, roadmap,
                                      [receipt("r", "L01", "design")])
        self.assertEqual(view["total_milestones"], 2)
        self.assertEqual(view["milestones"][0]["milestone_id"], "L01")
        kinds = [b["kind"] for b in view["blockers"]]
        self.assertIn("duplicate_roadmap_entry", kinds)


class UnknownDependencyTests(unittest.TestCase):
    def test_missing_and_unresolved_dependencies_flagged(self):
        roadmap = [
            milestone("L01", ["L00", "L99"]),
            milestone("L02", ["L01"]),
        ]
        view = build_project_progress(
            REV, roadmap, [receipt("r", "L01", "local_test")])
        by_id = {m["milestone_id"]: m for m in view["milestones"]}
        # L00 exists but has no evidence, L99 is absent: both unmet.
        self.assertEqual(by_id["L01"]["unknown_dependencies"], ["L00", "L99"])
        # L02 depends only on resolved L01.
        self.assertEqual(by_id["L02"]["unknown_dependencies"], [])
        self.assertIsNone(view["percent_complete"])
        self.assertIn("dependency_unknown",
                      [b["kind"] for b in view["blockers"]])

    def test_unresolved_dependency_of_known_milestone_flagged(self):
        roadmap = [milestone("L00"), milestone("L01", ["L00"])]
        view = build_project_progress(REV, roadmap,
                                      [receipt("r", "L01", "local_test")])
        by_id = {m["milestone_id"]: m for m in view["milestones"]}
        self.assertEqual(by_id["L01"]["unknown_dependencies"], ["L00"])
        self.assertIsNone(view["percent_complete"])

    def test_orphan_receipt_counted_never_dropped(self):
        roadmap = [milestone("L01")]
        view = build_project_progress(
            REV, roadmap, [receipt("r", "LXX", "design")])
        self.assertIsNone(view["percent_complete"])
        kinds = [b["kind"] for b in view["blockers"]]
        self.assertIn("orphan_receipt", kinds)
        # Orphan receipts never enter the project timeline or counts.
        self.assertEqual(view["timeline"], [])
        self.assertEqual(view["undated"], [])
        self.assertEqual(sum(view["status_counts"].values()), 0)

    def test_malformed_receipt_is_blocker_not_dropped(self):
        roadmap = [milestone("L01")]
        view = build_project_progress(REV, roadmap, [
            {"milestone_id": "L01", "status": "design"},      # no receipt_id
            receipt("r2", "L01", "shipped"),                  # unobserved status
        ])
        kinds = [b["kind"] for b in view["blockers"]]
        self.assertEqual(kinds.count("malformed_receipt"), 2)
        self.assertIsNone(view["percent_complete"])


class AccessControlTests(unittest.TestCase):
    def setUp(self):
        self.roadmap = [milestone("L00"), milestone("L01", ["L00"])]
        self.receipts = [receipt("r1", "L00", "deployed", "2026-12-01T10:00:00")]

    def test_revoked_access_redacts_everything(self):
        view = build_project_progress(
            {"revoked": True, "revision": REV["revision"],
             "required_revision": REV["required_revision"]},
            self.roadmap, self.receipts)
        self.assertTrue(view["redacted"])
        self.assertEqual(view["state"], "REDACTED_ACCESS_REVOKED")
        self.assertEqual(view["milestones"], [])
        self.assertEqual(view["timeline"], [])
        self.assertIsNone(view["percent_complete"])
        # No milestone identity may leak through the redacted projection.
        blob = json.dumps(view)
        self.assertNotIn("L00", blob)
        self.assertNotIn("r1", blob)

    def test_stale_or_missing_revision_is_redacted(self):
        stale = dict(REV, revision="0" * 40)
        view = build_project_progress(stale, self.roadmap, self.receipts)
        self.assertTrue(view["redacted"])
        self.assertEqual(view["state"], "REDACTED_STALE_OR_MISSING_REVISION")
        self.assertNotIn("L00", json.dumps(view))

        missing = {"revoked": False, "revision": None,
                   "required_revision": REV["required_revision"]}
        view = build_project_progress(missing, self.roadmap, self.receipts)
        self.assertTrue(view["redacted"])

    def test_structurally_unusable_input_raises(self):
        with self.assertRaises(ModelInputError):
            build_project_progress(REV, [{"nope": 1}], [])
        with self.assertRaises(ModelInputError):
            build_project_progress("not-a-mapping", [], [])


class ZeroTotalsTests(unittest.TestCase):
    def test_empty_inputs_explicit_unknown_zero_no_fake_percent(self):
        view = build_project_progress(REV, [], [])
        self.assertEqual(view["state"], "OK")
        self.assertEqual(view["total_milestones"], 0)
        self.assertEqual(view["unknown_total"], 0)
        self.assertIsNone(view["percent_complete"])
        self.assertIsNone(view["percent_basis"])
        self.assertNotIn('"percent_complete": 0', json.dumps(view))
        self.assertEqual(view["status_counts"],
                         {name: 0 for name in EVIDENCE_STATUSES})


class VoiceTests(unittest.TestCase):
    def test_screen_voice_and_receipt_projection_are_distinct(self):
        view = build_project_progress(REV, [milestone("L01")],
                                      [receipt("r1", "L01", "design",
                                               "2026-12-01T00:00:00")])
        self.assertEqual(view["voice"], SCREEN_VOICE)
        for entry in view["timeline"]:
            self.assertEqual(entry["voice"], RECEIPT_VOICE)
        for milestone_view in view["milestones"]:
            self.assertEqual(milestone_view["voice"], SCREEN_VOICE)
            self.assertNotIn("receipt_id", milestone_view)
        for blocker in view["blockers"]:
            self.assertEqual(blocker["voice"], SCREEN_VOICE)


if __name__ == "__main__":
    unittest.main()
