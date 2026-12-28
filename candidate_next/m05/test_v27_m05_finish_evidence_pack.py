"""Tests for the M05 V27 finish evidence pack (PRODUCT:F05/F06/F07).

Covers the nominal acceptance (reproducible checks recorded for F05, F06 and
F07), the targeted-failure acceptance (a missing required evidence item fails),
and the negative acceptance (no item qualified without a matching receipt, no
existing free-only work converted or duplicated). Zero skipped tests.
"""
from __future__ import annotations

import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_m05_finish_evidence_pack as pack_module

SHA_A = "0ce20a7d6bd8dbca76aa5f990f3fb2441409b0e7"
SHA_B = "e609de04535c4a24be0ac11f9213a273b924b24b"
SHA_C = "c30ca1d8af8dfdc5f4224bb3596426783ac5196956ae55e3304970487c0fc264"

F05, F06, F07 = pack_module.REQUIRED_ITEMS


def item(criterion=F05, check="python3 -m unittest tests.test_f05_quota:run",
         result="pass", observed="plafond 0 EUR respecté, aucun fallback payant",
         receipt_sha256=SHA_A, qualified=False):
    entry = {"criterion": criterion, "check": check, "result": result,
             "observed": observed, "qualified": qualified}
    if receipt_sha256 is not None:
        entry["receipt_sha256"] = receipt_sha256
    return entry


def receipt(criterion=F05, check="python3 -m unittest tests.test_f05_quota:run",
            result="pass", receipt_id="rec-f05"):
    return {"criterion": criterion, "check": check, "result": result,
            "issued": "2026-12-27T00:00:00+00:00", "receipt_id": receipt_id}


def nominal_pack():
    return {
        "items": [
            item(F05, "python3 -m unittest tests.test_f05_quota:run",
                 observed="plafond 0 EUR, aucune API payante", qualified=True),
            item(F06, "python3 -m unittest tests.test_f06_search:run",
                 receipt_sha256=SHA_B, observed="recherche publique bornée"),
            item(F07, "python3 -m unittest tests.test_f07_pages:run",
                 receipt_sha256=SHA_C, observed="lecture bornée, SSRF refusé"),
        ],
        "receipts": {
            SHA_A: receipt(F05, "python3 -m unittest tests.test_f05_quota:run"),
            SHA_B: receipt(F06, "python3 -m unittest tests.test_f06_search:run",
                           receipt_id="rec-f06"),
            SHA_C: receipt(F07, "python3 -m unittest tests.test_f07_pages:run",
                           receipt_id="rec-f07"),
        },
    }


class TestNominalAcceptance(unittest.TestCase):
    def test_records_reproducible_checks_for_f05_f06_f07(self):
        built = pack_module.build(nominal_pack())
        self.assertEqual(built.criteria, (F05, F06, F07))
        self.assertTrue(built.complete)
        for entry in built.entries:
            self.assertTrue(entry.check)
            self.assertIn(entry.result, pack_module.ADMITTED_RESULTS)
        text = built.render()
        for criterion in pack_module.REQUIRED_ITEMS:
            self.assertIn(criterion, text)

    def test_qualified_entry_requires_and_shows_its_receipt(self):
        built = pack_module.build(nominal_pack())
        self.assertEqual(built.qualified, (F05,))
        first = built.entries[0]
        self.assertTrue(first.qualified)
        self.assertEqual(first.receipt_sha256, SHA_A)
        self.assertEqual(first.receipt_id, "rec-f05")
        self.assertIn("qualifié par reçu", first.status)

    def test_unqualified_entry_stays_recorded_but_not_qualified(self):
        built = pack_module.build(nominal_pack())
        self.assertEqual(
            [e.criterion for e in built.entries if not e.qualified],
            [F06, F07],
        )
        for entry in built.entries:
            if not entry.qualified:
                self.assertEqual(entry.status, "enregistré, non qualifié")

    def test_output_is_deterministic(self):
        first = pack_module.build(nominal_pack()).render()
        second = pack_module.build(nominal_pack()).render()
        self.assertEqual(first, second)

    def test_to_dict_round_trips_the_recorded_fields(self):
        data = pack_module.build(nominal_pack()).to_dict()
        self.assertEqual(data["schema"], pack_module.SCHEMA)
        self.assertEqual(data["criteria"], list(pack_module.REQUIRED_ITEMS))
        self.assertEqual(data["qualified"], [F05])
        self.assertEqual(data["missing_receipts"], [])
        self.assertTrue(data["complete"])
        self.assertEqual(len(data["entries"]), 3)


class TestTargetedMissingItemFailures(unittest.TestCase):
    def test_missing_f05_fails_with_missing_item(self):
        source = nominal_pack()
        source["items"] = [i for i in source["items"] if i["criterion"] != F05]
        source["receipts"].pop(SHA_A)
        with self.assertRaises(pack_module.Refusal) as ctx:
            pack_module.build(source)
        self.assertEqual(ctx.exception.reason, pack_module.MISSING_ITEM)

    def test_missing_f06_fails_with_missing_item(self):
        source = nominal_pack()
        source["items"] = [i for i in source["items"] if i["criterion"] != F06]
        source["receipts"].pop(SHA_B)
        with self.assertRaises(pack_module.Refusal) as ctx:
            pack_module.build(source)
        self.assertEqual(ctx.exception.reason, pack_module.MISSING_ITEM)

    def test_missing_f07_fails_with_missing_item(self):
        source = nominal_pack()
        source["items"] = [i for i in source["items"] if i["criterion"] != F07]
        source["receipts"].pop(SHA_C)
        with self.assertRaises(pack_module.Refusal) as ctx:
            pack_module.build(source)
        self.assertEqual(ctx.exception.reason, pack_module.MISSING_ITEM)

    def test_empty_items_and_non_list_items_fail(self):
        for bad in ([], {"items": None}, {"items": "F05,F06,F07"}):
            with self.assertRaises(pack_module.Refusal) as ctx:
                pack_module.build(bad)
            self.assertEqual(ctx.exception.reason, pack_module.INPUT_INVALID)

    def test_missing_item_precedes_receipt_handling(self):
        # Even with an empty receipt map, the reported reason is the absent
        # evidence item itself, not a receipt complaint.
        source = nominal_pack()
        source["items"] = [i for i in source["items"] if i["criterion"] != F05]
        source["receipts"] = {}
        with self.assertRaises(pack_module.Refusal) as ctx:
            pack_module.build(source)
        self.assertEqual(ctx.exception.reason, pack_module.MISSING_ITEM)


class TestNegativeNoQualificationWithoutReceipt(unittest.TestCase):
    def test_qualified_without_any_receipt_is_refused(self):
        source = nominal_pack()
        source["receipts"] = {}
        with self.assertRaises(pack_module.Refusal) as ctx:
            pack_module.build(source)
        self.assertEqual(
            ctx.exception.reason, pack_module.QUALIFICATION_NOT_ADMITTED
        )

    def test_qualified_with_receipt_for_another_criterion_is_refused(self):
        source = nominal_pack()
        # F05 points at F06's receipt: a sha exists but cannot match.
        source["items"][0]["receipt_sha256"] = SHA_B
        with self.assertRaises(pack_module.Refusal) as ctx:
            pack_module.build(source)
        self.assertEqual(
            ctx.exception.reason, pack_module.QUALIFICATION_NOT_ADMITTED
        )

    def test_qualified_with_differing_check_command_is_refused(self):
        source = nominal_pack()
        source["items"][0]["check"] = "python3 -m unittest other_suite"
        with self.assertRaises(pack_module.Refusal) as ctx:
            pack_module.build(source)
        self.assertEqual(
            ctx.exception.reason, pack_module.QUALIFICATION_NOT_ADMITTED
        )

    def test_qualified_on_failing_result_is_refused(self):
        source = nominal_pack()
        source["items"][0]["result"] = "fail"
        source["receipts"][SHA_A]["result"] = "fail"
        with self.assertRaises(pack_module.Refusal) as ctx:
            pack_module.build(source)
        self.assertEqual(
            ctx.exception.reason, pack_module.QUALIFICATION_NOT_ADMITTED
        )

    def test_qualified_without_receipt_sha_is_refused(self):
        source = nominal_pack()
        source["items"][0].pop("receipt_sha256")
        with self.assertRaises(pack_module.Refusal) as ctx:
            pack_module.build(source)
        self.assertEqual(
            ctx.exception.reason, pack_module.QUALIFICATION_NOT_ADMITTED
        )

    def test_dangling_receipt_sha_without_qualification_is_refused(self):
        source = nominal_pack()
        source["items"][1]["receipt_sha256"] = "f" * 40
        with self.assertRaises(pack_module.Refusal) as ctx:
            pack_module.build(source)
        self.assertEqual(ctx.exception.reason, pack_module.MISSING_RECEIPT)

    def test_receipt_result_mismatch_is_refused(self):
        source = nominal_pack()
        source["receipts"][SHA_B]["result"] = "fail"
        with self.assertRaises(pack_module.Refusal) as ctx:
            pack_module.build(source)
        self.assertEqual(ctx.exception.reason, pack_module.MISSING_RECEIPT)


class TestNegativeFreeOnlyNeverConvertedNorDuplicated(unittest.TestCase):
    FORBIDDEN = (
        "convert_free_only_work",
        "convert_to_free_only",
        "migrate_free_only_work",
        "duplicate_free_only_work",
        "duplicate_existing_work",
        "reuse_as_duplicate",
    )

    def test_forbidden_conversion_key_in_pack_is_refused(self):
        for key in self.FORBIDDEN:
            source = nominal_pack()
            source[key] = True
            with self.assertRaises(pack_module.Refusal) as ctx:
                pack_module.build(source)
            self.assertEqual(
                ctx.exception.reason, pack_module.FREE_ONLY_NOT_ADMITTED, key
            )

    def test_forbidden_conversion_key_in_item_is_refused(self):
        for key in self.FORBIDDEN:
            source = nominal_pack()
            source["items"][1][key] = True
            with self.assertRaises(pack_module.Refusal) as ctx:
                pack_module.build(source)
            self.assertEqual(
                ctx.exception.reason, pack_module.FREE_ONLY_NOT_ADMITTED, key
            )

    def test_forbidden_conversion_key_in_receipt_is_refused(self):
        for key in self.FORBIDDEN:
            source = nominal_pack()
            source["receipts"][SHA_C][key] = "migrate"
            with self.assertRaises(pack_module.Refusal) as ctx:
                pack_module.build(source)
            self.assertEqual(
                ctx.exception.reason, pack_module.FREE_ONLY_NOT_ADMITTED, key
            )

    def test_one_entry_per_criterion_never_duplicated(self):
        source = nominal_pack()
        source["items"].append(
            item(F06, "python3 -m unittest tests.test_f06_search:run",
                 receipt_sha256=SHA_B)
        )
        with self.assertRaises(pack_module.Refusal) as ctx:
            pack_module.build(source)
        self.assertEqual(ctx.exception.reason, pack_module.INPUT_INVALID)

    def test_module_does_not_import_or_read_existing_candidates(self):
        source = pathlib.Path(pack_module.__file__).read_text(encoding="utf-8")
        for forbidden in ("open(", "urllib", "socket", "subprocess",
                          "result_media_disclosure", "v27_voice_consent_gate",
                          "v27_executive_synthesis_view", "deploy/",
                          "candidate_next/", "receipts/"):
            self.assertNotIn(forbidden, source, forbidden)

    def test_build_does_not_mutate_the_input_pack(self):
        import copy

        source = nominal_pack()
        snapshot = copy.deepcopy(source)
        pack_module.build(source)
        self.assertEqual(source, snapshot)


class TestBoundaryAndAdversarialInput(unittest.TestCase):
    def test_unknown_pack_keys_fail_closed(self):
        source = nominal_pack()
        source["surprise"] = 1
        with self.assertRaises(pack_module.Refusal) as ctx:
            pack_module.build(source)
        self.assertEqual(ctx.exception.reason, pack_module.INPUT_INVALID)

    def test_unknown_item_keys_fail_closed(self):
        source = nominal_pack()
        source["items"][0]["production_qualified"] = True
        with self.assertRaises(pack_module.Refusal) as ctx:
            pack_module.build(source)
        self.assertEqual(ctx.exception.reason, pack_module.INPUT_INVALID)

    def test_malformed_criterion_shapes_fail(self):
        for criterion in ("F05", "PRODUCT:F08", "PRODUCT:F055", "", None, 5):
            source = nominal_pack()
            source["items"][0]["criterion"] = criterion
            with self.assertRaises(pack_module.Refusal) as ctx:
                pack_module.build(source)
            self.assertEqual(
                ctx.exception.reason, pack_module.INPUT_INVALID, criterion
            )

    def test_bad_result_values_fail(self):
        for result in ("passed", "", None, True, 0):
            source = nominal_pack()
            source["items"][0]["result"] = result
            with self.assertRaises(pack_module.Refusal) as ctx:
                pack_module.build(source)
            self.assertEqual(ctx.exception.reason, pack_module.INPUT_INVALID)

    def test_bad_receipt_sha_fail(self):
        for sha in ("zz" * 20, "abc", SHA_A + "00", None, 12345):
            source = nominal_pack()
            source["items"][0]["receipt_sha256"] = sha
            with self.assertRaises(pack_module.Refusal) as ctx:
                pack_module.build(source)
            expected = (
                pack_module.QUALIFICATION_NOT_ADMITTED
                if sha is None
                else pack_module.INPUT_INVALID
            )
            self.assertEqual(ctx.exception.reason, expected)

    def test_receipt_map_key_must_be_a_full_sha(self):
        source = nominal_pack()
        receipt = source["receipts"].pop(SHA_B)
        source["receipts"]["not-a-sha"] = receipt
        with self.assertRaises(pack_module.Refusal) as ctx:
            pack_module.build(source)
        self.assertEqual(ctx.exception.reason, pack_module.INPUT_INVALID)

    def test_qualified_boolean_must_be_a_real_bool(self):
        for value in ("true", 1, None):
            source = nominal_pack()
            source["items"][0]["qualified"] = value
            with self.assertRaises(pack_module.Refusal) as ctx:
                pack_module.build(source)
            self.assertEqual(ctx.exception.reason, pack_module.INPUT_INVALID)

    def test_control_characters_in_observed_are_refused(self):
        source = nominal_pack()
        source["items"][0]["observed"] = "ok\x00fail"
        with self.assertRaises(pack_module.Refusal) as ctx:
            pack_module.build(source)
        self.assertEqual(ctx.exception.reason, pack_module.INPUT_INVALID)

    def test_observed_length_bound(self):
        source = nominal_pack()
        source["items"][0]["observed"] = "x" * (pack_module.MAX_OBSERVED + 1)
        with self.assertRaises(pack_module.Refusal) as ctx:
            pack_module.build(source)
        self.assertEqual(ctx.exception.reason, pack_module.INPUT_INVALID)

    def test_too_many_items_are_refused(self):
        source = nominal_pack()
        source["items"] = [
            item() for _ in range(pack_module.MAX_ITEMS + 1)
        ]
        source["items"][0]["criterion"] = F05
        source["items"][1]["criterion"] = F06
        source["items"][2]["criterion"] = F07
        with self.assertRaises(pack_module.Refusal) as ctx:
            pack_module.build(source)
        self.assertEqual(ctx.exception.reason, pack_module.INPUT_INVALID)

    def test_non_dict_pack_is_refused(self):
        for bad in (None, [], "PRODUCT:F05", 7):
            with self.assertRaises(pack_module.Refusal) as ctx:
                pack_module.build(bad)
            self.assertEqual(ctx.exception.reason, pack_module.INPUT_INVALID)

    def test_receipts_must_be_a_mapping(self):
        source = nominal_pack()
        source["receipts"] = [SHA_A]
        with self.assertRaises(pack_module.Refusal) as ctx:
            pack_module.build(source)
        self.assertEqual(ctx.exception.reason, pack_module.INPUT_INVALID)

    def test_empty_check_command_is_refused(self):
        source = nominal_pack()
        source["items"][0]["check"] = "   "
        with self.assertRaises(pack_module.Refusal) as ctx:
            pack_module.build(source)
        self.assertEqual(ctx.exception.reason, pack_module.INPUT_INVALID)


class TestReproducibleCheckRecording(unittest.TestCase):
    def test_each_entry_keeps_the_exact_command_literal(self):
        built = pack_module.build(nominal_pack())
        self.assertEqual(
            [e.check for e in built.entries],
            [
                "python3 -m unittest tests.test_f05_quota:run",
                "python3 -m unittest tests.test_f06_search:run",
                "python3 -m unittest tests.test_f07_pages:run",
            ],
        )
        for entry in built.entries:
            self.assertIn(entry.check, built.render())

    def test_missing_receipts_are_surfaced_not_hidden(self):
        source = nominal_pack()
        for item_entry in source["items"]:
            item_entry.pop("receipt_sha256")
            item_entry["qualified"] = False
        source["receipts"] = {}
        built = pack_module.build(source)
        self.assertEqual(built.missing, pack_module.REQUIRED_ITEMS)
        self.assertFalse(built.complete)
        self.assertIn("Receipts manquants", built.render())
        self.assertEqual(built.qualified, ())

    def test_fail_result_is_recorded_without_qualification(self):
        source = nominal_pack()
        source["items"][2]["result"] = "fail"
        source["receipts"][SHA_C]["result"] = "fail"
        source["items"][2]["qualified"] = False
        built = pack_module.build(source)
        entry = built.entries[2]
        self.assertEqual(entry.result, "fail")
        self.assertFalse(entry.qualified)
        self.assertNotIn(entry.criterion, built.qualified)


if __name__ == "__main__":
    unittest.main()
