"""Nominal, restart, boundary and adversarial tests for M04/F04 acceptance.

Run with the exact mission command:
python3 -m unittest discover -s candidate_next/m04 -p test_v27_m04_file_acceptance_restart_idempotent_rollback.py
All fixtures are local temporary files.  No test is skipped.
"""

import copy
import hashlib
import json
import os
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import v27_m04_file_acceptance_restart_idempotent_rollback as acceptance


MISSING = object()


class JourneyCase(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.root = pathlib.Path(holder.name)
        self.store = self.root / "store"
        self.source = self.root / "source.txt"
        self.payload = b"accepted file payload\n"
        self.source.write_bytes(self.payload)
        self.request = self.make_request()

    def make_request(self, request_id="request-1", receipt_id="receipt-1",
                     payload=None, source=None):
        data = self.payload if payload is None else payload
        source_path = self.source if source is None else source
        return {
            "schema": acceptance.REQUEST_SCHEMA,
            "request_id": request_id,
            "source_path": str(source_path),
            "receipt": {
                "schema": acceptance.RECEIPT_SCHEMA,
                "receipt_id": receipt_id,
                "file_sha256": hashlib.sha256(data).hexdigest(),
            },
        }

    def journey(self):
        return acceptance.FileAcceptanceJourney(self.store)

    def submit(self, request=MISSING):
        return acceptance.submit_file_acceptance(
            self.request if request is MISSING else request, self.store)

    def load_ledger(self):
        return json.loads((self.store / "ledger.json").read_text(encoding="utf-8"))

    def record(self):
        records = self.load_ledger()["acceptances"]
        self.assertEqual(len(records), 1)
        return records[0]

    def relative_paths(self, request_id="request-1"):
        return {
            "accepted": self.store / "accepted" / (request_id + ".file"),
            "staged": self.store / "staging" / (request_id + ".file"),
            "rollback": self.store / "rollback" / (request_id + ".json"),
        }

    def snapshot(self):
        """Bytes, mtimes and directory entries detect even non-content rewrites."""
        if not self.store.exists():
            return {}
        observed = {}
        for path in sorted(self.store.rglob("*")):
            name = str(path.relative_to(self.store))
            if path.is_dir():
                observed[name] = ("dir",)
            else:
                stat = path.stat()
                observed[name] = ("file", path.read_bytes(), stat.st_mtime_ns)
        return observed

    def crash_after_staging(self):
        def crash(_staged, _accepted):
            raise KeyboardInterrupt("simulated process crash after staging")

        with patch.object(acceptance.FileAcceptanceJourney, "_commit_staged",
                          new=staticmethod(crash)):
            with self.assertRaises(KeyboardInterrupt):
                self.submit()
        self.assertEqual(self.record()["status"], acceptance.STAGED)
        self.assertTrue(self.relative_paths()["staged"].is_file())
        self.assertFalse(self.relative_paths()["accepted"].exists())

    def assert_rejected_without_mutation(self, request, reason, code=None):
        before = self.snapshot()
        source_before = self.source.read_bytes() if self.source.exists() else None
        result = self.submit(request)
        self.assertEqual(result["status"], "REJECTED")
        self.assertEqual(result["reason"], reason)
        self.assertFalse(result["accepted"])
        self.assertEqual(result["acceptance_count"], 0)
        if code is not None:
            self.assertIn(code, [item["code"] for item in result["violations"]])
        self.assertEqual(self.snapshot(), before)
        if source_before is not None:
            self.assertEqual(self.source.read_bytes(), source_before)
        return result


class NominalJourneyTest(JourneyCase):
    def test_real_caller_crash_restart_replay_commits_exactly_once(self):
        self.crash_after_staging()
        paths = self.relative_paths()
        evidence_before = paths["rollback"].read_bytes()
        # Recovery must consume durable staging, not read the caller source again.
        self.source.unlink()

        restarted = acceptance.FileAcceptanceJourney(self.store)
        result = restarted.submit(copy.deepcopy(self.request))

        self.assertEqual(result["status"], acceptance.COMMITTED)
        self.assertTrue(result["accepted"])
        self.assertTrue(result["recovered"])
        self.assertFalse(result["duplicate"])
        self.assertEqual(result["acceptance_count"], 1)
        self.assertEqual(restarted.acceptance_count("request-1"), 1)
        self.assertEqual(len(self.load_ledger()["acceptances"]), 1)
        self.assertEqual(self.record()["status"], acceptance.COMMITTED)
        self.assertEqual(paths["accepted"].read_bytes(), self.payload)
        self.assertFalse(paths["staged"].exists())
        self.assertEqual(paths["rollback"].read_bytes(), evidence_before)
        self.assertTrue(result["rollback_evidence_retained"])

    def test_replay_after_commit_does_not_mutate_any_retained_state(self):
        first = self.submit()
        self.assertEqual(first["status"], acceptance.COMMITTED)
        before = self.snapshot()

        replay = self.submit()

        self.assertEqual(replay["status"], "REPLAYED")
        self.assertTrue(replay["accepted"])
        self.assertTrue(replay["duplicate"])
        self.assertFalse(replay["recovered"])
        self.assertEqual(replay["acceptance_count"], 1)
        self.assertEqual(self.journey().acceptance_count("request-1"), 1)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(replay["rollback_evidence"], first["rollback_evidence"])

    def test_fresh_valid_request_commits_and_retains_rollback_instructions(self):
        result = self.submit()
        paths = self.relative_paths()
        evidence = json.loads(paths["rollback"].read_text(encoding="utf-8"))

        self.assertEqual(result["status"], acceptance.COMMITTED)
        self.assertFalse(result["duplicate"])
        self.assertEqual(result["acceptance_count"], 1)
        self.assertEqual(paths["accepted"].read_bytes(), self.payload)
        self.assertEqual(evidence["schema"], acceptance.ROLLBACK_SCHEMA)
        self.assertEqual(evidence["request_sha256"], acceptance.request_sha256(self.request))
        self.assertEqual(evidence["accepted_sha256"], hashlib.sha256(self.payload).hexdigest())
        self.assertEqual(evidence["prior_state"], "ABSENT")
        self.assertEqual(evidence["rollback_operation"], "REMOVE_COMMITTED_FILE")
        self.assertEqual(evidence["accepted_path"], "accepted/request-1.file")
        self.assertFalse(paths["staged"].exists())

    def test_caller_request_and_source_are_not_mutated(self):
        request = copy.deepcopy(self.request)
        before = copy.deepcopy(request)
        source_before = self.source.read_bytes()
        result = self.submit(request)
        self.assertTrue(result["accepted"])
        self.assertEqual(request, before)
        self.assertEqual(self.source.read_bytes(), source_before)

    def test_committed_replay_does_not_depend_on_source_availability(self):
        self.submit()
        self.source.unlink()
        before = self.snapshot()
        result = self.submit()
        self.assertEqual(result["status"], "REPLAYED")
        self.assertEqual(result["acceptance_count"], 1)
        self.assertEqual(self.snapshot(), before)

    def test_two_distinct_requests_have_one_acceptance_each(self):
        other_source = self.root / "other.txt"
        other_source.write_bytes(b"other")
        other = self.make_request("request-2", "receipt-2", b"other", other_source)
        self.assertTrue(self.submit()["accepted"])
        self.assertTrue(self.submit(other)["accepted"])
        self.assertEqual(len(self.load_ledger()["acceptances"]), 2)
        self.assertEqual(self.journey().acceptance_count("request-1"), 1)
        self.assertEqual(self.journey().acceptance_count("request-2"), 1)
        self.assertTrue(self.submit()["duplicate"])
        self.assertTrue(self.submit(other)["duplicate"])
        self.assertEqual(len(self.load_ledger()["acceptances"]), 2)

    def test_accept_file_alias_uses_a_fresh_durable_journey(self):
        first = acceptance.accept_file(self.request, self.store)
        replay = acceptance.accept_file(self.request, self.store)
        self.assertEqual(first["acceptance_count"], 1)
        self.assertTrue(replay["duplicate"])
        self.assertEqual(self.journey().acceptance_count("request-1"), 1)


class CrashWindowTest(JourneyCase):
    def test_crash_after_rename_before_ledger_commit_recovers_without_second_rename(self):
        real_write = acceptance.FileAcceptanceJourney._write_ledger

        def crash_on_committed_write(self, ledger):
            if any(record["status"] == acceptance.COMMITTED
                   for record in ledger["acceptances"]):
                raise KeyboardInterrupt("crash after atomic rename")
            return real_write(self, ledger)

        with patch.object(acceptance.FileAcceptanceJourney, "_write_ledger",
                          new=crash_on_committed_write):
            with self.assertRaises(KeyboardInterrupt):
                self.submit()

        paths = self.relative_paths()
        self.assertEqual(self.record()["status"], acceptance.STAGED)
        self.assertTrue(paths["accepted"].is_file())
        self.assertFalse(paths["staged"].exists())
        evidence_before = paths["rollback"].read_bytes()

        def forbidden_second_commit(_staged, _accepted):
            raise AssertionError("a committed file must never be renamed twice")

        with patch.object(acceptance.FileAcceptanceJourney, "_commit_staged",
                          new=staticmethod(forbidden_second_commit)):
            result = self.submit()

        self.assertEqual(result["status"], acceptance.COMMITTED)
        self.assertTrue(result["recovered"])
        self.assertEqual(result["acceptance_count"], 1)
        self.assertEqual(self.record()["status"], acceptance.COMMITTED)
        self.assertEqual(paths["rollback"].read_bytes(), evidence_before)

    def test_crash_after_staging_leaves_no_atomic_temporary_files(self):
        self.crash_after_staging()
        temporary = [path for path in self.store.rglob("*")
                     if path.name.startswith(".acceptance-")]
        self.assertEqual(temporary, [])
        result = self.submit()
        self.assertTrue(result["accepted"])
        temporary = [path for path in self.store.rglob("*")
                     if path.name.startswith(".acceptance-")]
        self.assertEqual(temporary, [])

    def test_repeated_replays_after_recovery_keep_one_acceptance_and_evidence(self):
        self.crash_after_staging()
        recovered = self.submit()
        self.assertTrue(recovered["recovered"])
        before = self.snapshot()
        for _ in range(3):
            replay = self.submit()
            self.assertTrue(replay["duplicate"])
            self.assertEqual(replay["acceptance_count"], 1)
            self.assertEqual(self.snapshot(), before)


class SchemaBoundaryTest(JourneyCase):
    def test_missing_receipt_rejects_without_creating_store(self):
        request = copy.deepcopy(self.request)
        del request["receipt"]
        result = self.assert_rejected_without_mutation(
            request, "INVALID_REQUEST", "MISSING_FIELD")
        self.assertFalse(self.store.exists())
        self.assertEqual(result["rollback_evidence"], None)

    def test_unknown_top_level_field_rejects_without_creating_store(self):
        request = copy.deepcopy(self.request)
        request["unexpected"] = True
        self.assert_rejected_without_mutation(request, "INVALID_REQUEST", "UNKNOWN_FIELD")
        self.assertFalse(self.store.exists())

    def test_unknown_receipt_field_preserves_prior_committed_state(self):
        self.submit()
        request = copy.deepcopy(self.request)
        request["receipt"]["unexpected"] = "ignored?"
        self.assert_rejected_without_mutation(request, "INVALID_REQUEST", "UNKNOWN_FIELD")
        self.assertEqual(self.journey().acceptance_count("request-1"), 1)

    def test_missing_receipt_preserves_prior_committed_state(self):
        self.submit()
        request = copy.deepcopy(self.request)
        del request["receipt"]
        self.assert_rejected_without_mutation(request, "INVALID_REQUEST", "MISSING_FIELD")
        self.assertEqual(self.journey().acceptance_count("request-1"), 1)

    def test_wrong_request_schema_and_non_object_roots_reject(self):
        wrong_schema = copy.deepcopy(self.request)
        wrong_schema["schema"] = "stale-schema"
        for request in (wrong_schema, None, [], "request"):
            with self.subTest(request=type(request).__name__):
                self.assert_rejected_without_mutation(request, "INVALID_REQUEST")
        self.assertFalse(self.store.exists())

    def test_non_object_receipt_and_missing_receipt_fields_reject(self):
        variants = []
        non_object = copy.deepcopy(self.request)
        non_object["receipt"] = None
        variants.append(non_object)
        for field in ("schema", "receipt_id", "file_sha256"):
            request = copy.deepcopy(self.request)
            del request["receipt"][field]
            variants.append(request)
        for request in variants:
            with self.subTest(request=request):
                self.assert_rejected_without_mutation(request, "INVALID_REQUEST")
        self.assertFalse(self.store.exists())

    def test_request_id_boundaries_and_traversal_are_fail_closed(self):
        valid = self.make_request("a" * 64, "r" * 64)
        self.assertTrue(self.submit(valid)["accepted"])
        for invalid in ("", "../x", "a/b", "Upper", "a" * 65, True, None):
            with self.subTest(invalid=invalid):
                request = self.make_request()
                request["request_id"] = invalid
                before = self.snapshot()
                result = self.submit(request)
                self.assertEqual(result["reason"], "INVALID_REQUEST")
                self.assertEqual(self.snapshot(), before)

    def test_invalid_receipt_ids_and_hashes_reject(self):
        for field, value in (("receipt_id", "../receipt"),
                             ("file_sha256", "A" * 64),
                             ("file_sha256", True)):
            with self.subTest(field=field, value=value):
                request = copy.deepcopy(self.request)
                request["receipt"][field] = value
                self.assert_rejected_without_mutation(request, "INVALID_REQUEST")
        self.assertFalse(self.store.exists())

    def test_empty_and_control_character_source_paths_reject(self):
        for value in ("", "bad\x00path", None, 7):
            with self.subTest(value=value):
                request = copy.deepcopy(self.request)
                request["source_path"] = value
                self.assert_rejected_without_mutation(request, "INVALID_REQUEST")
        self.assertFalse(self.store.exists())


class SourceBoundaryTest(JourneyCase):
    def test_missing_source_rejects_without_side_effects(self):
        self.source.unlink()
        self.assert_rejected_without_mutation(self.request, "SOURCE_FILE_MISSING")
        self.assertFalse(self.store.exists())

    def test_receipt_digest_mismatch_rejects_without_side_effects(self):
        request = copy.deepcopy(self.request)
        request["receipt"]["file_sha256"] = hashlib.sha256(b"different").hexdigest()
        self.assert_rejected_without_mutation(request, "RECEIPT_FILE_MISMATCH")
        self.assertFalse(self.store.exists())

    def test_file_exactly_at_size_bound_is_accepted(self):
        payload = b"x" * acceptance.MAX_FILE_BYTES
        self.source.write_bytes(payload)
        request = self.make_request(payload=payload)
        result = self.submit(request)
        self.assertTrue(result["accepted"])
        self.assertEqual(self.relative_paths()["accepted"].stat().st_size,
                         acceptance.MAX_FILE_BYTES)

    def test_file_one_byte_over_size_bound_rejects_without_store(self):
        payload = b"x" * (acceptance.MAX_FILE_BYTES + 1)
        self.source.write_bytes(payload)
        request = self.make_request(payload=payload)
        self.assert_rejected_without_mutation(request, "FILE_TOO_LARGE")
        self.assertFalse(self.store.exists())

    def test_same_request_id_with_different_request_is_a_conflict(self):
        self.submit()
        conflicting = copy.deepcopy(self.request)
        conflicting["receipt"]["receipt_id"] = "another-receipt"
        self.assert_rejected_without_mutation(conflicting, "REQUEST_ID_CONFLICT")
        self.assertEqual(self.journey().acceptance_count("request-1"), 1)


class PersistedStateAdversarialTest(JourneyCase):
    def test_accepted_content_tampering_is_not_hidden_or_repaired_on_replay(self):
        self.submit()
        path = self.relative_paths()["accepted"]
        path.write_bytes(b"tampered")
        self.assert_rejected_without_mutation(self.request, "ACCEPTED_FILE_MISMATCH")
        self.assertEqual(path.read_bytes(), b"tampered")

    def test_missing_rollback_evidence_is_not_recreated_on_replay(self):
        self.submit()
        evidence = self.relative_paths()["rollback"]
        evidence.unlink()
        self.assert_rejected_without_mutation(self.request, "ROLLBACK_EVIDENCE_MISSING")
        self.assertFalse(evidence.exists())

    def test_modified_rollback_evidence_is_rejected_without_mutation(self):
        self.submit()
        evidence = self.relative_paths()["rollback"]
        evidence.write_text("{}\n", encoding="utf-8")
        self.assert_rejected_without_mutation(self.request, "ROLLBACK_EVIDENCE_MISMATCH")
        self.assertEqual(evidence.read_text(encoding="utf-8"), "{}\n")

    def test_unknown_ledger_field_rejects_without_rewriting_prior_state(self):
        self.submit()
        ledger = self.load_ledger()
        ledger["unknown"] = True
        (self.store / "ledger.json").write_text(json.dumps(ledger), encoding="utf-8")
        self.assert_rejected_without_mutation(self.request, "LEDGER_INVALID")

    def test_duplicate_durable_records_fail_closed(self):
        self.submit()
        ledger = self.load_ledger()
        ledger["acceptances"].append(copy.deepcopy(ledger["acceptances"][0]))
        (self.store / "ledger.json").write_text(json.dumps(ledger), encoding="utf-8")
        self.assert_rejected_without_mutation(self.request, "LEDGER_INVALID")

    def test_undecodable_ledger_fails_closed(self):
        self.submit()
        ledger_path = self.store / "ledger.json"
        ledger_path.write_bytes(b'{"truncated":')
        self.assert_rejected_without_mutation(self.request, "LEDGER_UNDECODABLE")
        self.assertEqual(ledger_path.read_bytes(), b'{"truncated":')

    def test_orphaned_accepted_file_is_never_adopted_or_overwritten(self):
        accepted = self.relative_paths()["accepted"]
        accepted.parent.mkdir(parents=True)
        accepted.write_bytes(b"orphan")
        self.assert_rejected_without_mutation(self.request, "ORPHANED_ACCEPTANCE_STATE")
        self.assertEqual(accepted.read_bytes(), b"orphan")
        self.assertFalse((self.store / "ledger.json").exists())

    def test_staged_and_accepted_copies_together_are_ambiguous(self):
        self.crash_after_staging()
        paths = self.relative_paths()
        paths["accepted"].parent.mkdir(parents=True, exist_ok=True)
        paths["accepted"].write_bytes(self.payload)
        self.assert_rejected_without_mutation(self.request, "AMBIGUOUS_STAGED_STATE")
        self.assertEqual(self.record()["status"], acceptance.STAGED)

    def test_staging_residue_after_commit_rejects_without_cleanup(self):
        self.submit()
        staged = self.relative_paths()["staged"]
        staged.parent.mkdir(parents=True, exist_ok=True)
        staged.write_bytes(self.payload)
        self.assert_rejected_without_mutation(self.request, "AMBIGUOUS_COMMITTED_STATE")
        self.assertTrue(staged.exists())

    def test_missing_staged_and_accepted_files_reject_without_state_repair(self):
        self.crash_after_staging()
        self.relative_paths()["staged"].unlink()
        self.assert_rejected_without_mutation(self.request, "STAGED_FILE_MISSING")
        self.assertEqual(self.record()["status"], acceptance.STAGED)

    def test_tampered_staged_bytes_reject_before_commit(self):
        self.crash_after_staging()
        staged = self.relative_paths()["staged"]
        staged.write_bytes(b"tampered")
        self.assert_rejected_without_mutation(self.request, "STAGED_FILE_MISMATCH")
        self.assertFalse(self.relative_paths()["accepted"].exists())
        self.assertEqual(self.record()["status"], acceptance.STAGED)


if __name__ == "__main__":
    unittest.main()
