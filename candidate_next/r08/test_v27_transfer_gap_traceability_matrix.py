"""Nominal, boundary and adversarial tests for transfer-gap traceability.

All evidence below is local fixture data.  Passing these tests demonstrates
schema validation and fail-closed traceability, not product qualification.
"""
import copy
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_transfer_gap_traceability_matrix as matrix  # noqa: E402


_UNSET = object()


def make_link(function_id="F01", gap_id="f01-transfer-gap", **overrides):
    link = {
        "link_id": f"{function_id.lower()}-baseline",
        "kind": matrix.LINK_EVALUATION_BASELINE,
        "ref": f"fixtures/{function_id.lower()}/baseline.json",
        "mission_id": f"MISSION-{function_id}",
        "evidence_status": matrix.EVIDENCE_EXISTING,
        "negative_acceptance": [
            {
                "ref": f"fixtures/{function_id.lower()}/negative.json",
                "expected_failure": "REJECT_INVALID_TRANSFER",
            }
        ],
    }
    link.update(overrides)
    return link


def make_row(function_id="F01", gap_id=_UNSET, **overrides):
    fixture_id = function_id if isinstance(function_id, str) and function_id else "F01"
    if gap_id is _UNSET:
        gap_id = f"{fixture_id.lower()}-transfer-gap"
    row = {
        "function_id": function_id,
        "gap_id": gap_id,
        "source_refs": [
            f"PRODUCT:{function_id}",
            "docs/oracle/reuse/CAPABILITES.md",
        ],
        "owner_role": "M04" if fixture_id >= "F06" else "M01",
        "tier": "deep_architect",
        "tier_rationale": "Exercise the isolated transfer gap before integrated acceptance.",
        "residual_gap_status": "OPEN",
        "traceability_links": [make_link(fixture_id, gap_id)],
    }
    row.update(overrides)
    return row


def all_rows():
    return [make_row(function_id) for function_id in matrix.FUNCTION_IDS]


def build(rows=_UNSET, uncovered=matrix.FUNCTION_IDS, covered=None):
    return matrix.build_transfer_gap_matrix(
        all_rows() if rows is _UNSET else rows,
        uncovered_functions=uncovered,
        covered_missions=covered,
    )


class NominalAcceptanceTests(unittest.TestCase):
    def test_every_f01_f15_function_has_evidence_and_required_metadata(self):
        result = build()
        self.assertTrue(result["complete"])
        self.assertEqual(result["schema"], matrix.SCHEMA)
        self.assertEqual(result["uncovered_functions"], list(matrix.FUNCTION_IDS))
        self.assertEqual(set(result["coverage"]), set(matrix.FUNCTION_IDS))
        self.assertEqual(result["summary"]["uncovered_function_count"], 15)
        self.assertEqual(result["summary"]["covered_function_count"], 15)
        self.assertEqual(result["summary"]["row_count"], 15)
        self.assertEqual(result["summary"]["traceability_link_count"], 15)
        self.assertEqual(result["summary"]["negative_acceptance_count"], 15)
        self.assertIn("not product qualification", result["scope"])
        for row in result["rows"]:
            with self.subTest(function_id=row["function_id"]):
                self.assertTrue(result["coverage"][row["function_id"]])
                self.assertIn(f"PRODUCT:{row['function_id']}", row["source_refs"])
                self.assertTrue(row["owner_role"])
                self.assertTrue(row["tier_rationale"])
                self.assertTrue(row["residual_gap_status"])
                self.assertTrue(row["traceability_links"])
                self.assertEqual(row["function_name"], matrix.FUNCTION_NAMES[row["function_id"]])

    def test_evaluation_baseline_and_acceptance_fixture_both_map_a_gap(self):
        first = make_row("F01", "f01-baseline-gap")
        second = make_row("F01", "f01-fixture-gap")
        second["traceability_links"] = [
            make_link(
                "F01",
                "f01-fixture-gap",
                link_id="f01-acceptance",
                kind=matrix.LINK_ACCEPTANCE_FIXTURE,
                ref="fixtures/f01/acceptance.json",
            )
        ]
        result = build([first, second], uncovered=["F01"])
        self.assertEqual(
            result["coverage"]["F01"],
            ["f01-baseline-gap", "f01-fixture-gap"],
        )
        self.assertEqual(
            {link["kind"] for row in result["rows"] for link in row["traceability_links"]},
            {matrix.LINK_EVALUATION_BASELINE, matrix.LINK_ACCEPTANCE_FIXTURE},
        )

    def test_explicit_empty_uncovered_scope_is_a_valid_empty_boundary(self):
        result = build([], uncovered=[])
        self.assertTrue(result["complete"])
        self.assertEqual(result["rows"], [])
        self.assertEqual(result["coverage"], {})
        self.assertEqual(result["summary"]["row_count"], 0)
        self.assertEqual(len(result["matrix_sha256"]), 64)

    def test_multiple_distinct_gaps_are_preserved_without_merging(self):
        rows = [
            make_row("F15", "f15-timeout-gap", residual_gap_status="OPEN"),
            make_row("F15", "f15-provenance-gap", residual_gap_status="PARTIAL"),
        ]
        result = build(rows, uncovered={"F15"})
        self.assertEqual(len(result["rows"]), 2)
        self.assertEqual(
            result["coverage"]["F15"],
            ["f15-provenance-gap", "f15-timeout-gap"],
        )
        self.assertEqual(
            {row["residual_gap_status"] for row in result["rows"]},
            {"OPEN", "PARTIAL"},
        )

    def test_existing_covered_mission_evidence_is_reusable(self):
        result = build(
            [make_row("F01")],
            uncovered=["F01"],
            covered={"MISSION-F01": ["f01-transfer-gap"]},
        )
        link = result["rows"][0]["traceability_links"][0]
        self.assertEqual(link["evidence_status"], matrix.EVIDENCE_EXISTING)
        self.assertIsNone(link["distinct_gap"])

    def test_new_covered_mission_evidence_with_distinct_gap_is_accepted(self):
        row = make_row("F01")
        row["traceability_links"] = [
            make_link(
                evidence_status=matrix.EVIDENCE_NEW,
                distinct_gap="f01-transfer-gap",
            )
        ]
        result = build(
            [row],
            uncovered=["F01"],
            covered={"MISSION-F01": {"covered_gaps": ["f01-old-gap"]}},
        )
        link = result["rows"][0]["traceability_links"][0]
        self.assertEqual(link["distinct_gap"], "f01-transfer-gap")
        self.assertEqual(result["covered_missions"]["MISSION-F01"], ["f01-old-gap"])

    def test_new_evidence_from_uncovered_mission_needs_no_covered_mission_exception(self):
        row = make_row("F01")
        row["traceability_links"][0]["evidence_status"] = matrix.EVIDENCE_NEW
        result = build([row], uncovered=["F01"], covered={"OTHER-MISSION": []})
        self.assertEqual(result["rows"][0]["traceability_links"][0]["distinct_gap"], None)

    def test_negative_acceptance_records_are_retained_on_every_link(self):
        row = make_row("F02")
        row["traceability_links"].append(
            make_link(
                "F02",
                link_id="f02-fixture",
                kind=matrix.LINK_ACCEPTANCE_FIXTURE,
                negative_acceptance=[
                    {"ref": "fixtures/f02/duplicate.json", "expected_failure": "NO_DOUBLE_EFFECT"},
                    {"ref": "fixtures/f02/crash.json", "expected_failure": "SAFE_RECOVERY"},
                ],
            )
        )
        result = build([row], uncovered=["F02"])
        self.assertEqual(result["summary"]["negative_acceptance_count"], 3)
        for link in result["rows"][0]["traceability_links"]:
            self.assertTrue(link["negative_acceptance"])
            for evidence in link["negative_acceptance"]:
                self.assertTrue(evidence["ref"])
                self.assertTrue(evidence["expected_failure"])

    def test_determinism_order_independence_and_input_immutability(self):
        rows = all_rows()
        snapshot = copy.deepcopy(rows)
        forward = build(rows)
        self.assertEqual(rows, snapshot)
        backward_rows = list(reversed(copy.deepcopy(rows)))
        for row in backward_rows:
            row["source_refs"].reverse()
            row["traceability_links"].reverse()
        backward = build(backward_rows, uncovered=reversed(matrix.FUNCTION_IDS))
        self.assertEqual(forward, backward)
        projection = {key: value for key, value in forward.items() if key != "matrix_sha256"}
        self.assertEqual(forward["matrix_sha256"], matrix.matrix_digest(projection))
        changed = copy.deepcopy(projection)
        changed["rows"][0]["tier_rationale"] = "A different, explicit rationale."
        self.assertNotEqual(forward["matrix_sha256"], matrix.matrix_digest(changed))

    def test_concise_alias_and_stable_digest(self):
        direct = build([make_row("F01")], uncovered=["F01"])
        alias = matrix.build_matrix([make_row("F01")], uncovered_functions=["F01"])
        self.assertEqual(direct, alias)
        self.assertRegex(direct["matrix_sha256"], r"^[0-9a-f]{64}$")


class CompletenessAndBoundaryTests(unittest.TestCase):
    def assert_refusal(self, code, rows, uncovered=matrix.FUNCTION_IDS, covered=None):
        with self.assertRaises(matrix.MatrixValidationError) as caught:
            build(rows, uncovered=uncovered, covered=covered)
        self.assertEqual(caught.exception.code, code)
        self.assertTrue(caught.exception.path)
        self.assertIn(code, str(caught.exception))
        return caught.exception

    def test_omitting_any_uncovered_function_fails_closed(self):
        for omitted in matrix.FUNCTION_IDS:
            with self.subTest(omitted=omitted):
                rows = [make_row(fid) for fid in matrix.FUNCTION_IDS if fid != omitted]
                error = self.assert_refusal(matrix.ERROR_MISSING_FUNCTION, rows)
                self.assertIn(omitted, error.detail)

    def test_row_outside_declared_uncovered_scope_is_rejected(self):
        self.assert_refusal(
            matrix.ERROR_UNEXPECTED_FUNCTION,
            [make_row("F02")],
            uncovered=["F01"],
        )

    def test_unknown_and_duplicate_uncovered_functions_are_rejected(self):
        self.assert_refusal(matrix.ERROR_UNKNOWN_FUNCTION, [], uncovered=["F16"])
        self.assert_refusal(
            matrix.ERROR_DUPLICATE_FUNCTION,
            [make_row("F01")],
            uncovered=["F01", "F01"],
        )

    def test_unknown_row_function_is_rejected(self):
        self.assert_refusal(
            matrix.ERROR_UNKNOWN_FUNCTION,
            [make_row("F16")],
            uncovered=["F01"],
        )

    def test_duplicate_gap_ids_across_functions_are_rejected(self):
        rows = [make_row("F01", "shared-gap"), make_row("F02", "shared-gap")]
        self.assert_refusal(matrix.ERROR_DUPLICATE_GAP, rows, uncovered=["F01", "F02"])

    def test_malformed_top_level_and_row_containers_are_rejected(self):
        for rows in (None, "rows", {"function_id": "F01"}, 3):
            with self.subTest(rows=type(rows).__name__):
                self.assert_refusal(matrix.ERROR_INVALID_INPUT, rows)
        self.assert_refusal(matrix.ERROR_INVALID_INPUT, ["not-a-row"], uncovered=["F01"])

    def test_covered_mission_container_and_entries_are_validated(self):
        for covered in ("MISSION-F01", 4, [""], {"MISSION-F01": {"other": []}}):
            with self.subTest(covered=covered):
                self.assert_refusal(
                    matrix.ERROR_INVALID_COVERED,
                    [make_row("F01")],
                    uncovered=["F01"],
                    covered=covered,
                )
        self.assert_refusal(
            matrix.ERROR_INVALID_COVERED,
            [make_row("F01")],
            uncovered=["F01"],
            covered=["MISSION-F01", "MISSION-F01"],
        )


class MetadataValidationTests(unittest.TestCase):
    def assert_refusal(self, code, row, covered=None):
        with self.assertRaises(matrix.MatrixValidationError) as caught:
            build([row], uncovered=["F01"], covered=covered)
        self.assertEqual(caught.exception.code, code)
        return caught.exception

    def test_required_row_metadata_cannot_be_missing_or_blank(self):
        fields = (
            "function_id",
            "gap_id",
            "owner_role",
            "tier",
            "tier_rationale",
            "residual_gap_status",
        )
        for field in fields:
            for value in (None, "", "   "):
                with self.subTest(field=field, value=value):
                    self.assert_refusal(matrix.ERROR_REQUIRED_FIELD, make_row(**{field: value}))
            with self.subTest(field=field, value="missing"):
                row = make_row()
                del row[field]
                self.assert_refusal(matrix.ERROR_REQUIRED_FIELD, row)

    def test_source_refs_must_be_nonempty_unique_and_include_product_ref(self):
        for refs in (None, [], "PRODUCT:F01", [""], ["PRODUCT:F01", "PRODUCT:F01"]):
            with self.subTest(refs=refs):
                self.assert_refusal(
                    matrix.ERROR_INVALID_SOURCE_REFS,
                    make_row(source_refs=refs),
                )
        error = self.assert_refusal(
            matrix.ERROR_MISSING_PRODUCT_REF,
            make_row(source_refs=["PRODUCT:F02", matrix.CATALOGUE_SOURCE]),
        )
        self.assertIn("PRODUCT:F01", error.detail)

    def test_at_least_one_well_formed_traceability_link_is_required(self):
        for links in (None, [], "baseline", {}):
            with self.subTest(links=links):
                self.assert_refusal(matrix.ERROR_LINK_REQUIRED, make_row(traceability_links=links))
        self.assert_refusal(matrix.ERROR_INVALID_LINK, make_row(traceability_links=["baseline"]))

    def test_link_identity_reference_kind_and_status_are_strict(self):
        cases = (
            ({"link_id": ""}, matrix.ERROR_INVALID_LINK),
            ({"ref": None}, matrix.ERROR_INVALID_LINK),
            ({"kind": "anecdote"}, matrix.ERROR_INVALID_LINK),
            ({"evidence_status": "unknown"}, matrix.ERROR_INVALID_LINK),
            ({"mission_id": "  "}, matrix.ERROR_INVALID_LINK),
            ({"distinct_gap": ""}, matrix.ERROR_INVALID_LINK),
        )
        for overrides, code in cases:
            with self.subTest(overrides=overrides):
                self.assert_refusal(code, make_row(traceability_links=[make_link(**overrides)]))

    def test_duplicate_link_id_within_a_row_is_rejected(self):
        links = [make_link(), make_link()]
        self.assert_refusal(
            matrix.ERROR_DUPLICATE_LINK,
            make_row(traceability_links=links),
        )


class NegativeAcceptanceTests(unittest.TestCase):
    def assert_refusal(self, code, row, covered=None):
        with self.assertRaises(matrix.MatrixValidationError) as caught:
            build([row], uncovered=["F01"], covered=covered)
        self.assertEqual(caught.exception.code, code)
        return caught.exception

    def test_missing_empty_or_scalar_negative_acceptance_fails(self):
        for value in (None, [], (), "", {}):
            with self.subTest(value=value):
                self.assert_refusal(
                    matrix.ERROR_NEGATIVE_REQUIRED,
                    make_row(traceability_links=[make_link(negative_acceptance=value)]),
                )
        row = make_row()
        del row["traceability_links"][0]["negative_acceptance"]
        self.assert_refusal(matrix.ERROR_NEGATIVE_REQUIRED, row)

    def test_every_link_needs_negative_evidence_not_just_the_first(self):
        links = [
            make_link(),
            make_link(link_id="second", negative_acceptance=[]),
        ]
        self.assert_refusal(
            matrix.ERROR_NEGATIVE_REQUIRED,
            make_row(traceability_links=links),
        )

    def test_negative_records_need_ref_and_expected_failure(self):
        cases = (
            "negative",
            {},
            {"ref": "fixtures/negative.json"},
            {"expected_failure": "REJECT"},
            {"ref": "", "expected_failure": "REJECT"},
            {"ref": "fixtures/negative.json", "expected_failure": " "},
        )
        for evidence in cases:
            with self.subTest(evidence=evidence):
                self.assert_refusal(
                    matrix.ERROR_INVALID_NEGATIVE,
                    make_row(traceability_links=[make_link(negative_acceptance=[evidence])]),
                )

    def test_duplicate_negative_record_is_rejected(self):
        evidence = {"ref": "fixtures/negative.json", "expected_failure": "REJECT"}
        self.assert_refusal(
            matrix.ERROR_INVALID_NEGATIVE,
            make_row(traceability_links=[make_link(negative_acceptance=[evidence, evidence])]),
        )

    def test_new_evidence_from_covered_mission_without_distinct_gap_fails(self):
        link = make_link(evidence_status=matrix.EVIDENCE_NEW)
        error = self.assert_refusal(
            matrix.ERROR_DISTINCT_GAP_REQUIRED,
            make_row(traceability_links=[link]),
            covered={"MISSION-F01": []},
        )
        self.assertIn("MISSION-F01", error.detail)

    def test_distinct_gap_must_be_the_gap_traceable_to_the_row(self):
        link = make_link(
            evidence_status=matrix.EVIDENCE_NEW,
            distinct_gap="some-unrelated-gap",
        )
        self.assert_refusal(
            matrix.ERROR_DISTINCT_GAP_MISMATCH,
            make_row(traceability_links=[link]),
            covered={"MISSION-F01": []},
        )

    def test_gap_already_covered_by_mission_cannot_be_relabelled_distinct(self):
        link = make_link(
            evidence_status=matrix.EVIDENCE_NEW,
            distinct_gap="f01-transfer-gap",
        )
        self.assert_refusal(
            matrix.ERROR_GAP_ALREADY_COVERED,
            make_row(traceability_links=[link]),
            covered={"MISSION-F01": ["f01-transfer-gap"]},
        )

    def test_negative_acceptance_cannot_be_waived_for_new_distinct_evidence(self):
        link = make_link(
            evidence_status=matrix.EVIDENCE_NEW,
            distinct_gap="f01-transfer-gap",
            negative_acceptance=[],
        )
        self.assert_refusal(
            matrix.ERROR_NEGATIVE_REQUIRED,
            make_row(traceability_links=[link]),
            covered={"MISSION-F01": ["f01-old-gap"]},
        )


class ErrorContractTests(unittest.TestCase):
    def test_typed_error_exposes_code_path_detail_and_alias(self):
        with self.assertRaises(matrix.TraceabilityError) as caught:
            build([], uncovered=["F01"])
        error = caught.exception
        self.assertIsInstance(error, ValueError)
        self.assertEqual(error.code, matrix.ERROR_MISSING_FUNCTION)
        self.assertEqual(error.path, "$.rows")
        self.assertIn("F01", error.detail)

    def test_digest_helper_rejects_non_mapping_and_predigested_input(self):
        for value in (None, [], "matrix"):
            with self.subTest(value=value):
                with self.assertRaises(matrix.MatrixValidationError) as caught:
                    matrix.matrix_digest(value)
                self.assertEqual(caught.exception.code, matrix.ERROR_INVALID_INPUT)
        result = build([make_row("F01")], uncovered=["F01"])
        with self.assertRaises(matrix.MatrixValidationError) as caught:
            matrix.matrix_digest(result)
        self.assertEqual(caught.exception.code, matrix.ERROR_INVALID_INPUT)


if __name__ == "__main__":
    unittest.main()
