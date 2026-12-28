"""Tests for v27_m04_file_accept_digest_restart_gate (M04/F04, synthetic data only).

Covers the nominal restart story (crash between file commit and receipt write,
digest match accepted exactly once, idempotent reconciliation), boundaries
(empty content, size limits, identifier/key validation) and adversarial cases
(tampered / truncated / foreign / orphaned / corrupted records).  No test is
skipped, there is no network access and nothing outside the temporary scratch
or the in-memory store is touched.
"""
import hashlib
import json
import pathlib
import re
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_m04_file_accept_digest_restart_gate as gate


def digest_of(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def receipt_bytes(receipt_id, file_id, claimed_digest):
    return (json.dumps({
        "schema": gate.RECEIPT_SCHEMA,
        "receipt_id": receipt_id,
        "file_id": file_id,
        "file_sha256": claimed_digest,
    }, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def snapshot(store):
    return {key: store.read(key) for key in store.keys()}


class GateTestCase(unittest.TestCase):
    def setUp(self):
        self.store = gate.MemoryStore()
        self.gate = gate.FileAcceptDigestRestartGate(self.store)

    def restart(self):
        """A restart = a fresh gate over the surviving store."""
        self.gate = gate.FileAcceptDigestRestartGate(self.store)
        return self.gate

    def commit(self, file_id="doc-1", content=b"payload one\n", **kw):
        return self.gate.commit_file(file_id, content, **kw)

    def commit_and_receipt(self, file_id="doc-1", content=b"payload one\n",
                           receipt_id="rcpt-1"):
        record = self.commit(file_id, content)
        self.gate.write_receipt(file_id, receipt_id, record["file_sha256"])
        return record


# ---------------------------------------------------------------------------
# Nominal acceptance
# ---------------------------------------------------------------------------


class TestNominal(GateTestCase):
    def test_matching_receipt_is_accepted_with_marker(self):
        content = b"nominal payload\n"
        self.commit_and_receipt(content=content)
        report = self.restart().reconcile()
        outcome = report.outcome_for("doc-1")
        self.assertEqual(outcome.status, gate.STATUS_ACCEPTED)
        self.assertIsNone(outcome.error_code)
        self.assertTrue(outcome.marker_written)
        self.assertTrue(report.is_accepted("doc-1"))
        self.assertTrue(self.gate.is_accepted("doc-1"))
        self.assertEqual(outcome.file_sha256, digest_of(content))
        self.assertEqual(outcome.receipt_digest, digest_of(content))
        self.assertEqual(outcome.acceptance_count, 1)
        self.assertEqual(report.accepted_ids(), ["doc-1"])

    def test_crash_between_commit_and_receipt_mismatch_fails_closed(self):
        # commit lands, the process dies before the receipt write, then a
        # receipt shows up whose digest does not match the committed file
        content = b"the committed bytes\n"
        self.commit(content=content)
        self.restart()
        self.gate.write_receipt("doc-1", "rcpt-bad", digest_of(b"other bytes\n"))
        report = self.gate.reconcile()
        outcome = report.outcome_for("doc-1")
        self.assertEqual(outcome.status, gate.STATUS_REJECTED)
        self.assertEqual(outcome.error_code, gate.ERR_DIGEST_MISMATCH)
        self.assertTrue(outcome.fail_closed)
        self.assertFalse(report.is_accepted("doc-1"))
        self.assertFalse(self.gate.is_accepted("doc-1"))
        self.assertEqual(report.accepted_ids(), [])
        self.assertFalse(self.store.exists(gate.marker_key("doc-1")))
        self.assertIsNone(self.gate.accepted_marker("doc-1"))
        self.assertEqual(self.gate.acceptance_state("doc-1"), gate.STATUS_REJECTED)

    def test_matching_receipt_digest_is_read_back_exactly_once(self):
        self.commit_and_receipt()
        first = self.restart().reconcile()
        self.assertEqual(first.outcome_for("doc-1").receipt_reads, 1)
        self.assertEqual(self.gate.receipt_read_count("doc-1"), 1)
        for _ in range(3):
            self.restart()
            report = self.gate.reconcile()
            outcome = report.outcome_for("doc-1")
            self.assertEqual(outcome.status, gate.STATUS_ACCEPTED)
            self.assertFalse(outcome.marker_written)
            self.assertEqual(outcome.acceptance_count, 1)
            self.assertEqual(outcome.receipt_reads, 1)
        self.assertEqual(self.gate.receipt_read_count("doc-1"), 1)
        self.assertEqual(self.store.write_count(gate.marker_key("doc-1")), 1)

    def test_acceptance_state_is_idempotent_across_restarts(self):
        self.commit_and_receipt()
        self.restart().reconcile()
        baseline = None
        for _ in range(3):
            self.restart()
            entries = [e.to_dict() for e in self.gate.reconcile().entries]
            if baseline is None:
                baseline = entries
            self.assertEqual(entries, baseline)
        self.assertEqual(baseline[0]["status"], gate.STATUS_ACCEPTED)
        self.assertEqual(baseline[0]["acceptance_count"], 1)

    def test_accepted_state_survives_receipt_corruption_without_reread(self):
        # proves the receipt is never consumed a second time: after acceptance
        # the stored receipt may be destroyed and reconciliation still succeeds
        self.commit_and_receipt()
        self.restart().reconcile()
        self.store.write(gate.receipt_key("doc-1"), b"corrupted-after-accept",
                         overwrite=True)
        self.restart()
        outcome = self.gate.reconcile().outcome_for("doc-1")
        self.assertEqual(outcome.status, gate.STATUS_ACCEPTED)
        self.assertEqual(outcome.acceptance_count, 1)
        self.assertEqual(self.gate.receipt_read_count("doc-1"), 1)

    def test_missing_receipt_is_recoverable_and_completes_after_receipt(self):
        self.commit(content=b"crash window content\n")
        report = self.restart().reconcile()
        outcome = report.outcome_for("doc-1")
        self.assertEqual(outcome.status, gate.STATUS_PENDING)
        self.assertEqual(outcome.error_code, gate.ERR_MISSING_RECEIPT)
        self.assertTrue(outcome.recoverable)
        self.assertFalse(outcome.fail_closed)
        self.assertFalse(report.is_accepted("doc-1"))
        self.assertFalse(self.store.exists(gate.marker_key("doc-1")))
        errors = report.errors()
        self.assertEqual(errors[0]["error_code"], gate.ERR_MISSING_RECEIPT)
        self.assertTrue(errors[0]["recoverable"])
        # the recoverable error is fixable: write the late receipt and retry
        self.gate.write_receipt("doc-1", "rcpt-late",
                                digest_of(b"crash window content\n"))
        self.restart()
        outcome = self.gate.reconcile().outcome_for("doc-1")
        self.assertEqual(outcome.status, gate.STATUS_ACCEPTED)
        self.assertTrue(outcome.marker_written)
        self.assertTrue(self.gate.is_accepted("doc-1"))

    def test_report_is_deterministic_and_ordered_by_file_id(self):
        for file_id, content in (("doc-b", b"b"), ("doc-a", b"a"), ("doc-c", b"c")):
            self.commit(file_id, content)
            self.gate.write_receipt(file_id, "rcpt-" + file_id, digest_of(content))
        first = [e.to_dict() for e in self.gate.reconcile().entries]
        self.assertEqual([e["file_id"] for e in first], ["doc-a", "doc-b", "doc-c"])
        self.restart()
        second = [e.to_dict() for e in self.gate.reconcile().entries]
        # identical apart from the one-shot marker write of the first pass
        for entry in first:
            self.assertTrue(entry.pop("marker_written"))
        for entry in second:
            self.assertFalse(entry.pop("marker_written"))
        self.assertEqual(first, second)

    def test_outcome_and_report_dict_shapes(self):
        self.commit_and_receipt()
        report = self.gate.reconcile()
        outcome = report.outcome_for("doc-1").to_dict()
        self.assertEqual(sorted(outcome), sorted([
            "file_id", "status", "error_code", "fail_closed", "recoverable",
            "file_sha256", "receipt_digest", "receipt_reads",
            "acceptance_count", "marker_written"]))
        doc = report.to_dict()
        self.assertEqual(doc["schema"], gate.REPORT_SCHEMA)
        self.assertEqual(doc["accepted_ids"], ["doc-1"])
        self.assertEqual(doc["error_count"], 0)
        self.assertEqual(self.store.read(gate.marker_key("doc-1")),
                         (json.dumps({
                             "schema": gate.MARKER_SCHEMA,
                             "file_id": "doc-1",
                             "file_sha256": digest_of(b"payload one\n"),
                             "receipt_id": "rcpt-1",
                             "acceptance_count": 1,
                         }, sort_keys=True, separators=(",", ":")) + "\n").encode())

    def test_committed_digest_matches_content_hash(self):
        content = b"digest check\n"
        record = self.commit(content=content)
        self.assertEqual(record["file_sha256"], digest_of(content))
        self.assertEqual(record["size"], len(content))
        self.assertEqual(self.gate.committed_digest("doc-1"), digest_of(content))


# ---------------------------------------------------------------------------
# Boundaries
# ---------------------------------------------------------------------------


class TestBoundaries(GateTestCase):
    def test_empty_content_round_trip(self):
        record = self.commit(content=b"")
        self.assertEqual(record["file_sha256"], digest_of(b""))
        self.gate.write_receipt("doc-1", "rcpt-1", record["file_sha256"])
        outcome = self.gate.reconcile().outcome_for("doc-1")
        self.assertEqual(outcome.status, gate.STATUS_ACCEPTED)

    def test_binary_and_unicode_content(self):
        content = "中文 ünïcode \x00\x01".encode("utf-8")
        record = self.commit(content=content)
        self.gate.write_receipt("doc-1", "rcpt-1", record["file_sha256"])
        outcome = self.gate.reconcile().outcome_for("doc-1")
        self.assertEqual(outcome.status, gate.STATUS_ACCEPTED)
        self.assertEqual(outcome.file_sha256, digest_of(content))

    def test_max_file_bytes_boundary(self):
        small = gate.FileAcceptDigestRestartGate(gate.MemoryStore(),
                                                 max_file_bytes=16)
        record = small.commit_file("edge", b"0123456789abcdef")
        self.assertEqual(record["size"], 16)
        with self.assertRaises(ValueError):
            small.commit_file("over", b"0123456789abcdef!")
        with self.assertRaises(TypeError):
            small.commit_file("wrong-type", "not-bytes")

    def test_invalid_file_ids_are_rejected(self):
        for bad in ("", "A", "a/b", "../x", "a" * 65, "sp ace", "doc 1", None, 7):
            with self.subTest(file_id=bad):
                with self.assertRaises(ValueError):
                    self.gate.commit_file(bad, b"x")
                with self.assertRaises(ValueError):
                    self.gate.write_receipt(bad, "rcpt", digest_of(b"x"))
                with self.assertRaises(ValueError):
                    gate.marker_key(bad)
        with self.assertRaises(ValueError):
            self.gate.acceptance_state("doc/1")

    def test_invalid_receipt_identifiers_rejected_at_write_time(self):
        self.commit()
        with self.assertRaises(ValueError):
            self.gate.write_receipt("doc-1", "RCPT-1", digest_of(b"payload one\n"))
        with self.assertRaises(ValueError):
            self.gate.write_receipt("doc-1", "rcpt-1", "A" * 64)  # uppercase hex
        with self.assertRaises(ValueError):
            self.gate.write_receipt("doc-1", "rcpt-1", digest_of(b"x")[:32])
        with self.assertRaises(ValueError):
            self.gate.write_receipt("doc-1", "rcpt-1", None)
        self.assertFalse(self.store.exists(gate.receipt_key("doc-1")))

    def test_store_keys_cannot_escape_the_store_root(self):
        for bad in ("../escape", "/etc/passwd", "a//b", "a/./b", "a/../b", "",
                    "UPPER/case", "..", "files/\u2024\u2024/x"):
            with self.subTest(key=bad):
                with self.assertRaises(ValueError):
                    self.store.write(bad, b"x")
                with self.assertRaises(ValueError):
                    self.store.read(bad)

    def test_commit_replay_of_identical_content_is_idempotent(self):
        first = self.commit(content=b"same\n")
        second = self.commit(content=b"same\n")
        self.assertEqual(first, second)
        self.assertEqual(self.store.write_count(gate.file_key("doc-1")), 1)

    def test_accessors_do_not_mutate_the_store(self):
        self.commit(content=b"no receipt yet\n")
        before = snapshot(self.store)
        self.assertEqual(self.gate.acceptance_state("doc-1"), gate.STATUS_PENDING)
        self.assertFalse(self.gate.is_accepted("doc-1"))
        self.assertIsNone(self.gate.accepted_marker("doc-1"))
        self.assertEqual(self.gate.acceptance_state("doc-404"), gate.STATUS_UNKNOWN)
        self.assertEqual(snapshot(self.store), before)


# ---------------------------------------------------------------------------
# Adversarial / negative acceptance
# ---------------------------------------------------------------------------


class TestAdversarial(GateTestCase):
    def test_tampered_receipt_digest_fails_closed_without_overwrite(self):
        content = b"real content\n"
        record = self.commit(content=content)
        claimed = record["file_sha256"]
        tampered = ("0" if claimed[0] != "0" else "1") + claimed[1:]
        self.gate.write_receipt("doc-1", "rcpt-1", tampered)
        before = snapshot(self.store)
        report = self.restart().reconcile()
        outcome = report.outcome_for("doc-1")
        self.assertEqual(outcome.status, gate.STATUS_REJECTED)
        self.assertEqual(outcome.error_code, gate.ERR_DIGEST_MISMATCH)
        self.assertTrue(outcome.fail_closed)
        self.assertFalse(outcome.recoverable)
        self.assertFalse(self.gate.is_accepted("doc-1"))
        self.assertFalse(self.store.exists(gate.marker_key("doc-1")))
        # no silent overwrite of the committed file nor of the bad receipt
        self.assertEqual(snapshot(self.store), before)

    def test_truncated_receipt_digest_fails_closed(self):
        record = self.commit()
        for bad in (record["file_sha256"][:63], record["file_sha256"][:32], ""):
            with self.subTest(claimed=bad):
                self.store.write(gate.receipt_key("doc-1"),
                                 receipt_bytes("rcpt-1", "doc-1", bad),
                                 overwrite=True)
                before = snapshot(self.store)
                self.restart()
                outcome = self.gate.reconcile().outcome_for("doc-1")
                self.assertEqual(outcome.status, gate.STATUS_REJECTED)
                self.assertEqual(outcome.error_code,
                                 gate.ERR_RECEIPT_DIGEST_MALFORMED)
                self.assertTrue(outcome.fail_closed)
                self.assertFalse(self.gate.is_accepted("doc-1"))
                self.assertEqual(snapshot(self.store), before)

    def test_uppercased_or_extended_digest_fails_closed(self):
        record = self.commit()
        for bad in (record["file_sha256"].upper(), record["file_sha256"] + "a",
                    "0x" + record["file_sha256"][2:]):
            with self.subTest(claimed=bad):
                self.store.write(gate.receipt_key("doc-1"),
                                 receipt_bytes("rcpt-1", "doc-1", bad),
                                 overwrite=True)
                self.restart()
                outcome = self.gate.reconcile().outcome_for("doc-1")
                self.assertEqual(outcome.status, gate.STATUS_REJECTED)
                self.assertEqual(outcome.error_code,
                                 gate.ERR_RECEIPT_DIGEST_MALFORMED)
                self.assertFalse(self.store.exists(gate.marker_key("doc-1")))

    def test_non_string_digest_fails_closed(self):
        self.commit()
        payload = (json.dumps({
            "schema": gate.RECEIPT_SCHEMA, "receipt_id": "rcpt-1",
            "file_id": "doc-1", "file_sha256": 123456,
        }, sort_keys=True, separators=(",", ":")) + "\n").encode()
        self.store.write(gate.receipt_key("doc-1"), payload)
        self.restart()
        outcome = self.gate.reconcile().outcome_for("doc-1")
        self.assertEqual(outcome.error_code, gate.ERR_RECEIPT_DIGEST_MALFORMED)
        self.assertTrue(outcome.fail_closed)

    def test_truncated_receipt_json_fails_closed(self):
        self.commit_and_receipt()
        raw = self.store.read(gate.receipt_key("doc-1"))
        self.store.write(gate.receipt_key("doc-1"), raw[: len(raw) - 12],
                         overwrite=True)
        before = snapshot(self.store)
        self.restart()
        outcome = self.gate.reconcile().outcome_for("doc-1")
        self.assertEqual(outcome.status, gate.STATUS_REJECTED)
        self.assertEqual(outcome.error_code, gate.ERR_RECEIPT_MALFORMED)
        self.assertTrue(outcome.fail_closed)
        self.assertFalse(self.gate.is_accepted("doc-1"))
        self.assertEqual(snapshot(self.store), before)

    def test_empty_and_garbage_receipt_bytes_fail_closed(self):
        self.commit()
        for garbage in (b"", b"\x00\x01\x02", b"not json at all",
                        b"[1, 2, 3]", b'"string"'):
            with self.subTest(garbage=garbage):
                self.store.write(gate.receipt_key("doc-1"), garbage,
                                 overwrite=True)
                self.restart()
                outcome = self.gate.reconcile().outcome_for("doc-1")
                self.assertEqual(outcome.status, gate.STATUS_REJECTED)
                self.assertEqual(outcome.error_code, gate.ERR_RECEIPT_MALFORMED)
                self.assertFalse(self.store.exists(gate.marker_key("doc-1")))

    def test_receipt_wrong_schema_or_extra_field_fails_closed(self):
        record = self.commit()
        variants = [
            {"schema": "jarvis.m04.file-accept-digest.receipt.v0",
             "receipt_id": "rcpt-1", "file_id": "doc-1",
             "file_sha256": record["file_sha256"]},
            {"schema": gate.RECEIPT_SCHEMA, "receipt_id": "rcpt-1",
             "file_id": "doc-1", "file_sha256": record["file_sha256"],
             "bonus": 1},
            {"receipt_id": "rcpt-1", "file_id": "doc-1",
             "file_sha256": record["file_sha256"]},
            {"schema": gate.RECEIPT_SCHEMA, "receipt_id": "RCPT",
             "file_id": "doc-1", "file_sha256": record["file_sha256"]},
        ]
        for variant in variants:
            with self.subTest(variant=variant):
                payload = (json.dumps(variant, sort_keys=True,
                                      separators=(",", ":")) + "\n").encode()
                self.store.write(gate.receipt_key("doc-1"), payload,
                                 overwrite=True)
                self.restart()
                outcome = self.gate.reconcile().outcome_for("doc-1")
                self.assertEqual(outcome.status, gate.STATUS_REJECTED)
                self.assertEqual(outcome.error_code, gate.ERR_RECEIPT_MALFORMED)
                self.assertFalse(self.store.exists(gate.marker_key("doc-1")))

    def test_receipt_for_another_file_id_fails_closed(self):
        record = self.commit()
        self.store.write(gate.receipt_key("doc-1"),
                         receipt_bytes("rcpt-1", "doc-2", record["file_sha256"]))
        self.restart()
        outcome = self.gate.reconcile().outcome_for("doc-1")
        self.assertEqual(outcome.status, gate.STATUS_REJECTED)
        self.assertEqual(outcome.error_code, gate.ERR_RECEIPT_ID_MISMATCH)
        self.assertTrue(outcome.fail_closed)
        self.assertFalse(self.store.exists(gate.marker_key("doc-1")))

    def test_orphan_receipt_without_committed_file_fails_closed(self):
        self.store.write(gate.receipt_key("ghost"),
                         receipt_bytes("rcpt-g", "ghost", digest_of(b"ghost")))
        before = snapshot(self.store)
        self.restart()
        report = self.gate.reconcile()
        outcome = report.outcome_for("ghost")
        self.assertEqual(outcome.status, gate.STATUS_REJECTED)
        self.assertEqual(outcome.error_code, gate.ERR_COMMITTED_FILE_MISSING)
        self.assertTrue(outcome.fail_closed)
        self.assertFalse(report.is_accepted("ghost"))
        self.assertFalse(self.store.exists(gate.marker_key("ghost")))
        self.assertEqual(snapshot(self.store), before)

    def test_committed_file_with_missing_receipt_is_never_accepted(self):
        self.commit()
        self.restart()
        report = self.gate.reconcile()
        self.assertFalse(report.is_accepted("doc-1"))
        self.assertFalse(self.gate.is_accepted("doc-1"))
        self.assertIsNone(self.gate.accepted_marker("doc-1"))
        self.assertEqual(self.gate.receipt_read_count("doc-1"), 0)
        self.assertFalse(self.store.exists(gate.marker_key("doc-1")))

    def test_no_silent_overwrite_of_an_existing_receipt(self):
        self.commit_and_receipt()
        before = snapshot(self.store)
        with self.assertRaises(gate.ReceiptConflictError):
            self.gate.write_receipt("doc-1", "rcpt-2", digest_of(b"payload one\n"))
        with self.assertRaises(gate.ReceiptConflictError):
            self.gate.write_receipt("doc-1", "rcpt-1", digest_of(b"payload one\n"))
        with self.assertRaises(gate.UnknownFileError):
            self.gate.write_receipt("doc-404", "rcpt-x", digest_of(b"x"))
        self.assertEqual(snapshot(self.store), before)

    def test_no_silent_overwrite_of_a_committed_file(self):
        self.commit(content=b"first\n")
        before = snapshot(self.store)
        with self.assertRaises(gate.CommitConflictError):
            self.commit(content=b"second\n")
        self.assertEqual(snapshot(self.store), before)
        self.assertEqual(self.store.read(gate.file_key("doc-1")), b"first\n")

    def test_rejection_is_sticky_and_rewrites_nothing(self):
        self.commit()
        self.gate.write_receipt("doc-1", "rcpt-1", digest_of(b"wrong\n"))
        self.restart().reconcile()
        before = snapshot(self.store)
        for _ in range(3):
            self.restart()
            outcome = self.gate.reconcile().outcome_for("doc-1")
            self.assertEqual(outcome.status, gate.STATUS_REJECTED)
            self.assertEqual(outcome.error_code, gate.ERR_DIGEST_MISMATCH)
            self.assertFalse(outcome.marker_written)
        self.assertEqual(snapshot(self.store), before)
        self.assertFalse(self.store.exists(gate.marker_key("doc-1")))
        self.assertEqual(self.gate.acceptance_state("doc-1"), gate.STATUS_REJECTED)

    def test_corrupted_accepted_marker_fails_closed_without_overwrite(self):
        self.commit_and_receipt()
        self.gate.reconcile()
        junk = b"broken-marker"
        self.store.write(gate.marker_key("doc-1"), junk, overwrite=True)
        before = snapshot(self.store)
        self.restart()
        outcome = self.gate.reconcile().outcome_for("doc-1")
        self.assertEqual(outcome.status, gate.STATUS_REJECTED)
        self.assertEqual(outcome.error_code, gate.ERR_MARKER_MALFORMED)
        self.assertTrue(outcome.fail_closed)
        self.assertFalse(self.gate.is_accepted("doc-1"))
        self.assertEqual(self.store.read(gate.marker_key("doc-1")), junk)
        self.assertEqual(snapshot(self.store), before)

    def test_tampered_marker_acceptance_count_fails_closed(self):
        self.commit_and_receipt()
        self.gate.reconcile()
        marker = json.loads(self.store.read(gate.marker_key("doc-1")))
        for bad_count in (2, 0, "1", None, True):
            with self.subTest(acceptance_count=bad_count):
                marker["acceptance_count"] = bad_count
                payload = (json.dumps(marker, sort_keys=True,
                                      separators=(",", ":")) + "\n").encode()
                self.store.write(gate.marker_key("doc-1"), payload, overwrite=True)
                self.restart()
                outcome = self.gate.reconcile().outcome_for("doc-1")
                self.assertEqual(outcome.status, gate.STATUS_REJECTED)
                self.assertEqual(outcome.error_code, gate.ERR_MARKER_MALFORMED)
                self.assertFalse(self.gate.is_accepted("doc-1"))

    def test_error_catalogue_fails_closed_except_missing_receipt(self):
        for code, (status, fail_closed, recoverable) in \
                gate._ERROR_CATALOGUE.items():
            with self.subTest(code=code):
                if code == gate.ERR_MISSING_RECEIPT:
                    self.assertEqual((status, fail_closed, recoverable),
                                     (gate.STATUS_PENDING, False, True))
                else:
                    self.assertEqual(status, gate.STATUS_REJECTED)
                    self.assertTrue(fail_closed)
                    self.assertFalse(recoverable)

    def test_module_imports_no_network_or_process_modules(self):
        source = pathlib.Path(gate.__file__).read_text(encoding="utf-8")
        pattern = re.compile(
            r"^\s*(?:import|from)\s+"
            r"(socket|ssl|urllib|http|requests|subprocess|multiprocessing|"
            r"ctypes|pickle|shelve)\b", re.MULTILINE)
        self.assertEqual(pattern.findall(source), [])


# ---------------------------------------------------------------------------
# Directory-backed store: real restart over persisted bytes
# ---------------------------------------------------------------------------


class TestDirectoryStore(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.store = gate.DirectoryStore(self._tmp.name)
        self.gate = gate.FileAcceptDigestRestartGate(self.store)

    def test_restart_over_persisted_bytes(self):
        content = b"persisted payload\n"
        record = self.gate.commit_file("doc-1", content)
        self.gate.write_receipt("doc-1", "rcpt-1", record["file_sha256"])
        self.gate = gate.FileAcceptDigestRestartGate(self.store)
        outcome = self.gate.reconcile().outcome_for("doc-1")
        self.assertEqual(outcome.status, gate.STATUS_ACCEPTED)
        self.assertEqual(outcome.receipt_reads, 1)
        # brand new store handle over the same directory: still accepted once
        fresh = gate.DirectoryStore(self._tmp.name)
        fresh_gate = gate.FileAcceptDigestRestartGate(fresh)
        again = fresh_gate.reconcile().outcome_for("doc-1")
        self.assertEqual(again.status, gate.STATUS_ACCEPTED)
        self.assertFalse(again.marker_written)
        self.assertEqual(again.acceptance_count, 1)
        self.assertEqual(fresh.read_count(gate.receipt_key("doc-1")), 0)

    def test_mismatch_over_disk_fails_closed_without_overwrite(self):
        record = self.gate.commit_file("doc-1", b"disk bytes\n")
        claimed = record["file_sha256"]
        tampered = ("9" if claimed[0] != "9" else "8") + claimed[1:]
        self.gate.write_receipt("doc-1", "rcpt-1", tampered)
        before = {k: self.store.read(k) for k in self.store.keys()}
        self.gate = gate.FileAcceptDigestRestartGate(self.store)
        outcome = self.gate.reconcile().outcome_for("doc-1")
        self.assertEqual(outcome.status, gate.STATUS_REJECTED)
        self.assertEqual(outcome.error_code, gate.ERR_DIGEST_MISMATCH)
        self.assertFalse(self.store.exists(gate.marker_key("doc-1")))
        self.assertEqual({k: self.store.read(k) for k in self.store.keys()}, before)

    def test_directory_store_refuses_overwrite_and_path_escape(self):
        self.store.write("files/a.bin", b"x")
        with self.assertRaises(gate.StoreWriteConflict):
            self.store.write("files/a.bin", b"y")
        self.store.write("files/a.bin", b"y", overwrite=True)
        self.assertEqual(self.store.read("files/a.bin"), b"y")
        for bad in ("../out.bin", "/abs.bin", "a/../../b.bin"):
            with self.subTest(key=bad):
                with self.assertRaises(ValueError):
                    self.store.write(bad, b"z")
                with self.assertRaises(ValueError):
                    self.store.exists(bad)


if __name__ == "__main__":
    unittest.main()
