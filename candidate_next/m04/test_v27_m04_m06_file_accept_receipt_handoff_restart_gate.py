import hashlib
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m04_m06_file_accept_receipt_handoff_restart_gate import (
    EMITTER_M04,
    HANDOFF_SCHEMA,
    M04ReceiptGate,
    M06DigestReadback,
    RECEIPT_SCHEMA,
    REASON_DIGEST_MISMATCH,
    REASON_HANDOFF_MISMATCH,
    REASON_MALFORMED_RECEIPT,
    REASON_MISSING_RECEIPT,
    REASON_RECEIPT_IDENTITY_UNBOUND,
    ReceiptError,
    bind_handoff,
    derive_receipt_id,
    receipt_digest,
    run_restart_sequence,
)

FILE_SHA = hashlib.sha256(b"mission payload").hexdigest()
FILE_ID = "mission.bin"


def make_receipt(file_id=FILE_ID, file_sha256=FILE_SHA):
    gate = M04ReceiptGate()
    return gate.emit(file_id, file_sha256)


class TestNominal(unittest.TestCase):
    def test_emit_returns_bound_receipt_with_stable_digest(self):
        receipt = make_receipt()
        self.assertEqual(receipt["schema"], RECEIPT_SCHEMA)
        self.assertEqual(receipt["emitter"], EMITTER_M04)
        self.assertEqual(receipt["status"], "ACCEPTED")
        self.assertEqual(
            receipt["receipt_id"], derive_receipt_id(FILE_ID, FILE_SHA))
        self.assertEqual(receipt["digest"], receipt_digest(receipt))

    def test_restart_sequence_reads_same_digest_exactly_once(self):
        gate = M04ReceiptGate()
        reader = M06DigestReadback()
        result = run_restart_sequence(gate, reader, FILE_ID, FILE_SHA)

        pre_crash_digest = receipt_digest(make_receipt())
        self.assertEqual(result["digest"], pre_crash_digest)
        self.assertEqual(result["readback"]["digest"], pre_crash_digest)
        self.assertEqual(result["emission_count"], 1)
        self.assertEqual(result["confirmed_count"], 1)
        self.assertEqual(reader.confirmed_count, 1)
        self.assertEqual(reader.confirmed_receipts[0]["digest"],
                         pre_crash_digest)

    def test_current_candidate_fails_then_handoff_fix_passes(self):
        current_candidate = M06DigestReadback(bind_receipt_identity=False)
        with self.assertRaises(ReceiptError) as ctx:
            run_restart_sequence(M04ReceiptGate(), current_candidate,
                                 FILE_ID, FILE_SHA)
        self.assertEqual(ctx.exception.reason, REASON_RECEIPT_IDENTITY_UNBOUND)

        fixed = M06DigestReadback(bind_receipt_identity=True)
        result = run_restart_sequence(M04ReceiptGate(), fixed, FILE_ID,
                                      FILE_SHA)
        self.assertEqual(result["confirmed_count"], 1)
        self.assertEqual(result["emission_count"], 1)

    def test_duplicate_restart_replay_emits_no_second_receipt(self):
        gate = M04ReceiptGate()
        reader = M06DigestReadback()
        first = run_restart_sequence(gate, reader, FILE_ID, FILE_SHA)
        second = run_restart_sequence(gate, reader, FILE_ID, FILE_SHA)

        self.assertEqual(gate.emission_count, 1)
        self.assertEqual(first["digest"], second["digest"])
        self.assertEqual(first["readback"], second["readback"])
        self.assertEqual(reader.confirmed_count, 1)

    def test_handoff_binds_receipt_identity(self):
        receipt = make_receipt()
        handoff = bind_handoff(receipt)
        self.assertEqual(handoff["schema"], HANDOFF_SCHEMA)
        self.assertTrue(handoff["bound"])
        self.assertEqual(handoff["receipt_id"], receipt["receipt_id"])
        self.assertEqual(handoff["file_id"], receipt["file_id"])
        self.assertEqual(handoff["emitter"], receipt["emitter"])


class TestBoundary(unittest.TestCase):
    def test_repeated_emit_returns_identical_receipt(self):
        gate = M04ReceiptGate()
        first = gate.emit(FILE_ID, FILE_SHA)
        replay = gate.emit(FILE_ID, FILE_SHA)
        self.assertEqual(first, replay)
        self.assertEqual(gate.emission_count, 1)
        self.assertEqual(len(gate.emitted_receipts), 1)

    def test_repeated_readback_is_idempotent(self):
        reader = M06DigestReadback()
        receipt = make_receipt()
        handoff = bind_handoff(receipt)
        one = reader.readback(receipt, handoff)
        two = reader.readback(receipt, handoff)
        self.assertEqual(one, two)
        self.assertEqual(reader.confirmed_count, 1)
        self.assertEqual(reader.readback_calls, 2)

    def test_distinct_files_emit_distinct_receipts(self):
        gate = M04ReceiptGate()
        other_sha = hashlib.sha256(b"other payload").hexdigest()
        first = gate.emit(FILE_ID, FILE_SHA)
        second = gate.emit("other.bin", other_sha)
        self.assertNotEqual(first["receipt_id"], second["receipt_id"])
        self.assertEqual(gate.emission_count, 2)

    def test_max_length_file_id_accepted_longer_rejected(self):
        gate = M04ReceiptGate()
        ok = gate.emit("a" * 256, FILE_SHA)
        self.assertEqual(len(ok["receipt_id"]), 16)
        with self.assertRaises(ReceiptError) as ctx:
            gate.emit("a" * 257, FILE_SHA)
        self.assertEqual(ctx.exception.reason, REASON_MALFORMED_RECEIPT)

    def test_receipt_with_zero_digest_fields_recomputed(self):
        receipt = make_receipt()
        self.assertEqual(len(receipt["digest"]), 64)
        self.assertEqual(receipt_digest(receipt), receipt["digest"])

    def test_handoff_rejects_non_mapping_and_missing_fields(self):
        with self.assertRaises(ReceiptError) as ctx:
            bind_handoff("not-a-receipt")
        self.assertEqual(ctx.exception.reason, REASON_MALFORMED_RECEIPT)
        with self.assertRaises(ReceiptError) as ctx:
            bind_handoff({"receipt_id": "x"})
        self.assertEqual(ctx.exception.reason, REASON_MALFORMED_RECEIPT)


class TestNegative(unittest.TestCase):
    def test_mutated_digest_field_rejected_with_stable_reason(self):
        gate = M04ReceiptGate()
        reader = M06DigestReadback()
        receipt = gate.emit(FILE_ID, FILE_SHA)
        handoff = bind_handoff(receipt)

        mutated = dict(receipt)
        mutated["digest"] = "0" * 64  # mutated between emission and readback
        with self.assertRaises(ReceiptError) as ctx:
            reader.readback(mutated, handoff)
        self.assertEqual(ctx.exception.reason, REASON_DIGEST_MISMATCH)
        self.assertEqual(reader.confirmed_count, 0)

        again = dict(receipt)
        again["digest"] = "f" * 64
        with self.assertRaises(ReceiptError) as ctx:
            reader.readback(again, handoff)
        self.assertEqual(ctx.exception.reason, REASON_DIGEST_MISMATCH)
        self.assertEqual(reader.confirmed_count, 0)

    def test_mutated_content_then_recomputed_digest_still_rejected(self):
        reader = M06DigestReadback()
        receipt = make_receipt()
        handoff = bind_handoff(receipt)

        forged = dict(receipt)
        forged["file_sha256"] = hashlib.sha256(b"tampered").hexdigest()
        forged["digest"] = receipt_digest(forged)
        with self.assertRaises(ReceiptError) as ctx:
            reader.readback(forged, handoff)
        self.assertEqual(ctx.exception.reason, REASON_DIGEST_MISMATCH)
        self.assertEqual(reader.confirmed_count, 0)

    def test_mutated_status_rejected_as_malformed(self):
        reader = M06DigestReadback()
        receipt = make_receipt()
        handoff = bind_handoff(receipt)
        forged = dict(receipt)
        forged["status"] = "REJECTED"
        forged["digest"] = receipt_digest(forged)
        with self.assertRaises(ReceiptError) as ctx:
            reader.readback(forged, handoff)
        self.assertEqual(ctx.exception.reason, REASON_MALFORMED_RECEIPT)

    def test_missing_receipt_rejected(self):
        reader = M06DigestReadback()
        with self.assertRaises(ReceiptError) as ctx:
            reader.readback(None, None)
        self.assertEqual(ctx.exception.reason, REASON_MISSING_RECEIPT)

    def test_replay_with_different_content_digest_rejected(self):
        gate = M04ReceiptGate()
        original = gate.emit(FILE_ID, FILE_SHA)
        other_sha = hashlib.sha256(b"changed payload").hexdigest()
        with self.assertRaises(ReceiptError) as ctx:
            gate.emit(FILE_ID, other_sha)
        self.assertEqual(ctx.exception.reason, REASON_DIGEST_MISMATCH)
        self.assertEqual(gate.emission_count, 1)
        self.assertEqual(gate.emitted_receipts[0]["digest"],
                         original["digest"])

    def test_readback_without_handoff_rejected_when_bound(self):
        reader = M06DigestReadback()
        receipt = make_receipt()
        with self.assertRaises(ReceiptError) as ctx:
            reader.readback(receipt, None)
        self.assertEqual(ctx.exception.reason, REASON_RECEIPT_IDENTITY_UNBOUND)
        self.assertEqual(reader.confirmed_count, 0)

    def test_handoff_with_wrong_identity_rejected(self):
        reader = M06DigestReadback()
        receipt = make_receipt()
        handoff = bind_handoff(receipt)
        forged = dict(handoff)
        forged["receipt_id"] = "deadbeefdeadbeef"
        with self.assertRaises(ReceiptError) as ctx:
            reader.readback(receipt, forged)
        self.assertEqual(ctx.exception.reason, REASON_HANDOFF_MISMATCH)
        self.assertEqual(reader.confirmed_count, 0)

    def test_unbound_handoff_flag_rejected(self):
        reader = M06DigestReadback()
        receipt = make_receipt()
        handoff = bind_handoff(receipt)
        forged = dict(handoff)
        forged["bound"] = False
        with self.assertRaises(ReceiptError) as ctx:
            reader.readback(receipt, forged)
        self.assertEqual(ctx.exception.reason, REASON_HANDOFF_MISMATCH)

    def test_handoff_with_extra_field_rejected(self):
        reader = M06DigestReadback()
        receipt = make_receipt()
        handoff = bind_handoff(receipt)
        forged = dict(handoff)
        forged["attacker"] = "extra"
        with self.assertRaises(ReceiptError) as ctx:
            reader.readback(receipt, forged)
        self.assertEqual(ctx.exception.reason, REASON_MALFORMED_RECEIPT)

    def test_foreign_emitter_receipt_rejected(self):
        reader = M06DigestReadback()
        receipt = make_receipt()
        handoff = bind_handoff(receipt)
        forged = dict(receipt)
        forged["emitter"] = "M06"
        forged["digest"] = receipt_digest(forged)
        with self.assertRaises(ReceiptError) as ctx:
            reader.readback(forged, handoff)
        self.assertEqual(ctx.exception.reason, REASON_MALFORMED_RECEIPT)

    def test_invalid_inputs_rejected_before_receipt(self):
        gate = M04ReceiptGate()
        for file_id, file_sha in ((None, FILE_SHA), ("", FILE_SHA),
                                  (FILE_ID, "not-a-sha"), (FILE_ID, None),
                                  (FILE_ID, "abc")):
            with self.assertRaises(ReceiptError) as ctx:
                gate.emit(file_id, file_sha)
            self.assertEqual(ctx.exception.reason, REASON_MALFORMED_RECEIPT)
        self.assertEqual(gate.emission_count, 0)

    def test_truncated_receipt_rejected(self):
        reader = M06DigestReadback()
        receipt = make_receipt()
        handoff = bind_handoff(receipt)
        truncated = dict(receipt)
        del truncated["digest"]
        with self.assertRaises(ReceiptError) as ctx:
            reader.readback(truncated, handoff)
        self.assertEqual(ctx.exception.reason, REASON_MALFORMED_RECEIPT)
        self.assertEqual(reader.confirmed_count, 0)

    def test_foreign_schema_receipt_rejected(self):
        reader = M06DigestReadback()
        receipt = make_receipt()
        handoff = bind_handoff(receipt)
        forged = dict(receipt)
        forged["schema"] = "jarvis.m06.fake.v1"
        forged["digest"] = receipt_digest(forged)
        with self.assertRaises(ReceiptError) as ctx:
            reader.readback(forged, handoff)
        self.assertEqual(ctx.exception.reason, REASON_MALFORMED_RECEIPT)


if __name__ == "__main__":
    unittest.main()
