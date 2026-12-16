#!/usr/bin/env python3
"""Source-derived PR98 Draft7/2020-12 versus reference-handler integer mismatch."""
import copy
import json
import math
from jsonschema import Draft7Validator, Draft202012Validator

# Exact schema fields from m02_pilot_hermes_tool.py blob
# 9915f0166dcf2ce071934efd09fc3cf40903a6bc
SCHEMA = {
    "type": "object",
    "properties": {
        "tasks": {
            "type": "array", "minItems": 2, "maxItems": 2,
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string", "enum": ["A", "B"]},
                    "autorise": {"type": "boolean"},
                    "preuve": {"type": "boolean"},
                    "priorite": {"type": "integer", "minimum": 0, "maximum": 3},
                    "note": {"type": "string", "maxLength": 120},
                },
                "required": ["id", "autorise", "preuve", "priorite", "note"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["tasks"], "additionalProperties": False,
}

def make_common_schema():
    schema = copy.deepcopy(SCHEMA)
    schema["properties"]["tasks"]["allOf"] = [
        {"contains": {"properties": {"id": {"const": "A"}}, "required": ["id"]}},
        {"contains": {"properties": {"id": {"const": "B"}}, "required": ["id"]}},
    ]
    return schema

def validate_reference_rows(rows):
    # Source-derived exact numeric-type condition from
    # m02_pilot_reference.py blob 1b3de15cbc139af4231f41b84dd816100250bad7.
    if not isinstance(rows, list) or len(rows) != 2:
        raise ValueError("two synthetic tasks required")
    if any(not isinstance(r, dict) or set(r) != {"id", "autorise", "preuve", "priorite", "note"} for r in rows):
        raise ValueError("exact synthetic task fields required")
    if [r["id"] for r in rows] != ["A", "B"]:
        raise ValueError("task IDs must be A then B")
    for r in rows:
        if (type(r["autorise"]) is not bool or type(r["preuve"]) is not bool
            or type(r["priorite"]) is not int or not 0 <= r["priorite"] <= 3
            or not isinstance(r["note"], str) or len(r["note"]) > 120):
            raise ValueError("invalid bounded synthetic field")
    return rows

def adapter_handle(args):
    # Source-derived JSON serialization + shared parser boundary.
    try:
        if not isinstance(args, dict) or set(args) != {"tasks"}:
            raise ValueError("unexpected tool arguments")
        validate_reference_rows(json.loads(json.dumps(args["tasks"], ensure_ascii=False, allow_nan=False)))
        return {"verdict": "REFERENCE_ONLY", "execution_authorized": False, "promotion": False}
    except (ValueError, TypeError, RecursionError):
        return {"verdict": "BLOCK_INVALID_INPUT", "execution_authorized": False, "promotion": False}

def adapter_normalize_integral_priority(args):
    # Minimal scratch-only adapter normalization; shared reference stays unchanged.
    normalized = copy.deepcopy(args)
    rows = normalized.get("tasks") if isinstance(normalized, dict) else None
    if isinstance(rows, list):
        for row in rows:
            if isinstance(row, dict):
                value = row.get("priorite")
                if type(value) is float and math.isfinite(value) and value.is_integer():
                    row["priorite"] = int(value)
        if all(isinstance(row, dict) for row in rows):
            rows.sort(key=lambda row: row.get("id") if isinstance(row.get("id"), str) else "")
    return adapter_handle(normalized)

def task(ident, priority):
    return {"id": ident, "autorise": True, "preuve": True, "priorite": priority, "note": ""}

def main():
    schema = make_common_schema()
    Draft7Validator.check_schema(schema)
    Draft202012Validator.check_schema(schema)
    validators = (Draft7Validator(schema), Draft202012Validator(schema))

    mismatch = {}
    for value in (0.0, 1.0, 3.0):
        args = {"tasks": [task("A", value), task("B", 3)]}
        accepted = [validator.is_valid(args) for validator in validators]
        original = adapter_handle(args)
        normalized = adapter_normalize_integral_priority(args)
        assert accepted == [True, True], (value, accepted)
        assert original["verdict"] == "BLOCK_INVALID_INPUT", (value, original)
        assert normalized["verdict"] == "REFERENCE_ONLY", (value, normalized)
        assert args["tasks"][0]["priorite"] == value
        mismatch[str(value)] = {"schema": accepted, "original": original["verdict"],
                                "normalized": normalized["verdict"]}

    invalid = {}
    for value in (True, 1.5, 4.0, -1.0):
        args = {"tasks": [task("A", value), task("B", 3)]}
        accepted = [validator.is_valid(args) for validator in validators]
        original = adapter_handle(args)
        normalized = adapter_normalize_integral_priority(args)
        assert accepted == [False, False], (value, accepted)
        assert original["verdict"] == "BLOCK_INVALID_INPUT"
        assert normalized["verdict"] == "BLOCK_INVALID_INPUT"
        invalid[repr(value)] = {"schema": accepted, "original": original["verdict"],
                                "normalized": normalized["verdict"]}

    print("PR98_INTEGRAL_FLOAT_SCHEMA_HANDLER_MISMATCH=PASS")
    print("DRAFT7_AND_2020_12_ACCEPTED_INTEGRAL_FLOATS=3/3")
    print("ORIGINAL_HANDLER_REJECTED_INTEGRAL_FLOATS=3/3")
    print("ADAPTER_NORMALIZATION_RESTORED_ALIGNMENT=3/3")
    print("INVALID_TYPE_AND_RANGE_CONTROLS_REMAIN_BLOCKED=4/4")
    print("INPUT_MUTATION=NONE")
    print("MISMATCH_CASES=" + json.dumps(mismatch, sort_keys=True))
    print("INVALID_CASES=" + json.dumps(invalid, sort_keys=True))
    print("MODEL_RUNTIME=NOT_EXERCISED")
    print("C2=STOP_NON_EXECUTED")

if __name__ == "__main__":
    main()
