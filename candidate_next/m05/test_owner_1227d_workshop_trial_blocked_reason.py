"""Tests for OWNER-20261227-D-M05-WORKSHOP-TRIAL-BLOCKED-REASON candidate.

Fixtures are in-memory SQLite databases built with the versioned
``deploy/conversation/workshop.py`` schema and mutated through its real
``change()`` function, so the observed rows and reasons come from the actual
contract (read-only import).  The candidate itself is pure and isolated.

Run from the repository root with:

    python3 -m unittest discover -s candidate_next/m05 -p test_owner_1227d_workshop_trial_blocked_reason.py
"""
from __future__ import annotations

import ast
from pathlib import Path
import sqlite3
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "deploy" / "conversation"))

import owner_1227d_workshop_trial_blocked_reason as candidate  # noqa: E402
import workshop  # noqa: E402

TRIAL_ID = "a" * 32
EPOCH = 1


class FixtureWorkshop(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.executescript(workshop.SCHEMA)
        self.db.execute(
            "INSERT INTO trials(id,epoch,target,auto,base,build,status,created)"
            " VALUES(?,?,?,?,?,?,?,?)",
            (TRIAL_ID, EPOCH, "bilan", 0, "b0", "b1", "queued", 100),
        )
        self.db.commit()

    def tearDown(self):
        self.db.close()

    def apply_change(self, status, reason=None):
        workshop.change(self.db, TRIAL_ID, status, reason)
        self.db.commit()
        return self.db.execute(
            "SELECT * FROM trials WHERE id=?", (TRIAL_ID,)
        ).fetchone()

    def snapshot(self):
        trials = [dict(r) for r in self.db.execute("SELECT * FROM trials ORDER BY id")]
        changes = [dict(r) for r in self.db.execute("SELECT * FROM changes ORDER BY n")]
        releases = [dict(r) for r in self.db.execute("SELECT * FROM releases")]
        return trials, changes, releases


class PositiveDisplayFromChange(FixtureWorkshop):
    def test_change_stores_reason_and_candidate_displays_it_with_status(self):
        row = self.apply_change("rejected", "Évaluation refusée")
        view = candidate.display_blocked_reason(row)
        self.assertEqual(view.status, "rejected")
        self.assertEqual(view.state, candidate.DISPLAYABLE_REASON)
        self.assertEqual(view.reason, "Évaluation refusée")
        self.assertEqual(view.display_text, "Évaluation refusée")
        self.assertTrue(view.has_reason)
        self.assertEqual(
            view.as_dict(),
            {
                "status": "rejected",
                "state": candidate.DISPLAYABLE_REASON,
                "reason": "Évaluation refusée",
                "has_reason": True,
            },
        )

    def test_observed_status_is_preserved_for_every_change_status(self):
        for status, reason in (
            ("interrupted", "Accès révoqué"),
            ("revoked", "Accès révoqué"),
            ("unknown", "Résultat d'apprentissage non vérifié"),
            ("rolled_back", "Retour demandé par le propriétaire"),
            ("cancelled", "Essai annulé"),
            ("rejected", "Gain insuffisant"),
            ("ready", "Essai prêt"),
            ("live", None),
        ):
            with self.subTest(status=status):
                row = self.apply_change(status, reason)
                view = candidate.display_blocked_reason(row)
                self.assertEqual(view.status, status)
                if reason is None:
                    self.assertEqual(view.state, candidate.NO_REASON)
                    self.assertIsNone(view.reason)
                    self.assertFalse(view.has_reason)
                else:
                    self.assertEqual(view.state, candidate.DISPLAYABLE_REASON)
                    self.assertEqual(view.reason, reason)
                    self.assertTrue(view.has_reason)

    def test_reason_text_is_preserved_exactly(self):
        text = "  Blocage avec espaces, accents é à et sauts\nligne  "
        row = self.apply_change("rejected", text)
        view = candidate.display_blocked_reason(row)
        self.assertEqual(view.reason, text)
        self.assertEqual(view.status, "rejected")

    def test_mapping_input_and_sqlite_row_agree(self):
        row = self.apply_change("revoked", "Accès révoqué")
        from_row = candidate.display_blocked_reason(row)
        from_dict = candidate.display_blocked_reason(dict(row))
        self.assertEqual(from_row, from_dict)


class AbsenceOfReason(FixtureWorkshop):
    def test_change_without_reason_is_no_reason_but_status_kept(self):
        row = self.apply_change("queued", None)
        self.assertIsNone(row["reason"])
        view = candidate.display_blocked_reason(row)
        self.assertEqual(view.status, "queued")
        self.assertEqual(view.state, candidate.NO_REASON)
        self.assertIsNone(view.reason)
        self.assertIsNone(view.display_text)
        self.assertFalse(view.has_reason)

    def test_missing_reason_key_is_no_reason(self):
        view = candidate.display_blocked_reason({"status": "building"})
        self.assertEqual(view.status, "building")
        self.assertEqual(view.state, candidate.NO_REASON)
        self.assertIsNone(view.reason)

    def test_blank_reason_is_not_a_displayable_motif(self):
        for blank in ("", "   ", "\n\t "):
            with self.subTest(blank=repr(blank)):
                view = candidate.display_blocked_reason(
                    {"status": "rejected", "reason": blank}
                )
                self.assertEqual(view.status, "rejected")
                self.assertEqual(view.state, candidate.NO_REASON)
                self.assertIsNone(view.reason)
                self.assertFalse(view.has_reason)

    def test_absent_and_displayable_states_are_distinct(self):
        absent = candidate.display_blocked_reason({"status": "rejected"})
        shown = candidate.display_blocked_reason(
            {"status": "rejected", "reason": "refus"}
        )
        self.assertNotEqual(absent.state, shown.state)
        self.assertEqual(absent.status, shown.status)
        self.assertEqual(
            set(candidate.DISPLAY_STATES),
            {candidate.NO_REASON, candidate.DISPLAYABLE_REASON},
        )


class Refusals(unittest.TestCase):
    def test_status_missing_or_invalid_refused(self):
        for row in (
            {},
            {"reason": "peu importe"},
            {"status": None, "reason": "x"},
            {"status": "", "reason": "x"},
            {"status": "   ", "reason": "x"},
            {"status": 1, "reason": "x"},
            {"status": True, "reason": "x"},
            {"status": b"rejected", "reason": "x"},
            {"status": ["rejected"], "reason": "x"},
            {"status": {"name": "rejected"}, "reason": "x"},
            None,
            [],
        ):
            with self.subTest(row=row):
                with self.assertRaises(candidate.Refusal) as ctx:
                    candidate.display_blocked_reason(row)
                self.assertEqual(ctx.exception.reason, candidate.STATUS_MISSING)
                self.assertIn("STATUS_MISSING", str(ctx.exception))

    def test_non_textual_reason_refused_with_valid_status(self):
        for bad in (
            0,
            1,
            42,
            3.14,
            True,
            False,
            b"bytes",
            bytearray(b"bytes"),
            ["refus"],
            ("refus",),
            {"reason": "refus"},
            object(),
        ):
            with self.subTest(reason=bad):
                with self.assertRaises(candidate.Refusal) as ctx:
                    candidate.display_blocked_reason(
                        {"status": "rejected", "reason": bad}
                    )
                self.assertEqual(ctx.exception.reason, candidate.REASON_NOT_TEXT)
                self.assertIn("REASON_NOT_TEXT", str(ctx.exception))

    def test_refusal_validates_reason_label(self):
        with self.assertRaises(ValueError):
            candidate.Refusal("UNKNOWN")

    def test_status_checked_before_reason(self):
        for row in (
            {"reason": 123},
            {"status": None, "reason": 123},
            {"status": "", "reason": []},
        ):
            with self.subTest(row=row):
                with self.assertRaises(candidate.Refusal) as ctx:
                    candidate.display_blocked_reason(row)
                self.assertEqual(ctx.exception.reason, candidate.STATUS_MISSING)


class NoSideEffects(FixtureWorkshop):
    def test_candidate_does_not_change_fixture_db_or_input_mapping(self):
        row = self.apply_change("interrupted", "Accès révoqué")
        before_db = self.snapshot()
        source = dict(row)
        before_input = dict(source)
        view = candidate.display_blocked_reason(source)
        self.assertEqual(view.reason, "Accès révoqué")
        self.assertEqual(source, before_input)
        self.assertEqual(self.snapshot(), before_db)
        self.assertEqual(
            self.db.execute("SELECT status,reason FROM trials WHERE id=?",
                            (TRIAL_ID,)).fetchone()["status"],
            "interrupted",
        )

    def test_candidate_makes_no_network_call(self):
        row = self.apply_change("rejected", "refus")
        with patch(
            "socket.socket.connect", side_effect=AssertionError("network forbidden")
        ), patch(
            "socket.create_connection",
            side_effect=AssertionError("network forbidden"),
        ):
            view = candidate.display_blocked_reason(row)
        self.assertEqual(view.reason, "refus")

    def test_candidate_module_is_pure_stdlib_without_io_or_network_imports(self):
        source = (HERE / "owner_1227d_workshop_trial_blocked_reason.py").read_text(
            encoding="utf-8"
        )
        tree = ast.parse(source)
        imported = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
        self.assertTrue(imported <= {"__future__", "collections", "dataclasses", "typing"})
        called = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name):
                    called.add(node.func.id)
                elif isinstance(node.func, ast.Attribute):
                    called.add(node.func.attr)
            elif isinstance(node, ast.Name):
                called.add(node.id)
        forbidden = {
            "sqlite3",
            "socket",
            "urllib",
            "http",
            "subprocess",
            "workshop",
            "skills_runtime",
            "open",
            "connect",
            "execute",
            "commit",
            "system",
            "popen",
        }
        self.assertFalse(imported & forbidden)
        self.assertFalse(called & forbidden)


if __name__ == "__main__":
    unittest.main()
