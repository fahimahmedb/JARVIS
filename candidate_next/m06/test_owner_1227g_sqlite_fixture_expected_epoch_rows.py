"""Tests oracle des lignes attendues par epoch — fixtures SQLite fictives, en mémoire.

 positif : plusieurs epochs, tous les objets du contrat versionné, rapport par identifiant ;
 négatif : ligne ancienne (STALE_ROW), ligne absente (MISSING_ROW), ligne
 supplémentaire (EXTRA_ROW), marqueur d'epoch ancien (GENERATION_MISMATCH),
 base absente — aucune validation de l'epoch cible ; zéro écriture de base réelle.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import sqlite3
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
CANDIDATE_PATH = HERE / "owner_1227g_sqlite_fixture_expected_epoch_rows.py"
REPO_ROOT = HERE.parents[1]
SOURCE_PATH = REPO_ROOT / "tools" / "m06_f24_sqlite_dev.py"

_spec = importlib.util.spec_from_file_location(
    "owner_1227g_sqlite_fixture_expected_epoch_rows", CANDIDATE_PATH
)
candidate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(candidate)

# Contrat versionné, reproduit ici comme expectation littérale indépendante.
DBS = ("projects.db", "kanban/boards/a/board.db", "kanban/boards/b/board.db")
PROJECTS, BOARD_A, BOARD_B = DBS

LITERALS = {
    (PROJECTS, 1): [("A", "task-A-1", "proof-A-1"), ("B", "task-B-1", "proof-B-1")],
    (BOARD_A, 1): [("A", "task-A-1", "proof-A-1")],
    (BOARD_B, 1): [("B", "task-B-1", "proof-B-1")],
    (PROJECTS, 7): [("A", "task-A-7", "proof-A-7"), ("B", "task-B-7", "proof-B-7")],
    (BOARD_A, 7): [("A", "task-A-7", "proof-A-7")],
    (BOARD_B, 7): [("B", "task-B-7", "proof-B-7")],
}


def clean_state(epoch: int, rows: dict, **kwargs) -> dict:
    """État fixture construit sans aucune base (dictionnaire pur)."""
    state = {
        "user_version": 1,
        "generations": [epoch],
        "rows": rows,
        "duplicates": [],
        "raw_count": len(rows),
    }
    state.update(kwargs)
    return state


class VersionedContractTests(unittest.TestCase):
    """REUSE : l'oracle charge la fonction versionnée, il ne la réinvente pas."""

    def test_source_exposes_expected_rows_interface(self):
        self.assertTrue(SOURCE_PATH.is_file(), SOURCE_PATH)
        text = SOURCE_PATH.read_text(encoding="utf-8")
        self.assertIn("def expected_rows(rel, epoch):", text)
        self.assertIn(
            'DBS = ("projects.db", "kanban/boards/a/board.db", '
            '"kanban/boards/b/board.db")',
            text,
        )

    def test_contract_matches_source_literals(self):
        contract = candidate.load_versioned_contract()
        self.assertEqual(contract.dbs, DBS)
        for (rel, epoch), rows in LITERALS.items():
            self.assertEqual(contract.expected_rows(rel, epoch), rows)
            self.assertEqual(candidate.expected_rows(rel, epoch), rows)
        self.assertEqual(candidate.fixture_dbs(), DBS)

    def test_contract_rejects_missing_source(self):
        with self.assertRaises(candidate.ContractError):
            candidate.load_versioned_contract(
                REPO_ROOT / "tools" / "source_versionnee_absente.py"
            )
        # Le contrat valide reste disponible après un échec de chargement.
        self.assertEqual(candidate.load_versioned_contract().dbs, DBS)

    def test_contract_rejects_source_without_interface(self):
        other = REPO_ROOT / "tools" / "m06_f24_strict_patch.py"
        self.assertTrue(other.is_file(), other)
        with self.assertRaises(candidate.ContractError):
            candidate._parse_contract(other)


class FixturePositiveTests(unittest.TestCase):
    def setUp(self):
        self.group = candidate.fixture_group(2)
        self.addCleanup(candidate.close_group, self.group)

    def test_group_covers_all_objects_with_in_memory_connections(self):
        self.assertEqual(list(self.group), list(DBS))
        for rel, conn in self.group.items():
            databases = conn.execute("PRAGMA database_list").fetchall()
            self.assertEqual(len(databases), 1, rel)
            _kind, _name, filename = databases[0]
            self.assertEqual(filename, "", f"{rel} écrit hors mémoire: {filename}")

    def test_fixture_rows_equal_expected_rows(self):
        contract = candidate.load_versioned_contract()
        for rel, conn in self.group.items():
            rows = conn.execute(
                "SELECT project, task, proof FROM item ORDER BY project"
            ).fetchall()
            self.assertEqual(rows, [tuple(r) for r in contract.expected_rows(rel, 2)])

    def test_state_matches_fixture_schema(self):
        state = candidate.read_epoch_state(self.group[PROJECTS])
        self.assertEqual(state["user_version"], candidate.SCHEMA_VERSION)
        self.assertEqual(state["generations"], [2])
        self.assertEqual(state["duplicates"], [])
        self.assertEqual(state["raw_count"], 2)
        self.assertEqual(
            state["rows"],
            {"A": ("task-A-2", "proof-A-2"), "B": ("task-B-2", "proof-B-2")},
        )

    def test_multiple_epochs_validate_clean_group(self):
        candidate.close_group(self.group)
        for epoch in (1, 2, 3, 7):
            group = candidate.fixture_group(epoch)
            self.addCleanup(candidate.close_group, group)
            report = candidate.report_epoch_group(group, epoch)
            self.assertTrue(report["valid"], candidate.format_report(report))
            self.assertEqual(report["epoch"], epoch)
            for rel, entry in report["databases"].items():
                self.assertTrue(entry["ok"], rel)
                self.assertEqual(entry["findings"], [], rel)
                self.assertEqual(entry["by_identifier"], {}, rel)
            self.assertIn(f"epoch={epoch} valid=True",
                          candidate.format_report(report))

    def test_report_structure_is_keyed_per_identifier(self):
        report = candidate.report_epoch_group(self.group, 2)
        self.assertEqual(set(report), {"epoch", "valid", "databases"})
        self.assertEqual(list(report["databases"]), list(DBS))
        for entry in report["databases"].values():
            self.assertEqual(set(entry), {"ok", "findings", "by_identifier"})
            for finding in entry["findings"]:
                self.assertEqual(
                    set(finding), {"identifier", "kind", "expected", "observed"}
                )


class StaleRowTests(unittest.TestCase):
    """Une ligne ancienne n' valide jamais l'epoch cible."""

    def setUp(self):
        self.group = candidate.fixture_group(5)
        self.addCleanup(candidate.close_group, self.group)

    def test_stale_row_from_previous_epoch_reported_by_identifier(self):
        candidate.write_row(self.group[PROJECTS], "A", "task-A-4", "proof-A-4")
        report = candidate.report_epoch_group(self.group, 5)
        self.assertFalse(report["valid"])
        entry = report["databases"][PROJECTS]
        self.assertFalse(entry["ok"])
        self.assertEqual(entry["findings"], [{
            "identifier": "A",
            "kind": "STALE_ROW",
            "expected": ("task-A-5", "proof-A-5"),
            "observed": ("task-A-4", "proof-A-4"),
        }])
        self.assertEqual(entry["by_identifier"], {"A": ["STALE_ROW"]})
        self.assertTrue(report["databases"][BOARD_A]["ok"])
        self.assertTrue(report["databases"][BOARD_B]["ok"])

    def test_stale_epoch_marker_blocks_even_with_target_rows(self):
        candidate.write_generation(self.group[BOARD_B], 4)
        report = candidate.report_epoch_group(self.group, 5)
        self.assertFalse(report["valid"])
        entry = report["databases"][BOARD_B]
        self.assertEqual(entry["findings"], [{
            "identifier": None,
            "kind": "GENERATION_MISMATCH",
            "expected": [5],
            "observed": [4],
        }])
        self.assertEqual(entry["by_identifier"], {None: ["GENERATION_MISMATCH"]})
        self.assertEqual(
            [f["kind"] for f in entry["findings"] if f["kind"] == "STALE_ROW"], []
        )

    def test_whole_group_left_at_previous_epoch_not_valid(self):
        candidate.close_group(self.group)
        self.group = candidate.fixture_group(4)
        report = candidate.report_epoch_group(self.group, 5)
        self.assertFalse(report["valid"])
        stale = 0
        for rel, entry in report["databases"].items():
            kinds = [f["kind"] for f in entry["findings"]]
            self.assertIn("GENERATION_MISMATCH", kinds, rel)
            stale += kinds.count("STALE_ROW")
        self.assertEqual(stale, 4)  # projects: A+B, board a: A, board b: B

    def test_target_epoch_differs_from_fixture_epoch(self):
        candidate.close_group(self.group)
        self.group = candidate.fixture_group(5)
        report = candidate.report_epoch_group(self.group, 6)
        self.assertFalse(report["valid"])
        for rel, entry in report["databases"].items():
            kinds = [f["kind"] for f in entry["findings"]]
            self.assertIn("GENERATION_MISMATCH", kinds, rel)
            self.assertIn("STALE_ROW", kinds, rel)

    def test_stale_state_detected_without_any_database(self):
        stale = {
            PROJECTS: clean_state(2, {
                "A": ("task-A-1", "proof-A-1"),
                "B": ("task-B-2", "proof-B-2"),
            }),
            BOARD_A: clean_state(2, {"A": ("task-A-2", "proof-A-2")}),
            BOARD_B: clean_state(2, {"B": ("task-B-2", "proof-B-2")}),
        }
        report = candidate.report_epoch_group(stale, 2)
        self.assertFalse(report["valid"])
        self.assertEqual(
            report["databases"][PROJECTS]["by_identifier"], {"A": ["STALE_ROW"]}
        )
        self.assertTrue(report["databases"][BOARD_A]["ok"])
        self.assertTrue(report["databases"][BOARD_B]["ok"])

    def test_duplicate_identifier_reported_from_state(self):
        group = {
            PROJECTS: clean_state(
                5,
                {"A": ("task-A-5", "proof-A-5"), "B": ("task-B-5", "proof-B-5")},
                duplicates=["A"], raw_count=3,
            ),
            BOARD_A: clean_state(5, {"A": ("task-A-5", "proof-A-5")}),
            BOARD_B: clean_state(5, {"B": ("task-B-5", "proof-B-5")}),
        }
        report = candidate.report_epoch_group(group, 5)
        self.assertFalse(report["valid"])
        self.assertEqual(
            report["databases"][PROJECTS]["by_identifier"], {"A": ["DUPLICATE_IDENTIFIER"]}
        )


class MissingRowTests(unittest.TestCase):
    def setUp(self):
        self.group = candidate.fixture_group(3)
        self.addCleanup(candidate.close_group, self.group)

    def test_missing_row_reported_by_identifier(self):
        candidate.delete_row(self.group[PROJECTS], "B")
        report = candidate.report_epoch_group(self.group, 3)
        self.assertFalse(report["valid"])
        entry = report["databases"][PROJECTS]
        self.assertEqual(entry["findings"], [{
            "identifier": "B",
            "kind": "MISSING_ROW",
            "expected": ("task-B-3", "proof-B-3"),
            "observed": None,
        }])
        self.assertEqual(entry["by_identifier"], {"B": ["MISSING_ROW"]})
        self.assertTrue(report["databases"][BOARD_A]["ok"])
        self.assertTrue(report["databases"][BOARD_B]["ok"])

    def test_absent_object_of_group_blocks_validation(self):
        del self.group[BOARD_A]
        report = candidate.report_epoch_group(self.group, 3)
        self.assertFalse(report["valid"])
        entry = report["databases"][BOARD_A]
        self.assertFalse(entry["ok"])
        self.assertEqual(
            [f["kind"] for f in entry["findings"]], ["DATABASE_ABSENT"]
        )
        self.assertTrue(report["databases"][PROJECTS]["ok"])

    def test_null_object_of_group_blocks_validation(self):
        self.group[BOARD_B] = None
        report = candidate.report_epoch_group(self.group, 3)
        self.assertFalse(report["valid"])
        self.assertEqual(
            [f["kind"] for f in report["databases"][BOARD_B]["findings"]],
            ["DATABASE_ABSENT"],
        )

    def test_empty_epoch_table_blocks_validation(self):
        conn = self.group[PROJECTS]
        with conn:
            conn.execute("DELETE FROM epoch")
        report = candidate.report_epoch_group(self.group, 3)
        self.assertFalse(report["valid"])
        entry = report["databases"][PROJECTS]
        self.assertEqual(entry["findings"], [{
            "identifier": None,
            "kind": "EPOCH_TABLE_EMPTY",
            "expected": [3],
            "observed": [],
        }])
        self.assertEqual(entry["by_identifier"], {None: ["EPOCH_TABLE_EMPTY"]})

    def test_schema_version_drift_blocks_validation(self):
        self.group[BOARD_A].execute("PRAGMA user_version=2")
        report = candidate.report_epoch_group(self.group, 3)
        self.assertFalse(report["valid"])
        self.assertEqual(
            [f["kind"] for f in report["databases"][BOARD_A]["findings"]],
            ["SCHEMA_VERSION"],
        )


class ExtraRowTests(unittest.TestCase):
    def setUp(self):
        self.group = candidate.fixture_group(3)
        self.addCleanup(candidate.close_group, self.group)

    def test_extra_row_reported_by_identifier(self):
        candidate.write_row(self.group[PROJECTS], "Z", "task-Z-3", "proof-Z-3")
        report = candidate.report_epoch_group(self.group, 3)
        self.assertFalse(report["valid"])
        entry = report["databases"][PROJECTS]
        self.assertEqual(entry["findings"], [{
            "identifier": "Z",
            "kind": "EXTRA_ROW",
            "expected": None,
            "observed": ("task-Z-3", "proof-Z-3"),
        }])
        self.assertEqual(entry["by_identifier"], {"Z": ["EXTRA_ROW"]})
        self.assertTrue(report["databases"][BOARD_A]["ok"])
        self.assertTrue(report["databases"][BOARD_B]["ok"])

    def test_unknown_object_of_mapping_reported(self):
        report = candidate.report_epoch_group(
            dict(self.group, **{"ghost.db": clean_state(3, {})}), 3
        )
        self.assertFalse(report["valid"])
        self.assertEqual(
            [f["kind"] for f in report["databases"]["ghost.db"]["findings"]],
            ["UNKNOWN_DATABASE"],
        )
        self.assertTrue(report["databases"][PROJECTS]["ok"])

    def test_combined_stale_missing_and_extra_reported_per_object(self):
        candidate.write_row(self.group[PROJECTS], "A", "task-A-2", "proof-A-2")
        candidate.delete_row(self.group[BOARD_A], "A")
        candidate.write_row(self.group[BOARD_B], "Z", "task-Z-3", "proof-Z-3")
        report = candidate.report_epoch_group(self.group, 3)
        self.assertFalse(report["valid"])
        self.assertEqual(
            report["databases"][PROJECTS]["by_identifier"], {"A": ["STALE_ROW"]}
        )
        self.assertEqual(
            report["databases"][BOARD_A]["by_identifier"], {"A": ["MISSING_ROW"]}
        )
        self.assertEqual(
            report["databases"][BOARD_B]["by_identifier"], {"Z": ["EXTRA_ROW"]}
        )
        text = candidate.format_report(report)
        self.assertIn("valid=False", text)
        for marker in ("STALE_ROW", "MISSING_ROW", "EXTRA_ROW"):
            self.assertIn(marker, text)


class NoRealDatabaseWriteTests(unittest.TestCase):
    """Aucune écriture de base réelle : uniquement sqlite3.connect(':memory:')."""

    def test_fixture_build_opens_only_in_memory_connections(self):
        real_connect = sqlite3.connect
        opened = []

        def guarded(database=":memory:", *args, **kwargs):
            opened.append(database)
            if database != ":memory:":
                raise AssertionError(f"écriture de base réelle refusée: {database}")
            return real_connect(database, *args, **kwargs)

        with patch.object(candidate.sqlite3, "connect", new=guarded):
            group = candidate.fixture_group(9)
        self.addCleanup(candidate.close_group, group)
        self.assertEqual(opened, [":memory:", ":memory:", ":memory:"])
        self.assertTrue(candidate.validate_epoch_group(group, 9))

    def test_oracle_never_opens_a_connection(self):
        group = candidate.fixture_group(2)
        self.addCleanup(candidate.close_group, group)

        def forbidden(*_args, **_kwargs):
            raise AssertionError("l'oracle ne doit pas ouvrir de connexion")

        with patch.object(candidate.sqlite3, "connect", new=forbidden):
            report = candidate.report_epoch_group(group, 2)
            self.assertTrue(report["valid"])
            self.assertTrue(candidate.validate_epoch_group(group, 2))
            self.assertIn("valid=True", candidate.format_report(report))
            self.assertIsNotNone(candidate.read_epoch_state(group[PROJECTS]))

    def test_invalid_group_closes_without_touching_disk(self):
        group = candidate.fixture_group(2)
        candidate.write_row(group[PROJECTS], "A", "task-A-1", "proof-A-1")
        self.assertFalse(candidate.validate_epoch_group(group, 2))
        candidate.close_group(group)
        for conn in group.values():
            with self.assertRaises(sqlite3.ProgrammingError):
                conn.execute("SELECT 1")


class ExecutableCandidateTests(unittest.TestCase):
    def test_candidate_main_positives_and_negatives(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            status = candidate.main([])
        self.assertEqual(status, 0)
        output = out.getvalue()
        self.assertIn("PASS_ORACLE_EXPECTED_EPOCH_ROWS", output)
        self.assertIn("valid=True", output)
        self.assertIn("valid=False", output)
        self.assertIn("STALE_ROW", output)
        self.assertIn("MISSING_ROW", output)
        self.assertIn("EXTRA_ROW", output)


if __name__ == "__main__":
    unittest.main()
