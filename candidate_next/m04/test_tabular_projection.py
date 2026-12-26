"""B44 M04 tabular projection: nominal and negative local candidate tests.

Pure fixture work only: no runtime, no server, no external effects. The
dependency candidates B23 (prose projection) and B24 (arithmetic adapter) are
not materialized in this sandbox, so this suite validates B44 in isolation and
claims no consumer integration (M04/M02, recipe M06 remain PENDING).
"""
from __future__ import annotations

import hashlib
import sys
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import tabular_projection as tp
from tabular_projection import (
    DECIMAL,
    TEXT,
    CellLocator,
    Column,
    ProjectionResult,
    ProjectionRefusal,
    SourceRef,
    digest_text,
    project,
)

GRANT = "GRANT:M04-B44-LOCAL-FIXTURE"


def source_for(text: str, **overrides) -> SourceRef:
    fields = {"grant": GRANT, "digest": digest_text(text), "name": "fixture.csv"}
    fields.update(overrides)
    return SourceRef(**fields)


SCHEMA = (Column("id", TEXT), Column("amount", DECIMAL), Column("qty", DECIMAL))


class NominalTests(unittest.TestCase):
    def setUp(self):
        self.text = "id,amount,qty\na-1,12.50,3\nb-2,0.05,-1\n"
        self.result = project(self.text, SCHEMA, source_for(self.text))

    def test_nominal_typed_values_with_row_cell_locators(self):
        self.assertTrue(self.result.accepted, self.result.issues)
        self.assertEqual(self.result.issue_codes, ())
        self.assertEqual(self.result.data_rows, 2)
        self.assertEqual(len(self.result.values), 6)
        first = self.result.at(2, 1)
        self.assertEqual(first.column, "id")
        self.assertEqual(first.value, "a-1")
        self.assertEqual(first.locator, CellLocator(2, 1))
        self.assertEqual(first.locator.ref, "R2C1")
        amount = self.result.at(2, 2)
        self.assertIs(type(amount.value), Decimal)
        self.assertEqual(amount.value, Decimal("12.50"))
        self.assertEqual(amount.raw, "12.50")
        self.assertNotIsInstance(amount.value, float)
        self.assertEqual(self.result.at(3, 3).value, Decimal("-1"))

    def test_header_record_is_row_one_so_data_starts_at_row_two(self):
        rows = {value.locator.row for value in self.result.values}
        self.assertEqual(rows, {2, 3})

    def test_column_mapping_is_by_name_and_locators_point_at_source_cells(self):
        text = "id,amount\n7,1.50\n"
        schema = (Column("amount", DECIMAL), Column("id", TEXT))
        result = project(text, schema, source_for(text))
        self.assertTrue(result.accepted, result.issues)
        self.assertEqual([value.column for value in result.values], ["amount", "id"])
        self.assertEqual(result.values[0].locator, CellLocator(2, 2))
        self.assertEqual(result.values[1].locator, CellLocator(2, 1))
        self.assertEqual(result.values[0].value, Decimal("1.50"))
        self.assertEqual(result.values[1].value, "7")

    def test_input_digest_and_source_ref_carry_every_value(self):
        expected = hashlib.sha256(self.text.encode("utf-8")).hexdigest()
        self.assertEqual(self.result.input_sha256, expected)
        self.assertEqual(self.result.input_sha256, digest_text(self.text))
        for value in self.result.values:
            self.assertEqual(value.source.grant, GRANT)
            self.assertEqual(value.source.digest, expected)

    def test_text_cells_are_verbatim_and_empty_text_is_allowed(self):
        text = "id,note\nx, caf\u00e9 \"quoted\"\n,\n"
        schema = (Column("id", TEXT), Column("note", TEXT))
        result = project(text, schema, source_for(text))
        self.assertTrue(result.accepted, result.issues)
        self.assertEqual(result.at(2, 2).value, " caf\u00e9 \"quoted\"")
        self.assertEqual(result.at(3, 2).value, "")
        self.assertFalse(result.at(3, 2).formula_like)

    def test_projection_is_deterministic(self):
        again = project(self.text, SCHEMA, source_for(self.text))
        self.assertEqual(again, self.result)
        self.assertEqual(again.values, self.result.values)

    def test_scope_surface_is_closed(self):
        self.assertEqual(
            tp.__all__,
            [
                "TEXT",
                "DECIMAL",
                "MAX_TEXT_BYTES",
                "MAX_ROWS",
                "MAX_COLUMNS",
                "MAX_CELL_CHARS",
                "Column",
                "SourceRef",
                "CellLocator",
                "ProjectedValue",
                "Issue",
                "ProjectionResult",
                "ProjectionRefusal",
                "project",
                "digest_text",
            ],
        )


class RejectionTests(unittest.TestCase):
    def assertRejected(self, result: ProjectionResult, *codes: str):
        self.assertIsInstance(result, ProjectionResult)
        self.assertFalse(result.accepted)
        self.assertEqual(result.values, ())
        self.assertEqual(result.issue_codes, codes)
        for issue in result.issues:
            self.assertTrue(issue.message)

    def project_ok_text(self, text, schema):
        return project(text, schema, source_for(text))

    def test_missing_source_grant_rejected(self):
        text = "id\na\n"
        result = project(text, (Column("id", TEXT),), source_for(text, grant=""))
        self.assertRejected(result, "MISSING_SOURCE_GRANT")

    def test_missing_source_digest_rejected(self):
        text = "id\na\n"
        result = project(text, (Column("id", TEXT),), source_for(text, digest=""))
        self.assertRejected(result, "MISSING_SOURCE_DIGEST")

    def test_invalid_source_digest_rejected(self):
        text = "id\na\n"
        result = project(text, (Column("id", TEXT),), source_for(text, digest="not-a-digest"))
        self.assertRejected(result, "INVALID_SOURCE_DIGEST")

    def test_missing_grant_and_digest_reported_together(self):
        text = "id\na\n"
        result = project(text, (Column("id", TEXT),), SourceRef(grant=" ", digest=""))
        self.assertRejected(result, "MISSING_SOURCE_GRANT", "MISSING_SOURCE_DIGEST")

    def test_source_digest_mismatch_rejected_on_frozen_drift(self):
        text = "id\na\n"
        drifted = "id\nb\n"
        result = project(drifted, (Column("id", TEXT),), source_for(text))
        self.assertRejected(result, "SOURCE_DIGEST_MISMATCH")

    def test_duplicate_headers_rejected(self):
        text = "qty,qty\n1,2\n"
        self.assertRejected(self.project_ok_text(text, (Column("qty", TEXT),)), "HEADER_DUPLICATE")

    def test_ambiguous_columns_rejected(self):
        text = "Amount,AMOUNT\n1,2\n"
        self.assertRejected(self.project_ok_text(text, (Column("amount", TEXT),)), "HEADER_AMBIGUOUS")

    def test_ambiguous_schema_columns_rejected(self):
        text = "amount,other\n1,x\n"
        schema = (Column("amount", TEXT), Column("AMOUNT", TEXT))
        self.assertRejected(self.project_ok_text(text, schema), "SCHEMA_AMBIGUOUS")

    def test_unknown_header_column_rejected_strict_schema(self):
        text = "id,extra\n1,x\n"
        self.assertRejected(self.project_ok_text(text, (Column("id", TEXT),)), "UNKNOWN_COLUMN")

    def test_missing_schema_column_rejected(self):
        text = "id\n1\n"
        schema = (Column("id", TEXT), Column("amount", DECIMAL))
        self.assertRejected(self.project_ok_text(text, schema), "COLUMN_MISSING")

    def test_empty_header_cell_rejected(self):
        text = "id,,qty\n1,2,3\n"
        self.assertRejected(self.project_ok_text(text, SCHEMA[:1] + SCHEMA[2:]), "HEADER_EMPTY")

    def test_ragged_rows_rejected(self):
        text = "id,amount,qty\na,1,2\nb,3\n,4,5,6\n"
        result = self.project_ok_text(text, SCHEMA)
        self.assertRejected(result, "RAGGED_ROW", "RAGGED_ROW")
        self.assertEqual(result.issues[0].locator, CellLocator(3, 1))
        self.assertEqual(result.issues[1].locator, CellLocator(4, 1))

    def test_malformed_csv_rejected(self):
        text = 'id,amount\n"unterminated,12.50\n'
        self.assertRejected(self.project_ok_text(text, SCHEMA[:2]), "MALFORMED_CSV")

    def test_nul_byte_rejected_as_malformed(self):
        text = "id\na\x00b\n"
        self.assertRejected(self.project_ok_text(text, (Column("id", TEXT),)), "MALFORMED_CSV")

    def test_empty_input_rejected(self):
        self.assertRejected(self.project_ok_text("   \n", (Column("id", TEXT),)), "EMPTY_INPUT")

    def test_non_finite_numerics_rejected(self):
        text = "amount\nNaN\nInfinity\n-inf\n"
        result = self.project_ok_text(text, (Column("amount", DECIMAL),))
        self.assertRejected(
            result, "NON_FINITE_NUMERIC", "NON_FINITE_NUMERIC", "NON_FINITE_NUMERIC"
        )

    def test_non_decimal_text_rejected_without_evaluation(self):
        text = "amount\n1e5\n12.50 EUR\nabc\n"
        result = self.project_ok_text(text, (Column("amount", DECIMAL),))
        self.assertRejected(result, "NOT_A_DECIMAL", "NOT_A_DECIMAL", "NOT_A_DECIMAL")

    def test_empty_decimal_cell_rejected(self):
        text = "id,amount\na,\n"
        self.assertRejected(self.project_ok_text(text, SCHEMA[:2]), "MISSING_VALUE")

    def test_formula_like_text_is_inert_and_never_evaluated(self):
        text = "id,note\nx,=SUM(A1:A9)\ny,@cmd\nz,-draft\n"
        schema = (Column("id", TEXT), Column("note", TEXT))
        result = self.project_ok_text(text, schema)
        self.assertTrue(result.accepted, result.issues)
        self.assertEqual(result.at(2, 2).value, "=SUM(A1:A9)")
        self.assertEqual(result.at(3, 2).value, "@cmd")
        self.assertEqual(result.at(4, 2).value, "-draft")
        self.assertTrue(all(result.at(row, 2).formula_like for row in (2, 3, 4)))
        self.assertFalse(result.at(2, 1).formula_like)

    def test_formula_in_decimal_column_is_refused_not_computed(self):
        text = "amount\n=1+1\n"
        result = self.project_ok_text(text, (Column("amount", DECIMAL),))
        self.assertRejected(result, "NOT_A_DECIMAL")
        self.assertNotIn(Decimal(2), [getattr(v, "value", None) for v in result.values])

    def test_script_like_text_stays_literal_data(self):
        marker = HERE / "SHOULD_NOT_EXIST_B44"
        text = "id,note\nx,__import__('os').system('touch %s')\n" % marker
        schema = (Column("id", TEXT), Column("note", TEXT))
        result = self.project_ok_text(text, schema)
        self.assertTrue(result.accepted, result.issues)
        self.assertIn("touch", result.at(2, 2).value)
        self.assertFalse(marker.exists())

    def test_no_filesystem_or_network_access_during_projection(self):
        text = "id,amount,qty\na-1,1.25,2\n"
        with patch("builtins.open", side_effect=AssertionError("file access forbidden")), patch(
            "socket.socket.connect", side_effect=AssertionError("network forbidden")
        ):
            result = project(text, SCHEMA, source_for(text))
        self.assertTrue(result.accepted, result.issues)
        self.assertEqual(result.at(2, 2).value, Decimal("1.25"))

    def test_text_bound_rejected(self):
        text = "note\n" + "x" * tp.MAX_TEXT_BYTES + "\n"
        self.assertRejected(self.project_ok_text(text, (Column("note", TEXT),)), "INPUT_TOO_LARGE")

    def test_row_bound_rejected(self):
        text = "note\n" + "x\n" * (tp.MAX_ROWS + 1)
        self.assertRejected(self.project_ok_text(text, (Column("note", TEXT),)), "ROW_LIMIT")

    def test_column_bound_rejected(self):
        names = [f"c{i}" for i in range(tp.MAX_COLUMNS + 1)]
        text = ",".join(names) + "\n" + ",".join("1" for _ in names) + "\n"
        schema = tuple(Column(name, DECIMAL) for name in names)
        self.assertRejected(self.project_ok_text(text, schema), "COLUMN_LIMIT")

    def test_cell_bound_rejected(self):
        text = "note\n" + "x" * (tp.MAX_CELL_CHARS + 1) + "\n"
        self.assertRejected(self.project_ok_text(text, (Column("note", TEXT),)), "CELL_LIMIT")

    def test_call_contract_misuse_is_refused(self):
        text = "id\na\n"
        with self.assertRaises(ProjectionRefusal):
            project(123, (Column("id", TEXT),), source_for(text))
        with self.assertRaises(ProjectionRefusal):
            project(text, ("id",), source_for(text))
        with self.assertRaises(ProjectionRefusal):
            project(text, (Column("id", TEXT),), GRANT)

    def test_unknown_column_kind_refused_as_issue(self):
        text = "id\na\n"
        self.assertRejected(
            self.project_ok_text(text, (Column("id", "formula"),)), "SCHEMA_INVALID"
        )


if __name__ == "__main__":
    unittest.main()
