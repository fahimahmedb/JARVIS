"""Positive and negative proofs for the M06 group-integrity report candidate.

Exercised candidate: candidate_next/m06/owner_1227f_sqlite_fixture_integrity_readback.py
Contract under reuse: tools/m06_f24_sqlite_dev.py (check_group/state/
expected_rows/read_uri/DBS/RejectedSnapshot), loaded by the candidate itself.

All stimuli act on small disposable SQLite fixtures inside temp directories.
Nothing here touches production state, the network, or any file outside the
temp scratch; the report readback itself must leave every fixture byte
identical.
"""
import contextlib
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import owner_1227f_sqlite_fixture_integrity_readback as candidate

CANDIDATE_PATH = HERE / "owner_1227f_sqlite_fixture_integrity_readback.py"
EPOCH = 1


class FixtureCase(unittest.TestCase):
    """Common disposable three-DB fixture at epoch 1."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="owner1227f-")
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name) / "fixtures"
        self.home.mkdir()
        candidate.seed_disposable_group(self.home, EPOCH)
        self.contract = candidate.load_contract()
        self.dbs = self.contract.DBS

    def report(self, epoch=EPOCH, integrity=None):
        return candidate.build_report(self.home, epoch, integrity)

    @staticmethod
    def entry(report, rel):
        return next(f for f in report["files"] if f["path"] == rel)

    @staticmethod
    def tree_digest(home):
        return {str(p.relative_to(home)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(Path(home).rglob("*")) if p.is_file()}

    def failing(self, report):
        return [f for f in report["files"] if not f["ok"]]


class TestContractBinding(FixtureCase):
    """REUSE: the candidate must bind to the versioned source, not fork it."""

    def test_contract_bound_to_versioned_source(self):
        module = candidate.load_contract()
        self.assertEqual(Path(module.__file__).resolve(),
                         (candidate.TOOLS_DIR / "m06_f24_sqlite_dev.py").resolve())
        self.assertTrue(callable(module.check_group))
        self.assertEqual(module.DBS, self.dbs)

    def test_report_names_the_versioned_contract_and_separates_layers(self):
        report = self.report()
        self.assertEqual(report["contract"], candidate.REPORT_CONTRACT)
        self.assertIn("check_group", report["contract"])
        self.assertEqual(len(report["files"]), 3)
        self.assertEqual([f["path"] for f in report["files"]], list(self.dbs))
        self.assertEqual(
            set(report["group"]),
            {"files_total", "files_ok", "files_failed", "failed_files",
             "contract_verdict", "contract_error", "valid"})
        for entry in report["files"]:
            self.assertEqual(set(entry["checks"]), set(candidate.CHECK_ORDER))
            self.assertIsInstance(entry["ok"], bool)
            # A passing proof carries no error; a failing proof always names one.
            self.assertEqual(entry["error"] is None, entry["ok"])
            self.assertIsInstance(entry["checks"], dict)

    def test_report_is_json_serializable(self):
        payload = json.dumps(self.report())
        self.assertIn('"group"', payload)
        self.assertIn('"files"', payload)


class TestValidGroup(FixtureCase):
    """Positive proofs: every per-file check passes and the aggregate is valid."""

    def test_valid_group_reports_each_file_and_aggregate(self):
        report = self.report()
        group = report["group"]
        self.assertIs(group["valid"], True)
        self.assertEqual(group["files_total"], 3)
        self.assertEqual(group["files_ok"], 3)
        self.assertEqual(group["files_failed"], 0)
        self.assertEqual(group["failed_files"], [])
        self.assertEqual(group["contract_verdict"], "VALID")
        self.assertIsNone(group["contract_error"])
        for entry in report["files"]:
            self.assertIs(entry["ok"], True)
            self.assertIsNone(entry["failed_check"])
            for check in candidate.CHECK_ORDER:
                proof = entry["checks"][check]
                self.assertIs(proof["ok"], True)
                self.assertFalse(proof["skipped"])
                self.assertIsNone(proof["error"])

    def test_valid_state_readback_matches_contract_oracle(self):
        report = self.report()
        for entry in report["files"]:
            detail = entry["checks"]["state_readback"]["detail"]
            self.assertEqual(detail["mismatch"], [])
            self.assertEqual(detail["observed"], detail["expected"])
            self.assertEqual(detail["observed"]["user_version"], 1)
            self.assertEqual(detail["observed"]["epochs"], [[EPOCH]])
            self.assertEqual(detail["observed"]["rows"],
                             [list(r) for r in self.contract.expected_rows(
                                 entry["path"], EPOCH)])

    def test_independent_fixture_oracle_reports_valid(self):
        """Fixtures built by hand from contract.expected_rows also validate."""
        home = Path(self.tmp.name) / "handmade"
        epoch = 7
        for rel in self.dbs:
            path = home / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            with contextlib.closing(sqlite3.connect(path)) as conn:
                conn.execute("CREATE TABLE epoch (generation INTEGER NOT NULL)")
                conn.execute(
                    "CREATE TABLE item (project TEXT PRIMARY KEY, task TEXT, proof TEXT)")
                conn.execute("INSERT INTO epoch VALUES (?)", (epoch,))
                conn.executemany("INSERT INTO item VALUES (?, ?, ?)",
                                 self.contract.expected_rows(rel, epoch))
                conn.execute("PRAGMA user_version=1")
                conn.commit()
        report = candidate.build_report(home, epoch)
        self.assertIs(report["group"]["valid"], True)
        self.assertEqual(report["group"]["contract_verdict"], "VALID")
        self.assertEqual(report["group"]["failed_files"], [])

    def test_valid_group_agrees_with_direct_contract_call(self):
        report = self.report()
        self.assertEqual(report["group"]["contract_verdict"], "VALID")
        self.assertIs(self.contract.check_group(self.home, EPOCH,
                                                candidate.fixture_integrity), True)


class TestSingleFailureNeverValid(FixtureCase):
    """Negative proofs: one bad database or one discordant epoch -> invalid group."""

    def test_missing_single_db_rejected_with_contract_error_equality(self):
        missing = self.dbs[1]
        (self.home / missing).unlink()
        report = self.report()
        entry = self.entry(report, missing)
        self.assertIs(entry["ok"], False)
        self.assertEqual(entry["failed_check"], "presence")
        self.assertEqual(entry["error"], f"missing or linked {missing}")
        # Remaining checks of the failing file are skipped, never passing.
        for check in ("sidecars", "integrity", "state_readback"):
            proof = entry["checks"][check]
            self.assertIsNone(proof["ok"])
            self.assertTrue(proof["skipped"])
        # Per-file proof of the healthy databases is preserved.
        for rel in self.dbs:
            if rel != missing:
                self.assertIs(self.entry(report, rel)["ok"], True)
        group = report["group"]
        self.assertIs(group["valid"], False)
        self.assertEqual(group["failed_files"], [missing])
        self.assertEqual(group["contract_verdict"], "REJECTED")
        self.assertEqual(group["contract_error"], entry["error"])
        with self.assertRaises(self.contract.RejectedSnapshot) as ctx:
            self.contract.check_group(self.home, EPOCH, candidate.fixture_integrity)
        self.assertEqual(str(ctx.exception), entry["error"])

    def test_discordant_epoch_single_db_rejected(self):
        discordant = self.dbs[2]
        path = self.home / discordant
        with contextlib.closing(sqlite3.connect(path)) as conn:
            conn.execute("UPDATE epoch SET generation = ?", (EPOCH + 1,))
            conn.commit()
        report = self.report()
        entry = self.entry(report, discordant)
        self.assertIs(entry["ok"], False)
        self.assertEqual(entry["failed_check"], "state_readback")
        self.assertEqual(entry["checks"]["state_readback"]["detail"]["mismatch"], ["epoch"])
        self.assertEqual(entry["checks"]["state_readback"]["detail"]["observed"]["epochs"],
                         [[EPOCH + 1]])
        group = report["group"]
        self.assertIs(group["valid"], False)
        self.assertEqual(group["failed_files"], [discordant])
        self.assertEqual(group["contract_verdict"], "REJECTED")
        self.assertEqual(group["contract_error"], entry["error"])
        for rel in self.dbs:
            if rel != discordant:
                self.assertIs(self.entry(report, rel)["ok"], True)

    def test_wrong_expected_epoch_rejects_every_file(self):
        report = self.report(epoch=EPOCH + 1)
        group = report["group"]
        self.assertIs(group["valid"], False)
        self.assertEqual(group["failed_files"], list(self.dbs))
        self.assertEqual(group["files_ok"], 0)
        self.assertEqual(group["contract_verdict"], "REJECTED")
        for entry in report["files"]:
            self.assertIs(entry["ok"], False)
            self.assertEqual(entry["failed_check"], "state_readback")
            self.assertEqual(entry["checks"]["state_readback"]["detail"]["mismatch"],
                             ["epoch", "business_rows"])
        self.assertEqual(group["contract_error"], self.entry(report, self.dbs[0])["error"])

    def test_corrupt_single_db_integrity_failure(self):
        corrupt = self.dbs[0]
        path = self.home / corrupt
        data = path.read_bytes()
        path.write_bytes(bytes([data[0] ^ 1]) + data[1:])
        report = self.report()
        entry = self.entry(report, corrupt)
        self.assertIs(entry["ok"], False)
        self.assertEqual(entry["failed_check"], "integrity")
        self.assertIs(entry["checks"]["integrity"]["detail"]["valid"], False)
        group = report["group"]
        self.assertIs(group["valid"], False)
        self.assertEqual(group["failed_files"], [corrupt])
        self.assertEqual(group["contract_verdict"], "REJECTED")
        self.assertEqual(group["contract_error"], entry["error"])
        for rel in self.dbs:
            if rel != corrupt:
                self.assertIs(self.entry(report, rel)["ok"], True)

    def test_stray_sidecar_rejected(self):
        stray = self.dbs[0]
        Path(str(self.home / stray) + "-wal").write_bytes(b"stray sidecar")
        report = self.report()
        entry = self.entry(report, stray)
        self.assertIs(entry["ok"], False)
        self.assertEqual(entry["failed_check"], "sidecars")
        self.assertEqual(entry["error"], f"unexpected sidecars {stray}")
        group = report["group"]
        self.assertIs(group["valid"], False)
        self.assertEqual(group["failed_files"], [stray])
        self.assertEqual(group["contract_verdict"], "REJECTED")
        self.assertEqual(group["contract_error"], entry["error"])

    def test_symlinked_fixture_rejected(self):
        db = self.home / self.dbs[1]
        outside = Path(self.tmp.name) / "outside.db"
        outside.write_bytes(db.read_bytes())
        db.unlink()
        db.symlink_to(outside)
        report = self.report()
        entry = self.entry(report, self.dbs[1])
        self.assertIs(entry["ok"], False)
        self.assertEqual(entry["failed_check"], "presence")
        self.assertTrue(entry["checks"]["presence"]["detail"]["is_symlink"])
        self.assertEqual(entry["error"], f"missing or linked {self.dbs[1]}")
        self.assertIs(report["group"]["valid"], False)
        self.assertEqual(report["group"]["contract_verdict"], "REJECTED")
        self.assertEqual(report["group"]["contract_error"], entry["error"])

    def test_hardlinked_fixture_rejected(self):
        db = self.home / self.dbs[1]
        os.link(db, Path(self.tmp.name) / "hardlink.db")
        report = self.report()
        entry = self.entry(report, self.dbs[1])
        self.assertIs(entry["ok"], False)
        self.assertEqual(entry["failed_check"], "presence")
        self.assertEqual(entry["checks"]["presence"]["detail"]["nlink"], 2)
        self.assertIs(report["group"]["valid"], False)
        self.assertEqual(report["group"]["failed_files"], [self.dbs[1]])
        self.assertEqual(report["group"]["contract_verdict"], "REJECTED")
        self.assertEqual(report["group"]["contract_error"], entry["error"])

    def test_forced_integrity_hook_failure_never_valid_group(self):
        def forced(_path):
            return {"valid": False, "message": "forced failure"}

        report = self.report(integrity=forced)
        group = report["group"]
        self.assertIs(group["valid"], False)
        self.assertEqual(group["failed_files"], list(self.dbs))
        self.assertEqual(group["contract_verdict"], "REJECTED")
        first = self.entry(report, self.dbs[0])
        self.assertEqual(first["failed_check"], "integrity")
        self.assertEqual(first["error"], f"integrity {self.dbs[0]}: forced failure")
        self.assertEqual(group["contract_error"], first["error"])

    def test_missing_epoch_table_reported_as_state_error(self):
        broken = self.dbs[1]
        path = self.home / broken
        with contextlib.closing(sqlite3.connect(path)) as conn:
            conn.execute("DROP TABLE epoch")
            conn.commit()
        report = self.report()
        entry = self.entry(report, broken)
        self.assertIs(entry["ok"], False)
        self.assertEqual(entry["failed_check"], "state_readback")
        self.assertIn("epoch", entry["error"])
        group = report["group"]
        self.assertIs(group["valid"], False)
        self.assertEqual(group["failed_files"], [broken])
        self.assertEqual(group["contract_verdict"], "REJECTED")
        self.assertEqual(group["contract_error"], entry["error"])

    def test_every_mode_never_reports_valid_group(self):
        """Acceptance: one errored DB or discordant epoch is never a valid group.

        Each mode runs on its own freshly seeded fixture tree so mutations
        of one mode cannot influence another.
        """
        for mode in ("valid",) + candidate.NEGATIVE_MODES:
            with self.subTest(mode=mode):
                home = Path(self.tmp.name) / f"mode-{mode}"
                home.mkdir()
                candidate.seed_disposable_group(home, EPOCH)
                expectation = candidate.apply_negative(mode, home, EPOCH,
                                                       self.contract)
                check_epoch = EPOCH + 1 if mode == "wrong_expected_epoch" else EPOCH
                report = candidate.build_report(home, check_epoch)
                group = report["group"]
                if mode == "valid":
                    self.assertIs(group["valid"], True)
                    self.assertEqual(group["contract_verdict"], "VALID")
                    continue
                expected_check, expected_files = expectation
                self.assertIs(group["valid"], False,
                              f"{mode} must not be assimilated to a valid group")
                self.assertEqual(group["contract_verdict"], "REJECTED")
                self.assertEqual(group["failed_files"], expected_files)
                for entry in (e for e in report["files"] if not e["ok"]):
                    self.assertEqual(entry["failed_check"], expected_check)
                    self.assertTrue(entry["error"])
                self.assertEqual(
                    group["contract_error"],
                    self.entry(report, expected_files[0])["error"])
                self.assertGreaterEqual(group["files_ok"], 0)
                self.assertEqual(group["files_ok"] + group["files_failed"],
                                 group["files_total"])


class TestReadbackIsReadOnly(FixtureCase):
    """No real database write: the report leaves every fixture byte identical."""

    def test_report_never_mutates_valid_fixtures(self):
        before = self.tree_digest(self.home)
        report = self.report()
        self.assertIs(report["group"]["valid"], True)
        self.assertEqual(self.tree_digest(self.home), before)

    def test_report_never_mutates_failing_fixtures(self):
        path = self.home / self.dbs[2]
        with contextlib.closing(sqlite3.connect(path)) as conn:
            conn.execute("UPDATE epoch SET generation = ?", (EPOCH + 1,))
            conn.commit()
        corrupt = self.home / self.dbs[0]
        data = corrupt.read_bytes()
        corrupt.write_bytes(bytes([data[0] ^ 1]) + data[1:])
        before = self.tree_digest(self.home)
        report = self.report()
        self.assertIs(report["group"]["valid"], False)
        self.assertEqual(self.tree_digest(self.home), before)
        self.assertEqual(set(self.tree_digest(self.home)), set(before))

    def test_report_creates_no_files_in_fixture_tree(self):
        before = sorted(str(p.relative_to(self.home)) for p in self.home.rglob("*"))
        self.report()
        after = sorted(str(p.relative_to(self.home)) for p in self.home.rglob("*"))
        self.assertEqual(after, before)


class TestExecutableSelfDemonstration(unittest.TestCase):
    """The candidate must run standalone, both nominal and negative."""

    def run_cli(self, mode):
        return subprocess.run(
            [sys.executable, str(CANDIDATE_PATH), "--mode", mode],
            capture_output=True, text=True, timeout=90)

    def test_cli_valid_mode(self):
        proc = self.run_cli("valid")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads(proc.stdout)
        self.assertIs(report["group"]["valid"], True)
        self.assertEqual(report["group"]["contract_verdict"], "VALID")
        self.assertEqual(report["group"]["files_failed"], 0)
        self.assertIn("SELF_DEMO mode=valid", proc.stderr)

    def test_cli_negative_modes(self):
        for mode in candidate.NEGATIVE_MODES:
            with self.subTest(mode=mode):
                proc = self.run_cli(mode)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                report = json.loads(proc.stdout)
                self.assertIs(report["group"]["valid"], False)
                self.assertEqual(report["group"]["contract_verdict"], "REJECTED")
                self.assertGreaterEqual(report["group"]["files_failed"], 1)
                self.assertIn(f"SELF_DEMO mode={mode}", proc.stderr)


if __name__ == "__main__":
    unittest.main()
