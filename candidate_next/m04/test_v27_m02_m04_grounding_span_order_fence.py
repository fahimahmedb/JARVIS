"""Nominal, boundary and adversarial tests for the M02 -> M04 span-order fence.

Regression focus: on the current candidate M04 commits the M02 span completion
receipt before verifying the M02 span order, so
``RegressionSpanOrderBeforeCommitTests`` fails there.  All fixtures are local,
deterministic and synthetic.  No test is skipped and no production module is
imported or mutated.
"""

from __future__ import annotations

from copy import deepcopy
from decimal import Decimal
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_m02_m04_grounding_span_order_fence as fence  # noqa: E402
from civil_allocation_residual import PhaseInput, allocate_phases  # noqa: E402

EPOCH = "epoch-1"
OTHER_EPOCH = "epoch-2"
EMITTER_ID = "m02-span-emitter"
OTHER_EMITTER_ID = "m02-other-emitter"
SOURCE_DATE = "2026-12-28"


def make_payload(total: int = 1000) -> dict:
    return {
        "total_minor_units": total,
        "phases": [
            {
                "phase_id": "A",
                "weight": "1",
                "currency": "EUR",
                "source_date": SOURCE_DATE,
            },
            {
                "phase_id": "B",
                "weight": "2",
                "currency": "EUR",
                "source_date": SOURCE_DATE,
            },
            {
                "phase_id": "C",
                "weight": "3",
                "currency": "EUR",
                "source_date": SOURCE_DATE,
            },
        ],
    }


def make_emitter(emitter_id: str = EMITTER_ID, epoch: str = EPOCH):
    return fence.M02SpanCompletionEmitter(emitter_id, epoch)


def make_consumer(epoch: str = EPOCH):
    return fence.M04ResidualConsumer(epoch)


def emit_from(emitter, count: int, payload=None) -> list:
    receipts = []
    for span_index in range(count):
        outcome = emitter.emit_span_completion(span_index, payload or make_payload())
        receipts.append(outcome["span_completion_receipt"])
    return receipts


def emit_receipts(count: int, payload=None) -> list:
    return emit_from(make_emitter(), count, payload)


def resign(receipt: dict) -> dict:
    """Recompute receipt_id and chain digest after a deliberate tamper."""
    forged = deepcopy(receipt)
    body = {key: forged[key] for key in fence.RECEIPT_BODY_FIELDS}
    forged["receipt_id"] = fence.sha256_text(fence.canonical(body))
    forged["digest"] = fence.span_chain_digest(
        forged["receipt_id"], forged["prev_digest"]
    )
    return forged


def consumer_snapshot(consumer) -> tuple:
    return (
        consumer.residual,
        consumer.committed,
        consumer.expected_span_index,
        consumer.chain_head,
    )


def emitter_snapshot(emitter) -> tuple:
    # Commit-relevant state only: the refusal log is expected to grow.
    return (
        emitter.next_span_index,
        emitter.chain_head,
        emitter.issued_receipts,
    )


def direct_allocation(payload: dict):
    phases = [
        PhaseInput(
            phase["phase_id"],
            Decimal(str(phase["weight"])),
            phase["currency"],
            phase["source_date"],
        )
        for phase in payload["phases"]
    ]
    return allocate_phases(payload["total_minor_units"], phases)


class EmitterNominalTests(unittest.TestCase):
    def test_first_span_emission_accepted(self):
        emitter = make_emitter()
        outcome = emitter.emit_span_completion(0, make_payload())
        self.assertEqual(outcome["status"], fence.ACCEPTED)
        self.assertTrue(outcome["accepted"])
        self.assertFalse(outcome["refused"])
        self.assertIsNone(outcome["reason"])
        self.assertIsNone(outcome["commit"])
        receipt = outcome["span_completion_receipt"]
        self.assertEqual(set(receipt), set(fence.RECEIPT_FIELDS))
        self.assertEqual(receipt["schema"], fence.RECEIPT_SCHEMA)
        self.assertEqual(receipt["emitter_id"], EMITTER_ID)
        self.assertEqual(receipt["epoch"], EPOCH)
        self.assertEqual(receipt["span_index"], 0)
        self.assertIsNone(receipt["prev_digest"])
        self.assertEqual(fence.compute_receipt_id(receipt), receipt["receipt_id"])
        self.assertEqual(
            fence.span_chain_digest(receipt["receipt_id"], None), receipt["digest"]
        )
        self.assertEqual(
            receipt["allocation_digest"], fence.allocation_digest(receipt["payload"])
        )
        self.assertEqual(emitter.next_span_index, 1)
        self.assertEqual(emitter.chain_head, receipt["digest"])
        self.assertEqual(len(emitter.issued_receipts), 1)
        self.assertEqual(emitter.refusals, ())

    def test_sequential_receipts_chain_by_digest(self):
        emitter = make_emitter()
        receipts = emit_from(emitter, 3)
        for span_index, receipt in enumerate(receipts):
            self.assertEqual(receipt["span_index"], span_index)
            self.assertEqual(receipt["epoch"], EPOCH)
            self.assertEqual(receipt["emitter_id"], EMITTER_ID)
        self.assertIsNone(receipts[0]["prev_digest"])
        self.assertEqual(receipts[1]["prev_digest"], receipts[0]["digest"])
        self.assertEqual(receipts[2]["prev_digest"], receipts[1]["digest"])
        receipt_ids = [receipt["receipt_id"] for receipt in receipts]
        self.assertEqual(len(set(receipt_ids)), 3)
        self.assertEqual(emitter.next_span_index, 3)
        self.assertEqual(emitter.chain_head, receipts[2]["digest"])

    def test_emission_is_deterministic(self):
        payload = make_payload()
        first = make_emitter().emit_span_completion(0, deepcopy(payload))
        second = make_emitter().emit_span_completion(0, deepcopy(payload))
        self.assertEqual(
            first["span_completion_receipt"], second["span_completion_receipt"]
        )
        self.assertEqual(
            first["span_completion_receipt"]["receipt_id"],
            fence.compute_receipt_id(second["span_completion_receipt"]),
        )

    def test_emitter_requires_identity(self):
        for bad_id in (None, "", "   ", 7):
            with self.subTest(emitter_id=bad_id):
                with self.assertRaises(ValueError):
                    fence.M02SpanCompletionEmitter(bad_id, EPOCH)
        for bad_epoch in (None, "", 7):
            with self.subTest(epoch=bad_epoch):
                with self.assertRaises(ValueError):
                    fence.M02SpanCompletionEmitter(EMITTER_ID, bad_epoch)


class EmitterOutOfOrderFenceTests(unittest.TestCase):
    def test_out_of_order_span_refused_before_commit(self):
        emitter = make_emitter()
        outcome = emitter.emit_span_completion(1, make_payload())
        self.assertEqual(outcome["status"], fence.REFUSED)
        self.assertEqual(outcome["reason"], fence.REASON_OUT_OF_ORDER)
        self.assertIsNone(outcome["span_completion_receipt"])
        self.assertEqual(outcome["span_index"], 1)
        # Nothing was committed on the caller side.
        self.assertEqual(emitter.next_span_index, 0)
        self.assertIsNone(emitter.chain_head)
        self.assertEqual(emitter.issued_receipts, ())
        self.assertEqual(emitter.refusals, (fence.REASON_OUT_OF_ORDER,))

    def test_far_future_span_refused(self):
        emitter = make_emitter()
        outcome = emitter.emit_span_completion(7, make_payload())
        self.assertEqual(outcome["reason"], fence.REASON_OUT_OF_ORDER)
        self.assertEqual(emitter.next_span_index, 0)
        self.assertEqual(emitter.issued_receipts, ())

    def test_gap_refused_then_sequence_recovers(self):
        emitter = make_emitter()
        first = emitter.emit_span_completion(0, make_payload())
        self.assertEqual(first["status"], fence.ACCEPTED)
        gap = emitter.emit_span_completion(2, make_payload())
        self.assertEqual(gap["reason"], fence.REASON_OUT_OF_ORDER)
        self.assertEqual(emitter.next_span_index, 1)
        second = emitter.emit_span_completion(1, make_payload())
        self.assertEqual(second["status"], fence.ACCEPTED)
        third = emitter.emit_span_completion(2, make_payload())
        self.assertEqual(third["status"], fence.ACCEPTED)
        self.assertEqual(emitter.next_span_index, 3)
        self.assertEqual(emitter.chain_head, third["span_completion_receipt"]["digest"])
        self.assertEqual(len(emitter.issued_receipts), 3)

    def test_duplicate_span_refused_deterministically(self):
        emitter = make_emitter()
        accepted = emitter.emit_span_completion(0, make_payload())
        self.assertEqual(accepted["status"], fence.ACCEPTED)
        reasons = []
        for _ in range(3):
            outcome = emitter.emit_span_completion(0, make_payload())
            self.assertEqual(outcome["status"], fence.REFUSED)
            self.assertEqual(outcome["reason"], fence.REASON_DUPLICATE)
            self.assertIsNone(outcome["span_completion_receipt"])
            reasons.append(outcome["reason"])
        self.assertEqual(len(set(reasons)), 1)
        self.assertEqual(emitter.next_span_index, 1)
        self.assertEqual(len(emitter.issued_receipts), 1)
        self.assertEqual(emitter.refusals, (fence.REASON_DUPLICATE,) * 3)

    def test_non_integer_and_negative_span_index_refused(self):
        emitter = make_emitter()
        for bad_index in (True, 1.0, "1", None, 3.5, b"0"):
            with self.subTest(span_index=bad_index):
                outcome = emitter.emit_span_completion(bad_index, make_payload())
                self.assertEqual(outcome["status"], fence.REFUSED)
                self.assertEqual(outcome["reason"], fence.REASON_SPAN_INDEX)
        negative = emitter.emit_span_completion(-1, make_payload())
        self.assertEqual(negative["reason"], fence.REASON_SPAN_INDEX)
        self.assertEqual(negative["span_index"], -1)
        # None of the refusals committed anything on the caller side.
        self.assertEqual(emitter.next_span_index, 0)
        self.assertIsNone(emitter.chain_head)
        self.assertEqual(emitter.issued_receipts, ())
        accepted = emitter.emit_span_completion(0, make_payload())
        self.assertEqual(accepted["status"], fence.ACCEPTED)

    def test_invalid_payload_refused_without_consuming_span(self):
        base = make_payload()
        zero_weight = deepcopy(base)
        zero_weight["phases"][1]["weight"] = 0
        zero_weight_string = deepcopy(base)
        zero_weight_string["phases"][1]["weight"] = "0"
        blank_weight = deepcopy(base)
        blank_weight["phases"][1]["weight"] = ""
        float_weight = deepcopy(base)
        float_weight["phases"][1]["weight"] = 1.5
        bool_weight = deepcopy(base)
        bool_weight["phases"][1]["weight"] = True
        unparsable_weight = deepcopy(base)
        unparsable_weight["phases"][1]["weight"] = "abc"
        mixed_currency = deepcopy(base)
        mixed_currency["phases"][1]["currency"] = "USD"
        duplicate_ids = deepcopy(base)
        duplicate_ids["phases"][1]["phase_id"] = "A"
        empty_source_date = deepcopy(base)
        empty_source_date["phases"][0]["source_date"] = ""
        blank_phase_id = deepcopy(base)
        blank_phase_id["phases"][0]["phase_id"] = "   "
        extra_payload_key = deepcopy(base)
        extra_payload_key["note"] = "smuggled"
        missing_phase_field = deepcopy(base)
        del missing_phase_field["phases"][2]["currency"]
        negative_total = deepcopy(base)
        negative_total["total_minor_units"] = -1
        float_total = deepcopy(base)
        float_total["total_minor_units"] = 1000.0
        bool_total = deepcopy(base)
        bool_total["total_minor_units"] = True

        bad_payloads = [
            None,
            "payload",
            42,
            {},
            {"total_minor_units": 1000},
            {"total_minor_units": 1000, "phases": []},
            {"total_minor_units": 1000, "phases": {"A": 1}},
            {"total_minor_units": 1000, "phases": [123]},
            negative_total,
            float_total,
            bool_total,
            zero_weight,
            zero_weight_string,
            blank_weight,
            float_weight,
            bool_weight,
            unparsable_weight,
            mixed_currency,
            duplicate_ids,
            empty_source_date,
            blank_phase_id,
            extra_payload_key,
            missing_phase_field,
        ]
        emitter = make_emitter()
        for bad_payload in bad_payloads:
            with self.subTest(payload=bad_payload):
                outcome = emitter.emit_span_completion(0, bad_payload)
                self.assertEqual(outcome["status"], fence.REFUSED)
                self.assertEqual(outcome["reason"], fence.REASON_PAYLOAD)
                self.assertEqual(outcome["span_index"], 0)
        self.assertEqual(emitter.next_span_index, 0)
        self.assertIsNone(emitter.chain_head)
        self.assertEqual(emitter.issued_receipts, ())
        self.assertEqual(
            emitter.refusals, (fence.REASON_PAYLOAD,) * len(bad_payloads)
        )
        accepted = emitter.emit_span_completion(0, make_payload())
        self.assertEqual(accepted["status"], fence.ACCEPTED)
        self.assertEqual(emitter.next_span_index, 1)


class ConsumerNominalTests(unittest.TestCase):
    def test_in_order_consumption_commits_residual(self):
        receipts = emit_receipts(2)
        consumer = make_consumer()
        first = consumer.consume_span_completion(receipts[0])
        self.assertEqual(first["status"], fence.ACCEPTED)
        self.assertTrue(first["accepted"])
        self.assertIsNone(first["reason"])
        self.assertEqual(first["commit"]["span_index"], 0)
        second = consumer.consume_span_completion(receipts[1])
        self.assertEqual(second["status"], fence.ACCEPTED)
        expected_remainder = fence.compute_allocation(receipts[1]["payload"])[1]
        self.assertEqual(consumer.residual, expected_remainder)
        self.assertEqual(second["commit"]["remainder"], expected_remainder)
        self.assertEqual(len(consumer.committed), 2)
        self.assertEqual(consumer.expected_span_index, 2)
        self.assertEqual(consumer.chain_head, receipts[1]["digest"])
        self.assertEqual(consumer.refusals, ())

    def test_committed_record_matches_civil_allocator(self):
        receipts = emit_receipts(1)
        consumer = make_consumer()
        verdict = consumer.consume_span_completion(receipts[0])
        self.assertEqual(verdict["status"], fence.ACCEPTED)
        commit = consumer.committed[0]
        payload = receipts[0]["payload"]
        direct_allocs, direct_remainder = direct_allocation(payload)
        direct_map = {
            item.phase_id: (
                item.allocated_units,
                item.residual,
                str(item.unrounded_share),
            )
            for item in direct_allocs
        }
        commit_map = {
            item["phase_id"]: (
                item["allocated_units"],
                item["residual"],
                item["unrounded_share"],
            )
            for item in commit["allocations"]
        }
        self.assertEqual(commit_map, direct_map)
        self.assertEqual(commit["remainder"], direct_remainder)
        self.assertEqual(consumer.residual, direct_remainder)
        self.assertEqual(commit["schema"], fence.COMMIT_SCHEMA)

    def test_five_span_chain_all_accepted(self):
        receipts = emit_receipts(5)
        consumer = make_consumer()
        for receipt in receipts:
            verdict = consumer.consume_span_completion(receipt)
            self.assertEqual(verdict["status"], fence.ACCEPTED)
        self.assertEqual(consumer.expected_span_index, 5)
        self.assertEqual(len(consumer.committed), 5)
        self.assertEqual(
            consumer.residual, fence.compute_allocation(receipts[4]["payload"])[1]
        )
        self.assertEqual(consumer.refusals, ())

    def test_zero_total_minor_units_boundary(self):
        receipts = emit_receipts(1, payload=make_payload(0))
        consumer = make_consumer()
        verdict = consumer.consume_span_completion(receipts[0])
        self.assertEqual(verdict["status"], fence.ACCEPTED)
        self.assertEqual(consumer.residual, 0)
        # A commit still happened even though the remainder is zero.
        self.assertEqual(len(consumer.committed), 1)
        self.assertEqual(consumer.expected_span_index, 1)

    def test_single_phase_boundary(self):
        payload = {
            "total_minor_units": 777,
            "phases": [
                {
                    "phase_id": "ONLY",
                    "weight": "7",
                    "currency": "EUR",
                    "source_date": SOURCE_DATE,
                }
            ],
        }
        receipts = emit_receipts(1, payload=payload)
        consumer = make_consumer()
        verdict = consumer.consume_span_completion(receipts[0])
        self.assertEqual(verdict["status"], fence.ACCEPTED)
        commit = consumer.committed[0]
        self.assertEqual(len(commit["allocations"]), 1)
        self.assertEqual(commit["allocations"][0]["allocated_units"], 777)
        self.assertEqual(commit["remainder"], 0)

    def test_integer_weight_payload_accepted(self):
        payload = {
            "total_minor_units": 99,
            "phases": [
                {
                    "phase_id": "A",
                    "weight": 1,
                    "currency": "EUR",
                    "source_date": SOURCE_DATE,
                },
                {
                    "phase_id": "B",
                    "weight": 2,
                    "currency": "EUR",
                    "source_date": SOURCE_DATE,
                },
            ],
        }
        receipts = emit_receipts(1, payload=payload)
        consumer = make_consumer()
        verdict = consumer.consume_span_completion(receipts[0])
        self.assertEqual(verdict["status"], fence.ACCEPTED)
        self.assertEqual(consumer.residual, 0)

    def test_consumer_requires_epoch(self):
        for bad_epoch in (None, "", 7):
            with self.subTest(epoch=bad_epoch):
                with self.assertRaises(ValueError):
                    fence.M04ResidualConsumer(bad_epoch)


class ConsumerOutOfOrderTests(unittest.TestCase):
    def test_out_of_order_receipt_refused_before_commit(self):
        receipts = emit_receipts(2)
        consumer = make_consumer()
        verdict = consumer.consume_span_completion(receipts[1])
        self.assertEqual(verdict["status"], fence.REFUSED)
        self.assertEqual(verdict["reason"], fence.REASON_OUT_OF_ORDER)
        self.assertEqual(verdict["span_index"], 1)
        self.assertIsNone(verdict["commit"])
        self.assertEqual(consumer.residual, 0)
        self.assertEqual(consumer.committed, ())
        self.assertEqual(consumer.expected_span_index, 0)
        self.assertIsNone(consumer.chain_head)
        self.assertEqual(consumer.refusals, (fence.REASON_OUT_OF_ORDER,))
        # The fence still accepts the receipts once they arrive in order.
        self.assertEqual(
            consumer.consume_span_completion(receipts[0])["status"], fence.ACCEPTED
        )
        self.assertEqual(
            consumer.consume_span_completion(receipts[1])["status"], fence.ACCEPTED
        )
        self.assertEqual(consumer.expected_span_index, 2)
        self.assertEqual(
            consumer.residual, fence.compute_allocation(receipts[1]["payload"])[1]
        )

    def test_deep_gap_refused_then_recovered_in_order(self):
        receipts = emit_receipts(3)
        consumer = make_consumer()
        self.assertEqual(
            consumer.consume_span_completion(receipts[2])["reason"],
            fence.REASON_OUT_OF_ORDER,
        )
        self.assertEqual(
            consumer.consume_span_completion(receipts[1])["reason"],
            fence.REASON_OUT_OF_ORDER,
        )
        self.assertEqual(consumer.committed, ())
        for receipt in receipts:
            self.assertEqual(
                consumer.consume_span_completion(receipt)["status"], fence.ACCEPTED
            )
        self.assertEqual(consumer.expected_span_index, 3)
        self.assertEqual(len(consumer.committed), 3)

    def test_epoch_mismatch_refused_before_commit(self):
        foreign = make_emitter(epoch=OTHER_EPOCH)
        receipt = emit_from(foreign, 1)[0]
        consumer = make_consumer()
        verdict = consumer.consume_span_completion(receipt)
        self.assertEqual(verdict["status"], fence.REFUSED)
        self.assertEqual(verdict["reason"], fence.REASON_EPOCH)
        self.assertEqual(verdict["span_index"], 0)
        self.assertEqual(consumer.residual, 0)
        self.assertEqual(consumer.committed, ())
        self.assertEqual(consumer.expected_span_index, 0)


class MissingReceiptTests(unittest.TestCase):
    def test_missing_receipt_leaves_residual_unchanged(self):
        consumer = make_consumer()
        before = consumer_snapshot(consumer)
        verdict = consumer.consume_span_completion(None)
        self.assertEqual(verdict["status"], fence.REFUSED)
        self.assertEqual(verdict["reason"], fence.REASON_MISSING)
        self.assertIsNone(verdict["commit"])
        self.assertEqual(consumer_snapshot(consumer), before)
        self.assertEqual(consumer.refusals, (fence.REASON_MISSING,))

    def test_missing_receipt_after_commit_leaves_residual_unchanged(self):
        receipts = emit_receipts(1)
        consumer = make_consumer()
        self.assertEqual(
            consumer.consume_span_completion(receipts[0])["status"], fence.ACCEPTED
        )
        before = consumer_snapshot(consumer)
        self.assertNotEqual(consumer.residual, 0)
        verdict = consumer.consume_span_completion(None)
        self.assertEqual(verdict["reason"], fence.REASON_MISSING)
        self.assertEqual(consumer_snapshot(consumer), before)

    def test_receipt_missing_required_fields_refused(self):
        receipts = emit_receipts(1)
        complete = receipts[0]
        cases = [{}, {key: complete[key] for key in complete if key != "payload"}]
        for dropped in ("digest", "receipt_id", "span_index", "epoch"):
            cases.append(
                {key: complete[key] for key in complete if key != dropped}
            )
        consumer = make_consumer()
        before = consumer_snapshot(consumer)
        for case in cases:
            with self.subTest(missing=sorted(set(complete) - set(case))):
                verdict = consumer.consume_span_completion(case)
                self.assertEqual(verdict["status"], fence.REFUSED)
                self.assertEqual(verdict["reason"], fence.REASON_MISSING)
                self.assertEqual(consumer_snapshot(consumer), before)
        self.assertEqual(consumer.refusals, (fence.REASON_MISSING,) * len(cases))


class DuplicateReceiptTests(unittest.TestCase):
    def test_duplicate_receipt_refused_deterministically(self):
        receipts = emit_receipts(1)
        consumer = make_consumer()
        self.assertEqual(
            consumer.consume_span_completion(receipts[0])["status"], fence.ACCEPTED
        )
        before = consumer_snapshot(consumer)
        reasons = []
        for _ in range(3):
            verdict = consumer.consume_span_completion(receipts[0])
            self.assertEqual(verdict["status"], fence.REFUSED)
            self.assertEqual(verdict["reason"], fence.REASON_DUPLICATE)
            self.assertEqual(verdict["span_index"], 0)
            self.assertIsNone(verdict["commit"])
            self.assertEqual(consumer_snapshot(consumer), before)
            reasons.append(verdict["reason"])
        self.assertEqual(len(set(reasons)), 1)
        self.assertEqual(
            consumer.refusals, (fence.REASON_DUPLICATE,) * 3
        )

    def test_replayed_earlier_span_after_later_commit_refused(self):
        receipts = emit_receipts(2)
        consumer = make_consumer()
        for receipt in receipts:
            self.assertEqual(
                consumer.consume_span_completion(receipt)["status"], fence.ACCEPTED
            )
        before = consumer_snapshot(consumer)
        verdict = consumer.consume_span_completion(receipts[0])
        self.assertEqual(verdict["reason"], fence.REASON_DUPLICATE)
        self.assertEqual(consumer_snapshot(consumer), before)

    def test_foreign_emitter_lower_span_refused_as_duplicate(self):
        primary = emit_receipts(2)
        foreign = emit_from(make_emitter(OTHER_EMITTER_ID), 2)
        consumer = make_consumer()
        self.assertEqual(
            consumer.consume_span_completion(primary[0])["status"], fence.ACCEPTED
        )
        self.assertEqual(
            consumer.consume_span_completion(primary[1])["status"], fence.ACCEPTED
        )
        before = consumer_snapshot(consumer)
        verdict = consumer.consume_span_completion(foreign[0])
        self.assertEqual(verdict["status"], fence.REFUSED)
        self.assertEqual(verdict["reason"], fence.REASON_DUPLICATE)
        self.assertEqual(consumer_snapshot(consumer), before)

    def test_foreign_chain_head_refused(self):
        primary = emit_receipts(2)
        foreign = emit_from(make_emitter(OTHER_EMITTER_ID), 2)
        consumer = make_consumer()
        self.assertEqual(
            consumer.consume_span_completion(primary[0])["status"], fence.ACCEPTED
        )
        before = consumer_snapshot(consumer)
        verdict = consumer.consume_span_completion(foreign[1])
        self.assertEqual(verdict["status"], fence.REFUSED)
        self.assertEqual(verdict["reason"], fence.REASON_OUT_OF_ORDER)
        self.assertEqual(verdict["span_index"], 1)
        self.assertEqual(consumer_snapshot(consumer), before)


class AdversarialReceiptTests(unittest.TestCase):
    def test_non_mapping_receipt_refused(self):
        consumer = make_consumer()
        before = consumer_snapshot(consumer)
        for bogus in ("receipt", 42, [], (None,), 1.5, b"receipt"):
            with self.subTest(receipt=bogus):
                verdict = consumer.consume_span_completion(bogus)
                self.assertEqual(verdict["status"], fence.REFUSED)
                self.assertEqual(verdict["reason"], fence.REASON_INVALID)
                self.assertEqual(consumer_snapshot(consumer), before)

    def test_wrong_schema_refused(self):
        receipts = emit_receipts(1)
        forged = deepcopy(receipts[0])
        forged["schema"] = "JARVIS-M02-SPAN-COMPLETION-RECEIPT/2"
        forged = resign(forged)
        consumer = make_consumer()
        verdict = consumer.consume_span_completion(forged)
        self.assertEqual(verdict["reason"], fence.REASON_INVALID)
        self.assertEqual(consumer.committed, ())

    def test_extra_field_refused(self):
        receipts = emit_receipts(1)
        forged = deepcopy(receipts[0])
        forged["smuggled"] = 1
        forged = resign(forged)
        consumer = make_consumer()
        verdict = consumer.consume_span_completion(forged)
        self.assertEqual(verdict["reason"], fence.REASON_INVALID)
        self.assertEqual(consumer.committed, ())

    def test_tampered_span_index_caught_by_receipt_id(self):
        receipts = emit_receipts(2)
        forged = deepcopy(receipts[1])
        forged["span_index"] = 0
        consumer = make_consumer()
        verdict = consumer.consume_span_completion(forged)
        self.assertEqual(verdict["reason"], fence.REASON_RECEIPT_ID)
        self.assertEqual(consumer.committed, ())
        self.assertEqual(consumer.expected_span_index, 0)

    def test_tampered_payload_caught_by_receipt_id(self):
        receipts = emit_receipts(1)
        forged = deepcopy(receipts[0])
        forged["payload"]["total_minor_units"] += 7
        consumer = make_consumer()
        verdict = consumer.consume_span_completion(forged)
        self.assertEqual(verdict["reason"], fence.REASON_RECEIPT_ID)
        self.assertEqual(consumer.committed, ())

    def test_tampered_receipt_id_caught(self):
        receipts = emit_receipts(1)
        forged = deepcopy(receipts[0])
        forged["receipt_id"] = "0" * 64
        consumer = make_consumer()
        verdict = consumer.consume_span_completion(forged)
        self.assertEqual(verdict["reason"], fence.REASON_RECEIPT_ID)
        self.assertEqual(consumer.committed, ())

    def test_tampered_chain_digest_caught(self):
        receipts = emit_receipts(1)
        forged = deepcopy(receipts[0])
        forged["digest"] = "0" * 64
        consumer = make_consumer()
        verdict = consumer.consume_span_completion(forged)
        self.assertEqual(verdict["reason"], fence.REASON_CHAIN)
        self.assertEqual(consumer.committed, ())

    def test_tampered_prev_digest_caught_by_receipt_id(self):
        receipts = emit_receipts(1)
        forged = deepcopy(receipts[0])
        forged["prev_digest"] = "0" * 64
        consumer = make_consumer()
        verdict = consumer.consume_span_completion(forged)
        self.assertEqual(verdict["reason"], fence.REASON_RECEIPT_ID)
        self.assertEqual(consumer.committed, ())

    def test_wrong_epoch_type_refused(self):
        receipts = emit_receipts(1)
        forged = deepcopy(receipts[0])
        forged["epoch"] = 7
        forged = resign(forged)
        consumer = make_consumer()
        verdict = consumer.consume_span_completion(forged)
        self.assertEqual(verdict["reason"], fence.REASON_EPOCH)
        self.assertEqual(consumer.committed, ())

    def test_bool_span_index_refused(self):
        receipts = emit_receipts(1)
        forged = deepcopy(receipts[0])
        forged["span_index"] = True
        forged = resign(forged)
        consumer = make_consumer()
        verdict = consumer.consume_span_completion(forged)
        self.assertEqual(verdict["reason"], fence.REASON_SPAN_INDEX)
        self.assertEqual(consumer.committed, ())

    def test_negative_span_index_refused(self):
        receipts = emit_receipts(1)
        forged = deepcopy(receipts[0])
        forged["span_index"] = -1
        forged = resign(forged)
        consumer = make_consumer()
        verdict = consumer.consume_span_completion(forged)
        self.assertEqual(verdict["reason"], fence.REASON_SPAN_INDEX)
        self.assertEqual(consumer.committed, ())

    def test_forged_allocation_caught_by_grounding(self):
        receipts = emit_receipts(1)
        forged = deepcopy(receipts[0])
        forged["payload"]["total_minor_units"] += 1
        forged = resign(forged)
        consumer = make_consumer()
        verdict = consumer.consume_span_completion(forged)
        self.assertEqual(verdict["status"], fence.REFUSED)
        self.assertEqual(verdict["reason"], fence.REASON_GROUNDING)
        self.assertIsNone(verdict["commit"])
        self.assertEqual(consumer.residual, 0)
        self.assertEqual(consumer.committed, ())
        self.assertEqual(consumer.expected_span_index, 0)

    def test_malformed_payload_with_recomputed_ids_refused(self):
        receipts = emit_receipts(1)
        forged = deepcopy(receipts[0])
        forged["payload"]["phases"][1]["weight"] = "0"
        forged = resign(forged)
        consumer = make_consumer()
        verdict = consumer.consume_span_completion(forged)
        self.assertEqual(verdict["reason"], fence.REASON_PAYLOAD)
        self.assertEqual(consumer.committed, ())

    def test_no_refusal_mutates_consumer_state(self):
        receipts = emit_receipts(2)
        forged_allocation = deepcopy(receipts[0])
        forged_allocation["payload"]["total_minor_units"] += 1
        forged_allocation = resign(forged_allocation)
        bad_inputs = [
            None,
            "receipt",
            {},
            {key: receipts[0][key] for key in receipts[0] if key != "payload"},
            receipts[1],
            forged_allocation,
        ]
        consumer = make_consumer()
        before = consumer_snapshot(consumer)
        for bad_input in bad_inputs:
            verdict = consumer.consume_span_completion(bad_input)
            self.assertEqual(verdict["status"], fence.REFUSED)
            self.assertIsNone(verdict["commit"])
            self.assertEqual(consumer_snapshot(consumer), before)
        self.assertEqual(len(consumer.refusals), len(bad_inputs))


class RegressionSpanOrderBeforeCommitTests(unittest.TestCase):
    """These tests fail on the current candidate (commit before span order)."""

    def test_regression_m04_commits_before_verifying_m02_span_order(self):
        receipts = emit_receipts(2)
        consumer = make_consumer()
        # The pre-fix behaviour demonstrably commits the out-of-order receipt
        # for span 1 on arrival...
        pre_fix = fence.current_candidate_commit_before_span_order(receipts[1])
        self.assertEqual(pre_fix["schema"], fence.COMMIT_SCHEMA)
        self.assertEqual(pre_fix["span_index"], 1)
        # ...while the fixed fence refuses it before any commit.  On a
        # candidate whose M04 still commits before verifying the M02 span
        # order, the residual/committed assertions below fail.
        verdict = consumer.consume_span_completion(receipts[1])
        self.assertEqual(verdict["status"], fence.REFUSED)
        self.assertEqual(verdict["reason"], fence.REASON_OUT_OF_ORDER)
        self.assertIsNone(verdict["commit"])
        self.assertEqual(consumer.residual, 0)
        self.assertEqual(consumer.committed, ())
        self.assertEqual(consumer.expected_span_index, 0)
        self.assertIsNone(consumer.chain_head)
        # In-order replay still reaches commit end to end.
        self.assertEqual(
            consumer.consume_span_completion(receipts[0])["status"], fence.ACCEPTED
        )
        self.assertEqual(
            consumer.consume_span_completion(receipts[1])["status"], fence.ACCEPTED
        )
        self.assertEqual(len(consumer.committed), 2)

    def test_both_sides_reject_out_of_order_span_completion_before_commit(self):
        emitter = make_emitter()
        consumer = make_consumer()
        # Callee side receives span 1 before span 0.
        receipts = emit_from(emitter, 2)
        callee = consumer.consume_span_completion(receipts[1])
        self.assertEqual(callee["status"], fence.REFUSED)
        self.assertEqual(callee["reason"], fence.REASON_OUT_OF_ORDER)
        self.assertEqual(consumer.residual, 0)
        self.assertEqual(consumer.committed, ())
        # Caller side is asked for span 1 before span 0 exists.
        other = make_emitter()
        caller = other.emit_span_completion(1, make_payload())
        self.assertEqual(caller["status"], fence.REFUSED)
        self.assertEqual(caller["reason"], fence.REASON_OUT_OF_ORDER)
        self.assertIsNone(caller["span_completion_receipt"])
        self.assertEqual(other.next_span_index, 0)
        self.assertEqual(other.issued_receipts, ())


class ResultShapeAndDeterminismTests(unittest.TestCase):
    def test_result_shape_carries_source_refs(self):
        receipts = emit_receipts(2)
        consumer = make_consumer()
        accepted = consumer.consume_span_completion(receipts[0])
        refused = consumer.consume_span_completion(receipts[1])
        for verdict in (accepted, refused):
            self.assertEqual(verdict["schema"], fence.RESULT_SCHEMA)
            self.assertEqual(verdict["source_refs"], list(fence.SOURCE_REFS))
            self.assertIn(verdict["status"], (fence.ACCEPTED, fence.REFUSED))
            self.assertEqual(verdict["accepted"], verdict["status"] == fence.ACCEPTED)
            self.assertEqual(verdict["refused"], verdict["status"] == fence.REFUSED)
            self.assertNotEqual(verdict["accepted"], verdict["refused"])

    def test_refusal_reasons_are_deterministic(self):
        receipts = emit_receipts(2)
        reasons_by_run = []
        for _ in range(2):
            consumer = make_consumer()
            sequence = [
                consumer.consume_span_completion(None)["reason"],
                consumer.consume_span_completion(42)["reason"],
                consumer.consume_span_completion(receipts[1])["reason"],
            ]
            reasons_by_run.append(sequence)
        self.assertEqual(reasons_by_run[0], reasons_by_run[1])
        self.assertEqual(
            reasons_by_run[0],
            [
                fence.REASON_MISSING,
                fence.REASON_INVALID,
                fence.REASON_OUT_OF_ORDER,
            ],
        )
        emitter_runs = []
        for _ in range(2):
            emitter = make_emitter()
            sequence = [
                emitter.emit_span_completion(1, make_payload())["reason"],
                emitter.emit_span_completion(None, make_payload())["reason"],
                emitter.emit_span_completion(0, None)["reason"],
            ]
            emitter_runs.append(sequence)
        self.assertEqual(emitter_runs[0], emitter_runs[1])
        self.assertEqual(
            emitter_runs[0],
            [
                fence.REASON_OUT_OF_ORDER,
                fence.REASON_SPAN_INDEX,
                fence.REASON_PAYLOAD,
            ],
        )

    def test_no_refusal_mutates_emitter_state(self):
        emitter = make_emitter()
        before = emitter_snapshot(emitter)
        bad_cases = [
            (9, make_payload()),
            (None, make_payload()),
            (-3, make_payload()),
            (0, None),
            (0, {"total_minor_units": 1000}),
        ]
        for span_index, payload in bad_cases:
            outcome = emitter.emit_span_completion(span_index, payload)
            self.assertEqual(outcome["status"], fence.REFUSED)
            self.assertEqual(emitter_snapshot(emitter), before)
        self.assertEqual(len(emitter.refusals), len(bad_cases))
        self.assertEqual(
            set(emitter.refusals),
            {
                fence.REASON_OUT_OF_ORDER,
                fence.REASON_SPAN_INDEX,
                fence.REASON_PAYLOAD,
            },
        )


if __name__ == "__main__":
    unittest.main()
