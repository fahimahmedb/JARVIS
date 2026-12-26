from __future__ import annotations

import copy
import json
import smtplib
import socket
import unittest
import urllib.request
from unittest.mock import patch

from employment_project_advice import build_employment_project_advice


AS_OF = "2027-02-01"


def source(**changes):
    value = {
        "reference": "synthetic-employer-bulletin-001",
        "access": "granted",
        "provenance_verified": True,
        "revision": 4,
        "latest_revision": 4,
    }
    value.update(changes)
    return value


def opportunity(opportunity_id="opp-a", **changes):
    value = {
        "id": opportunity_id,
        "title": f"Synthetic analyst {opportunity_id}",
        "deadline": "2027-02-10",
        "source": source(),
        "eligibility": [
            {"criterion": "right_to_work", "status": "met"},
            {"criterion": "python", "status": "met"},
        ],
    }
    value.update(changes)
    return value


def criteria(required=None, preferred=None):
    return {
        "required": ["right_to_work"] if required is None else required,
        "preferred": ["python"] if preferred is None else preferred,
    }


def advise(items, *, criterion_definitions=None, as_of=AS_OF):
    return build_employment_project_advice(
        as_of=as_of,
        criteria=criteria() if criterion_definitions is None else criterion_definitions,
        opportunities=items,
    )


class EmploymentProjectAdviceTests(unittest.TestCase):
    def test_nominal_rank_and_local_unsent_draft(self):
        result = advise([opportunity()])

        self.assertEqual(result["qualification"], "DEV_CANDIDATE_ONLY")
        self.assertEqual(result["ranking"], [{
            "rank": 1,
            "opportunity_id": "opp-a",
            "deadline": "2027-02-10",
            "explicit_preference_score": 1,
        }])
        self.assertEqual(result["opportunities"][0]["eligibility"], "ELIGIBLE")
        self.assertEqual(result["missing_facts"], [])
        self.assertEqual(len(result["drafts"]), 1)
        draft = result["drafts"][0]
        self.assertEqual(draft["status"], "DRAFT_ONLY")
        self.assertFalse(draft["sent"])
        self.assertEqual(draft["submission_status"], "NOT_ATTEMPTED")
        self.assertEqual(draft["external_communication"], "NONE")
        self.assertEqual(draft["do_not_claim"], [])
        self.assertIn("has not been sent or submitted", draft["text"])
        self.assertEqual(result["external_effects"], {
            "network_calls": 0,
            "messages_sent": 0,
            "applications_submitted": 0,
            "drafts_sent": False,
        })

    def test_competing_deadlines_are_disclosed_and_arbitration_is_local(self):
        first = opportunity("opp-a", eligibility=[
            {"criterion": "right_to_work", "status": "met"},
            {"criterion": "python", "status": "unknown"},
        ])
        second = opportunity("opp-b")
        result = advise([first, second])

        self.assertEqual([row["opportunity_id"] for row in result["ranking"]], ["opp-b", "opp-a"])
        self.assertEqual(result["deadline_conflicts"], [{
            "deadline": "2027-02-10",
            "opportunity_ids": ["opp-a", "opp-b"],
        }])
        arbitration = result["next_actions"][0]
        self.assertEqual(arbitration["action"], "arbitrate_competing_deadlines")
        self.assertEqual(arbitration["external_effect"], "NONE")
        records = {row["opportunity_id"]: row for row in result["opportunities"]}
        self.assertEqual(records["opp-a"]["competing_opportunity_ids"], ["opp-b"])
        self.assertEqual(records["opp-b"]["competing_opportunity_ids"], ["opp-a"])

    def test_unknown_required_eligibility_is_never_inferred(self):
        item = opportunity(eligibility=[
            {"criterion": "right_to_work", "status": "unknown"},
            {"criterion": "python", "status": "met"},
        ])
        result = advise([item])

        record = result["opportunities"][0]
        self.assertEqual(record["status"], "ELIGIBILITY_UNKNOWN")
        self.assertEqual(record["eligibility"], "UNDETERMINED")
        self.assertEqual(record["missing_required_facts"], ["right_to_work"])
        self.assertEqual(result["ranking"], [])
        self.assertEqual(result["drafts"], [])
        self.assertEqual(result["next_actions"][0]["action"], "confirm_required_eligibility")
        self.assertEqual(result["next_actions"][0]["facts_to_establish"], ["right_to_work"])

    def test_absent_required_fact_is_missing_not_eligible(self):
        item = opportunity(eligibility=[
            {"criterion": "python", "status": "met"},
        ])
        result = advise([item])

        record = result["opportunities"][0]
        self.assertEqual(record["status"], "ELIGIBILITY_UNKNOWN")
        self.assertEqual(record["missing_facts"], ["right_to_work"])
        self.assertIsNone(record["explicit_preference_score"])
        self.assertEqual(result["ranking"], [])

    def test_explicit_unmet_required_fact_is_ineligible(self):
        item = opportunity(eligibility=[
            {"criterion": "right_to_work", "status": "unmet"},
            {"criterion": "python", "status": "met"},
        ])
        result = advise([item])

        record = result["opportunities"][0]
        self.assertEqual(record["status"], "INELIGIBLE")
        self.assertEqual(record["eligibility"], "INELIGIBLE")
        self.assertEqual(record["unmet_required_facts"], ["right_to_work"])
        self.assertEqual(record["missing_facts"], [])
        self.assertEqual(result["drafts"], [])

    def test_contradictory_facts_block_ranking_and_are_not_resolved_by_order(self):
        item = opportunity(eligibility=[
            {"criterion": "right_to_work", "status": "met"},
            {"criterion": "python", "status": "met"},
            {"criterion": "right_to_work", "status": "unmet"},
        ])
        result = advise([item])

        record = result["opportunities"][0]
        self.assertEqual(record["status"], "CONTRADICTION")
        self.assertEqual(record["contradictions"], [{
            "criterion": "right_to_work",
            "observed_statuses": ["met", "unmet"],
        }])
        self.assertEqual(record["eligibility"], "UNDETERMINED")
        self.assertEqual(result["ranking"], [])
        self.assertEqual(result["next_actions"][0]["action"], "resolve_eligibility_contradiction")

    def test_stale_source_blocks_otherwise_eligible_opportunity(self):
        item = opportunity(source=source(revision=3, latest_revision=4))
        result = advise([item])

        record = result["opportunities"][0]
        self.assertEqual(record["status"], "SOURCE_STALE")
        self.assertEqual(record["source_issues"], ["SOURCE_STALE"])
        self.assertEqual(record["eligibility"], "UNDETERMINED")
        self.assertEqual(record["missing_required_facts"], ["right_to_work"])
        self.assertEqual(result["ranking"], [])
        self.assertEqual(result["drafts"], [])

    def test_denied_source_blocks_and_cannot_create_draft(self):
        item = opportunity(source=source(access="denied"))
        result = advise([item])

        record = result["opportunities"][0]
        self.assertEqual(record["status"], "SOURCE_DENIED")
        self.assertEqual(record["source_issues"], ["SOURCE_DENIED"])
        self.assertEqual(result["next_actions"][0]["action"], "record_an_authorized_source")
        self.assertEqual(result["next_actions"][0]["external_effect"], "NONE")
        self.assertEqual(result["drafts"], [])

    def test_unverified_provenance_blocks_even_with_current_source(self):
        item = opportunity(source=source(provenance_verified=False))
        result = advise([item])

        self.assertEqual(result["opportunities"][0]["status"], "PROVENANCE_UNVERIFIED")
        self.assertEqual(result["ranking"], [])
        self.assertEqual(result["drafts"], [])

    def test_source_revision_ahead_of_latest_is_a_contradiction(self):
        item = opportunity(source=source(revision=5, latest_revision=4))
        result = advise([item])

        self.assertEqual(result["opportunities"][0]["status"], "SOURCE_REVISION_CONTRADICTION")
        self.assertEqual(result["ranking"], [])

    def test_past_deadline_is_not_ranked(self):
        item = opportunity(deadline="2027-01-31")
        result = advise([item])

        record = result["opportunities"][0]
        self.assertEqual(record["status"], "DEADLINE_PASSED")
        self.assertEqual(record["eligibility"], "ELIGIBLE")
        self.assertEqual(result["ranking"], [])
        self.assertEqual(result["next_actions"][0]["action"], "review_past_deadline")

    def test_unknown_optional_fact_is_disclosed_and_omitted_from_claims(self):
        item = opportunity(eligibility=[
            {"criterion": "right_to_work", "status": "met"},
            {"criterion": "python", "status": "unknown"},
        ])
        result = advise([item])

        self.assertEqual(len(result["ranking"]), 1)
        record = result["opportunities"][0]
        self.assertEqual(record["missing_facts"], ["python"])
        self.assertEqual(record["missing_required_facts"], [])
        draft = result["drafts"][0]
        self.assertEqual(draft["claims"], [{"criterion": "right_to_work", "status": "met"}])
        self.assertEqual(draft["do_not_claim"], [{"criterion": "python", "status": "unknown"}])
        self.assertIn("Unconfirmed facts not claimed: python", draft["text"])

    def test_duplicate_identical_fact_is_idempotent_and_input_is_not_mutated(self):
        item = opportunity(eligibility=[
            {"criterion": "right_to_work", "status": "met"},
            {"criterion": "right_to_work", "status": "met"},
            {"criterion": "python", "status": "met"},
        ])
        definitions = criteria()
        original = copy.deepcopy(item)
        original_definitions = copy.deepcopy(definitions)

        result = build_employment_project_advice(
            as_of=AS_OF, criteria=definitions, opportunities=[item]
        )

        self.assertEqual(item, original)
        self.assertEqual(definitions, original_definitions)
        self.assertEqual(result["opportunities"][0]["contradictions"], [])
        self.assertEqual(len(result["ranking"]), 1)

    def test_action_deadline_order_is_not_hidden_by_preference_rank(self):
        earlier = opportunity("earlier", deadline="2027-02-03", eligibility=[
            {"criterion": "right_to_work", "status": "met"},
            {"criterion": "python", "status": "unknown"},
        ])
        later_higher_score = opportunity("later", deadline="2027-02-20")
        result = advise([later_higher_score, earlier])

        self.assertEqual([row["opportunity_id"] for row in result["ranking"]], ["later", "earlier"])
        review_actions = [
            action for action in result["next_actions"] if action["action"] == "review_local_draft"
        ]
        self.assertEqual(
            [action["opportunity_id"] for action in review_actions], ["earlier", "later"]
        )

    def test_no_network_or_send_under_blocked_monkeypatch(self):
        with (
            patch.object(socket, "create_connection", side_effect=AssertionError("network forbidden")),
            patch.object(smtplib, "SMTP", side_effect=AssertionError("email forbidden")),
            patch.object(urllib.request, "urlopen", side_effect=AssertionError("HTTP forbidden")),
        ):
            result = advise([opportunity()])

        self.assertEqual(result["external_effects"]["network_calls"], 0)
        self.assertEqual(result["external_effects"]["messages_sent"], 0)
        self.assertFalse(result["drafts"][0]["sent"])

    def test_output_is_repeatable_and_json_serializable(self):
        first = advise([opportunity()])
        second = advise([opportunity()])

        self.assertEqual(first, second)
        encoded = json.dumps(first, sort_keys=True, ensure_ascii=False)
        self.assertIn('"drafts_sent": false', encoded)

    def test_malformed_status_and_undeclared_criterion_are_rejected(self):
        bad_status = opportunity(eligibility=[
            {"criterion": "right_to_work", "status": "probably"},
        ])
        undeclared = opportunity(eligibility=[
            {"criterion": "undocumented_criterion", "status": "met"},
        ])
        for item in (bad_status, undeclared):
            with self.subTest(item=item["eligibility"][0]["criterion"]):
                with self.assertRaises(ValueError):
                    advise([item])

    def test_contact_channels_and_other_unbounded_fields_are_rejected(self):
        item = opportunity()
        item["candidate_email"] = "synthetic-not-allowed@example.invalid"

        with self.assertRaisesRegex(ValueError, "unsupported fields"):
            advise([item])

    def test_conflicting_criteria_and_duplicate_ids_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "both required and preferred"):
            advise([], criterion_definitions={
                "required": ["right_to_work"],
                "preferred": ["right_to_work"],
            })
        with self.assertRaisesRegex(ValueError, "duplicate opportunity id"):
            advise([opportunity("same"), opportunity("same")])

    def test_empty_required_criteria_cannot_create_vacuous_eligibility(self):
        with self.assertRaisesRegex(ValueError, "at least one"):
            advise([], criterion_definitions={"required": [], "preferred": ["python"]})


if __name__ == "__main__":
    unittest.main()
