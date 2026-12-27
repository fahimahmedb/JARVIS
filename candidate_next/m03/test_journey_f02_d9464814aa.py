"""F02 journey tests — real pair wiring, refusal gates, duplicate proof.

Every fixture obeys the real strict schemas: proposals carry exactly
schema_version/intents/receipt, intents carry exactly
intent_id/intent/source/revision/right/evidence_needs/actual_effect, and the
envelope carries exactly schema_version/allowed_intents/
minimal_evidence_needs/sources/current_rights.  No mocks of the two domain
modules: the validator and the runner run for real and a call-recording extra
handler proves when nothing executed.
"""

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "m02"))

from journey_f02_d9464814aa import (
    OUTCOME_PLANNED,
    OUTCOME_RAN,
    OUTCOME_REFUSED_TASK,
    OUTCOME_REFUSED_VALIDATION,
    OUTCOME_RUNNER_ERROR,
    F02Journey,
    intent_to_task,
    plan_tasks,
    run_journey,
    run_journey_real,
)
from structured_intent_schema import SCHEMA_VERSION, validate_structured_intent
from v27_non_ai_automation_runner import (
    STATUS_EXECUTED,
    STATUS_REJECTED,
    STATUS_SKIPPED,
    validate_task,
)


def make_intent(intent_id, handler, source="user-cli", revision="rev-7",
                evidence_needs=(), actual_effect="none"):
    return {
        "intent_id": intent_id,
        "intent": handler,
        "source": source,
        "revision": revision,
        "right": "right-" + intent_id,
        "evidence_needs": list(evidence_needs),
        "actual_effect": actual_effect,
    }


def make_envelope(intents, revisions=("rev-7",), right_status="active",
                  minimal_needs=None):
    return {
        "schema_version": SCHEMA_VERSION,
        "allowed_intents": [
            {"intent_id": i["intent_id"], "intent": i["intent"],
             "source": i["source"], "revision": i["revision"],
             "right": i["right"]}
            for i in intents
        ],
        "minimal_evidence_needs": {
            i["intent_id"]: list((minimal_needs or {}).get(i["intent_id"], []))
            for i in intents
        },
        "sources": {i["source"]: list(revisions) for i in intents},
        "current_rights": {
            i["right"]: {"intent": i["intent"], "source": i["source"],
                         "revision": i["revision"], "status": right_status}
            for i in intents
        },
    }


def make_proposal(intents, schema_version=SCHEMA_VERSION):
    return {
        "schema_version": schema_version,
        "intents": list(intents),
        "receipt": {"submitted_by": "user", "channel": "cli"},
    }


class Recorder:
    """Extra handler that records every real dispatch attempt."""

    def __init__(self):
        self.calls = []

    def handler(self, payload):
        self.calls.append(dict(payload))
        return {"ok": True, "seen": dict(payload)}

    @property
    def count(self):
        return len(self.calls)


class JourneyTestCase(unittest.TestCase):
    def make_journey(self):
        self.recorder = Recorder()
        return F02Journey(extra_handlers={"record_event": (self.recorder.handler, 1)})


class TestNominalJourney(JourneyTestCase):
    """Real pair: schema validator -> adapter -> automation runner."""

    def setUp(self):
        self.journey = self.make_journey()
        self.intent = make_intent("ord-1", "record_event")
        self.proposal = make_proposal([self.intent])
        self.envelope = make_envelope([self.intent])

    def test_validator_accepts_wellformed_pair(self):
        result = validate_structured_intent(self.proposal, self.envelope)
        self.assertTrue(result.accepted)
        self.assertEqual(result.intent_count, 1)
        self.assertEqual(result.errors, ())

    def test_adapter_maps_intent_to_task_traceably(self):
        task = intent_to_task(self.intent, {"ord-1": {"msg": "hi"}})
        self.assertEqual(task, {"handler": "record_event",
                                "idempotency_key": "ord-1",
                                "payload": {"msg": "hi"}})
        validated, code = validate_task(task)
        self.assertIsNone(code)
        self.assertEqual(validated["handler"], "record_event")
        self.assertEqual(validated["idempotency_key"], "ord-1")

    def test_end_to_end_real_output_built_in_handler(self):
        # Builtin dedupe_ids runs for real; the assertion is on the final
        # user-visible output computed by the runner, not a mock.
        intent = make_intent("ord-9", "dedupe_ids")
        out = run_journey_real(
            make_proposal([intent]), make_envelope([intent]),
            payloads={"ord-9": {"ids": ["a", "b", "a"]}})
        self.assertEqual(out["outcome"], OUTCOME_RAN)
        self.assertTrue(out["succeeded"])
        report = out["report"]
        self.assertIsNotNone(report)
        self.assertEqual(report["counts"][STATUS_EXECUTED], 1)
        self.assertEqual(report["results"][0]["handler"], "dedupe_ids")
        self.assertEqual(report["results"][0]["idempotency_key"], "ord-9")
        self.assertEqual(report["results"][0]["result"],
                         {"unique_ids": ["a", "b"], "duplicates_removed": 1})
        self.assertEqual(report["ai_calls_avoided"], 1)

    def test_dry_run_plans_without_executing_then_executes_once(self):
        out = self.journey.dry_run(self.proposal, self.envelope,
                                   payloads={"ord-1": {"msg": "plan"}})
        self.assertEqual(out["outcome"], OUTCOME_PLANNED)
        self.assertTrue(out["succeeded"])
        report = out["report"]
        self.assertIsNotNone(report)
        self.assertEqual(report["counts"][STATUS_EXECUTED], 0)
        self.assertEqual(report["counts"][STATUS_SKIPPED], 0)
        self.assertEqual(report["results"][0]["status"], "dry_run_planned")
        self.assertEqual(self.recorder.count, 0)
        self.assertEqual(self.journey.runner.completed_keys, {})
        # A dry run must not poison the ledger: the real submit still runs.
        out2 = self.journey.submit(self.proposal, self.envelope,
                                   payloads={"ord-1": {"msg": "plan"}})
        self.assertEqual(out2["report"]["counts"][STATUS_EXECUTED], 1)
        self.assertEqual(self.recorder.count, 1)
        self.assertEqual(self.recorder.calls, [{"msg": "plan"}])

    def test_validation_evidence_is_carried_in_outcome(self):
        out = self.journey.submit(self.proposal, self.envelope)
        self.assertTrue(out["accepted"])
        self.assertIs(out["validation"].accepted, True)
        self.assertEqual(out["validation"].intent_count, 1)
        self.assertEqual(len(out["tasks"]), 1)


class TestValidationGate(JourneyTestCase):
    """A validation refusal means the runner is never touched at all."""

    def setUp(self):
        self.journey = self.make_journey()
        self.intent = make_intent("ord-1", "record_event")
        self.proposal = make_proposal([self.intent])
        self.envelope = make_envelope([self.intent])

    def assert_refused_before_runner(self, out):
        self.assertEqual(out["outcome"], OUTCOME_REFUSED_VALIDATION)
        self.assertFalse(out["succeeded"])
        self.assertIsNone(out["report"])
        self.assertEqual(out["tasks"], [])
        self.assertEqual(out["refusal"], "VALIDATION_REFUSED")
        self.assertEqual(self.recorder.count, 0)
        self.assertEqual(self.journey.runner.completed_keys, {})

    def test_dry_run_refused_after_validation_refusal(self):
        broken = make_envelope([self.intent])
        broken["current_rights"]["right-ord-1"]["status"] = "revoked"
        out = self.journey.dry_run(self.proposal, broken)
        self.assertIn("RIGHT_REVOKED", out["validation"].error_codes)
        self.assert_refused_before_runner(out)

    def test_submit_refused_after_validation_refusal(self):
        broken = make_envelope([self.intent])
        broken["current_rights"]["right-ord-1"]["status"] = "revoked"
        out = self.journey.submit(self.proposal, broken)
        self.assert_refused_before_runner(out)

    def test_wrapper_run_journey_refused_after_validation_refusal(self):
        # Direct regression for the reported anomaly: the old code re-ran
        # tasks through validate_task and dry-ran despite the refusal.
        out = run_journey(self.proposal, "not-an-envelope",
                          journey=self.journey)
        self.assertIn("MALFORMED_ENVELOPE", out["validation"].error_codes)
        self.assert_refused_before_runner(out)

    def test_wrapper_run_journey_real_refused_after_validation_refusal(self):
        out = run_journey_real("not-a-proposal", self.envelope,
                               journey=self.journey)
        self.assertIn("MALFORMED_PROPOSAL", out["validation"].error_codes)
        self.assert_refused_before_runner(out)

    def test_ungranted_intent_refused(self):
        other = make_intent("ord-x", "record_event")
        out = self.journey.submit(make_proposal([other]), self.envelope)
        self.assertIn("INTENT_OUTSIDE_GRANT", out["validation"].error_codes)
        self.assert_refused_before_runner(out)

    def test_stale_revision_refused(self):
        stale = make_intent("ord-1", "record_event", revision="rev-6")
        out = self.journey.submit(make_proposal([stale]),
                                  make_envelope([self.intent]))
        self.assertIn("UNKNOWN_REVISION", out["validation"].error_codes)
        self.assert_refused_before_runner(out)

    def test_unsupported_actual_effect_refused(self):
        greedy = make_intent("ord-1", "record_event",
                             actual_effect="deletes_prod")
        out = self.journey.submit(make_proposal([greedy]),
                                  make_envelope([greedy]))
        self.assertIn("UNSUPPORTED_ACTUAL_EFFECT",
                      out["validation"].error_codes)
        self.assert_refused_before_runner(out)

    def test_missing_minimal_evidence_need_refused(self):
        envelope = make_envelope([self.intent],
                                 minimal_needs={"ord-1": ["audit-log"]})
        out = self.journey.submit(self.proposal, envelope)
        self.assertIn("MINIMAL_EVIDENCE_NEED_MISSING",
                      out["validation"].error_codes)
        self.assert_refused_before_runner(out)


class TestMalformedAndEmptyInputs(JourneyTestCase):
    """Malformed, empty or unsupported input never implies success."""

    def setUp(self):
        self.journey = self.make_journey()

    def assert_never_succeeded(self, out):
        self.assertFalse(out["succeeded"])
        self.assertIsNone(out["report"])
        self.assertEqual(self.recorder.count, 0)
        self.assertEqual(self.journey.runner.completed_keys, {})

    def test_empty_intent_list_refused(self):
        proposal = make_proposal([])
        envelope = make_envelope([make_intent("placeholder", "record_event")])
        out = self.journey.submit(proposal, envelope)
        self.assertIn("EMPTY_INTENT_LIST", out["validation"].error_codes)
        self.assert_never_succeeded(out)

    def test_non_dict_proposal_refused(self):
        envelope = make_envelope([make_intent("ord-1", "record_event")])
        for bad in ("not-a-dict", None, 42, ["intents"]):
            out = self.journey.submit(bad, envelope)
            self.assertIn("MALFORMED_PROPOSAL", out["validation"].error_codes)
            self.assert_never_succeeded(out)

    def test_unsupported_schema_version_refused(self):
        intent = make_intent("ord-1", "record_event")
        proposal = make_proposal([intent], schema_version="intent-v0-draft")
        out = self.journey.submit(proposal, make_envelope([intent]))
        self.assertIn("UNSUPPORTED_SCHEMA_VERSION",
                      out["validation"].error_codes)
        self.assert_never_succeeded(out)

    def test_schema_valid_but_invalid_runner_key_refuses_whole_batch(self):
        # "bad key" passes the schema's text check but the runner's key
        # syntax; the batch is refused before the runner ever runs.
        intent = make_intent("bad key", "record_event")
        out = self.journey.submit(make_proposal([intent]),
                                  make_envelope([intent]))
        self.assertEqual(out["outcome"], OUTCOME_REFUSED_TASK)
        self.assertEqual(out["refusal"], "KEY_SHELL_LIKE")
        self.assertIsNone(out["report"])
        self.assertEqual(self.recorder.count, 0)

    def test_shell_like_payload_refuses_batch_without_partial_success(self):
        good = make_intent("ord-1", "record_event")
        bad = make_intent("ord-2", "record_event")
        out = self.journey.submit(
            make_proposal([good, bad]), make_envelope([good, bad]),
            payloads={"ord-2": {"cmd": "ls; rm -rf /"}})
        self.assertEqual(out["outcome"], OUTCOME_REFUSED_TASK)
        self.assertEqual(out["refusal"], "PAYLOAD_SHELL_LIKE")
        self.assertIsNone(out["report"])
        self.assertEqual(self.recorder.count, 0)
        # The schema-valid first order must not have executed either.
        self.assertEqual(self.journey.runner.completed_keys, {})

    def test_invalid_payload_shapes_refused(self):
        intent = make_intent("ord-1", "record_event")
        proposal = make_proposal([intent])
        envelope = make_envelope([intent])
        out = self.journey.submit(proposal, envelope, payloads="nope")
        self.assertEqual(out["refusal"], "PAYLOADS_INVALID")
        self.assert_never_succeeded(out)
        out = self.journey.submit(proposal, envelope,
                                  payloads={"ord-1": [1, 2]})
        self.assertEqual(out["refusal"], "PAYLOAD_INVALID")
        self.assert_never_succeeded(out)

    def test_payload_bound_to_unknown_intent_refused(self):
        intent = make_intent("ord-1", "record_event")
        out = self.journey.submit(make_proposal([intent]),
                                  make_envelope([intent]),
                                  payloads={"ord-ghost": {"msg": "x"}})
        self.assertEqual(out["refusal"], "PAYLOADS_UNBOUND_KEY")
        self.assert_never_succeeded(out)

    def test_unknown_handler_refused_before_dispatch(self):
        # Schema-granted but outside the runner allowlist: refused whole.
        intent = make_intent("ord-1", "launch_missiles")
        out = self.journey.submit(make_proposal([intent]),
                                  make_envelope([intent]))
        self.assertEqual(out["outcome"], OUTCOME_REFUSED_TASK)
        self.assertEqual(out["refusal"], "HANDLER_UNKNOWN")
        self.assertIsNone(out["report"])
        self.assertEqual(self.recorder.count, 0)

    def test_stop_active_refuses_without_executing(self):
        intent = make_intent("ord-1", "record_event")
        self.journey.runner.request_stop()
        out = self.journey.submit(make_proposal([intent]),
                                  make_envelope([intent]))
        self.assertEqual(out["outcome"], OUTCOME_RUNNER_ERROR)
        self.assertEqual(out["refusal"], "STOP_ACTIVE")
        self.assert_never_succeeded(out)


class TestDuplicateOrders(JourneyTestCase):
    """Duplicate orders are refused, with exact ledger-level proof."""

    def setUp(self):
        self.journey = self.make_journey()
        self.intent = make_intent("dup-1", "record_event")
        self.proposal = make_proposal([self.intent])
        self.envelope = make_envelope([self.intent])
        self.payloads = {"dup-1": {"msg": "once"}}

    def test_duplicate_intent_in_proposal_refused_by_schema(self):
        out = self.journey.submit(make_proposal([self.intent, self.intent]),
                                  self.envelope)
        self.assertIn("DUPLICATE_INTENT", out["validation"].error_codes)
        self.assertFalse(out["accepted"])
        self.assertEqual(out["outcome"], OUTCOME_REFUSED_VALIDATION)
        self.assertIsNone(out["report"])
        self.assertEqual(self.recorder.count, 0)

    def test_replayed_order_skipped_not_executed_twice(self):
        first = self.journey.submit(self.proposal, self.envelope,
                                    self.payloads)
        self.assertEqual(first["outcome"], OUTCOME_RAN)
        self.assertTrue(first["succeeded"])
        first_report = first["report"]
        self.assertIsNotNone(first_report)
        self.assertEqual(len(first_report["results"]), 1)
        self.assertEqual(first_report["counts"][STATUS_EXECUTED], 1)
        self.assertEqual(first_report["counts"][STATUS_SKIPPED], 0)
        self.assertEqual(self.recorder.count, 1)

        second = self.journey.submit(self.proposal, self.envelope,
                                     self.payloads)
        second_report = second["report"]
        self.assertIsNotNone(second_report)
        self.assertEqual(len(second_report["results"]), 1)
        self.assertEqual(second_report["counts"][STATUS_EXECUTED], 0)
        self.assertEqual(second_report["counts"][STATUS_SKIPPED], 1)
        self.assertEqual(second_report["results"][0]["status"],
                         "skipped_duplicate")
        self.assertEqual(second_report["results"][0]["error"], None)
        self.assertEqual(second_report["ai_calls_avoided"], 0)
        self.assertEqual(self.recorder.count, 1)
        self.assertTrue(second["succeeded"])

    def test_completed_key_reused_with_different_payload_refused(self):
        first = self.journey.submit(self.proposal, self.envelope,
                                    self.payloads)
        self.assertEqual(first["report"]["counts"][STATUS_EXECUTED], 1)
        tampered = self.journey.submit(self.proposal, self.envelope,
                                       {"dup-1": {"msg": "different"}})
        report = tampered["report"]
        self.assertIsNotNone(report)
        self.assertEqual(report["counts"][STATUS_EXECUTED], 0)
        self.assertEqual(report["counts"][STATUS_REJECTED], 1)
        self.assertEqual(report["results"][0]["status"], "rejected")
        self.assertEqual(report["results"][0]["error"], "KEY_CONFLICT")
        self.assertFalse(tampered["succeeded"])
        self.assertEqual(self.recorder.count, 1)

    def test_two_identical_orders_across_separate_submissions(self):
        # Same journey, one submission per user click: exactly one execution.
        a = self.journey.submit(self.proposal, self.envelope, self.payloads)
        b = self.journey.submit(self.proposal, self.envelope, self.payloads)
        total_executed = (a["report"]["counts"][STATUS_EXECUTED]
                          + b["report"]["counts"][STATUS_EXECUTED])
        total_skipped = (a["report"]["counts"][STATUS_SKIPPED]
                         + b["report"]["counts"][STATUS_SKIPPED])
        self.assertEqual(total_executed, 1)
        self.assertEqual(total_skipped, 1)
        self.assertEqual(self.recorder.count, 1)


class TestPlanTasksBoundary(JourneyTestCase):
    """plan_tasks exposes the gate directly and never dispatches."""

    def test_plan_refuses_without_running(self):
        journey = self.make_journey()
        intent = make_intent("ord-1", "record_event")
        result, tasks, refusal = plan_tasks(
            make_proposal([intent]), make_envelope([intent]))
        self.assertTrue(result.accepted)
        self.assertIsNone(refusal)
        self.assertEqual(tasks, [{"handler": "record_event",
                                  "idempotency_key": "ord-1",
                                  "payload": {}}])
        self.assertEqual(self.recorder.count, 0)
        self.assertEqual(journey.runner.completed_keys, {})
        result, tasks, refusal = plan_tasks({"intents": []},
                                            make_envelope([intent]))
        self.assertFalse(result.accepted)
        self.assertEqual(refusal, "VALIDATION_REFUSED")
        self.assertEqual(tasks, [])


if __name__ == "__main__":
    unittest.main()
