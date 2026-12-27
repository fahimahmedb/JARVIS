"""Tests for v27_dropin_guard_rollback_recovery (SFD V27-AI-M01-DROPIN-GUARD-ROLLBACK-RECO).

Covers the four SFD acceptance points with local-filesystem fixtures only:

* nominal: a failed apply restores the previous unit state and reports the
  rollback outcome; restart after an interrupted apply reconciles partial
  drop-ins idempotently (recover() converges, repeated calls are no-ops);
* negative: preflight refusals (permission-like failures, missing unit,
  invalid names, guard BLOCK/REJECT) leave no orphan drop-in and never
  report success; repeated rollback touches only journal-listed targets and
  never deletes or clobbers unrelated unit files.

No network, no systemctl, no skipped tests, no root/euid-dependent
assertions: failure injection goes through the module's own test seams
(``_fail_after`` / ``_crash_after``), hand-built journals, and narrowly
scoped ``unittest.mock`` patches simulating I/O errors on the journal,
never through filesystem permission tricks.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import pathlib
import sys
import tempfile
import unittest
import unittest.mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_dropin_guard_rollback_recovery as rec  # noqa: E402


BASE_UNIT = (
    "[Unit]\n"
    "Description=Jarvis test app\n"
    "[Service]\n"
    "ExecStart=/bin/true\n"
)
DROPIN_A0 = "[Service]\nRestart=on-failure\n"
DROPIN_A1 = "[Service]\nRestart=always\n"
DROPIN_B0 = "[Service]\nTimeoutStopSec=30\n"
DROPIN_B1 = "[Service]\nTimeoutStopSec=60\n"
DROPIN_C1 = "[Service]\nEnvironment=JARVIS_TX=1\n"
QUANT_DROPIN = "[Unit]\nWants=quant-agent.service\n"
UNRELATED_DROPIN = "[Service]\nEnvironment=UNRELATED=keep-me\n"
UNRELATED_UNIT = "[Service]\nExecStart=/bin/echo unrelated\n"


def _capture(fn, *args, **kwargs):
    """Run ``fn`` capturing stdout/stderr; returns (value, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        value = fn(*args, **kwargs)
    return value, out.getvalue(), err.getvalue()


class TreeFixture(unittest.TestCase):
    """Temporary unit tree with one base unit; helpers for state and snapshots."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="v27-dropin-reco-")
        self.addCleanup(self._tmp.cleanup)
        self.root = pathlib.Path(self._tmp.name) / "units"
        self.root.mkdir()
        self.unit = "jarvis-app.service"
        (self.root / self.unit).write_text(BASE_UNIT, encoding="utf-8")

    # -- paths ---------------------------------------------------------------
    def dropin_dir(self) -> pathlib.Path:
        return self.root / (self.unit + ".d")

    def state(self) -> pathlib.Path:
        return self.root / rec.STATE_DIR_NAME

    def target(self, name: str) -> pathlib.Path:
        return self.dropin_dir() / name

    def read(self, path: pathlib.Path) -> str:
        return path.read_text(encoding="utf-8")

    # -- assertions ----------------------------------------------------------
    def assert_no_journal_leftovers(self) -> None:
        if self.state().exists():
            self.assertEqual(rec._journal_files(self.state()), [])
            for child in self.state().iterdir():
                self.fail(f"leftover state entry: {child.name}")

    def snapshot(self, base: pathlib.Path) -> dict[str, str]:
        """Byte-exact picture of a subtree (content, 'dir', or 'symlink')."""
        picture: dict[str, str] = {}
        for path in sorted(base.rglob("*")):
            rel = str(path.relative_to(base))
            if path.is_symlink():
                picture[rel] = "symlink"
            elif path.is_dir():
                picture[rel] = "dir"
            else:
                picture[rel] = path.read_bytes().hex()
        return picture

    def crash(self, dropins, fail_after=None, crash_after=None, **kwargs):
        """apply_dropins with the module's interruption seams."""
        return rec.apply_dropins(
            self.root, self.unit, dropins,
            _fail_after=fail_after, _crash_after=crash_after, **kwargs,
        )

    def interrupt_existing_and_new(self) -> None:
        """Leave one in-progress journal on disk: 10-a overwritten, 20-b and
        30-c never applied (crash model after the first entry)."""
        self.dropin_dir().mkdir(exist_ok=True)
        self.target("10-a.conf").write_text(DROPIN_A0, encoding="utf-8")
        self.target("20-b.conf").write_text(DROPIN_B0, encoding="utf-8")
        with self.assertRaises(rec._SimulatedCrash):
            self.crash(
                [("10-a.conf", DROPIN_A1), ("20-b.conf", DROPIN_B1), ("30-c.conf", DROPIN_C1)],
                crash_after=1,
            )


class TestNominalApply(TreeFixture):
    def test_apply_creates_dropin_dir_files_and_cleans_state(self) -> None:
        result = rec.apply_dropins(
            self.root, self.unit,
            [("10-a.conf", DROPIN_A1), ("20-b.conf", DROPIN_B1)],
        )
        self.assertTrue(result["ok"])
        self.assertEqual(result["outcome"], rec.OUTCOME_APPLIED)
        self.assertEqual(result["changed"], ["10-a.conf", "20-b.conf"])
        self.assertFalse(result["systemctl_executed"])
        self.assertIsNotNone(result["txn_id"])
        self.assertEqual(result["errors"], [])
        self.assertIsNone(result["rollback"])
        self.assertEqual(result["guard"]["verdict"], "PASS")
        self.assertEqual(self.read(self.target("10-a.conf")), DROPIN_A1)
        self.assertEqual(self.read(self.target("20-b.conf")), DROPIN_B1)
        # unit base is never rewritten by an apply
        self.assertEqual(self.read(self.root / self.unit), BASE_UNIT)
        self.assert_no_journal_leftovers()

    def test_apply_overwrites_existing_dropin_and_drops_backup(self) -> None:
        self.dropin_dir().mkdir()
        self.target("10-a.conf").write_text(DROPIN_A0, encoding="utf-8")
        result = rec.apply_dropins(self.root, self.unit, [("10-a.conf", DROPIN_A1)])
        self.assertTrue(result["ok"])
        self.assertEqual(self.read(self.target("10-a.conf")), DROPIN_A1)
        self.assert_no_journal_leftovers()

    def test_apply_state_dir_outside_root(self) -> None:
        state = pathlib.Path(self._tmp.name) / "state"
        result = rec.apply_dropins(
            self.root, self.unit, [("10-a.conf", DROPIN_A1)], state_dir=state,
        )
        self.assertTrue(result["ok"])
        self.assertEqual(self.read(self.target("10-a.conf")), DROPIN_A1)
        self.assertFalse(self.state().exists())
        self.assertEqual(rec._journal_files(state), [])
        self.assertEqual(list(state.iterdir()), [])

    def test_status_report_clean_tree(self) -> None:
        report = rec.status_report(self.root)
        self.assertEqual(report["pending"], [])
        self.assertEqual(report["malformed"], [])
        self.assertFalse(report["systemctl_executed"])


class TestInlineRollback(TreeFixture):
    def test_failed_apply_restores_previous_state_and_reports(self) -> None:
        """SFD #1: failure at entry 3 of 3 restores the two prior drop-ins."""
        self.dropin_dir().mkdir()
        self.target("10-a.conf").write_text(DROPIN_A0, encoding="utf-8")
        self.target("20-b.conf").write_text(DROPIN_B0, encoding="utf-8")
        result = self.crash(
            [("10-a.conf", DROPIN_A1), ("20-b.conf", DROPIN_B1), ("30-c.conf", DROPIN_C1)],
            fail_after=2,
        )
        self.assertFalse(result["ok"])
        self.assertEqual(result["outcome"], rec.OUTCOME_ROLLED_BACK)
        self.assertEqual(rec.EXIT_CODES[result["outcome"]], 3)
        rb = result["rollback"]
        self.assertIsNotNone(rb)
        self.assertTrue(rb["ok"])
        self.assertEqual(rb["restored"], ["10-a.conf", "20-b.conf"])
        self.assertEqual(rb["removed"], [])
        self.assertEqual(rb["conflicts"], [])
        self.assertEqual(rb["errors"], [])
        self.assertTrue(any(e.startswith(rec.REASON_APPLY_ERROR) for e in result["errors"]))
        # unit state back to exactly what it was before the transaction
        self.assertEqual(self.read(self.target("10-a.conf")), DROPIN_A0)
        self.assertEqual(self.read(self.target("20-b.conf")), DROPIN_B0)
        self.assertFalse(self.target("30-c.conf").exists())
        self.assert_no_journal_leftovers()

    def test_failed_apply_removes_created_files_and_dir(self) -> None:
        """All-new drop-ins: rollback deletes them and the dir it created."""
        result = self.crash(
            [("10-a.conf", DROPIN_A1), ("20-b.conf", DROPIN_B1), ("30-c.conf", DROPIN_C1)],
            fail_after=1,
        )
        self.assertFalse(result["ok"])
        self.assertEqual(result["outcome"], rec.OUTCOME_ROLLED_BACK)
        rb = result["rollback"]
        self.assertTrue(rb["ok"])
        self.assertEqual(rb["removed"], ["10-a.conf"])
        self.assertTrue(rb["dir_removed"])
        self.assertFalse(self.dropin_dir().exists())
        self.assert_no_journal_leftovers()

    def test_failed_apply_keeps_preexisting_dropin_dir(self) -> None:
        """dir_created=False: the rollback must not remove a directory it did
        not create, even when that directory is empty afterwards."""
        self.dropin_dir().mkdir()
        result = self.crash([("10-a.conf", DROPIN_A1)], fail_after=1)
        self.assertEqual(result["outcome"], rec.OUTCOME_ROLLED_BACK)
        self.assertFalse(result["rollback"]["dir_removed"])
        self.assertTrue(self.dropin_dir().is_dir())
        self.assertEqual(list(self.dropin_dir().iterdir()), [])
        self.assert_no_journal_leftovers()

    def test_rollback_never_touches_unrelated_files(self) -> None:
        """SFD negative #4 (inline path): files outside the journal survive
        byte-for-byte: unrelated drop-in, unrelated unit, base unit."""
        self.dropin_dir().mkdir()
        keep = self.target("90-unrelated.conf")
        keep.write_text(UNRELATED_DROPIN, encoding="utf-8")
        other = self.root / "other.service.d"
        other.mkdir()
        other_keep = other / "keep.conf"
        other_keep.write_text(UNRELATED_DROPIN, encoding="utf-8")
        (self.root / "other.service").write_text(UNRELATED_UNIT, encoding="utf-8")
        self.target("10-a.conf").write_text(DROPIN_A0, encoding="utf-8")
        before = {
            "keep": self.read(keep), "other_keep": self.read(other_keep),
            "unit": self.read(self.root / self.unit),
            "other_unit": self.read(self.root / "other.service"),
        }
        result = self.crash(
            [("10-a.conf", DROPIN_A1), ("20-b.conf", DROPIN_B1)], fail_after=2,
        )
        self.assertEqual(result["outcome"], rec.OUTCOME_ROLLED_BACK)
        self.assertEqual(self.read(keep), before["keep"])
        self.assertEqual(self.read(other_keep), before["other_keep"])
        self.assertEqual(self.read(self.root / self.unit), before["unit"])
        self.assertEqual(self.read(self.root / "other.service"), before["other_unit"])

    def test_state_path_blocked_by_regular_file_fails_closed(self) -> None:
        """Permission-like failure (state path unusable): ok=False,
        rolled_back outcome, no orphan drop-in anywhere in the tree."""
        self.state().write_text("not a directory", encoding="utf-8")
        result = rec.apply_dropins(self.root, self.unit, [("10-a.conf", DROPIN_A1)])
        self.assertFalse(result["ok"])
        self.assertEqual(result["outcome"], rec.OUTCOME_ROLLED_BACK)
        self.assertFalse(self.dropin_dir().exists())
        self.assertEqual(
            sorted(p.name for p in self.root.iterdir()),
            sorted([self.unit, rec.STATE_DIR_NAME]),
        )

    def test_prejournal_failure_preserves_preexisting_empty_dropin_dir(self) -> None:
        """Regression (counter-review): with the state path unusable the apply
        dies before any journal exists — the rollback must NOT delete an
        empty <unit>.d that it did not create."""
        self.state().write_text("not a directory", encoding="utf-8")
        self.dropin_dir().mkdir()
        result = rec.apply_dropins(self.root, self.unit, [("10-a.conf", DROPIN_A1)])
        self.assertFalse(result["ok"])
        self.assertEqual(result["outcome"], rec.OUTCOME_ROLLED_BACK)
        self.assertTrue(
            any(e.startswith(rec.REASON_APPLY_ERROR) for e in result["errors"]))
        rb = result["rollback"]
        self.assertTrue(rb["ok"])
        self.assertFalse(rb["dir_removed"])
        # the operator's empty drop-in dir survives untouched
        self.assertTrue(self.dropin_dir().is_dir())
        self.assertEqual(list(self.dropin_dir().iterdir()), [])
        self.assertEqual(
            sorted(p.name for p in self.root.iterdir()),
            sorted([self.unit, rec.STATE_DIR_NAME, self.unit + ".d"]),
        )

    def test_dropin_dir_occupied_by_regular_file_rolls_back(self) -> None:
        """<unit>.d exists as a regular file: mkdir fails mid-transaction,
        rollback runs from the journal, the foreign file is preserved."""
        self.state().mkdir()  # so the journal can be written
        self.dropin_dir().write_text("foreign", encoding="utf-8")
        result = rec.apply_dropins(self.root, self.unit, [("10-a.conf", DROPIN_A1)])
        self.assertFalse(result["ok"])
        self.assertEqual(result["outcome"], rec.OUTCOME_ROLLED_BACK)
        rb = result["rollback"]
        self.assertTrue(rb["ok"])
        self.assertFalse(rb["dir_removed"])
        self.assertEqual(self.read(self.dropin_dir()), "foreign")
        self.assert_no_journal_leftovers()


class TestCommittedApplyFinalization(TreeFixture):
    """The commit point is irreversible: cleanup failures *after* a durable
    COMMITTED journal finish the transaction (recover completes them) and
    must never undo applied drop-ins; a commit that never reached disk still
    rolls everything back."""

    def _journal_status_on_disk(self) -> list[dict]:
        return [
            json.loads(p.read_text(encoding="utf-8"))
            for p in rec._journal_files(self.state())
        ]

    def test_journal_unlink_failure_after_commit_completes_not_rolls_back(self) -> None:
        """os.unlink(journal) failing post-commit: applied files stay, ok
        stays True with a FINALIZE_ERROR note, and recover finalizes."""
        self.dropin_dir().mkdir()
        self.target("10-a.conf").write_text(DROPIN_A0, encoding="utf-8")
        real_unlink = os.unlink

        def fake_unlink(path, *args, **kwargs):
            name = os.path.basename(str(path))
            if name.startswith(rec.JOURNAL_PREFIX) and name.endswith(rec.JOURNAL_SUFFIX):
                raise OSError(28, "No space left on device (injected)")
            return real_unlink(path, *args, **kwargs)

        with unittest.mock.patch.object(os, "unlink", fake_unlink):
            result = rec.apply_dropins(
                self.root, self.unit,
                [("10-a.conf", DROPIN_A1), ("20-b.conf", DROPIN_B1)],
            )
        self.assertTrue(result["ok"], result["errors"])
        self.assertEqual(result["outcome"], rec.OUTCOME_APPLIED)
        self.assertIsNone(result["rollback"])
        self.assertTrue(any(e.startswith(rec.REASON_FINALIZE) for e in result["errors"]))
        # applied content preserved, not cancelled by a phantom rollback
        self.assertEqual(self.read(self.target("10-a.conf")), DROPIN_A1)
        self.assertEqual(self.read(self.target("20-b.conf")), DROPIN_B1)
        journals = self._journal_status_on_disk()
        self.assertEqual([j["status"] for j in journals], [rec.STATUS_COMMITTED])

        report = rec.recover(self.root)
        self.assertTrue(report["clean"], report)
        self.assertEqual(report["results"][0]["action"], rec.ACTION_COMMIT_COMPLETED)
        self.assertEqual(self.read(self.target("10-a.conf")), DROPIN_A1)
        self.assertEqual(self.read(self.target("20-b.conf")), DROPIN_B1)
        self.assert_no_journal_leftovers()

    def test_commit_write_failure_before_disk_still_rolls_back(self) -> None:
        """Counter-example: the COMMITTED journal never reaches disk, so the
        transaction is NOT committed and must roll back to the prior state."""
        self.dropin_dir().mkdir()
        self.target("10-a.conf").write_text(DROPIN_A0, encoding="utf-8")
        real_write = rec._write_journal

        def flaky_write(journal, journal_path):
            if journal.get("status") == rec.STATUS_COMMITTED:
                raise OSError(5, "injected commit journal write failure")
            return real_write(journal, journal_path)

        with unittest.mock.patch.object(rec, "_write_journal", flaky_write):
            result = rec.apply_dropins(self.root, self.unit, [("10-a.conf", DROPIN_A1)])
        self.assertFalse(result["ok"])
        self.assertEqual(result["outcome"], rec.OUTCOME_ROLLED_BACK)
        self.assertEqual(result["rollback"]["restored"], ["10-a.conf"])
        self.assertEqual(self.read(self.target("10-a.conf")), DROPIN_A0)
        self.assert_no_journal_leftovers()


class TestPreflightRefusals(TreeFixture):
    """SFD negative #3: refused requests write nothing and never claim ok."""

    def assert_refused(self, result, reason: str,
                       preexisting_dropin_dir: bool = False) -> None:
        self.assertFalse(result["ok"])
        self.assertEqual(result["outcome"], rec.OUTCOME_BLOCKED)
        self.assertEqual(rec.EXIT_CODES[result["outcome"]], 2)
        self.assertIsNone(result["rollback"])
        self.assertEqual(result["changed"], [])
        self.assertTrue(
            any(e.startswith(reason) for e in result["errors"]),
            f"expected reason {reason} in {result['errors']}",
        )
        # nothing was written: no drop-in dir, no state dir, no journal.
        # When the scenario itself pre-created the drop-in dir (symlink or
        # occupied-target cases), each test asserts its own stricter
        # "unchanged tree" invariant instead.
        if not preexisting_dropin_dir:
            self.assertFalse(self.dropin_dir().exists())
        self.assertFalse(self.state().exists())

    def test_missing_unit(self) -> None:
        result = rec.apply_dropins(
            self.root, "ghost.service", [("10-a.conf", DROPIN_A1)],
        )
        self.assert_refused(result, rec.REASON_MISSING_UNIT)

    def test_unit_is_a_directory(self) -> None:
        (self.root / "dir.service").mkdir()
        result = rec.apply_dropins(
            self.root, "dir.service", [("10-a.conf", DROPIN_A1)],
        )
        self.assert_refused(result, rec.REASON_MISSING_UNIT)

    def test_unit_unreadable_binary(self) -> None:
        (self.root / "bin.service").write_bytes(b"\xff\xfe\x00 invalid utf-8")
        result = rec.apply_dropins(
            self.root, "bin.service", [("10-a.conf", DROPIN_A1)],
        )
        self.assert_refused(result, rec.REASON_UNREADABLE_UNIT)

    def test_no_dropins(self) -> None:
        result = rec.apply_dropins(self.root, self.unit, [])
        self.assert_refused(result, rec.REASON_NO_DROPINS)

    def test_invalid_unit_names(self) -> None:
        for bad in ("", ".", "..", "../evil.service", "app", "app.service/",
                    "sub/app.service", ".hidden.service", "app.txt", "app.SERVICE"):
            with self.subTest(unit=bad):
                result = rec.apply_dropins(
                    self.root, bad, [("10-a.conf", DROPIN_A1)],
                )
                self.assert_refused(result, rec.REASON_INVALID_UNIT)

    def test_valid_timer_suffix_accepted(self) -> None:
        timer = "jarvis-app.timer"
        (self.root / timer).write_text("[Timer]\nOnUnitActiveSec=60s\n", encoding="utf-8")
        result = rec.apply_dropins(self.root, timer, [("10-a.conf", DROPIN_A1)])
        self.assertTrue(result["ok"], result["errors"])

    def test_invalid_and_duplicate_dropin_names(self) -> None:
        for names in (
            [("", DROPIN_A1)],
            [("notes.txt", DROPIN_A1)],
            [("sub/10.conf", DROPIN_A1)],
            [("../escape.conf", DROPIN_A1)],
            [("10.conf/", DROPIN_A1)],
            [("10-a.conf", DROPIN_A1), ("10-a.conf", DROPIN_B1)],
        ):
            with self.subTest(names=names):
                result = rec.apply_dropins(self.root, self.unit, names)
                self.assert_refused(result, rec.REASON_INVALID_DROPIN_NAME)

    def test_uppercase_conf_suffix_refused(self) -> None:
        """systemd only loads *lowercase* ``*.conf`` drop-ins: an uppercase
        suffix would land as a silently dead file, and an empty stem is not a
        drop-in either — both refused at preflight with zero writes."""
        for name in ("10-a.CONF", "10-a.Conf", "10-a.cOnF", ".conf", ".CONF"):
            with self.subTest(name=name):
                result = rec.apply_dropins(self.root, self.unit, [(name, DROPIN_A1)])
                self.assert_refused(result, rec.REASON_INVALID_DROPIN_NAME)

    def test_symlinked_dropin_dir_refused(self) -> None:
        outside = pathlib.Path(self._tmp.name) / "outside"
        outside.mkdir()
        self.dropin_dir().symlink_to(outside)
        result = rec.apply_dropins(self.root, self.unit, [("10-a.conf", DROPIN_A1)])
        self.assert_refused(result, rec.REASON_SYMLINK_DROPIN_DIR,
                            preexisting_dropin_dir=True)
        # the refusal must not have followed the symlink or written through it
        self.assertTrue(self.dropin_dir().is_symlink())
        self.assertEqual(list(outside.iterdir()), [])

    def test_symlinked_existing_dropin_refused(self) -> None:
        outside = pathlib.Path(self._tmp.name) / "sneaky.conf"
        outside.write_text(DROPIN_A0, encoding="utf-8")
        self.dropin_dir().mkdir()
        self.target("10-a.conf").symlink_to(outside)
        result = rec.apply_dropins(self.root, self.unit, [("10-a.conf", DROPIN_A1)])
        self.assert_refused(result, rec.REASON_SYMLINK_DROPIN,
                            preexisting_dropin_dir=True)
        # the drop-in dir is unchanged: still only the symlink, untargeted
        self.assertEqual([p.name for p in self.dropin_dir().iterdir()], ["10-a.conf"])
        self.assertTrue(self.target("10-a.conf").is_symlink())
        self.assertEqual(self.read(outside), DROPIN_A0)
        self.assertFalse(self.state().exists())

    def test_dropin_target_directory_refused(self) -> None:
        self.dropin_dir().mkdir()
        self.target("10-a.conf").mkdir()
        result = rec.apply_dropins(self.root, self.unit, [("10-a.conf", DROPIN_A1)])
        self.assert_refused(result, rec.REASON_INVALID_DROPIN_NAME,
                            preexisting_dropin_dir=True)
        # the occupied target directory is untouched, nothing else appeared
        self.assertEqual([p.name for p in self.dropin_dir().iterdir()], ["10-a.conf"])
        self.assertTrue(self.target("10-a.conf").is_dir())
        self.assertEqual(list(self.target("10-a.conf").iterdir()), [])

    def test_guard_block_refused_before_any_write(self) -> None:
        result = rec.apply_dropins(self.root, self.unit, [("10-quant.conf", QUANT_DROPIN)])
        self.assert_refused(result, rec.REASON_GUARD_BLOCK)
        self.assertEqual(result["guard"]["verdict"], "BLOCK")

    def test_guard_reject_malformed_content_refused(self) -> None:
        result = rec.apply_dropins(
            self.root, self.unit,
            [("10-bad.conf", "this is not a unit config line\n")],
        )
        self.assert_refused(result, rec.REASON_GUARD_BLOCK)
        self.assertEqual(result["guard"]["verdict"], "REJECT")

    def test_verify_disabled_skips_guard(self) -> None:
        """verify=False is the documented DEV escape hatch: guard payload
        None but writes still transactional."""
        result = rec.apply_dropins(
            self.root, self.unit, [("10-a.conf", DROPIN_A1)], verify=False,
        )
        self.assertTrue(result["ok"])
        self.assertIsNone(result["guard"])

    def test_allowed_units_passed_through_to_guard(self) -> None:
        content = "[Unit]\nWants=network.target\n"
        result = rec.apply_dropins(
            self.root, self.unit, [("10-a.conf", content)],
            allowed_units=["network.target"],
        )
        self.assertTrue(result["ok"], result["errors"])
        self.assertEqual(result["guard"]["verdict"], "PASS")
        result2 = rec.apply_dropins(
            self.root, self.unit, [("20-b.conf", content)],
            allowed_units=["other.target"],
        )
        # unlisted dependency is a WARN, not a block: still applied
        self.assertTrue(result2["ok"], result2["errors"])
        self.assertEqual(result2["guard"]["verdict"], "WARN")


class TestCrashRecovery(TreeFixture):
    """SFD #2: restart after an interrupted apply reconciles idempotently."""

    def interrupt_existing_and_new(self):
        self.dropin_dir().mkdir(exist_ok=True)
        self.target("10-a.conf").write_text(DROPIN_A0, encoding="utf-8")
        self.target("20-b.conf").write_text(DROPIN_B0, encoding="utf-8")
        with self.assertRaises(rec._SimulatedCrash):
            self.crash(
                [("10-a.conf", DROPIN_A1), ("20-b.conf", DROPIN_B1), ("30-c.conf", DROPIN_C1)],
                crash_after=1,
            )

    def test_recover_reverses_partial_apply_and_converges(self) -> None:
        self.interrupt_existing_and_new()
        # interrupted on-disk state: 10-a overwritten, journal on disk
        self.assertEqual(self.read(self.target("10-a.conf")), DROPIN_A1)
        journals = rec._journal_files(self.state())
        self.assertEqual(len(journals), 1)

        report = rec.recover(self.root)
        self.assertTrue(report["clean"], report)
        self.assertEqual(report["counts"]["reconciled"], 1)
        self.assertEqual(report["pending"], [])
        self.assertFalse(report["systemctl_executed"])
        item = report["results"][0]
        self.assertEqual(item["action"], rec.ACTION_ROLLED_BACK)
        self.assertTrue(item["ok"])
        self.assertEqual(item["restored"], ["10-a.conf"])
        self.assertEqual(self.read(self.target("10-a.conf")), DROPIN_A0)
        self.assertEqual(self.read(self.target("20-b.conf")), DROPIN_B0)
        self.assertFalse(self.target("30-c.conf").exists())
        self.assert_no_journal_leftovers()

        # idempotent: a second recover finds nothing and changes nothing
        picture = self.snapshot(self.root)
        again = rec.recover(self.root)
        self.assertTrue(again["clean"])
        self.assertEqual(again["results"], [])
        self.assertEqual(self.snapshot(self.root), picture)

    def test_recover_reverses_created_files_only(self) -> None:
        with self.assertRaises(rec._SimulatedCrash):
            self.crash(
                [("10-a.conf", DROPIN_A1), ("20-b.conf", DROPIN_B1)],
                crash_after=1,
            )
        report = rec.recover(self.root)
        self.assertTrue(report["clean"], report)
        item = report["results"][0]
        self.assertEqual(item["removed"], ["10-a.conf"])
        self.assertFalse(self.target("10-a.conf").exists())
        self.assertFalse(self.target("20-b.conf").exists())
        self.assertFalse(self.dropin_dir().exists())  # dir was created by txn
        self.assert_no_journal_leftovers()

    def test_crash_between_journal_and_mkdir_leaves_no_orphan(self) -> None:
        """Interruption after the dir_created journal write but before the
        mkdir: no directory exists, recovery finalizes the dead journal and
        neither invents nor deletes any directory; repeated, it stays clean."""
        real_write = rec._write_journal

        def crash_after_intent(journal, journal_path):
            real_write(journal, journal_path)
            if journal.get("dir_created"):
                raise rec._SimulatedCrash("interrupted before mkdir")

        with unittest.mock.patch.object(rec, "_write_journal", crash_after_intent):
            with self.assertRaises(rec._SimulatedCrash):
                rec.apply_dropins(self.root, self.unit, [("10-a.conf", DROPIN_A1)])
        self.assertFalse(self.dropin_dir().exists())
        self.assertEqual(len(rec._journal_files(self.state())), 1)

        report = rec.recover(self.root)
        self.assertTrue(report["clean"], report)
        self.assertFalse(self.dropin_dir().exists())
        self.assert_no_journal_leftovers()
        again = rec.recover(self.root)
        self.assertTrue(again["clean"])
        self.assertEqual(again["results"], [])

    def test_crash_right_after_mkdir_orphan_dir_recovered(self) -> None:
        """Regression (counter-review): interruption in the mkdir/journal
        window. dir_created is journaled *before* the mkdir now, so recovery
        owns the empty orphan <unit>.d and removes it."""
        real_mkdir = pathlib.Path.mkdir

        def crash_after_dropin_mkdir(self_path, *args, **kwargs):
            real_mkdir(self_path, *args, **kwargs)
            if self_path.name == self.unit + ".d":
                raise rec._SimulatedCrash("interrupted right after mkdir")

        with unittest.mock.patch.object(pathlib.Path, "mkdir", crash_after_dropin_mkdir):
            with self.assertRaises(rec._SimulatedCrash):
                rec.apply_dropins(self.root, self.unit, [("10-a.conf", DROPIN_A1)])
        self.assertTrue(self.dropin_dir().is_dir())
        self.assertEqual(list(self.dropin_dir().iterdir()), [])

        report = rec.recover(self.root)
        self.assertTrue(report["clean"], report)
        item = report["results"][0]
        self.assertEqual(item["action"], rec.ACTION_ROLLED_BACK)
        self.assertTrue(item["ok"])
        self.assertFalse(self.dropin_dir().exists())
        self.assert_no_journal_leftovers()
        # nothing else in the tree appeared or moved
        self.assertEqual(self.read(self.root / self.unit), BASE_UNIT)

    def test_recover_never_touches_unrelated_unit_files(self) -> None:
        """SFD negative #4 (recovery path): unrelated files are byte-identical
        after every recover call."""
        self.dropin_dir().mkdir()
        keep = self.target("90-unrelated.conf")
        keep.write_text(UNRELATED_DROPIN, encoding="utf-8")
        (self.root / "other.service").write_text(UNRELATED_UNIT, encoding="utf-8")
        other_dir = self.root / "other.service.d"
        other_dir.mkdir()
        other_keep = other_dir / "keep.conf"
        other_keep.write_text(UNRELATED_DROPIN, encoding="utf-8")
        self.interrupt_existing_and_new()

        protected = {
            "10-a.conf": DROPIN_A0,  # will be restored, then stable
            "90-unrelated.conf": UNRELATED_DROPIN,
        }
        rec.recover(self.root)
        first = self.snapshot(self.root)
        for _ in range(3):
            rec.recover(self.root)
        self.assertEqual(self.snapshot(self.root), first)
        for name, text in protected.items():
            self.assertEqual(self.read(self.target(name)), text)
        self.assertEqual(self.read(self.root / "other.service"), UNRELATED_UNIT)
        self.assertEqual(self.read(other_keep), UNRELATED_DROPIN)
        self.assertEqual(self.read(self.root / self.unit), BASE_UNIT)

    def test_recover_committed_journal_finalizes_without_rollback(self) -> None:
        """A crash between COMMITTED journal write and cleanup: the apply had
        fully landed, so recovery keeps the files and just finalizes."""
        self.dropin_dir().mkdir()
        self.target("10-a.conf").write_text(DROPIN_A1, encoding="utf-8")
        self.state().mkdir()
        txn = "deadbeefdeadbeef"
        journal = {
            "schema": rec.SCHEMA, "txn_id": txn, "unit": self.unit,
            "root": str(self.root), "dropin_dir": str(self.dropin_dir()),
            "status": rec.STATUS_COMMITTED, "dir_created": False,
            "entries": [{
                "index": 0, "name": "10-a.conf", "target": str(self.target("10-a.conf")),
                "existed": True, "before_sha256": rec._sha_bytes(DROPIN_A0.encode()),
                "new_sha256": rec._sha_bytes(DROPIN_A1.encode()),
                "backup": str(self.state() / f"{rec.BACKUP_PREFIX}{txn}" / "0"),
                "temp": None, "status": rec.ENTRY_APPLIED,
            }],
        }
        backup_dir = self.state() / f"{rec.BACKUP_PREFIX}{txn}"
        backup_dir.mkdir()
        (backup_dir / "0").write_text(DROPIN_A0, encoding="utf-8")
        journal_path = rec._journal_payload_path(self.state(), txn)
        rec._write_journal(journal, journal_path)

        report = rec.recover(self.root)
        self.assertTrue(report["clean"], report)
        self.assertEqual(report["results"][0]["action"], rec.ACTION_COMMIT_COMPLETED)
        self.assertEqual(self.read(self.target("10-a.conf")), DROPIN_A1)  # kept
        self.assert_no_journal_leftovers()

    def test_recover_malformed_journal_reports_error_and_keeps_it(self) -> None:
        self.state().mkdir()
        bogus = self.state() / f"{rec.JOURNAL_PREFIX}junk{rec.JOURNAL_SUFFIX}"
        bogus.write_text("{ not json", encoding="utf-8")
        wrong_schema = self.state() / f"{rec.JOURNAL_PREFIX}schema{rec.JOURNAL_SUFFIX}"
        wrong_schema.write_text(json.dumps({"schema": "other/0"}), encoding="utf-8")

        report = rec.recover(self.root)
        self.assertFalse(report["clean"])
        self.assertEqual(report["counts"]["failed"], 2)
        self.assertEqual(len(report["pending"]), 2)
        for item in report["results"]:
            self.assertEqual(item["action"], rec.ACTION_ERROR)
            self.assertFalse(item["ok"])
            self.assertTrue(any(e.startswith(rec.REASON_MALFORMED_JOURNAL)
                                for e in item["errors"]))
        # malformed journals are never deleted (operator must inspect)
        self.assertTrue(bogus.is_file() and wrong_schema.is_file())
        status = rec.status_report(self.root)
        self.assertEqual(len(status["malformed"]), 2)
        self.assertEqual(status["pending"], [])

    def test_recover_operator_edit_is_conflict_never_clobbered(self) -> None:
        """Between crash and recovery the operator edits the half-applied
        file: recovery flags a conflict, leaves the edit, and does not claim
        success — repeatedly, without degrading anything."""
        self.interrupt_existing_and_new()
        edited = "# operator fixed this by hand\n"
        self.target("10-a.conf").write_text(edited, encoding="utf-8")

        first = rec.recover(self.root)
        self.assertFalse(first["clean"])
        item = first["results"][0]
        self.assertEqual(item["action"], rec.ACTION_ROLLBACK_INCOMPLETE)
        self.assertFalse(item["ok"])
        self.assertTrue(any(c.startswith(rec.REASON_CONFLICT) for c in item["conflicts"]))
        self.assertEqual(self.read(self.target("10-a.conf")), edited)
        self.assertEqual(len(rec._journal_files(self.state())), 1)

        second = rec.recover(self.root)
        self.assertFalse(second["clean"])
        self.assertTrue(any(c.startswith(rec.REASON_CONFLICT)
                            for c in second["results"][0]["conflicts"]))
        self.assertEqual(self.read(self.target("10-a.conf")), edited)
        # unrelated state of the tree untouched through both passes
        self.assertEqual(self.read(self.target("20-b.conf")), DROPIN_B0)
        self.assertEqual(self.read(self.root / self.unit), BASE_UNIT)

    def test_recover_missing_backup_is_conflict_not_false_success(self) -> None:
        self.interrupt_existing_and_new()
        journal_path = rec._journal_files(self.state())[0]
        journal = json.loads(journal_path.read_text(encoding="utf-8"))
        backup = pathlib.Path(journal["entries"][0]["backup"])
        self.assertTrue(backup.is_file())
        backup.unlink()

        report = rec.recover(self.root)
        self.assertFalse(report["clean"])
        item = report["results"][0]
        self.assertEqual(item["action"], rec.ACTION_ROLLBACK_INCOMPLETE)
        self.assertTrue(any("backup missing" in c for c in item["conflicts"]))
        # never pretend success: new content stays (visible), journal kept
        self.assertEqual(self.read(self.target("10-a.conf")), DROPIN_A1)
        self.assertEqual(len(rec._journal_files(self.state())), 1)

    def test_recover_pending_entry_cleans_temp_file(self) -> None:
        """Crash model where a temp file survived but nothing was replaced:
        recovery removes only the temp, reports no_op, converges."""
        self.state().mkdir()
        self.dropin_dir().mkdir()
        txn = "feedfacefeedface"
        temp = self.target("10-a.conf") .with_name(f"10-a.conf{rec.TEMP_INFIX}{txn}")
        temp.write_text(DROPIN_A1, encoding="utf-8")
        journal = {
            "schema": rec.SCHEMA, "txn_id": txn, "unit": self.unit,
            "root": str(self.root), "dropin_dir": str(self.dropin_dir()),
            "status": rec.STATUS_IN_PROGRESS, "dir_created": False,
            "entries": [{
                "index": 0, "name": "10-a.conf", "target": str(self.target("10-a.conf")),
                "existed": False, "before_sha256": None,
                "new_sha256": rec._sha_bytes(DROPIN_A1.encode()),
                "backup": None, "temp": str(temp), "status": rec.ENTRY_PENDING,
            }],
        }
        rec._write_journal(journal, rec._journal_payload_path(self.state(), txn))

        report = rec.recover(self.root)
        self.assertTrue(report["clean"], report)
        self.assertFalse(temp.exists())
        self.assertFalse(self.target("10-a.conf").exists())
        self.assert_no_journal_leftovers()

    def test_recover_rolls_back_applied_content_behind_lost_journal_update(self) -> None:
        """Journal still says PENDING but the file matches new_sha (journal
        write lost): hash check must catch it and remove the created file."""
        self.state().mkdir()
        self.dropin_dir().mkdir()
        txn = "abcdabcdabcdabcd"
        target = self.target("10-a.conf")
        target.write_text(DROPIN_A1, encoding="utf-8")
        journal = {
            "schema": rec.SCHEMA, "txn_id": txn, "unit": self.unit,
            "root": str(self.root), "dropin_dir": str(self.dropin_dir()),
            "status": rec.STATUS_IN_PROGRESS, "dir_created": False,
            "entries": [{
                "index": 0, "name": "10-a.conf", "target": str(target),
                "existed": False, "before_sha256": None,
                "new_sha256": rec._sha_bytes(DROPIN_A1.encode()),
                "backup": None, "temp": None, "status": rec.ENTRY_PENDING,
            }],
        }
        rec._write_journal(journal, rec._journal_payload_path(self.state(), txn))

        report = rec.recover(self.root)
        self.assertTrue(report["clean"], report)
        self.assertEqual(report["results"][0]["removed"], ["10-a.conf"])
        self.assertFalse(target.exists())

    def test_recover_target_already_at_before_hash_is_noop(self) -> None:
        """Target already shows the old content: recovery must not rewrite,
        must drop the now-useless backup and finalize cleanly."""
        self.dropin_dir().mkdir()
        self.target("10-a.conf").write_text(DROPIN_A0, encoding="utf-8")
        self.state().mkdir()
        txn = "1234123412341234"
        backup_dir = self.state() / f"{rec.BACKUP_PREFIX}{txn}"
        backup_dir.mkdir()
        backup = backup_dir / "0"
        backup.write_text(DROPIN_A0, encoding="utf-8")
        journal = {
            "schema": rec.SCHEMA, "txn_id": txn, "unit": self.unit,
            "root": str(self.root), "dropin_dir": str(self.dropin_dir()),
            "status": rec.STATUS_IN_PROGRESS, "dir_created": False,
            "entries": [{
                "index": 0, "name": "10-a.conf",
                "target": str(self.target("10-a.conf")),
                "existed": True, "before_sha256": rec._sha_bytes(DROPIN_A0.encode()),
                "new_sha256": rec._sha_bytes(DROPIN_A1.encode()),
                "backup": str(backup), "temp": None, "status": rec.ENTRY_APPLIED,
            }],
        }
        rec._write_journal(journal, rec._journal_payload_path(self.state(), txn))

        report = rec.recover(self.root)
        self.assertTrue(report["clean"], report)
        self.assertEqual(self.read(self.target("10-a.conf")), DROPIN_A0)
        self.assert_no_journal_leftovers()

    def _applied_vanished_journal(self, txn: str, backup: pathlib.Path | None) -> None:
        """Hand-built journal: entry existed+APPLIED, target file absent,
        backup at ``backup`` (never created when None)."""
        self.state().mkdir(exist_ok=True)
        journal = {
            "schema": rec.SCHEMA, "txn_id": txn, "unit": self.unit,
            "root": str(self.root), "dropin_dir": str(self.dropin_dir()),
            "status": rec.STATUS_IN_PROGRESS, "dir_created": False,
            "entries": [{
                "index": 0, "name": "10-a.conf",
                "target": str(self.target("10-a.conf")),
                "existed": True, "before_sha256": rec._sha_bytes(DROPIN_A0.encode()),
                "new_sha256": rec._sha_bytes(DROPIN_A1.encode()),
                "backup": str(backup) if backup is not None else None,
                "temp": None, "status": rec.ENTRY_APPLIED,
            }],
        }
        rec._write_journal(journal, rec._journal_payload_path(self.state(), txn))

    def test_recover_applied_file_vanished_with_backup_restores_it(self) -> None:
        """Applied file was deleted after the crash but the backup survived:
        recovery must bring the pre-transaction content back, cleanly."""
        self.dropin_dir().mkdir()
        backup = self.state() / f"{rec.BACKUP_PREFIX}beefbeefbeefbeef" / "0"
        self.state().mkdir()
        backup.parent.mkdir()
        backup.write_text(DROPIN_A0, encoding="utf-8")
        self._applied_vanished_journal("beefbeefbeefbeef", backup)

        report = rec.recover(self.root)
        self.assertTrue(report["clean"], report)
        item = report["results"][0]
        self.assertEqual(item["action"], rec.ACTION_ROLLED_BACK)
        self.assertEqual(item["restored"], ["10-a.conf"])
        self.assertEqual(self.read(self.target("10-a.conf")), DROPIN_A0)
        self.assert_no_journal_leftovers()

    def test_recover_applied_file_vanished_without_backup_is_never_clean(self) -> None:
        """False-success regression: existed=True target gone and no backup
        (entry with a dead backup path, entry with backup=None) must surface
        as conflicts, keep the journal, and repeat without degrading."""
        self.dropin_dir().mkdir()
        self._applied_vanished_journal(
            "dead0000dead0000",
            self.state() / f"{rec.BACKUP_PREFIX}dead0000dead0000" / "0")  # path never written
        self._applied_vanished_journal("face0000face0000", None)

        first = rec.recover(self.root)
        self.assertFalse(first["clean"], first)
        self.assertEqual(first["counts"]["failed"], 2)
        for item in first["results"]:
            self.assertEqual(item["action"], rec.ACTION_ROLLBACK_INCOMPLETE)
            self.assertFalse(item["ok"])
            self.assertEqual(item["restored"], [])
            self.assertEqual(item["removed"], [])
            self.assertTrue(any(c.startswith(rec.REASON_CONFLICT)
                                for c in item["conflicts"]), item)
        self.assertEqual(len(rec._journal_files(self.state())), 2)
        for journal in rec._journal_files(self.state()):
            payload = json.loads(journal.read_text(encoding="utf-8"))
            self.assertEqual(payload["status"], rec.STATUS_ROLLBACK_FAILED)

        second = rec.recover(self.root)
        self.assertFalse(second["clean"])
        self.assertEqual(len(rec._journal_files(self.state())), 2)
        self.assertFalse(self.target("10-a.conf").exists())

    def test_recover_on_fresh_root_is_clean_noop(self) -> None:
        report = rec.recover(self.root)
        self.assertTrue(report["clean"])
        self.assertEqual(report["results"], [])
        self.assertEqual(report["counts"]["reconciled"], 0)
        self.assertFalse(self.state().exists())

    def test_recover_multiple_journals_reconciles_all(self) -> None:
        """Two interrupted transactions on two units in one root."""
        timer = "jarvis-app.timer"
        (self.root / timer).write_text("[Timer]\nOnUnit=app.service\n", encoding="utf-8")
        self.interrupt_existing_and_new()
        with self.assertRaises(rec._SimulatedCrash):
            rec.apply_dropins(
                self.root, timer, [("10-x.conf", DROPIN_C1)], _crash_after=1,
            )
        self.assertEqual(len(rec._journal_files(self.state())), 2)
        report = rec.recover(self.root)
        self.assertTrue(report["clean"], report)
        self.assertEqual(report["counts"]["reconciled"], 2)
        self.assert_no_journal_leftovers()
        self.assertFalse((self.root / (timer + ".d")).exists())


class TestStatusReportReadOnly(TreeFixture):
    def test_status_report_does_not_mutate_interrupted_state(self) -> None:
        self.interrupt_existing_and_new()
        before = self.snapshot(self.root)
        report = rec.status_report(self.root)
        self.assertEqual(len(report["pending"]), 1)
        self.assertEqual(report["pending"][0]["unit"], self.unit)
        self.assertEqual(report["pending"][0]["status"], rec.STATUS_IN_PROGRESS)
        self.assertEqual(self.snapshot(self.root), before)


class TestCli(TreeFixture):
    def test_usage_errors_return_4(self) -> None:
        cases = (
            [], ["bogus"], ["status"], ["apply"],
            ["apply", "--root", str(self.root)],
            ["apply", "--root", str(self.root), "--unit", self.unit],
            ["apply", "--root", str(self.root), "--unit", self.unit,
             "--dropin", "no-equals"],
            ["apply", "--root", str(self.root), "--unit", self.unit,
             "--dropin", "10-a.conf=/nonexistent/file.conf"],
            ["status", "--root"],
        )
        for argv in cases:
            with self.subTest(argv=argv):
                _, _, err = _capture(rec.main, argv)
                self.assertEqual(_silent_main(argv), 4)
                self.assertTrue(err)

    def test_apply_status_recover_round_trip(self) -> None:
        src = pathlib.Path(self._tmp.name) / "src-a.conf"
        src.write_text(DROPIN_A1, encoding="utf-8")
        code, out, _ = _capture(rec.main, [
            "apply", "--root", str(self.root), "--unit", self.unit,
            "--dropin", f"10-a.conf={src}",
        ])
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertTrue(payload["ok"])
        self.assertEqual(self.read(self.target("10-a.conf")), DROPIN_A1)

        code, out, _ = _capture(rec.main, ["status", "--root", str(self.root)])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["pending"], [])

        # left-over committed journal -> recover finalizes, exit 0
        self.state().mkdir(exist_ok=True)
        txn = "cafebabecafebabe"
        journal = {
            "schema": rec.SCHEMA, "txn_id": txn, "unit": self.unit,
            "root": str(self.root), "dropin_dir": str(self.dropin_dir()),
            "status": rec.STATUS_COMMITTED, "dir_created": False,
            "entries": [{
                "index": 0, "name": "10-a.conf",
                "target": str(self.target("10-a.conf")),
                "existed": True,
                "before_sha256": rec._sha_bytes(DROPIN_A0.encode()),
                "new_sha256": rec._sha_bytes(DROPIN_A1.encode()),
                "backup": None, "temp": None, "status": rec.ENTRY_APPLIED,
            }],
        }
        rec._write_journal(journal, rec._journal_payload_path(self.state(), txn))
        code, out, _ = _capture(rec.main, ["recover", "--root", str(self.root)])
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(out)["clean"])

    def test_apply_blocked_returns_exit_2(self) -> None:
        # missing unit: source file exists and is readable, refusal comes
        # from preflight (the unreadable-source case above already returns 4)
        src = pathlib.Path(self._tmp.name) / "src-a.conf"
        src.write_text(DROPIN_A1, encoding="utf-8")
        code, out, _ = _capture(rec.main, [
            "apply", "--root", str(self.root), "--unit", "ghost.service",
            "--dropin", f"10-a.conf={src}",
        ])
        self.assertEqual(code, 2)
        self.assertFalse(json.loads(out)["ok"])

    def test_invalid_utf8_dropin_source_returns_4_not_traceback(self) -> None:
        """A binary/invalid-UTF-8 --dropin source is a usage error (rc=4),
        never a UnicodeDecodeError traceback, and writes nothing."""
        src = pathlib.Path(self._tmp.name) / "bad-src.conf"
        src.write_bytes(b"[Service]\nRestart=\xff\xfe\x00invalid\n")
        code, out, err = _capture(rec.main, [
            "apply", "--root", str(self.root), "--unit", self.unit,
            "--dropin", f"10-a.conf={src}",
        ])
        self.assertEqual(code, 4)
        self.assertIn("cannot read drop-in source", err)
        self.assertNotIn("Traceback", out + err)
        self.assertEqual(out, "")
        self.assertFalse(self.dropin_dir().exists())
        self.assertFalse(self.state().exists())

    def test_recover_incomplete_returns_exit_3(self) -> None:
        self.interrupt_existing_and_new()
        self.target("10-a.conf").write_text("operator edit\n", encoding="utf-8")
        code, out, _ = _capture(rec.main, ["recover", "--root", str(self.root)])
        self.assertEqual(code, 3)
        self.assertFalse(json.loads(out)["clean"])


class TestModulePurity(unittest.TestCase):
    def test_no_process_network_or_systemd_access(self) -> None:
        # shutil is legitimately used for local backup cleanup only
        for banned in ("subprocess", "socket", "urllib", "http"):
            self.assertNotIn(banned, vars(rec), f"{banned} must not be imported")
        self.assertIs(rec.SYSTEMCTL_EXECUTED, False)

    def test_exit_code_table(self) -> None:
        self.assertEqual(rec.EXIT_CODES[rec.OUTCOME_APPLIED], 0)
        self.assertEqual(rec.EXIT_CODES[rec.OUTCOME_BLOCKED], 2)
        self.assertEqual(rec.EXIT_CODES[rec.OUTCOME_ROLLED_BACK], 3)
        self.assertEqual(rec.EXIT_CODES[rec.OUTCOME_ROLLBACK_FAILED], 3)


def _silent_main(argv):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return rec.main(argv)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
