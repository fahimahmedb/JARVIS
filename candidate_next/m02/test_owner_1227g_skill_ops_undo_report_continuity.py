"""Positive and negative tests for the skill-undo continuity report.

Fixture: a shared in-memory ``control.db`` compatible with the versioned
``skill_ops.operate`` (DEV_CANDIDATE_ONLY). No production database, no network,
no activation, and no historical receipt or prior state replayed as a current
cancellation.

Verdicts exercised:
* positive — a real withdrawal observed on the references, with plan identity
  and observed state;
* negative — undo of another identity, indeterminate state, historical proof;
* guard   — activation detected in the observation disqualifies the verdict.
"""

import unittest

import owner_1227g_skill_ops_undo_report_continuity as continuity

A = "a" * 32
B = "b" * 32
C = "c" * 32
MISSING = "0" * 32
INVALID = "not-a-trial-id"


class SkillOpsUndoReportContinuity(unittest.TestCase):
    def setUp(self):
        self.fx = self.enterContext(continuity.Fixture())

    def releases(self):
        return self.fx.db.execute("SELECT count(*) FROM releases").fetchone()[0]

    def live_trials(self):
        return [
            row[0]
            for row in self.fx.db.execute(
                "SELECT id FROM trials WHERE status='live' ORDER BY id"
            )
        ]

    # ------------------------------------------------------------------ fixture
    def test_in_memory_fixture_compatible_with_versioned_operate(self):
        listed = self.fx.db.execute("PRAGMA database_list").fetchall()
        self.assertEqual(listed[0][2], "")  # in-memory: no file behind the handle
        self.assertIn("mode=memory", (self.fx.home / "control.db").resolve().as_uri())
        self.assertIn("deploy/conversation/skill_ops.py", continuity.skill_ops.__file__)

        # The real, unmodified operate() reads the fixture policy epoch and undoes
        # through its versioned branch: {"withdrawn": id}.
        plan_id = self.fx.seed_live("bilan", A)
        outcome = self.fx.run_undo(A)
        self.assertEqual(outcome["kind"], "withdrawn")
        self.assertEqual(outcome["result"], {"withdrawn": A})
        after = self.fx.snapshot()
        self.assertEqual(after["states"][A]["status"], "rolled_back")
        self.assertEqual(after["references"], {})
        self.assertIn("rolled_back", after["events"][A])
        self.assertNotEqual(plan_id, None)

    # ------------------------------------------------------------------ positive
    def test_current_withdrawal_reports_references_plan_identity_and_state(self):
        plan_id = self.fx.seed_live("bilan", A)
        self.fx.seed_live("suite", B)
        before = self.fx.snapshot()
        releases_before = self.releases()

        outcome = self.fx.run_undo(A)
        after = self.fx.snapshot()
        report = continuity.continuity_report(
            before, after, requested_id=A, outcome=outcome
        )

        # verdict from the observed state
        self.assertEqual(report["verdict"], continuity.VERDICT_CURRENT)
        self.assertEqual(report["reason"], "WITHDRAWN_OBSERVED")
        self.assertEqual(report["requested_id"], A)
        self.assertEqual(report["claimed_id"], A)

        # comparator of the references before/after the annulation
        delta = continuity.compare_references(before, after)
        self.assertEqual(delta["withdrawn"], {"bilan": A})
        self.assertEqual(delta["unchanged"], {"suite": B})
        self.assertEqual(delta["activated"], {})
        self.assertEqual(delta["replaced"], {})
        self.assertEqual(delta["newly_live"], [])
        self.assertFalse(delta["activation_detected"])
        self.assertEqual(
            {t: e["trial"] for t, e in before["references"].items()},
            {"bilan": A, "suite": B},
        )

        # identity of plan
        self.assertEqual(report["plan_identity"]["before"], plan_id)
        self.assertEqual(report["plan_identity"]["after"], plan_id)
        self.assertTrue(report["plan_identity"]["consistent"])
        self.assertEqual(before["references"]["bilan"]["plan_identity"], plan_id)

        # observed state
        self.assertEqual(report["observed_state"]["before"], "live")
        self.assertEqual(report["observed_state"]["after"], "rolled_back")
        self.assertNotIn("rolled_back", report["observed_state"]["events_before"])
        self.assertIn("rolled_back", report["observed_state"]["events_after"])
        self.assertEqual(after["states"][A]["status"], "rolled_back")

        # the report carries both observations
        self.assertEqual(report["references"]["before"], before)
        self.assertEqual(report["references"]["after"], after)

        # no real activation: only the withdrawal, nothing new went live
        self.assertFalse(report["activation"]["detected"])
        self.assertEqual(self.releases(), releases_before - 1)
        self.assertEqual(self.live_trials(), [B])

    # ------------------------------------------------------- negative: other id
    def test_undo_of_another_identity_is_not_a_current_cancellation(self):
        plan_a = self.fx.seed_live("bilan", A)
        self.fx.seed_live("suite", B)
        before = self.fx.snapshot()
        outcome = self.fx.run_undo(B)  # a real withdrawal, but of another identity
        after = self.fx.snapshot()

        report = continuity.continuity_report(
            before, after, requested_id=B, claimed_id=A, outcome=outcome
        )
        self.assertEqual(report["verdict"], continuity.VERDICT_NOT_CURRENT)
        self.assertEqual(report["reason"], "ANOTHER_IDENTITY")
        # observed state: the claimed identity was not cancelled
        self.assertEqual(after["references"]["bilan"]["trial"], A)
        self.assertEqual(after["states"][A]["status"], "live")
        self.assertEqual(report["plan_identity"]["after"], plan_a)
        self.assertTrue(report["plan_identity"]["consistent"])

        # claiming A while the executed undo was B is refused the same way
        swapped = continuity.continuity_report(
            before, after, requested_id=A, outcome=outcome
        )
        self.assertEqual(swapped["verdict"], continuity.VERDICT_NOT_CURRENT)
        self.assertEqual(swapped["reason"], "ANOTHER_IDENTITY")

        # only B was withdrawn, and nothing was activated
        self.assertEqual(
            continuity.compare_references(before, after)["withdrawn"], {"suite": B}
        )
        self.assertFalse(report["activation"]["detected"])
        self.assertEqual(self.live_trials(), [A])

    # --------------------------------------------------- negative: indeterminate
    def test_missing_observation_is_indeterminate(self):
        self.fx.seed_live("bilan", A)
        before = self.fx.snapshot()
        outcome = self.fx.run_undo(A)

        no_after = continuity.continuity_report(
            before, None, requested_id=A, outcome=outcome
        )
        self.assertEqual(no_after["verdict"], continuity.VERDICT_UNKNOWN)
        self.assertEqual(no_after["reason"], "STATE_NOT_OBSERVED")
        self.assertIsNone(no_after["references"]["after"])
        self.assertIsNone(no_after["plan_identity"]["after"])
        self.assertIsNone(continuity.compare_references(before, None))
        self.assertIsNone(continuity.compare_references(None, before))

        # a later observation that lost the subject is indeterminate as well
        hollow = {"references": {}, "states": {}, "events": {}}
        lost = continuity.continuity_report(
            before, hollow, requested_id=A, outcome=outcome
        )
        self.assertEqual(lost["verdict"], continuity.VERDICT_UNKNOWN)
        self.assertEqual(lost["reason"], "SUBJECT_STATE_MISSING")

    def test_orphan_reference_state_is_indeterminate(self):
        self.fx.seed_live("bilan", A)
        with self.fx.db:  # registry inconsistent: a release without its trial
            self.fx.db.execute("DELETE FROM trials WHERE id=?", (A,))
        before = self.fx.snapshot()
        outcome = self.fx.run_undo(A)
        after = self.fx.snapshot()

        self.assertEqual(before["references"]["bilan"]["status"], None)
        self.assertEqual(outcome["kind"], "refused")
        self.assertEqual(outcome["message"], "Essai inconnu")
        report = continuity.continuity_report(
            before, after, requested_id=A, outcome=outcome
        )
        self.assertEqual(report["verdict"], continuity.VERDICT_UNKNOWN)
        self.assertEqual(report["reason"], "REFERENCE_STATE_INDETERMINATE")

    def test_plan_identity_mismatch_is_indeterminate(self):
        plan_id = self.fx.seed_live("bilan", A)
        before = self.fx.snapshot()
        tampered = {
            "target": "bilan",
            "blocks": list(continuity.runtime.TARGETS["bilan"]),
            "verb": "Documenter",
        }
        with self.fx.db:
            self.fx.db.execute(
                "UPDATE trials SET plan=? WHERE id=?",
                (continuity.runtime.encode(tampered), A),
            )
        outcome = self.fx.run_undo(A)
        after = self.fx.snapshot()

        # operate does not verify plans on undo, so the answer alone would pass
        self.assertEqual(outcome["kind"], "withdrawn")
        report = continuity.continuity_report(
            before, after, requested_id=A, outcome=outcome
        )
        self.assertEqual(report["verdict"], continuity.VERDICT_UNKNOWN)
        self.assertEqual(report["reason"], "PLAN_IDENTITY_MISMATCH")
        self.assertNotEqual(report["plan_identity"]["after"], plan_id)
        self.assertFalse(report["plan_identity"]["consistent"])

    # ----------------------------------------------------- negative: historical
    def test_historical_proof_is_not_a_current_cancellation(self):
        self.fx.seed_live("bilan", A)
        self.fx.run_undo(A)  # the real withdrawal
        before = self.fx.snapshot()  # already rolled_back and unreferenced
        outcome = self.fx.run_undo(A)  # operate still answers the withdrawal
        after = self.fx.snapshot()

        self.assertEqual(outcome["kind"], "withdrawn")
        self.assertEqual(outcome["result"], {"withdrawn": A})
        report = continuity.continuity_report(
            before, after, requested_id=A, outcome=outcome
        )
        self.assertEqual(report["verdict"], continuity.VERDICT_NOT_CURRENT)
        self.assertEqual(report["reason"], "HISTORICAL_WITHDRAWAL")
        self.assertEqual(report["observed_state"]["before"], "rolled_back")
        self.assertEqual(report["observed_state"]["after"], "rolled_back")

        # nothing changed between the two observations
        delta = continuity.compare_references(before, after)
        self.assertEqual(delta["withdrawn"], {})
        self.assertEqual(delta["unchanged"], {})
        self.assertFalse(delta["activation_detected"])
        self.assertFalse(report["activation"]["detected"])
        self.assertEqual(before, after)

    # ---------------------------------------------------------- negative: refusals
    def test_unknown_identity_refusal_is_not_a_current_cancellation(self):
        self.fx.seed_live("bilan", A)
        before = self.fx.snapshot()
        outcome = self.fx.run_undo(MISSING)
        after = self.fx.snapshot()

        self.assertEqual(outcome["kind"], "refused")
        self.assertEqual(outcome["message"], "Essai inconnu")
        report = continuity.continuity_report(
            before, after, requested_id=MISSING, outcome=outcome
        )
        self.assertEqual(report["verdict"], continuity.VERDICT_NOT_CURRENT)
        self.assertEqual(report["reason"], "SUBJECT_NOT_OBSERVED")
        self.assertEqual(before, after)
        self.assertFalse(report["activation"]["detected"])

    def test_invalid_identifier_never_touches_the_registry(self):
        self.fx.seed_live("bilan", A)
        before = self.fx.snapshot()
        outcome = self.fx.run_undo(INVALID)
        after = self.fx.snapshot()

        self.assertEqual(outcome["kind"], "invalid_id")
        self.assertEqual(outcome["message"], "Identifiant invalide")
        report = continuity.continuity_report(
            before, after, requested_id=INVALID, outcome=outcome
        )
        self.assertEqual(report["verdict"], continuity.VERDICT_NOT_CURRENT)
        self.assertEqual(report["reason"], "SUBJECT_NOT_OBSERVED")
        self.assertEqual(before, after)

        # a falsy identifier must not reach operate's read-only check() branch
        empty = self.fx.run_undo("")
        self.assertEqual(empty["kind"], "invalid_id")
        self.assertEqual(self.releases(), 1)
        self.assertEqual(self.live_trials(), [A])

    def test_non_live_trial_refusal_is_not_a_current_cancellation(self):
        self.fx.seed_live("bilan", A)
        with self.fx.db:  # queued, never promoted: undo must refuse it
            continuity.workshop.request(
                self.fx.db, self.fx.epoch, {"id": B, "target": "suite", "auto": False}
            )
        before = self.fx.snapshot()
        outcome = self.fx.run_undo(B)
        after = self.fx.snapshot()

        self.assertEqual(outcome["kind"], "refused")
        self.assertEqual(outcome["message"], "Version inactive")
        report = continuity.continuity_report(
            before, after, requested_id=B, outcome=outcome
        )
        self.assertEqual(report["verdict"], continuity.VERDICT_NOT_CURRENT)
        self.assertEqual(report["reason"], "SUBJECT_NOT_ACTIVE")
        self.assertEqual(report["observed_state"]["before"], "queued")
        self.assertEqual(before, after)

    # ------------------------------------------------------------- activation guard
    def test_activation_in_the_observation_disqualifies_the_verdict(self):
        plan_id = self.fx.seed_live("bilan", A)
        before = self.fx.snapshot()
        outcome = self.fx.run_undo(A)
        after = self.fx.snapshot()

        # Synthetic observation only (data, no operation): another plan took a
        # reference while A was withdrawn. The real fixture stays untouched.
        activated = {
            "references": dict(
                after["references"],
                preuves={
                    "trial": C,
                    "epoch": 1,
                    "plan_identity": "e" * 64,
                    "status": "live",
                },
            ),
            "states": dict(
                after["states"],
                **{
                    C: {
                        "epoch": 1,
                        "target": "preuves",
                        "status": "live",
                        "plan_identity": "e" * 64,
                    }
                },
            ),
            "events": dict(after["events"], **{C: ["queued", "live"]}),
        }
        delta = continuity.compare_references(before, activated)
        self.assertEqual(delta["activated"], {"preuves": C})
        self.assertTrue(delta["activation_detected"])

        report = continuity.continuity_report(
            before, activated, requested_id=A, outcome=outcome
        )
        self.assertEqual(report["verdict"], continuity.VERDICT_NOT_CURRENT)
        self.assertEqual(report["reason"], "ACTIVATION_DETECTED")
        self.assertTrue(report["activation"]["detected"])

        # and the real fixture never activated anything: no release, no live trial
        self.assertEqual(self.releases(), 0)
        self.assertEqual(self.live_trials(), [])
        # the plan identity of A itself is unchanged: only the foreign reference
        # disqualifies the verdict
        self.assertEqual(report["plan_identity"]["before"], plan_id)
        self.assertTrue(report["plan_identity"]["consistent"])


if __name__ == "__main__":
    unittest.main()
