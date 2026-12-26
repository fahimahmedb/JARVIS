"""Nominal, crash, rollback and adversarial tests for V27 R08.

Only local temporary fixtures are mutated.  No systemd service, external
process, network resource or product path is touched.
"""
from __future__ import annotations

import ast
import contextlib
import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import v27_r08_restart_rollback_guard as guard  # noqa: E402


OLD = b"[Service]\nRestart=no\n"
NEW = b"[Service]\nRestart=on-failure\nRestartSec=5\n"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Fixture:
    def __init__(self, root: Path, initial: bytes | None = OLD):
        self.root = root
        self.target = root / "jarvis.service.d" / "50-restart.conf"
        self.target.parent.mkdir(parents=True)
        if initial is not None:
            self.target.write_bytes(initial)
        self.transaction = root / "transaction"
        self.transaction.mkdir()
        self.journal_path = self.transaction / "journal.json"
        self.backup_path = self.transaction / "backup.bin"
        self.stage_path = self.transaction / "staged.bin"
        self.restore_path = self.transaction / "restore.bin"
        self.audit_path = self.transaction / "rollback-audit.json"

    def journal(self) -> dict:
        return json.loads(self.journal_path.read_text(encoding="utf-8"))

    def target_state(self) -> tuple[bool, str | None]:
        return self.target.exists(), digest(self.target.read_bytes()) if self.target.exists() else None


class ApplyRestartTests(unittest.TestCase):
    def test_nominal_apply_replaces_target_and_preserves_exact_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(Path(tmp))
            result = guard.apply_dropin(fixture.target, NEW, fixture.transaction)
            self.assertTrue(result.ok)
            self.assertEqual(result.exit_code, 0)
            self.assertEqual(result.status, guard.STATE_APPLIED)
            self.assertEqual(fixture.target.read_bytes(), NEW)
            self.assertEqual(fixture.backup_path.read_bytes(), OLD)
            self.assertFalse(fixture.stage_path.exists())
            journal = fixture.journal()
            self.assertEqual(journal["initial_sha256"], digest(OLD))
            self.assertEqual(journal["applied_sha256"], digest(NEW))
            self.assertEqual(journal["backup_sha256"], digest(OLD))
            self.assertEqual([event["event"] for event in journal["events"]], ["PREPARED", "APPLY_COMMITTED"])
            self.assertFalse(result.to_payload()["systemctl_executed"])

    def test_apply_to_absent_dropin_needs_no_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(Path(tmp), initial=None)
            result = guard.apply_dropin(fixture.target, NEW, fixture.transaction)
            self.assertTrue(result.ok)
            self.assertEqual(fixture.target.read_bytes(), NEW)
            self.assertFalse(fixture.backup_path.exists())
            self.assertFalse(fixture.journal()["backup_required"])
            self.assertIsNone(fixture.journal()["initial_sha256"])

    def test_crash_after_prepare_leaves_old_bytes_and_restart_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(Path(tmp))
            with self.assertRaises(guard.SimulatedCrash) as caught:
                guard.apply_dropin(
                    fixture.target, NEW, fixture.transaction,
                    crash_at=guard.CRASH_AFTER_PREPARE,
                )
            self.assertEqual(caught.exception.phase, guard.CRASH_AFTER_PREPARE)
            self.assertEqual(fixture.target.read_bytes(), OLD)
            self.assertEqual(fixture.journal()["state"], guard.STATE_PREPARED)
            self.assertTrue(fixture.stage_path.exists())

            first = guard.restart(fixture.target, fixture.transaction)
            self.assertTrue(first.ok)
            self.assertEqual(first.status, guard.STATE_APPLIED)
            self.assertEqual(fixture.target.read_bytes(), NEW)
            journal_bytes = fixture.journal_path.read_bytes()
            target_stat = fixture.target.stat()
            for _ in range(3):
                repeated = guard.restart(fixture.target, fixture.transaction)
                self.assertTrue(repeated.ok)
                self.assertEqual(fixture.journal_path.read_bytes(), journal_bytes)
                self.assertEqual(fixture.target.stat().st_ino, target_stat.st_ino)
                self.assertEqual(fixture.target.stat().st_mtime_ns, target_stat.st_mtime_ns)
                self.assertEqual(fixture.target.read_bytes(), NEW)

    def test_crash_after_replace_restarts_by_finalizing_without_second_replace(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(Path(tmp))
            with self.assertRaises(guard.SimulatedCrash):
                guard.apply_dropin(
                    fixture.target, NEW, fixture.transaction,
                    crash_at=guard.CRASH_AFTER_REPLACE,
                )
            self.assertEqual(fixture.target.read_bytes(), NEW)
            self.assertEqual(fixture.journal()["state"], guard.STATE_PREPARED)
            before = fixture.target.stat()
            result = guard.restart(fixture.target, fixture.transaction)
            after = fixture.target.stat()
            self.assertTrue(result.ok)
            self.assertEqual(fixture.journal()["state"], guard.STATE_APPLIED)
            self.assertEqual(fixture.journal()["events"][-1]["event"], "APPLY_FINALIZED")
            self.assertEqual(before.st_ino, after.st_ino)
            self.assertEqual(before.st_mtime_ns, after.st_mtime_ns)

    def test_repeated_identical_apply_is_safe_but_new_transaction_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(Path(tmp))
            guard.apply_dropin(fixture.target, NEW, fixture.transaction)
            journal_bytes = fixture.journal_path.read_bytes()
            same = guard.apply_dropin(fixture.target, NEW, fixture.transaction)
            self.assertTrue(same.ok)
            self.assertEqual(fixture.journal_path.read_bytes(), journal_bytes)
            different = guard.apply_dropin(fixture.target, OLD, fixture.transaction)
            self.assertFalse(different.ok)
            self.assertNotEqual(different.exit_code, 0)
            self.assertEqual(different.reason, "TRANSACTION_ALREADY_EXISTS")
            self.assertEqual(fixture.target.read_bytes(), NEW)


class RollbackTests(unittest.TestCase):
    def test_rollback_restores_exact_hash_and_emits_deterministic_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(Path(tmp))
            guard.apply_dropin(fixture.target, NEW, fixture.transaction)
            result = guard.rollback(fixture.target, fixture.transaction)
            self.assertTrue(result.ok)
            self.assertEqual(result.exit_code, 0)
            self.assertEqual(fixture.target.read_bytes(), OLD)
            self.assertEqual(fixture.target_state(), (True, digest(OLD)))
            self.assertEqual(fixture.journal()["state"], guard.STATE_ROLLED_BACK)
            audit_bytes = fixture.audit_path.read_bytes()
            journal_bytes = fixture.journal_path.read_bytes()
            audit = guard.read_rollback_audit(fixture.transaction)
            self.assertEqual(audit["schema"], guard.AUDIT_SCHEMA)
            self.assertEqual(audit["status"], guard.STATE_ROLLED_BACK)
            self.assertEqual(audit["pre_change_files"], {str(fixture.target): digest(OLD)})
            self.assertEqual(audit["post_rollback_files"], {str(fixture.target): digest(OLD)})
            self.assertEqual(audit["backup_sha256"], digest(OLD))
            self.assertEqual(audit["applied_sha256"], digest(NEW))
            self.assertNotIn("timestamp", audit)
            self.assertNotIn("pid", audit)
            self.assertEqual(audit_bytes, (json.dumps(audit, sort_keys=True, separators=(",", ":")) + "\n").encode())

            repeated_rollback = guard.rollback(fixture.target, fixture.transaction)
            self.assertTrue(repeated_rollback.ok)
            self.assertEqual(fixture.audit_path.read_bytes(), audit_bytes)
            self.assertEqual(fixture.journal_path.read_bytes(), journal_bytes)
            target_stat = fixture.target.stat()
            for _ in range(3):
                restarted = guard.restart(fixture.target, fixture.transaction)
                self.assertTrue(restarted.ok)
                self.assertEqual(restarted.status, guard.STATE_ROLLED_BACK)
                self.assertEqual(fixture.target.read_bytes(), OLD)
                self.assertEqual(fixture.target.stat().st_ino, target_stat.st_ino)
                self.assertEqual(fixture.target.stat().st_mtime_ns, target_stat.st_mtime_ns)
                self.assertEqual(fixture.journal_path.read_bytes(), journal_bytes)
                self.assertEqual(fixture.audit_path.read_bytes(), audit_bytes)

    def test_rollback_of_new_file_removes_it_and_restart_never_recreates_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(Path(tmp), initial=None)
            guard.apply_dropin(fixture.target, NEW, fixture.transaction)
            result = guard.rollback(fixture.target, fixture.transaction)
            self.assertTrue(result.ok)
            self.assertFalse(fixture.target.exists())
            audit = guard.read_rollback_audit(fixture.transaction)
            self.assertEqual(audit["pre_change_files"], {str(fixture.target): None})
            self.assertEqual(audit["post_rollback_files"], {str(fixture.target): None})
            for _ in range(2):
                self.assertTrue(guard.restart(fixture.target, fixture.transaction).ok)
                self.assertFalse(fixture.target.exists())

    def test_crash_after_rollback_prepare_resumes_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(Path(tmp))
            guard.apply_dropin(fixture.target, NEW, fixture.transaction)
            with self.assertRaises(guard.SimulatedCrash):
                guard.rollback(
                    fixture.target, fixture.transaction,
                    crash_at=guard.CRASH_AFTER_ROLLBACK_PREPARE,
                )
            self.assertEqual(fixture.target.read_bytes(), NEW)
            self.assertEqual(fixture.journal()["state"], guard.STATE_ROLLBACK_PREPARED)
            result = guard.restart(fixture.target, fixture.transaction)
            self.assertTrue(result.ok)
            self.assertEqual(result.status, guard.STATE_ROLLED_BACK)
            self.assertEqual(fixture.target.read_bytes(), OLD)
            self.assertEqual(fixture.journal()["events"][-1]["event"], "ROLLBACK_RECOVERED")

    def test_crash_after_rollback_replace_only_finalizes_on_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(Path(tmp))
            guard.apply_dropin(fixture.target, NEW, fixture.transaction)
            with self.assertRaises(guard.SimulatedCrash):
                guard.rollback(
                    fixture.target, fixture.transaction,
                    crash_at=guard.CRASH_AFTER_ROLLBACK_REPLACE,
                )
            self.assertEqual(fixture.target.read_bytes(), OLD)
            self.assertEqual(fixture.journal()["state"], guard.STATE_ROLLBACK_PREPARED)
            before = fixture.target.stat()
            result = guard.restart(fixture.target, fixture.transaction)
            after = fixture.target.stat()
            self.assertTrue(result.ok)
            self.assertEqual(fixture.journal()["events"][-1]["event"], "ROLLBACK_FINALIZED")
            self.assertEqual(before.st_ino, after.st_ino)
            self.assertEqual(before.st_mtime_ns, after.st_mtime_ns)
            self.assertTrue(fixture.audit_path.exists())

    def test_explicit_apply_after_rollback_cannot_reapply_stale_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(Path(tmp))
            guard.apply_dropin(fixture.target, NEW, fixture.transaction)
            guard.rollback(fixture.target, fixture.transaction)
            result = guard.apply_dropin(fixture.target, NEW, fixture.transaction)
            self.assertFalse(result.ok)
            self.assertEqual(result.reason, "STALE_CHANGE_REFUSED")
            self.assertEqual(fixture.target.read_bytes(), OLD)


class NegativePreflightTests(unittest.TestCase):
    def _prepared(self, root: Path) -> Fixture:
        fixture = Fixture(root)
        with self.assertRaises(guard.SimulatedCrash):
            guard.apply_dropin(
                fixture.target, NEW, fixture.transaction,
                crash_at=guard.CRASH_AFTER_PREPARE,
            )
        return fixture

    def test_partial_staged_write_aborts_before_mutation_and_is_terminal(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = self._prepared(Path(tmp))
            fixture.stage_path.write_bytes(NEW[:5])
            result = guard.restart(fixture.target, fixture.transaction)
            self.assertFalse(result.ok)
            self.assertNotEqual(result.exit_code, 0)
            self.assertEqual(result.reason, "PARTIAL_WRITE")
            self.assertEqual(result.status, guard.STATE_ABORTED)
            self.assertEqual(fixture.target.read_bytes(), OLD)
            journal_bytes = fixture.journal_path.read_bytes()
            repeated = guard.restart(fixture.target, fixture.transaction)
            self.assertFalse(repeated.ok)
            self.assertEqual(repeated.reason, "PARTIAL_WRITE")
            self.assertEqual(fixture.journal_path.read_bytes(), journal_bytes)
            self.assertEqual(fixture.target.read_bytes(), OLD)

    def test_missing_staged_write_also_aborts_before_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = self._prepared(Path(tmp))
            fixture.stage_path.unlink()
            result = guard.restart(fixture.target, fixture.transaction)
            self.assertFalse(result.ok)
            self.assertEqual(result.reason, "PARTIAL_WRITE")
            self.assertEqual(fixture.target.read_bytes(), OLD)

    def test_missing_backup_aborts_before_mutation_and_reports_nonzero(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = self._prepared(Path(tmp))
            fixture.backup_path.unlink()
            result = guard.restart(fixture.target, fixture.transaction)
            self.assertFalse(result.ok)
            self.assertNotEqual(result.exit_code, 0)
            self.assertEqual(result.reason, "MISSING_BACKUP")
            self.assertEqual(result.status, guard.STATE_ABORTED)
            self.assertEqual(fixture.target.read_bytes(), OLD)
            self.assertTrue(fixture.stage_path.exists())

    def test_tampered_backup_aborts_before_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = self._prepared(Path(tmp))
            fixture.backup_path.write_bytes(OLD + b"unexpected")
            result = guard.restart(fixture.target, fixture.transaction)
            self.assertFalse(result.ok)
            self.assertEqual(result.reason, "BACKUP_HASH_MISMATCH")
            self.assertEqual(fixture.target.read_bytes(), OLD)

    def test_external_target_change_before_commit_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = self._prepared(Path(tmp))
            external = b"[Service]\nRestart=always\n"
            fixture.target.write_bytes(external)
            result = guard.restart(fixture.target, fixture.transaction)
            self.assertFalse(result.ok)
            self.assertEqual(result.reason, "TARGET_CHANGED")
            self.assertEqual(fixture.target.read_bytes(), external)

    def test_rollback_missing_backup_fails_before_target_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(Path(tmp))
            guard.apply_dropin(fixture.target, NEW, fixture.transaction)
            fixture.backup_path.unlink()
            journal_before = fixture.journal_path.read_bytes()
            result = guard.rollback(fixture.target, fixture.transaction)
            self.assertFalse(result.ok)
            self.assertNotEqual(result.exit_code, 0)
            self.assertEqual(result.reason, "MISSING_BACKUP")
            self.assertEqual(fixture.target.read_bytes(), NEW)
            self.assertEqual(fixture.journal_path.read_bytes(), journal_before)

    def test_partial_restore_write_during_recovery_cannot_touch_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(Path(tmp))
            guard.apply_dropin(fixture.target, NEW, fixture.transaction)
            with self.assertRaises(guard.SimulatedCrash):
                guard.rollback(
                    fixture.target, fixture.transaction,
                    crash_at=guard.CRASH_AFTER_ROLLBACK_PREPARE,
                )
            fixture.restore_path.write_bytes(OLD[:3])
            result = guard.restart(fixture.target, fixture.transaction)
            self.assertFalse(result.ok)
            self.assertEqual(result.reason, "PARTIAL_WRITE")
            self.assertEqual(fixture.target.read_bytes(), NEW)
            self.assertEqual(fixture.journal()["state"], guard.STATE_ROLLBACK_PREPARED)

    def test_rollback_refuses_to_overwrite_external_edit(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(Path(tmp))
            guard.apply_dropin(fixture.target, NEW, fixture.transaction)
            external = NEW + b"AmbientCapabilities=CAP_NET_BIND_SERVICE\n"
            fixture.target.write_bytes(external)
            result = guard.rollback(fixture.target, fixture.transaction)
            self.assertFalse(result.ok)
            self.assertEqual(result.reason, "TARGET_CHANGED")
            self.assertEqual(fixture.target.read_bytes(), external)
            self.assertEqual(fixture.journal()["state"], guard.STATE_APPLIED)

    def test_missing_corrupt_and_foreign_journals_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(Path(tmp))
            missing = guard.restart(fixture.target, fixture.transaction)
            self.assertFalse(missing.ok)
            self.assertEqual(missing.reason, "JOURNAL_MISSING")
            fixture.journal_path.write_text("not json", encoding="utf-8")
            corrupt = guard.restart(fixture.target, fixture.transaction)
            self.assertFalse(corrupt.ok)
            self.assertEqual(corrupt.reason, "JOURNAL_INVALID")
            other = Fixture(Path(tmp) / "other")
            other.transaction.mkdir(exist_ok=True)
            guard.apply_dropin(other.target, NEW, other.transaction)
            foreign = guard.restart(fixture.target, other.transaction)
            self.assertFalse(foreign.ok)
            self.assertEqual(foreign.reason, "JOURNAL_TARGET_MISMATCH")
            self.assertEqual(fixture.target.read_bytes(), OLD)

    def test_symlink_target_is_rejected_without_touching_its_destination(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            destination = root / "destination.conf"
            destination.write_bytes(OLD)
            target = root / "link.conf"
            target.symlink_to(destination)
            result = guard.restart(target, root / "transaction")
            self.assertFalse(result.ok)
            self.assertEqual(destination.read_bytes(), OLD)
            with self.assertRaises(guard.GuardError) as caught:
                guard.apply_dropin(target, NEW, root / "transaction")
            self.assertEqual(caught.exception.reason, "TARGET_NOT_REGULAR")
            self.assertEqual(destination.read_bytes(), OLD)


class BoundaryAndContractTests(unittest.TestCase):
    def test_boundary_empty_and_binary_content_round_trip(self):
        for content in (b"", bytes(range(256)), b"x" * 131072):
            with self.subTest(size=len(content)), tempfile.TemporaryDirectory() as tmp:
                fixture = Fixture(Path(tmp))
                self.assertTrue(guard.apply_dropin(fixture.target, content, fixture.transaction).ok)
                self.assertEqual(fixture.target.read_bytes(), content)
                self.assertTrue(guard.rollback(fixture.target, fixture.transaction).ok)
                self.assertEqual(fixture.target.read_bytes(), OLD)

    def test_invalid_inputs_and_unsafe_transaction_layout_are_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(Path(tmp))
            with self.assertRaises(guard.GuardError):
                guard.apply_dropin(fixture.target, "text", fixture.transaction)  # type: ignore[arg-type]
            with self.assertRaises(guard.GuardError) as caught:
                guard.apply_dropin(fixture.target, NEW, fixture.transaction, crash_at="unknown")
            self.assertEqual(caught.exception.reason, "INVALID_CRASH_POINT")
            with self.assertRaises(guard.GuardError) as caught:
                guard.apply_dropin(fixture.target, NEW, fixture.target.parent)
            self.assertEqual(caught.exception.reason, "UNSAFE_TRANSACTION_LAYOUT")
            self.assertEqual(fixture.target.read_bytes(), OLD)

    def test_cli_success_failure_and_crash_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(Path(tmp))
            source = Path(tmp) / "source.conf"
            source.write_bytes(NEW)
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = guard.main([
                    "apply", str(fixture.target), "--content-file", str(source),
                    "--transaction", str(fixture.transaction),
                ])
            self.assertEqual(code, 0)
            payload = json.loads(output.getvalue())
            self.assertTrue(payload["ok"])
            self.assertFalse(payload["systemctl_executed"])
            self.assertEqual(fixture.target.read_bytes(), NEW)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(guard.main([
                    "rollback", str(fixture.target), "--transaction", str(fixture.transaction),
                ]), 0)
            self.assertEqual(fixture.target.read_bytes(), OLD)
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertNotEqual(guard.main([]), 0)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertNotEqual(guard.main([
                    "restart", str(fixture.target), "--transaction", str(Path(tmp) / "missing"),
                ]), 0)

    def test_simulated_crash_exception_has_stable_phase(self):
        # The public CLI deliberately has no crash flag; the explicit test hook
        # models process death without spawning or killing a real process.
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(Path(tmp))
            with self.assertRaises(guard.SimulatedCrash):
                guard.apply_dropin(
                    fixture.target, NEW, fixture.transaction,
                    crash_at=guard.CRASH_AFTER_PREPARE,
                )
            self.assertEqual(fixture.target.read_bytes(), OLD)
            self.assertEqual(guard.SimulatedCrash("x").phase, "x")

    def test_source_has_no_process_network_or_systemctl_execution(self):
        source = Path(guard.__file__).read_text(encoding="utf-8")
        tree = ast.parse(source)
        banned_imports = {"subprocess", "socket", "requests", "urllib", "asyncio"}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertNotIn(alias.name.split(".")[0], banned_imports)
            elif isinstance(node, ast.ImportFrom):
                self.assertNotIn((node.module or "").split(".")[0], banned_imports)
            elif isinstance(node, ast.Attribute):
                self.assertNotIn(node.attr, {"system", "popen", "run", "Popen"})
        self.assertFalse(guard.SYSTEMCTL_EXECUTED)
        self.assertEqual(guard.SOURCE_REFS, ("PRODUCT:F03", "PRODUCT:F07"))

    def test_result_payload_is_canonical_json_serializable(self):
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Fixture(Path(tmp))
            result = guard.apply_dropin(fixture.target, NEW, fixture.transaction)
            first = json.dumps(result.to_payload(), sort_keys=True, separators=(",", ":"))
            second = json.dumps(result.to_payload(), sort_keys=True, separators=(",", ":"))
            self.assertEqual(first, second)
            self.assertEqual(result.exit_code, 0)
            failed = guard.restart(fixture.target, Path(tmp) / "empty")
            self.assertEqual(failed.exit_code, 2)
            self.assertFalse(failed.to_payload()["ok"])


if __name__ == "__main__":
    unittest.main()
