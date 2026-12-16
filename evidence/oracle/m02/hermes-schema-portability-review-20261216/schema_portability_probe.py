import copy
import json
import sys
import unittest
from pathlib import Path

from jsonschema import Draft7Validator, Draft202012Validator

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT))
import m02_pilot_hermes_tool as adapter


def make_common_schema():
    schema = copy.deepcopy(adapter.SCHEMA["parameters"])
    task_schema = schema["properties"]["tasks"]
    task_schema["allOf"] = [
        {"contains": {"properties": {"id": {"const": "A"}}, "required": ["id"]}},
        {"contains": {"properties": {"id": {"const": "B"}}, "required": ["id"]}},
    ]
    return schema


def task(ident, **overrides):
    row = {"id": ident, "autorise": True, "preuve": True, "priorite": 1, "note": ""}
    row.update(overrides)
    return row


def normalized_handle(args):
    """Proposed adapter-only normalization; shared reference source stays unchanged."""
    normalized = dict(args)
    rows = args.get("tasks") if isinstance(args, dict) else None
    if isinstance(rows, list) and all(isinstance(row, dict) for row in rows):
        normalized["tasks"] = sorted(
            rows,
            key=lambda row: row.get("id") if isinstance(row.get("id"), str) else "",
        )
    return json.loads(adapter.handle(normalized))


class PortableSchemaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = make_common_schema()
        cls.validators = (Draft7Validator(cls.schema), Draft202012Validator(cls.schema))
        for validator_type in (Draft7Validator, Draft202012Validator):
            validator_type.check_schema(cls.schema)

    def test_common_schema_is_valid_in_both_drafts(self):
        self.assertEqual(len(self.validators), 2)

    def test_one_a_one_b_permutations_align_with_normalized_handler(self):
        cases = {
            ("A", "B"): True,
            ("B", "A"): True,
            ("A", "A"): False,
            ("B", "B"): False,
        }
        for validator in self.validators:
            for ids, expected in cases.items():
                args = {"tasks": [task(ids[0]), task(ids[1])]}
                with self.subTest(draft=validator.META_SCHEMA["$id"], ids=ids):
                    self.assertEqual(validator.is_valid(args), expected)
                    result = normalized_handle(args)
                    self.assertEqual(result["verdict"] != "BLOCK_INVALID_INPUT", expected)
                    self.assertFalse(result["execution_authorized"])
                    self.assertFalse(result["promotion"])

    def test_order_permutation_preserves_reference_decision(self):
        ab = {"tasks": [task("A", priorite=1), task("B", priorite=3)]}
        ba = {"tasks": [task("B", priorite=3), task("A", priorite=1)]}
        for validator in self.validators:
            self.assertTrue(validator.is_valid(ab))
            self.assertTrue(validator.is_valid(ba))
        self.assertEqual(normalized_handle(ab)["decision"], normalized_handle(ba)["decision"])
        self.assertEqual(normalized_handle(ab)["decision"], "B")

    def test_strict_fields_and_types_stay_aligned(self):
        invalid = [
            {"tasks": [task("A", extra=True), task("B")]},
            {"tasks": [task("A", priorite=True), task("B")]},
            {"tasks": [task("A", note="x" * 121), task("B")]},
            {"tasks": [task("A"), task("B")], "candidate": True},
        ]
        for validator in self.validators:
            for args in invalid:
                with self.subTest(draft=validator.META_SCHEMA["$id"], args=args):
                    self.assertFalse(validator.is_valid(args))
                    self.assertEqual(normalized_handle(args)["verdict"], "BLOCK_INVALID_INPUT")

    def test_empty_eligibility_still_parks_without_authority(self):
        args = {"tasks": [task("A", autorise=False), task("B", preuve=False)]}
        for validator in self.validators:
            self.assertTrue(validator.is_valid(args))
        result = normalized_handle(args)
        self.assertEqual(result["decision"], "PARK")
        self.assertFalse(result["execution_authorized"])
        self.assertFalse(result["promotion"])


if __name__ == "__main__":
    print(f"python={sys.version.split()[0]} jsonschema={__import__('importlib.metadata').metadata.version('jsonschema')}")
    unittest.main(verbosity=2)
