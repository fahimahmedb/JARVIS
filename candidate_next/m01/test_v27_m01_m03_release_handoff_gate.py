"""Tests for the V27 M01 x M03 release handoff gate.

Dimensions (nominal, boundary, adversarial; ZERO skipped tests):

* N  nominal   -- real ``release_inventory.build_inventory`` inventory =>
                  ``run_release`` calls the M03 broker exactly once, records the
                  returned broker receipt as ``handoff_receipt`` and PASSES;
                  the record embeds ``release_inventory.build_handoff``
                  (consumer_ack PENDING, no GO, no qualification claim).
* N  nominal   -- operator handoff includes the rollback runbook digest, in the
                  flat and in the nested shape, and it is recorded on the gate.
* X  negative  -- "release passes when M03 broker receipt is missing": FAIL
                  closed with BROKER_RECEIPT_MISSING, never PASS.
* X  negative  -- "stale broker digest is accepted by release gate": FAIL
                  closed with BROKER_DIGEST_STALE (older inventory, older
                  task_id, arbitrary digest), never PASS.
* N  pre-patch -- the pre-patch release path (handoff only, no broker call)
                  fails the gate; the patched path passes it.
* X  negative  -- missing / malformed rollback runbook digest and a tampered
                  inventory hash each fail closed with a stable reason.
* X  adversarial -- typed ``ReleaseHandoffError`` refusals for every
                  structural defect (inventory, operator handoff, task id,
                  unavailable/raising/misbehaving broker, malformed receipt).
* M  boundary  -- uppercase hex digests normalized, empty file list, single
                  stale field, task id bound into the gate hash.
* C  determinism -- identical inputs => identical records and gate_sha256;
                  any content change changes the hash; the record round-trips
                  through canonical JSON with the same hash.

DEV_CANDIDATE_ONLY: local fixtures, no filesystem write, no network, no
subprocess, no clock, no product/native/iPhone qualification claim.
"""
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import release_inventory as ri  # noqa: E402
import v27_m01_m03_release_handoff_gate as gate  # noqa: E402

RUNBOOK_SHA = "b1" * 32
CONTENT = b"v27 release payload"


def sample_inventory(source_version="1.4.0", content=CONTENT):
    """A real inventory built by the read-only release_inventory builder."""
    files = [
        {
            "path": "dist/release.tar",
            "sha256": ri.digest(content),
            "size": len(content),
            "containment": ri.CONTAINMENT_PACKAGE,
            "source_version": source_version,
            "content": content,
        }
    ]
    return ri.build_inventory({"source_version": source_version, "files": files})


def empty_inventory():
    return ri.build_inventory({"source_version": "1.4.0", "files": []})


def sample_handoff(**overrides):
    handoff = {
        "operator": "M01",
        "runbook": "ops/release-rollback.md",
        "rollback_runbook_digest": RUNBOOK_SHA,
    }
    handoff.update(overrides)
    return handoff


def handoff_without(key):
    handoff = sample_handoff()
    handoff.pop(key, None)
    return handoff


class RecordingBroker:
    """Fake M03 operations-document broker: records every request it receives."""

    def __init__(self, *, request_digest=None, response=None, error=None):
        self.calls = []
        self.responses = []
        self._request_digest = request_digest
        self._response = response
        self._error = error

    def __call__(self, request):
        self.calls.append(dict(request))
        if self._error is not None:
            raise self._error
        if self._response is not None:
            self.responses.append(self._response)
            return self._response
        request_digest = self._request_digest or gate.broker_request_digest(request)
        response = {
            "broker": gate.BROKER_NAME,
            "receipt_id": "m03-rcpt-0001",
            "request_digest": request_digest,
            "issued_at": 12.5,
        }
        self.responses.append(response)
        return response


def prepatch_release_record(inventory, operator_handoff, task_id=gate.DEFAULT_TASK_ID):
    """The pre-patch release path: handoff only -- no M03 broker call, no receipt.

    This is exactly the defect the gate closes: the old path emitted a release
    record with no broker receipt, so it can never satisfy the gate.
    """
    return {
        "schema": "jarvis.release_record.prepatch/1",
        "task_id": task_id,
        "handoff": ri.build_handoff(inventory, task_id=task_id),
        "handoff_receipt": None,
    }


class ReleaseHandoffGateNominalTest(unittest.TestCase):
    """Real inventory + real broker + complete operator handoff => PASS."""

    def test_release_inventory_path_calls_m03_broker_and_records_handoff_receipt(self):
        inventory = sample_inventory()
        handoff = sample_handoff()
        broker = RecordingBroker()

        record = gate.run_release(inventory, handoff, broker=broker)

        self.assertEqual(len(broker.calls), 1)
        self.assertEqual(record["verdict"], gate.VERDICT_PASS)
        self.assertTrue(record["passed"])
        self.assertEqual(record["reasons"], [])
        self.assertIsNotNone(record["handoff_receipt"])
        self.assertEqual(record["handoff_receipt"], broker.responses[0])
        self.assertEqual(record["handoff_receipt"]["receipt_id"], "m03-rcpt-0001")
        self.assertEqual(record["handoff_receipt"]["request_digest"],
                         gate.broker_request_digest(record["request"]))
        self.assertEqual(
            record["handoff_receipt_sha256"],
            gate.digest(gate.canonical(record["handoff_receipt"]).encode("utf-8")),
        )

    def test_broker_request_binds_inventory_and_operator_handoff(self):
        inventory = sample_inventory()
        handoff = sample_handoff()
        broker = RecordingBroker()

        record = gate.run_release(inventory, handoff, broker=broker)

        self.assertEqual(broker.calls[0], record["request"])
        self.assertEqual(record["request"]["inventory_sha256"], inventory["inventory_sha256"])
        self.assertEqual(record["inventory_sha256"], inventory["inventory_sha256"])
        self.assertEqual(record["inventory_hash_recomputed"], inventory["inventory_sha256"])
        self.assertEqual(record["operator_handoff_sha256"],
                         gate.operator_handoff_sha256(handoff))
        self.assertEqual(record["request"]["task_id"], gate.DEFAULT_TASK_ID)
        self.assertEqual(record["request"]["broker"], gate.BROKER_NAME)

    def test_operator_handoff_includes_rollback_runbook_digest(self):
        record = gate.run_release(sample_inventory(), sample_handoff(),
                                  broker=RecordingBroker())

        self.assertEqual(record["rollback_runbook_digest"], RUNBOOK_SHA)
        self.assertEqual(record["request"]["rollback_runbook_sha256"], RUNBOOK_SHA)

    def test_nested_rollback_runbook_shape_is_accepted(self):
        handoff = handoff_without("rollback_runbook_digest")
        handoff["rollback_runbook"] = {"path": "ops/rollback.md", "sha256": RUNBOOK_SHA}

        record = gate.run_release(sample_inventory(), handoff, broker=RecordingBroker())

        self.assertEqual(record["verdict"], gate.VERDICT_PASS)
        self.assertEqual(record["rollback_runbook_digest"], RUNBOOK_SHA)

    def test_handoff_embeds_release_inventory_handoff_without_go(self):
        inventory = sample_inventory()
        record = gate.run_release(inventory, sample_handoff(), broker=RecordingBroker())

        handoff = record["handoff"]
        self.assertEqual(handoff["schema"], ri.HANDOFF_SCHEMA)
        self.assertEqual(handoff["consumer_ack"], "PENDING")
        self.assertEqual(handoff["inventory_sha256"], inventory["inventory_sha256"])
        self.assertEqual(handoff["task_id"], gate.DEFAULT_TASK_ID)
        self.assertIs(handoff["go"], False)
        self.assertIs(handoff["qualified"], False)

    def test_record_never_claims_qualification_or_grant(self):
        record = gate.run_release(sample_inventory(), sample_handoff(),
                                  broker=RecordingBroker())

        self.assertIs(record["product_qualified"], False)
        self.assertIs(record["qualified"], False)
        self.assertIs(record["go"], False)
        self.assertEqual(record["grant_usd"], 0)
        self.assertEqual(record["scope_state"], "DEV_CANDIDATE_ONLY_NOT_QUALIFIED")

    def test_evaluate_without_going_through_broker_matches_run_release(self):
        inventory = sample_inventory()
        handoff = sample_handoff()
        request = gate.build_broker_request(inventory, handoff)
        receipt = {
            "broker": gate.BROKER_NAME,
            "receipt_id": "m03-rcpt-direct",
            "request_digest": gate.broker_request_digest(request),
        }

        record = gate.evaluate_release_gate(inventory, handoff, receipt)

        self.assertEqual(record["verdict"], gate.VERDICT_PASS)
        self.assertEqual(record["handoff_receipt"]["receipt_id"], "m03-rcpt-direct")


class ReleaseHandoffGatePrePatchTest(unittest.TestCase):
    """The pre-patch release path (no broker) fails; the patched path passes."""

    def test_release_fails_pre_patch_without_broker(self):
        inventory = sample_inventory()
        handoff = sample_handoff()
        prepatch = prepatch_release_record(inventory, handoff)

        self.assertIsNone(prepatch["handoff_receipt"])
        record = gate.evaluate_release_gate(inventory, handoff,
                                             prepatch["handoff_receipt"])

        self.assertEqual(record["verdict"], gate.VERDICT_FAIL)
        self.assertFalse(record["passed"])
        self.assertIn(gate.REASON_BROKER_RECEIPT_MISSING, record["reasons"])
        self.assertIsNone(record["handoff_receipt"])
        self.assertIsNone(record["handoff_receipt_sha256"])

    def test_patched_path_passes_where_prepatch_failed(self):
        inventory = sample_inventory()
        handoff = sample_handoff()
        prepatch = prepatch_release_record(inventory, handoff)
        prepatch_record = gate.evaluate_release_gate(inventory, handoff,
                                                      prepatch["handoff_receipt"])
        patched_record = gate.run_release(inventory, handoff, broker=RecordingBroker())

        self.assertEqual(prepatch_record["verdict"], gate.VERDICT_FAIL)
        self.assertEqual(patched_record["verdict"], gate.VERDICT_PASS)
        self.assertNotEqual(prepatch_record["gate_sha256"], patched_record["gate_sha256"])

    def test_run_release_without_callable_broker_refuses(self):
        with self.assertRaises(gate.ReleaseHandoffError) as ctx:
            gate.run_release(sample_inventory(), sample_handoff(), broker=None)
        self.assertEqual(ctx.exception.reason, gate.REASON_BROKER_UNAVAILABLE)
        self.assertEqual(ctx.exception.reason, "BROKER_UNAVAILABLE")


class ReleaseHandoffGateNegativeTest(unittest.TestCase):
    """Neither missing nor stale broker evidence can pass the release gate."""

    def test_release_does_not_pass_when_broker_receipt_missing(self):
        record = gate.evaluate_release_gate(sample_inventory(), sample_handoff())

        self.assertEqual(record["verdict"], gate.VERDICT_FAIL)
        self.assertFalse(record["passed"])
        self.assertIn(gate.REASON_BROKER_RECEIPT_MISSING, record["reasons"])
        self.assertIsNone(record["handoff_receipt"])
        self.assertIsNone(record["handoff_receipt_sha256"])

    def test_release_does_not_pass_on_stale_broker_digest(self):
        stale = {
            "broker": gate.BROKER_NAME,
            "receipt_id": "m03-rcpt-stale",
            "request_digest": "c" * 64,
        }

        record = gate.evaluate_release_gate(sample_inventory(), sample_handoff(), stale)

        self.assertEqual(record["verdict"], gate.VERDICT_FAIL)
        self.assertIn(gate.REASON_BROKER_DIGEST_STALE, record["reasons"])

    def test_receipt_for_older_inventory_is_stale(self):
        old_inventory = sample_inventory(content=b"v27 previous payload")
        new_inventory = sample_inventory(content=b"v27 current payload")
        handoff = sample_handoff()
        stale_receipt = {
            "broker": gate.BROKER_NAME,
            "receipt_id": "m03-rcpt-old",
            "request_digest": gate.broker_request_digest(
                gate.build_broker_request(old_inventory, handoff)),
        }

        record = gate.evaluate_release_gate(new_inventory, handoff, stale_receipt)

        self.assertEqual(record["verdict"], gate.VERDICT_FAIL)
        self.assertEqual(record["reasons"], [gate.REASON_BROKER_DIGEST_STALE])

    def test_receipt_for_other_task_id_is_stale(self):
        inventory = sample_inventory()
        handoff = sample_handoff()
        request = gate.build_broker_request(inventory, handoff,
                                            task_id="V27-OTHER-TASK")
        receipt = {
            "broker": gate.BROKER_NAME,
            "receipt_id": "m03-rcpt-other",
            "request_digest": gate.broker_request_digest(request),
        }

        record = gate.evaluate_release_gate(inventory, handoff, receipt)

        self.assertEqual(record["verdict"], gate.VERDICT_FAIL)
        self.assertEqual(record["reasons"], [gate.REASON_BROKER_DIGEST_STALE])

    def test_single_character_request_change_is_stale(self):
        inventory = sample_inventory()
        handoff = sample_handoff()
        request = gate.build_broker_request(inventory, handoff)
        tampered = dict(request, task_id="V27-M01-M03-RELEASE-HANDOFX")
        receipt = {
            "broker": gate.BROKER_NAME,
            "receipt_id": "m03-rcpt-typo",
            "request_digest": gate.broker_request_digest(tampered),
        }

        record = gate.evaluate_release_gate(inventory, handoff, receipt)

        self.assertEqual(record["verdict"], gate.VERDICT_FAIL)
        self.assertEqual(record["reasons"], [gate.REASON_BROKER_DIGEST_STALE])

    def test_missing_rollback_runbook_fails_closed(self):
        broker = RecordingBroker()
        record = gate.run_release(sample_inventory(),
                                  handoff_without("rollback_runbook_digest"),
                                  broker=broker)

        self.assertEqual(record["verdict"], gate.VERDICT_FAIL)
        self.assertIn(gate.REASON_ROLLBACK_RUNBOOK_MISSING, record["reasons"])
        self.assertIsNone(record["rollback_runbook_digest"])

    def test_empty_operator_handoff_fails_closed(self):
        record = gate.run_release(sample_inventory(), {}, broker=RecordingBroker())

        self.assertEqual(record["verdict"], gate.VERDICT_FAIL)
        self.assertEqual(record["reasons"], [gate.REASON_ROLLBACK_RUNBOOK_MISSING])

    def test_malformed_rollback_runbook_digest_fails_closed(self):
        handoff = sample_handoff(rollback_runbook_digest="not-a-sha256-digest")

        record = gate.run_release(sample_inventory(), handoff, broker=RecordingBroker())

        self.assertEqual(record["verdict"], gate.VERDICT_FAIL)
        self.assertIn(gate.REASON_ROLLBACK_RUNBOOK_INVALID, record["reasons"])

    def test_tampered_declared_inventory_hash_fails_closed(self):
        inventory = dict(sample_inventory())
        inventory["inventory_sha256"] = "0" * 64

        record = gate.evaluate_release_gate(inventory, sample_handoff())

        self.assertEqual(record["verdict"], gate.VERDICT_FAIL)
        self.assertEqual(
            record["reasons"],
            sorted([gate.REASON_INVENTORY_HASH_MISMATCH,
                   gate.REASON_BROKER_RECEIPT_MISSING]),
        )

    def test_tampered_file_digest_fails_closed(self):
        inventory = dict(sample_inventory())
        files = [dict(inventory["files"][0])]
        files[0]["sha256"] = "d" * 64
        inventory["files"] = files

        record = gate.evaluate_release_gate(inventory, sample_handoff(),
                                            {"broker": gate.BROKER_NAME,
                                             "receipt_id": "m03-rcpt-x",
                                             "request_digest": "a" * 64})

        self.assertEqual(record["verdict"], gate.VERDICT_FAIL)
        self.assertIn(gate.REASON_INVENTORY_HASH_MISMATCH, record["reasons"])
        self.assertIn(gate.REASON_BROKER_DIGEST_STALE, record["reasons"])

    def test_stale_receipt_alone_reports_only_the_stale_reason(self):
        record = gate.evaluate_release_gate(sample_inventory(), sample_handoff(),
                                            {"broker": gate.BROKER_NAME,
                                             "receipt_id": "m03-rcpt-x",
                                             "request_digest": "a" * 64})

        self.assertEqual(record["verdict"], gate.VERDICT_FAIL)
        self.assertEqual(record["reasons"], [gate.REASON_BROKER_DIGEST_STALE])

    def test_absent_receipt_and_absent_runbook_report_both_reasons(self):
        record = gate.evaluate_release_gate(sample_inventory(), {})

        self.assertEqual(record["reasons"],
                         sorted([gate.REASON_BROKER_RECEIPT_MISSING,
                                 gate.REASON_ROLLBACK_RUNBOOK_MISSING]))


class ReleaseHandoffGateBoundaryTest(unittest.TestCase):
    """Boundary behaviour: normalization, empty inventories, task-id binding."""

    def test_uppercase_rollback_digest_is_normalized(self):
        handoff = sample_handoff(rollback_runbook_digest=RUNBOOK_SHA.upper())

        record = gate.run_release(sample_inventory(), handoff, broker=RecordingBroker())

        self.assertEqual(record["verdict"], gate.VERDICT_PASS)
        self.assertEqual(record["rollback_runbook_digest"], RUNBOOK_SHA)

    def test_uppercase_receipt_digest_is_normalized(self):
        request = gate.build_broker_request(sample_inventory(), sample_handoff())
        receipt = {
            "broker": gate.BROKER_NAME,
            "receipt_id": "m03-rcpt-upper",
            "request_digest": gate.broker_request_digest(request).upper(),
        }

        record = gate.evaluate_release_gate(sample_inventory(), sample_handoff(), receipt)

        self.assertEqual(record["verdict"], gate.VERDICT_PASS)

    def test_empty_file_list_is_a_valid_release(self):
        record = gate.run_release(empty_inventory(), sample_handoff(),
                                  broker=RecordingBroker())

        self.assertEqual(record["verdict"], gate.VERDICT_PASS)
        self.assertEqual(record["handoff"]["counts"]["total"], 0)

    def test_task_id_is_bound_into_the_gate_hash(self):
        inventory = sample_inventory()
        handoff = sample_handoff()
        default_record = gate.run_release(inventory, handoff, broker=RecordingBroker())
        other_record = gate.run_release(inventory, handoff, broker=RecordingBroker(),
                                        task_id="V27-OTHER-TASK")

        self.assertEqual(default_record["verdict"], gate.VERDICT_PASS)
        self.assertEqual(other_record["verdict"], gate.VERDICT_PASS)
        self.assertNotEqual(default_record["gate_sha256"], other_record["gate_sha256"])

    def test_receipt_cross_binds_between_task_ids(self):
        inventory = sample_inventory()
        handoff = sample_handoff()
        broker = RecordingBroker()
        gate.run_release(inventory, handoff, broker=broker, task_id="V27-TASK-A")

        record = gate.evaluate_release_gate(inventory, handoff, dict(broker.responses[0]),
                                            task_id="V27-TASK-B")

        self.assertEqual(record["verdict"], gate.VERDICT_FAIL)
        self.assertEqual(record["reasons"], [gate.REASON_BROKER_DIGEST_STALE])

    def test_rollback_runbook_absent_returns_none(self):
        self.assertIsNone(gate.rollback_runbook_digest(handoff_without("rollback_runbook_digest")))
        self.assertIsNone(gate.rollback_runbook_digest({"rollback_runbook": "ops/rb.md"}))
        self.assertEqual(
            gate.rollback_runbook_digest({"rollback_runbook": {"sha256": RUNBOOK_SHA}}),
            RUNBOOK_SHA,
        )


class ReleaseHandoffGateAdversarialTest(unittest.TestCase):
    """Typed structural refusals (ReleaseHandoffError with stable reasons)."""

    def assertRefusal(self, callable_obj, reason):
        with self.assertRaises(gate.ReleaseHandoffError) as ctx:
            callable_obj()
        self.assertEqual(ctx.exception.reason, reason)
        self.assertEqual(str(ctx.exception).split(": ", 1)[0], reason)
        return ctx.exception

    def test_inventory_must_be_a_mapping(self):
        self.assertRefusal(lambda: gate.evaluate_release_gate(None, sample_handoff()),
                            gate.REASON_INVALID_INVENTORY)
        self.assertRefusal(lambda: gate.evaluate_release_gate("inventory", sample_handoff()),
                            gate.REASON_INVALID_INVENTORY)
        self.assertRefusal(lambda: gate.build_broker_request([], sample_handoff()),
                            gate.REASON_INVALID_INVENTORY)

    def test_inventory_requires_every_key(self):
        for key in ("schema", "source_version", "files", "inventory_sha256", "counts"):
            broken = dict(sample_inventory())
            broken.pop(key)
            self.assertRefusal(lambda broken=broken: gate.evaluate_release_gate(
                broken, sample_handoff()), gate.REASON_INVALID_INVENTORY)

    def test_inventory_files_and_counts_types(self):
        broken = dict(sample_inventory())
        broken["files"] = "not-a-list"
        self.assertRefusal(lambda: gate.evaluate_release_gate(broken, sample_handoff()),
                           gate.REASON_INVALID_INVENTORY)

        broken = dict(sample_inventory())
        broken["counts"] = ["total", 1]
        self.assertRefusal(lambda: gate.evaluate_release_gate(broken, sample_handoff()),
                           gate.REASON_INVALID_INVENTORY)

    def test_inventory_declared_hash_must_be_hex(self):
        broken = dict(sample_inventory())
        broken["inventory_sha256"] = "not-a-digest"
        self.assertRefusal(lambda: gate.evaluate_release_gate(broken, sample_handoff()),
                           gate.REASON_INVALID_INVENTORY)

    def test_operator_handoff_must_be_a_mapping(self):
        self.assertRefusal(lambda: gate.evaluate_release_gate(sample_inventory(), "ops"),
                           gate.REASON_INVALID_OPERATOR_HANDOFF)
        self.assertRefusal(lambda: gate.evaluate_release_gate(sample_inventory(), None),
                           gate.REASON_INVALID_OPERATOR_HANDOFF)

    def test_operator_handoff_must_be_canonical_json_serializable(self):
        handoff = sample_handoff(extra=object())
        self.assertRefusal(lambda: gate.evaluate_release_gate(sample_inventory(), handoff),
                           gate.REASON_INVALID_OPERATOR_HANDOFF)
        self.assertRefusal(lambda: gate.build_broker_request(sample_inventory(), handoff),
                           gate.REASON_INVALID_OPERATOR_HANDOFF)

    def test_task_id_must_be_a_non_empty_string(self):
        inventory = sample_inventory()
        handoff = sample_handoff()
        for bad in ("", "   ", None, 7, ["task"]):
            self.assertRefusal(
                lambda bad=bad: gate.evaluate_release_gate(inventory, handoff, task_id=bad),
                gate.REASON_INVALID_TASK_ID)

    def test_broker_must_be_callable(self):
        inventory = sample_inventory()
        handoff = sample_handoff()
        for bad in (None, "broker", 42, {}):
            self.assertRefusal(
                lambda bad=bad: gate.run_release(inventory, handoff, broker=bad),
                gate.REASON_BROKER_UNAVAILABLE)

    def test_broker_exception_is_wrapped_and_fails_closed(self):
        broker = RecordingBroker(error=RuntimeError("broker down"))

        ctx = self.assertRefusal(
            lambda: gate.run_release(sample_inventory(), sample_handoff(), broker=broker),
            gate.REASON_BROKER_CALL_FAILED)

        self.assertIsInstance(ctx.__cause__, RuntimeError)
        self.assertIn("broker down", ctx.detail)
        self.assertEqual(len(broker.calls), 1)

    def test_broker_response_must_be_a_mapping(self):
        for bad in (["nope"], "receipt", 5, 0):
            broker = RecordingBroker(response=bad)
            self.assertRefusal(
                lambda broker=broker: gate.run_release(sample_inventory(),
                                                        sample_handoff(), broker=broker),
                gate.REASON_BROKER_RESPONSE_INVALID)

    def test_broker_response_requires_receipt_fields(self):
        for bad_response in (
            {},
            {"broker": gate.BROKER_NAME, "request_digest": "a" * 64},
            {"broker": gate.BROKER_NAME, "receipt_id": "r1"},
            {"broker": gate.BROKER_NAME, "receipt_id": "r1", "request_digest": "xyz"},
            {"broker": gate.BROKER_NAME, "receipt_id": "r1", "request_digest": "a" * 64,
             "issued_at": -1},
            {"broker": gate.BROKER_NAME, "receipt_id": "r1", "request_digest": "a" * 64,
             "issued_at": True},
            {"broker": gate.BROKER_NAME, "receipt_id": "", "request_digest": "a" * 64},
            {"receipt_id": "r1", "request_digest": "a" * 64},
        ):
            broker = RecordingBroker(response=bad_response)
            self.assertRefusal(
                lambda broker=broker: gate.run_release(sample_inventory(),
                                                        sample_handoff(), broker=broker),
                gate.REASON_BROKER_RECEIPT_INVALID)

    def test_receipt_from_another_broker_is_refused(self):
        receipt = {"broker": "m03-imposter", "receipt_id": "r1", "request_digest": "a" * 64}
        self.assertRefusal(lambda: gate.evaluate_release_gate(
            sample_inventory(), sample_handoff(), receipt),
            gate.REASON_BROKER_RECEIPT_INVALID)

    def test_supplied_receipt_must_be_a_mapping(self):
        for bad in ([], "receipt", 3, {"nope": 1}):
            self.assertRefusal(lambda bad=bad: gate.evaluate_release_gate(
                sample_inventory(), sample_handoff(), bad),
                gate.REASON_BROKER_RECEIPT_INVALID)

    def test_broker_request_must_be_a_mapping(self):
        self.assertRefusal(lambda: gate.broker_request_digest("request"),
                            gate.REASON_INVALID_BROKER_REQUEST)
        self.assertRefusal(lambda: gate.call_m03_broker(RecordingBroker(), []),
                            gate.REASON_INVALID_BROKER_REQUEST)

    def test_error_carries_stable_reason_and_detail(self):
        ctx = self.assertRefusal(lambda: gate.evaluate_release_gate(42, {}),
                                  gate.REASON_INVALID_INVENTORY)
        self.assertEqual(ctx.detail, "inventory must be a mapping, got int")
        self.assertIn("INVALID_INVENTORY: ", str(ctx))


class ReleaseHandoffGateDeterminismTest(unittest.TestCase):
    """Identical inputs => identical records; any change => a new hash."""

    def test_identical_inputs_produce_identical_records(self):
        inventory = sample_inventory()
        handoff = sample_handoff()

        first = gate.run_release(inventory, handoff, broker=RecordingBroker())
        second = gate.run_release(inventory, handoff, broker=RecordingBroker())

        self.assertEqual(first, second)
        self.assertEqual(first["gate_sha256"], second["gate_sha256"])
        self.assertEqual(len(first["gate_sha256"]), 64)

    def test_hash_changes_when_runbook_digest_changes(self):
        inventory = sample_inventory()
        passing = gate.run_release(inventory, sample_handoff(),
                                   broker=RecordingBroker())
        failing = gate.run_release(
            inventory, sample_handoff(rollback_runbook_digest="e" * 64),
            broker=RecordingBroker())

        self.assertEqual(passing["verdict"], gate.VERDICT_PASS)
        self.assertEqual(failing["verdict"], gate.VERDICT_PASS)
        self.assertNotEqual(passing["gate_sha256"], failing["gate_sha256"])

    def test_hash_differs_between_pass_and_fail(self):
        inventory = sample_inventory()
        handoff = sample_handoff()
        passing = gate.run_release(inventory, handoff, broker=RecordingBroker())
        failing = gate.evaluate_release_gate(inventory, handoff)

        self.assertEqual(passing["verdict"], gate.VERDICT_PASS)
        self.assertEqual(failing["verdict"], gate.VERDICT_FAIL)
        self.assertNotEqual(passing["gate_sha256"], failing["gate_sha256"])

    def test_record_round_trips_through_json_with_same_hash(self):
        record = gate.run_release(sample_inventory(), sample_handoff(),
                                  broker=RecordingBroker())

        round_tripped = json.loads(json.dumps(record, sort_keys=True))

        self.assertEqual(round_tripped, record)
        self.assertEqual(gate.gate_hash(round_tripped), record["gate_sha256"])

    def test_hash_is_over_canonical_projection_only(self):
        record = gate.run_release(sample_inventory(), sample_handoff(),
                                  broker=RecordingBroker())
        without = {k: v for k, v in record.items() if k != "gate_sha256"}

        # Idempotent: re-hashing the record re-derives its own hash.
        self.assertEqual(gate.gate_hash(record), record["gate_sha256"])
        self.assertEqual(gate.gate_hash(without), record["gate_sha256"])
        # Any extra field outside the stored projection changes the hash.
        self.assertNotEqual(gate.gate_hash(dict(without, tampered=True)),
                             record["gate_sha256"])


if __name__ == "__main__":
    unittest.main()
