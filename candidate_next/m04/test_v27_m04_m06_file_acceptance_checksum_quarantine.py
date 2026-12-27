"""Nominal, boundary and adversarial tests for M04→M06 checksum quarantine."""
import copy
import hashlib
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m04_m06_file_acceptance_checksum_quarantine import (
    ACCEPTANCE_SCHEMA, QUARANTINE_SCHEMA, READBACK_SCHEMA, AcceptanceError,
    MAX_FILE_BYTES, REASON_CHECKSUM_MISMATCH, REASON_FILE_UNVERIFIABLE,
    REASON_MALFORMED_RECEIPT, REASON_MISSING_RECEIPT, REASON_REVISION_MISMATCH,
    RECOVERY_ACTION, STATUS_ACCEPTED, STATUS_QUARANTINED, STATUS_REJECTED,
    accept_file, m06_readback, readback_mobile, receipt_violations,
    sha256_hex, submit_acceptance,
)

REVISION = "f402cfe3dc03e44310e3da518425b8435ca59781"
OTHER_REVISION = "adee5bb4ca3c34289364fe5d5339ac7ed082f552"
CONTENT = b"mission dossier v27\n"


class _Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="m04-quarantine-")
        self.addCleanup(self._tmp.cleanup)
        self.dir = pathlib.Path(self._tmp.name)

    def write(self, name, data):
        path = self.dir / name
        path.write_bytes(data)
        return path

    def accept(self, name="dossier.txt", data=CONTENT, revision=REVISION,
               submission="submit-1", declared=None):
        path = self.write(name, data)
        return accept_file(submission, path, revision, declared_sha256=declared)


class TestAcceptanceNominal(_Base):
    def test_real_caller_gets_revision_pinned_receipt(self):
        receipt = self.accept()
        self.assertEqual(receipt["schema"], ACCEPTANCE_SCHEMA)
        self.assertEqual(receipt["status"], STATUS_ACCEPTED)
        self.assertEqual(receipt["revision"], REVISION)
        self.assertEqual(receipt["file_sha256"], hashlib.sha256(CONTENT).hexdigest())
        self.assertEqual(receipt["byte_size"], len(CONTENT))
        self.assertEqual(receipt["file_name"], "dossier.txt")
        self.assertRegex(receipt["receipt_id"], r"[0-9a-f]{32}")
        self.assertEqual(receipt_violations(receipt), [])

    def test_receipt_is_deterministic_for_identical_input(self):
        first = self.accept()
        second = self.accept()
        self.assertEqual(first, second)

    def test_receipt_id_and_digest_distinct_per_content(self):
        left = self.accept(name="a.txt", data=b"alpha\n", submission="s-a")
        right = self.accept(name="a.txt", data=b"beta\n", submission="s-a")
        self.assertNotEqual(left["receipt_id"], right["receipt_id"])
        self.assertNotEqual(left["receipt_sha256"], right["receipt_sha256"])

    def test_matching_declared_checksum_accepted(self):
        receipt = self.accept(declared=sha256_hex(CONTENT))
        self.assertEqual(receipt["schema"], ACCEPTANCE_SCHEMA)
        self.assertEqual(receipt["file_sha256"], sha256_hex(CONTENT))

    def test_submit_acceptance_alias_is_the_same_path(self):
        self.assertIs(submit_acceptance, accept_file)

    def test_readback_alias_exists(self):
        self.assertIs(readback_mobile, m06_readback)


class TestAcceptanceQuarantine(_Base):
    def test_checksum_mismatch_quarantined_before_handoff(self):
        receipt = self.accept(declared="a" * 64)
        self.assertEqual(receipt["schema"], QUARANTINE_SCHEMA)
        self.assertNotEqual(receipt["schema"], ACCEPTANCE_SCHEMA)
        self.assertEqual(receipt["reason"], REASON_CHECKSUM_MISMATCH)
        self.assertEqual(receipt["file_name"], "dossier.txt")
        self.assertEqual(receipt["expected_sha256"], "a" * 64)
        self.assertEqual(receipt["observed_sha256"], sha256_hex(CONTENT))
        self.assertEqual(receipt["recovery_action"], RECOVERY_ACTION)

    def test_quarantine_receipt_is_self_describing(self):
        receipt = self.accept(declared="b" * 64)
        core = {k: v for k, v in receipt.items() if k != "quarantine_sha256"}
        self.assertEqual(receipt["quarantine_sha256"], sha256_hex(
            json.dumps(core, sort_keys=True, separators=(",", ":"),
                       ensure_ascii=False).encode("utf-8")))
        self.assertIn("does not match", receipt["detail"])
        self.assertIn("file dossier.txt", receipt["detail"])

    def test_missing_source_file_fails_closed(self):
        with self.assertRaises(AcceptanceError) as ctx:
            accept_file("s-1", self.dir / "absent.txt", REVISION)
        self.assertEqual(ctx.exception.reason, "FILE_MISSING")

    def test_invalid_submission_id_rejected(self):
        path = self.write("d.txt", CONTENT)
        for bad in ("", "UPPER", "spaces here", "x" * 65, None, 7):
            with self.subTest(submission=bad):
                with self.assertRaises(AcceptanceError) as ctx:
                    accept_file(bad, path, REVISION)
                self.assertEqual(ctx.exception.reason, "INVALID_SUBMISSION_ID")

    def test_invalid_revision_rejected(self):
        path = self.write("d.txt", CONTENT)
        for bad in ("", "   ", None, 42, "r" * 129, "bad\x00rev"):
            with self.subTest(revision=bad):
                with self.assertRaises(AcceptanceError) as ctx:
                    accept_file("s-1", path, bad)
                self.assertEqual(ctx.exception.reason, "INVALID_REVISION")

    def test_invalid_declared_checksum_rejected(self):
        for bad in ("", "A" * 64, "z" * 64, "g" * 64, "a" * 63, 123, b"a" * 64):
            with self.subTest(declared=bad):
                path = self.write("d.txt", CONTENT)
                with self.assertRaises(AcceptanceError) as ctx:
                    accept_file("s-1", path, REVISION, declared_sha256=bad)
                self.assertEqual(ctx.exception.reason, "INVALID_DECLARED_CHECKSUM")

    def test_oversized_file_rejected(self):
        path = self.write("big.bin", b"x" * (MAX_FILE_BYTES + 1))
        with self.assertRaises(AcceptanceError) as ctx:
            accept_file("s-1", path, REVISION)
        self.assertEqual(ctx.exception.reason, "FILE_TOO_LARGE")


class TestReadbackNominal(_Base):
    def test_m06_reads_back_receipt_on_mobile(self):
        receipt = self.accept()
        state = {}
        result = m06_readback(receipt, revision=REVISION,
                              file_path=self.dir / "dossier.txt", mobile_state=state)
        self.assertEqual(result["schema"], READBACK_SCHEMA)
        self.assertEqual(result["status"], STATUS_ACCEPTED)
        self.assertIsNone(result["reason"])
        self.assertEqual(result["revision"], REVISION)
        self.assertIsNotNone(result["handoff"])
        self.assertEqual(result["handoff"]["file_sha256"], sha256_hex(CONTENT))
        self.assertIn("dossier.txt", result["user_message"])
        self.assertTrue(state["confirmation"]["confirmed"])
        self.assertEqual(result["mobile_confirmation"], state["confirmation"])
        self.assertEqual(result["mobile_confirmation"]["receipt_id"],
                         receipt["receipt_id"])

    def test_readback_does_not_mutate_the_receipt(self):
        receipt = self.accept()
        before = copy.deepcopy(receipt)
        m06_readback(receipt, revision=REVISION, file_path=self.dir / "dossier.txt")
        self.assertEqual(receipt, before)

    def test_acceptance_time_quarantine_readback_names_file_and_recovery(self):
        receipt = self.accept(declared="c" * 64)
        state = {}
        result = m06_readback(receipt, revision=REVISION,
                              file_path=self.dir / "dossier.txt", mobile_state=state)
        self.assertEqual(result["status"], STATUS_QUARANTINED)
        self.assertEqual(result["reason"], REASON_CHECKSUM_MISMATCH)
        self.assertIn("dossier.txt", result["user_message"])
        self.assertIn(RECOVERY_ACTION, result["user_message"])
        self.assertIsNone(result["handoff"])
        self.assertIsNone(result["mobile_confirmation"])
        self.assertEqual(state, {})

    def test_confirmation_is_deterministic_across_readbacks(self):
        self.accept()
        path = self.dir / "dossier.txt"
        first = m06_readback(self.accept(), revision=REVISION, file_path=path)
        second = m06_readback(self.accept(), revision=REVISION, file_path=path)
        self.assertEqual(first["mobile_confirmation"], second["mobile_confirmation"])
        self.assertEqual(first["handoff"], second["handoff"])


class TestReadbackChecksumQuarantine(_Base):
    def test_changed_checksum_denied_with_quarantine_receipt(self):
        receipt = self.accept()
        path = self.write("dossier.txt", CONTENT + b"tampered after acceptance\n")
        state = {}
        result = m06_readback(receipt, revision=REVISION, file_path=path,
                              mobile_state=state)
        self.assertEqual(result["status"], STATUS_QUARANTINED)
        self.assertEqual(result["reason"], REASON_CHECKSUM_MISMATCH)
        self.assertIsNone(result["handoff"])
        quarantine = result["quarantine"]
        self.assertEqual(quarantine["schema"], QUARANTINE_SCHEMA)
        self.assertEqual(quarantine["expected_sha256"], sha256_hex(CONTENT))
        self.assertEqual(quarantine["observed_sha256"],
                         sha256_hex(CONTENT + b"tampered after acceptance\n"))
        self.assertEqual(quarantine["file_name"], "dossier.txt")
        self.assertEqual(quarantine["recovery_action"], RECOVERY_ACTION)
        self.assertEqual(state, {})
        self.assertIsNone(result["mobile_confirmation"])
        self.assertIn("dossier.txt", result["user_message"])
        self.assertIn(RECOVERY_ACTION, result["user_message"])

    def test_single_byte_flip_is_quarantined(self):
        receipt = self.accept()
        flipped = bytearray(CONTENT)
        flipped[0] ^= 0x01
        result = m06_readback(receipt, revision=REVISION,
                              file_path=self.write("dossier.txt", bytes(flipped)))
        self.assertEqual(result["status"], STATUS_QUARANTINED)
        self.assertIsNone(result["handoff"])

    def test_removed_file_is_quarantined(self):
        receipt = self.accept()
        path = self.write("dossier.txt", CONTENT)
        path.unlink()
        state = {}
        result = m06_readback(receipt, revision=REVISION, file_path=path,
                              mobile_state=state)
        self.assertEqual(result["status"], STATUS_QUARANTINED)
        self.assertEqual(result["reason"], REASON_FILE_UNVERIFIABLE)
        self.assertIsNone(result["handoff"])
        self.assertEqual(state, {})
        self.assertIn("dossier.txt", result["user_message"])
        self.assertIn(RECOVERY_ACTION, result["user_message"])

    def test_oversized_file_at_readback_is_quarantined(self):
        receipt = self.accept()
        path = self.write("dossier.txt", b"y" * (MAX_FILE_BYTES + 1))
        result = m06_readback(receipt, revision=REVISION, file_path=path)
        self.assertEqual(result["status"], STATUS_QUARANTINED)
        self.assertEqual(result["reason"], REASON_FILE_UNVERIFIABLE)
        self.assertIsNone(result["handoff"])

    def test_restored_content_is_accepted_again(self):
        receipt = self.accept()
        path = self.write("dossier.txt", CONTENT + b"tampered\n")
        quarantined = m06_readback(receipt, revision=REVISION, file_path=path)
        self.assertEqual(quarantined["status"], STATUS_QUARANTINED)
        path.write_bytes(CONTENT)
        state = {}
        accepted = m06_readback(receipt, revision=REVISION, file_path=path,
                                mobile_state=state)
        self.assertEqual(accepted["status"], STATUS_ACCEPTED)
        self.assertTrue(state["confirmation"]["confirmed"])


class TestReadbackRejections(_Base):
    def test_missing_receipt_rejected_without_mobile_state(self):
        state = {}
        result = m06_readback(None, revision=REVISION,
                              file_path=self.dir / "dossier.txt", mobile_state=state)
        self.assertEqual(result["status"], STATUS_REJECTED)
        self.assertEqual(result["reason"], REASON_MISSING_RECEIPT)
        self.assertIsNone(result["mobile_confirmation"])
        self.assertIsNone(result["handoff"])
        self.assertEqual(state, {})

    def test_malformed_receipt_rejected_without_mobile_state(self):
        valid = self.accept()
        forged = copy.deepcopy(valid)
        forged["file_name"] = "../escape.txt"
        core = {k: v for k, v in forged.items() if k != "receipt_sha256"}
        forged["receipt_sha256"] = sha256_hex(
            json.dumps(core, sort_keys=True, separators=(",", ":"),
                       ensure_ascii=False).encode("utf-8"))
        cases = {
            "not_an_object": "just a string",
            "empty_object": {},
            "list": [valid],
            "missing_revision": {k: v for k, v in valid.items()
                                 if k != "revision"},
            "unknown_field": dict(valid, extra="field"),
            "wrong_schema": dict(valid, schema="jarvis.other.v1"),
            "bad_sha_format": dict(valid, file_sha256="z" * 64),
            "tampered_size_kept_digest": dict(valid, byte_size=999),
            "forged_file_name_with_fresh_digest": forged,
        }
        for label, receipt in cases.items():
            with self.subTest(case=label):
                state = {}
                result = m06_readback(receipt, revision=REVISION,
                                      file_path=self.dir / "dossier.txt",
                                      mobile_state=state)
                self.assertEqual(result["status"], STATUS_REJECTED)
                self.assertEqual(result["reason"], REASON_MALFORMED_RECEIPT)
                self.assertIsNone(result["mobile_confirmation"])
                self.assertIsNone(result["handoff"])
                self.assertEqual(state, {})

    def test_non_dict_receipt_rejected(self):
        for receipt in (42, ["receipt"], "receipt", 3.14):
            with self.subTest(receipt=receipt):
                result = m06_readback(receipt, revision=REVISION,
                                      file_path=self.dir / "dossier.txt")
                self.assertEqual(result["status"], STATUS_REJECTED)
                self.assertEqual(result["reason"], REASON_MALFORMED_RECEIPT)

    def test_revision_pinned_receipt_rejected_at_other_revision(self):
        receipt = self.accept()
        state = {}
        result = m06_readback(receipt, revision=OTHER_REVISION,
                              file_path=self.dir / "dossier.txt", mobile_state=state)
        self.assertEqual(result["status"], STATUS_REJECTED)
        self.assertEqual(result["reason"], REASON_REVISION_MISMATCH)
        self.assertEqual(state, {})
        self.assertIsNone(result["handoff"])

    def test_tampered_quarantine_receipt_rejected(self):
        quarantine = self.accept(declared="d" * 64)
        quarantine["detail"] = "attacker cleared the mismatch"
        state = {}
        result = m06_readback(quarantine, revision=REVISION,
                              file_path=self.dir / "dossier.txt", mobile_state=state)
        self.assertEqual(result["status"], STATUS_REJECTED)
        self.assertEqual(result["reason"], REASON_MALFORMED_RECEIPT)
        self.assertEqual(state, {})

    def test_quarantine_receipt_missing_field_rejected(self):
        quarantine = self.accept(declared="e" * 64)
        del quarantine["recovery_action"]
        result = m06_readback(quarantine, revision=REVISION,
                              file_path=self.dir / "dossier.txt")
        self.assertEqual(result["status"], STATUS_REJECTED)
        self.assertEqual(result["reason"], REASON_MALFORMED_RECEIPT)

    def test_invalid_readback_revision_fails_closed(self):
        receipt = self.accept()
        with self.assertRaises(AcceptanceError) as ctx:
            m06_readback(receipt, revision="", file_path=self.dir / "dossier.txt")
        self.assertEqual(ctx.exception.reason, "INVALID_REVISION")


class TestBoundary(_Base):
    def test_empty_file_accepted_and_read_back(self):
        receipt = self.accept(name="empty.bin", data=b"")
        self.assertEqual(receipt["byte_size"], 0)
        self.assertEqual(receipt_violations(receipt), [])
        state = {}
        result = m06_readback(receipt, revision=REVISION,
                              file_path=self.dir / "empty.bin", mobile_state=state)
        self.assertEqual(result["status"], STATUS_ACCEPTED)
        self.assertTrue(state["confirmation"]["confirmed"])

    def test_maximum_size_file_accepted(self):
        blob = b"m" * MAX_FILE_BYTES
        receipt = self.accept(name="max.bin", data=blob)
        self.assertEqual(receipt["byte_size"], MAX_FILE_BYTES)
        result = m06_readback(receipt, revision=REVISION,
                              file_path=self.dir / "max.bin")
        self.assertEqual(result["status"], STATUS_ACCEPTED)

    def test_longest_valid_revision_accepted(self):
        revision = "r" * 128
        receipt = self.accept(revision=revision)
        self.assertEqual(receipt["revision"], revision)
        result = m06_readback(receipt, revision=revision,
                              file_path=self.dir / "dossier.txt")
        self.assertEqual(result["status"], STATUS_ACCEPTED)
        with self.assertRaises(AcceptanceError):
            m06_readback(receipt, revision="r" * 129,
                         file_path=self.dir / "dossier.txt")

    def test_receipt_violations_flag_tampering(self):
        receipt = self.accept()
        receipt["revision"] = OTHER_REVISION
        self.assertTrue(any("digest" in p for p in receipt_violations(receipt)))

    def test_empty_mobile_state_mapping_is_preserved_until_accepted(self):
        self.accept()
        state = {"existing": True}
        result = m06_readback(None, revision=REVISION,
                              file_path=self.dir / "dossier.txt", mobile_state=state)
        self.assertEqual(result["status"], STATUS_REJECTED)
        self.assertEqual(state, {"existing": True})


if __name__ == "__main__":
    unittest.main()
