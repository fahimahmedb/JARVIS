"""Adversarial local-fixture tests for transactional drop-in rollback.

N  nominal: atomic apply, exact failure rollback, restart resume.
R  recovery: fresh guard validation and explicit rollback after a crash.
X  negative: malformed input, symlink escape, drift and backup integrity.
B  boundary: absent directories, size/count limits and stable payload contract.

No test invokes systemd or touches a host unit directory.  Simulated crashes
use a BaseException solely to leave an applying journal in a temporary tree.
"""
from __future__ import annotations

import ast
import json
import os
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_rollback_safety_dropin_guard as rb  # noqa: E402


BASE = "[Unit]\nDescription=local fixture\n[Service]\nType=oneshot\nExecStart=/bin/true\n"
OLD_A = "[Unit]\nDescription=old-a\n[Service]\nNice=1\n"
OLD_B = "[Unit]\nDescription=old-b\n[Service]\nNice=2\n"
NEW_A = "[Unit]\nDescription=new-a\n[Service]\nNice=11\n"
NEW_B = "[Unit]\nDescription=new-b\n[Service]\nNice=12\n"
FORBIDDEN = "[Unit]\nWants=quant-local-model.service\n"


class SimulatedCrash(BaseException):
    """Deliberately bypass ordinary Exception rollback to model process death."""


class FaultInjectedGuard(rb.DropinApplyGuard):
    """Fail at one destination replace, before or after the real os.replace."""

    def __init__(self, *args, fail_at=2, crash=False, after_replace=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.fail_at = fail_at
        self.crash = crash
        self.after_replace = after_replace
        self.install_calls = 0

    def _install(self, staged, target):
        self.install_calls += 1
        should_fail = self.install_calls == self.fail_at
        if should_fail and self.after_replace:
            super()._install(staged, target)
        if should_fail:
            if self.crash:
                raise SimulatedCrash("simulated process death")
            raise OSError("injected local replace failure")
        if not (should_fail and self.after_replace):
            super()._install(staged, target)


def _write(path, text, mode=0o644, mtime_ns=1_700_000_000_000_000_000):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    os.chmod(path, mode)
    os.utime(path, ns=(mtime_ns, mtime_ns))
    return path


def _guard(root, cls=rb.DropinApplyGuard, **kwargs):
    kwargs.setdefault("owner_uid", os.getuid())
    return cls(root, "jarvis-oracle.service", **kwargs)


def _file_state(path):
    if not os.path.lexists(path):
        return None
    info = os.lstat(path)
    if os.path.islink(path):
        return ("symlink", os.readlink(path))
    if path.is_dir():
        return ("dir", info.st_mode & 0o7777, info.st_uid, info.st_gid)
    return (
        "file",
        path.read_bytes(),
        info.st_mode & 0o7777,
        info.st_uid,
        info.st_gid,
        info.st_mtime_ns,
    )


def _tree_state(root):
    result = {}
    for directory, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames.sort()
        filenames.sort()
        current = pathlib.Path(directory)
        for name in dirnames + filenames:
            path = current / name
            result[str(path.relative_to(root))] = _file_state(path)
    return result


def _read_journal(root):
    return json.loads((root / ".v27-dropin-rollback" / "journal.json").read_text(encoding="utf-8"))


def _write_journal(root, journal):
    path = root / ".v27-dropin-rollback" / "journal.json"
    path.write_text(json.dumps(journal, sort_keys=True), encoding="utf-8")


class LocalFixtureTest(unittest.TestCase):
    def setUp(self):
        self._temporary = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self._temporary.name)
        os.chmod(self.root, 0o700)
        self.base = _write(self.root / "jarvis-oracle.service", BASE)
        self.dropins = self.root / "jarvis-oracle.service.d"
        self.dropins.mkdir()
        os.chmod(self.dropins, 0o755)
        self.a = _write(self.dropins / "10-a.conf", OLD_A, mode=0o640, mtime_ns=1_600_000_000_000_000_000)
        self.b = self.dropins / "20-b.conf"

    def tearDown(self):
        self._temporary.cleanup()

    def crash_after_first(self, proposal=None):
        proposal = proposal or {"10-a.conf": NEW_A, "20-b.conf": NEW_B}
        faulty = _guard(self.root, FaultInjectedGuard, fail_at=2, crash=True)
        with self.assertRaises(SimulatedCrash):
            faulty.apply(proposal)
        self.assertEqual(faulty.install_calls, 2)
        self.assertTrue((self.root / ".v27-dropin-rollback").is_dir())
        return proposal


class NominalApplyTests(LocalFixtureTest):
    def test_N_atomic_apply_replaces_and_creates_without_touching_base(self):
        base_before = _file_state(self.base)
        old_other = _write(self.dropins / "90-keep.conf", "[Unit]\nDescription=keep\n")
        other_before = _file_state(old_other)
        result = _guard(self.root).apply({"10-a.conf": NEW_A, "20-b.conf": NEW_B})
        self.assertEqual(result.status, rb.STATUS_APPLIED)
        self.assertTrue(result.applied)
        self.assertFalse(result.rolled_back)
        self.assertEqual(result.changed, ("10-a.conf", "20-b.conf"))
        self.assertEqual(self.a.read_text(encoding="utf-8"), NEW_A)
        self.assertEqual(self.b.read_text(encoding="utf-8"), NEW_B)
        self.assertEqual(_file_state(self.base), base_before)
        self.assertEqual(_file_state(old_other), other_before)
        self.assertEqual(os.stat(self.a).st_mode & 0o777, 0o640)
        self.assertEqual(os.stat(self.b).st_mode & 0o777, 0o644)
        self.assertFalse((self.root / ".v27-dropin-rollback").exists())

    def test_N_failed_apply_restores_exact_prior_files_and_removes_new_file(self):
        before = _tree_state(self.root)
        faulty = _guard(
            self.root, FaultInjectedGuard, fail_at=2, after_replace=True
        )
        result = faulty.apply({"10-a.conf": NEW_A, "20-b.conf": NEW_B})
        self.assertEqual(result.status, rb.STATUS_ROLLED_BACK)
        self.assertTrue(result.rolled_back)
        self.assertEqual(result.reason, rb.REASON_APPLY_FAILED)
        self.assertEqual(_tree_state(self.root), before)
        self.assertEqual(self.a.read_text(encoding="utf-8"), OLD_A)
        self.assertFalse(self.b.exists())

    def test_N_functional_surface_applies_and_recovers_noop(self):
        result = rb.apply_dropins(
            self.root, "jarvis-oracle.service", {"10-a.conf": NEW_A}, owner_uid=os.getuid()
        )
        self.assertEqual(result.status, rb.STATUS_APPLIED)
        noop = rb.recover_dropin_apply(
            self.root, "jarvis-oracle.service", owner_uid=os.getuid()
        )
        self.assertEqual(noop.status, rb.STATUS_NO_ACTIVE)
        self.assertIsNone(noop.transaction_id)

    def test_B_uppercase_conf_extension_is_part_of_guard_view(self):
        result = _guard(self.root).apply({"20-UPPER.CONF": NEW_B})
        self.assertEqual(result.status, rb.STATUS_APPLIED)
        self.assertEqual((self.dropins / "20-UPPER.CONF").read_text(encoding="utf-8"), NEW_B)

    def test_B_recover_without_transaction_is_side_effect_free(self):
        before = _tree_state(self.root)
        result = _guard(self.root).recover()
        self.assertEqual(result.status, rb.STATUS_NO_ACTIVE)
        self.assertEqual(_tree_state(self.root), before)


class RestartRecoveryTests(LocalFixtureTest):
    def test_R_restart_after_partial_apply_revalidates_and_completes(self):
        self.crash_after_first()
        self.assertEqual(self.a.read_text(encoding="utf-8"), NEW_A)
        self.assertFalse(self.b.exists())
        result = _guard(self.root).recover()
        self.assertEqual(result.status, rb.STATUS_RECOVERED)
        self.assertTrue(result.recovered)
        self.assertEqual(result.guard_verdict, "PASS")
        self.assertEqual(self.a.read_text(encoding="utf-8"), NEW_A)
        self.assertEqual(self.b.read_text(encoding="utf-8"), NEW_B)
        self.assertFalse((self.root / ".v27-dropin-rollback").exists())

    def test_R_restart_guard_rejection_rolls_back_instead_of_continuing(self):
        self.crash_after_first()
        evil = _write(self.dropins / "90-evil.conf", FORBIDDEN)
        evil_before = _file_state(evil)
        result = _guard(self.root).recover()
        self.assertEqual(result.status, rb.STATUS_ROLLED_BACK)
        self.assertEqual(result.reason, rb.REASON_GUARD_REJECTED)
        self.assertEqual(self.a.read_text(encoding="utf-8"), OLD_A)
        self.assertFalse(self.b.exists(), "recovery must not install the pending fragment")
        self.assertEqual(_file_state(evil), evil_before, "unrelated live content is preserved")
        self.assertFalse((self.root / ".v27-dropin-rollback").exists())

    def test_R_restart_revalidates_malformed_current_base_then_rolls_back(self):
        self.crash_after_first()
        self.base.write_text("[Unit\nDescription=broken\n", encoding="utf-8")
        result = _guard(self.root).recover()
        self.assertEqual(result.status, rb.STATUS_ROLLED_BACK)
        self.assertEqual(result.reason, rb.REASON_GUARD_REJECTED)
        self.assertEqual(self.a.read_text(encoding="utf-8"), OLD_A)
        self.assertFalse(self.b.exists())
        self.assertEqual(self.base.read_text(encoding="utf-8"), "[Unit\nDescription=broken\n")

    def test_R_explicit_rollback_after_crash_restores_without_resuming(self):
        self.crash_after_first()
        result = _guard(self.root).rollback()
        self.assertEqual(result.status, rb.STATUS_ROLLED_BACK)
        self.assertEqual(result.reason, "EXPLICIT_ROLLBACK")
        self.assertEqual(self.a.read_text(encoding="utf-8"), OLD_A)
        self.assertFalse(self.b.exists())
        self.assertFalse((self.root / ".v27-dropin-rollback").exists())

    def test_R_second_apply_refuses_active_transaction_without_mutation(self):
        self.crash_after_first()
        before = _tree_state(self.root)
        with self.assertRaises(rb.DropinGuardError) as caught:
            _guard(self.root).apply({"10-a.conf": OLD_B})
        self.assertEqual(caught.exception.code, rb.REASON_ACTIVE_TRANSACTION)
        self.assertEqual(_tree_state(self.root), before)

    def test_B_committed_journal_is_verified_before_cleanup(self):
        self.crash_after_first()
        # Model a crash after both replacements and the committed journal write.
        _write(self.b, NEW_B)
        journal = _read_journal(self.root)
        journal["phase"] = "committed"
        journal["applied"] = [0, 1]
        _write_journal(self.root, journal)
        result = _guard(self.root).recover()
        self.assertEqual(result.status, rb.STATUS_RECOVERED)
        self.assertEqual(self.a.read_text(encoding="utf-8"), NEW_A)
        self.assertEqual(self.b.read_text(encoding="utf-8"), NEW_B)


class InputAndSymlinkNegativeTests(LocalFixtureTest):
    def assert_rejected_without_mutation(self, proposal, code):
        before = _tree_state(self.root)
        with self.assertRaises(rb.DropinGuardError) as caught:
            _guard(self.root).apply(proposal)
        self.assertEqual(caught.exception.code, code)
        self.assertEqual(_tree_state(self.root), before)
        self.assertFalse((self.root / ".v27-dropin-rollback").exists())

    def test_X_malformed_dropin_is_rejected_before_any_host_mutation(self):
        for malformed in (
            "[Unit\nDescription=broken\n",
            "Description=outside-section\n",
            "[Unit]\nnot an assignment\n",
            "[Unit]\nDescription=dangling \\\n",
        ):
            with self.subTest(malformed=malformed):
                self.assert_rejected_without_mutation(
                    {"10-a.conf": malformed}, rb.REASON_GUARD_REJECTED
                )

    def test_X_forbidden_final_dependency_is_rejected_before_mutation(self):
        self.assert_rejected_without_mutation(
            {"10-a.conf": FORBIDDEN}, rb.REASON_GUARD_REJECTED
        )

    def test_X_preexisting_forbidden_unrelated_dropin_blocks_transaction(self):
        _write(self.dropins / "90-existing.conf", FORBIDDEN)
        self.assert_rejected_without_mutation(
            {"10-a.conf": NEW_A}, rb.REASON_GUARD_REJECTED
        )

    def test_X_filename_traversal_absolute_hidden_and_wrong_suffix_refused(self):
        for name in ("../escape.conf", "/tmp/escape.conf", "a/b.conf", ".hidden.conf", "x.txt"):
            with self.subTest(name=name):
                self.assert_rejected_without_mutation({name: NEW_A}, rb.REASON_INVALID_INPUT)

    def test_X_non_text_oversize_and_excess_file_count_refused(self):
        self.assert_rejected_without_mutation({"10-a.conf": b"bytes"}, rb.REASON_INVALID_INPUT)
        self.assert_rejected_without_mutation(
            {"10-a.conf": "x" * 1_048_577}, rb.REASON_INVALID_INPUT
        )
        too_many = {f"{index:02d}.conf": "[Unit]\nDescription=x\n" for index in range(65)}
        self.assert_rejected_without_mutation(too_many, rb.REASON_INVALID_INPUT)

    def test_X_symlinked_dropin_directory_escape_has_no_external_or_local_mutation(self):
        outside = self.root / "outside"
        outside.mkdir()
        os.chmod(outside, 0o755)
        payload = _write(outside / "10-a.conf", OLD_B)
        self.dropins.rmdir() if not any(self.dropins.iterdir()) else None
        # Replace the populated fixture directory without touching its files externally.
        for child in self.dropins.iterdir():
            child.unlink()
        self.dropins.rmdir()
        self.dropins.symlink_to(outside, target_is_directory=True)
        before = _tree_state(self.root)
        with self.assertRaises(rb.DropinGuardError) as caught:
            _guard(self.root).apply({"10-a.conf": NEW_A})
        self.assertEqual(caught.exception.code, rb.REASON_SYMLINK_ESCAPE)
        self.assertEqual(_tree_state(self.root), before)
        self.assertEqual(payload.read_text(encoding="utf-8"), OLD_B)
        self.assertFalse((self.root / ".v27-dropin-rollback").exists())

    def test_X_symlinked_target_is_rejected_without_following_it(self):
        outside = _write(self.root / "outside.conf", OLD_B)
        self.a.unlink()
        self.a.symlink_to(outside)
        before = _tree_state(self.root)
        with self.assertRaises(rb.DropinGuardError) as caught:
            _guard(self.root).apply({"10-a.conf": NEW_A})
        self.assertEqual(caught.exception.code, rb.REASON_SYMLINK_ESCAPE)
        self.assertEqual(_tree_state(self.root), before)
        self.assertEqual(outside.read_text(encoding="utf-8"), OLD_B)

    def test_X_symlinked_base_and_root_are_refused(self):
        outside = _write(self.root / "real-base.service", BASE)
        self.base.unlink()
        self.base.symlink_to(outside)
        self.assert_rejected_without_mutation({"10-a.conf": NEW_A}, rb.REASON_SYMLINK_ESCAPE)
        self.base.unlink()
        _write(self.base, BASE)

        with tempfile.TemporaryDirectory() as other:
            real = pathlib.Path(other) / "real"
            real.mkdir()
            os.chmod(real, 0o700)
            _write(real / "jarvis-oracle.service", BASE)
            link = pathlib.Path(other) / "link"
            link.symlink_to(real, target_is_directory=True)
            before = _tree_state(real)
            with self.assertRaises(rb.DropinGuardError) as caught:
                _guard(link).apply({"10-a.conf": NEW_A})
            self.assertEqual(caught.exception.code, rb.REASON_SYMLINK_ESCAPE)
            self.assertEqual(_tree_state(real), before)

    def test_B_real_root_below_symlinked_ancestor_uses_canonical_path(self):
        # macOS TemporaryDirectory() commonly has the /var -> /private/var
        # alias in its ancestors.  That alias must not mask the guard verdict,
        # while the root entry itself remains subject to the symlink refusal
        # exercised by the preceding test.
        real_parent = self.root / "real-parent"
        real_parent.mkdir()
        os.chmod(real_parent, 0o755)
        real_root = real_parent / "fixture"
        real_root.mkdir()
        os.chmod(real_root, 0o700)
        _write(real_root / "jarvis-oracle.service", BASE)
        real_dropins = real_root / "jarvis-oracle.service.d"
        real_dropins.mkdir()
        os.chmod(real_dropins, 0o755)
        target = _write(real_dropins / "10-a.conf", OLD_A)
        alias = self.root / "alias-parent"
        alias.symlink_to(real_parent, target_is_directory=True)

        guard = _guard(alias / "fixture")
        result = guard.apply({"10-a.conf": NEW_A})
        self.assertEqual(result.status, rb.STATUS_APPLIED)
        self.assertEqual(guard.root, real_root.resolve())
        self.assertEqual(target.read_text(encoding="utf-8"), NEW_A)
        self.assertFalse((real_root / ".v27-dropin-rollback").exists())

    def test_X_wrong_owner_and_writable_directory_fail_before_mutation(self):
        wrong_uid = 1 if os.getuid() != 1 else 2
        before = _tree_state(self.root)
        with self.assertRaises(rb.DropinGuardError) as caught:
            _guard(self.root, owner_uid=wrong_uid).apply({"10-a.conf": NEW_A})
        self.assertEqual(caught.exception.code, rb.REASON_UNSAFE_OWNER)
        self.assertEqual(_tree_state(self.root), before)

        os.chmod(self.dropins, 0o777)
        self.assert_rejected_without_mutation({"10-a.conf": NEW_A}, rb.REASON_UNSAFE_DIRECTORY)


class RollbackIntegrityNegativeTests(LocalFixtureTest):
    def test_X_backup_digest_mismatch_aborts_all_rollback_before_first_restore(self):
        _write(self.b, OLD_B)
        faulty = _guard(
            self.root,
            FaultInjectedGuard,
            fail_at=2,
            crash=True,
            after_replace=True,
        )
        with self.assertRaises(SimulatedCrash):
            faulty.apply({"10-a.conf": NEW_A, "20-b.conf": NEW_B})
        self.assertEqual(self.a.read_text(encoding="utf-8"), NEW_A)
        self.assertEqual(self.b.read_text(encoding="utf-8"), NEW_B)
        backup_b = self.root / ".v27-dropin-rollback" / "backup-001"
        backup_b.write_text("corrupted", encoding="utf-8")
        with self.assertRaises(rb.DropinGuardError) as caught:
            _guard(self.root).recover()
        self.assertEqual(caught.exception.code, rb.REASON_BACKUP_DIGEST)
        self.assertEqual(
            self.a.read_text(encoding="utf-8"), NEW_A,
            "a later corrupt backup must not permit a partial restore of a",
        )
        self.assertEqual(self.b.read_text(encoding="utf-8"), NEW_B)
        self.assertTrue((self.root / ".v27-dropin-rollback").is_dir())

    def test_X_backup_ownership_mismatch_aborts_rollback(self):
        self.crash_after_first()
        journal = _read_journal(self.root)
        journal["entries"][0]["backup_uid"] += 1
        _write_journal(self.root, journal)
        before_target = self.a.read_bytes()
        with self.assertRaises(rb.DropinGuardError) as caught:
            _guard(self.root).recover()
        self.assertEqual(caught.exception.code, rb.REASON_BACKUP_OWNER)
        self.assertEqual(self.a.read_bytes(), before_target)
        self.assertFalse(self.b.exists())

    def test_X_backup_symlink_is_rejected_without_touching_target_or_external_file(self):
        self.crash_after_first()
        state = self.root / ".v27-dropin-rollback"
        backup = state / "backup-000"
        backup.unlink()
        outside = _write(self.root / "outside-backup", OLD_A)
        backup.symlink_to(outside)
        target_before = self.a.read_bytes()
        with self.assertRaises(rb.DropinGuardError) as caught:
            _guard(self.root).rollback()
        self.assertEqual(caught.exception.code, rb.REASON_BACKUP_TYPE)
        self.assertEqual(self.a.read_bytes(), target_before)
        self.assertEqual(outside.read_text(encoding="utf-8"), OLD_A)

    def test_X_unexpected_target_drift_aborts_recovery_without_overwrite(self):
        self.crash_after_first()
        _write(self.a, "[Unit]\nDescription=concurrent-change\n")
        drifted = self.a.read_bytes()
        with self.assertRaises(rb.DropinGuardError) as caught:
            _guard(self.root).recover()
        self.assertEqual(caught.exception.code, rb.REASON_TARGET_DRIFT)
        self.assertEqual(self.a.read_bytes(), drifted)
        self.assertFalse(self.b.exists())

    def test_X_target_symlink_introduced_after_crash_aborts_without_host_mutation(self):
        self.crash_after_first()
        outside = _write(self.root / "outside.conf", OLD_B)
        self.a.unlink()
        self.a.symlink_to(outside)
        before = _tree_state(self.root)
        with self.assertRaises(rb.DropinGuardError) as caught:
            _guard(self.root).recover()
        self.assertEqual(caught.exception.code, rb.REASON_SYMLINK_ESCAPE)
        self.assertEqual(_tree_state(self.root), before)
        self.assertEqual(outside.read_text(encoding="utf-8"), OLD_B)

    def test_X_journal_content_or_backup_path_tampering_cannot_escape(self):
        self.crash_after_first()
        journal = _read_journal(self.root)
        journal["entries"][0]["content"] = NEW_B
        _write_journal(self.root, journal)
        target_before = self.a.read_bytes()
        with self.assertRaises(rb.DropinGuardError) as caught:
            _guard(self.root).recover()
        self.assertEqual(caught.exception.code, rb.REASON_JOURNAL_INVALID)
        self.assertEqual(self.a.read_bytes(), target_before)

        # Use a fresh valid interrupted fixture, then attempt a backup path escape.
        self.tearDown()
        self.setUp()
        self.crash_after_first()
        journal = _read_journal(self.root)
        journal["entries"][0]["backup"] = "../outside.conf"
        _write_journal(self.root, journal)
        before = _tree_state(self.root)
        with self.assertRaises(rb.DropinGuardError) as caught:
            _guard(self.root).recover()
        self.assertEqual(caught.exception.code, rb.REASON_JOURNAL_INVALID)
        self.assertEqual(_tree_state(self.root), before)


class BoundaryAndContractTests(LocalFixtureTest):
    def test_B_failure_with_new_dropin_directory_removes_only_created_state(self):
        for child in self.dropins.iterdir():
            child.unlink()
        self.dropins.rmdir()
        before = _tree_state(self.root)
        faulty = _guard(
            self.root, FaultInjectedGuard, fail_at=2, after_replace=True
        )
        result = faulty.apply({"10-a.conf": NEW_A, "20-b.conf": NEW_B})
        self.assertEqual(result.status, rb.STATUS_ROLLED_BACK)
        self.assertEqual(_tree_state(self.root), before)
        self.assertFalse(self.dropins.exists())

    def test_B_recovery_also_handles_originally_absent_directory(self):
        for child in self.dropins.iterdir():
            child.unlink()
        self.dropins.rmdir()
        self.crash_after_first()
        result = _guard(self.root).recover()
        self.assertEqual(result.status, rb.STATUS_RECOVERED)
        self.assertEqual(self.a.read_text(encoding="utf-8"), NEW_A)
        self.assertEqual(self.b.read_text(encoding="utf-8"), NEW_B)

    def test_B_result_payload_is_json_serializable_and_explicitly_local(self):
        result = _guard(self.root).apply({"10-a.conf": NEW_A})
        payload = result.to_payload()
        encoded = json.dumps(payload, sort_keys=True)
        self.assertIn("local_fixture_only", encoded)
        self.assertEqual(payload["source_refs"], ["PRODUCT:F03", "PRODUCT:F04"])
        self.assertFalse(payload["systemctl_executed"])
        self.assertTrue(payload["applied"])
        self.assertEqual(payload["changed"], ["10-a.conf"])

    def test_B_module_has_no_process_execution_or_production_path_default(self):
        source = pathlib.Path(rb.__file__).read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(rb.__file__))
        banned_modules = {"subprocess", "commands", "pty"}
        banned_attributes = {
            "system", "popen", "execv", "execve", "execvp", "execl", "execlp",
            "spawnv", "spawnl", "spawnlp", "posix_spawn", "fork", "forkpty",
        }
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertNotIn(alias.name.split(".")[0], banned_modules)
            elif isinstance(node, ast.ImportFrom):
                self.assertNotIn((node.module or "").split(".")[0], banned_modules)
            elif isinstance(node, ast.Attribute):
                self.assertNotIn(node.attr, banned_attributes)
            elif isinstance(node, ast.Name):
                self.assertNotIn(node.id, {"eval", "exec", "compile", "__import__"})
        self.assertFalse(rb.SYSTEMCTL_EXECUTED)
        self.assertNotIn("/etc/systemd", source)
        with self.assertRaises(TypeError):
            rb.DropinApplyGuard()  # no implicit host root


if __name__ == "__main__":
    unittest.main()
