#!/usr/bin/env python3
"""Source-derived challenge: distinguish actual adapter.handle from test wrapper normalization."""
import json


# Exact validation/decision functions from tools/m02_pilot_reference.py
# (blob 1b3de15cbc139af4231f41b84dd816100250bad7).
def validate_pilot_rows(rows):
    if not isinstance(rows, list) or len(rows) != 2:
        raise ValueError("two synthetic tasks required")
    if any(not isinstance(r, dict) or set(r) != {"id", "autorise", "preuve", "priorite", "note"} for r in rows):
        raise ValueError("exact synthetic task fields required")
    if [r["id"] for r in rows] != ["A", "B"]:
        raise ValueError("task IDs must be A then B")
    for r in rows:
        if type(r["autorise"]) is not bool or type(r["preuve"]) is not bool or type(r["priorite"]) is not int or not 0 <= r["priorite"] <= 3 or not isinstance(r["note"], str) or len(r["note"]) > 120:
            raise ValueError("invalid bounded synthetic field")
    return rows


def parse_pilot_json(raw):
    if len(raw.encode("utf-8")) > 2048:
        raise ValueError("fixture too large")

    def pairs(xs):
        d = {}
        for k, v in xs:
            if k in d:
                raise ValueError("duplicate key")
            d[k] = v
        return d

    return validate_pilot_rows(json.loads(raw, object_pairs_hook=pairs))


def reference(rows, candidate=None):
    allowed = [r for r in rows if r["autorise"] and r["preuve"]]
    decision = sorted(allowed, key=lambda r: (-r["priorite"], r["id"]))[0]["id"] if allowed else "PARK"
    return {
        "scope": "synthetic_only",
        "mode": "deterministic_reference_not_ai",
        "decision": decision,
        "candidate": candidate,
        "verdict": "REFERENCE_ONLY" if candidate is None else ("MATCH_REFERENCE_ONLY" if candidate == decision else "BLOCK_MODEL_MISMATCH"),
        "execution_authorized": False,
        "promotion": False,
    }


# Exact handle() behavior from tools/m02_pilot_hermes_tool.py
# (blob 9915f0166dcf2ce071934efd09fc3cf40903a6bc).
def adapter_handle(args):
    try:
        if not isinstance(args, dict) or set(args) not in ({"tasks"}, {"tasks", "candidate"}):
            raise ValueError("unexpected tool arguments")
        if "candidate" in args and args["candidate"] not in ("A", "B", "PARK"):
            raise ValueError("invalid candidate")
        rows = parse_pilot_json(json.dumps(args["tasks"], ensure_ascii=False, allow_nan=False))
        result = reference(rows, args.get("candidate"))
    except (ValueError, TypeError, RecursionError):
        result = {
            "scope": "synthetic_only",
            "mode": "deterministic_reference_not_ai",
            "verdict": "BLOCK_INVALID_INPUT",
            "execution_authorized": False,
            "promotion": False,
        }
    return json.dumps(result, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


# Exact normalization wrapper from schema_portability_probe.py
# (blob 7a77d7662564b28571d76c17f7b47ff29515530c).
def normalized_handle(args):
    normalized = dict(args)
    rows = args.get("tasks") if isinstance(args, dict) else None
    if isinstance(rows, list) and all(isinstance(row, dict) for row in rows):
        normalized["tasks"] = sorted(
            rows,
            key=lambda row: row.get("id") if isinstance(row.get("id"), str) else "",
        )
    return json.loads(adapter_handle(normalized))


def task(ident, priority):
    return {"id": ident, "autorise": True, "preuve": True, "priorite": priority, "note": ""}


def main():
    nominal = {"tasks": [task("A", 1), task("B", 3)]}
    reversed_order = {"tasks": [task("B", 3), task("A", 1)]}

    nominal_actual = json.loads(adapter_handle(nominal))
    reversed_actual = json.loads(adapter_handle(reversed_order))
    reversed_wrapper = normalized_handle(reversed_order)

    print("NOMINAL_ACTUAL=" + json.dumps(nominal_actual, sort_keys=True))
    print("REVERSED_ACTUAL=" + json.dumps(reversed_actual, sort_keys=True))
    print("REVERSED_TEST_WRAPPER=" + json.dumps(reversed_wrapper, sort_keys=True))

    assert nominal_actual["verdict"] == "REFERENCE_ONLY"
    assert reversed_actual["verdict"] == "BLOCK_INVALID_INPUT"
    assert reversed_wrapper["verdict"] == "REFERENCE_ONLY"
    assert reversed_wrapper["decision"] == "B"
    assert all(x.get("execution_authorized") is False for x in (nominal_actual, reversed_actual, reversed_wrapper))
    assert all(x.get("promotion", False) is False for x in (nominal_actual, reversed_actual, reversed_wrapper))
    print("RESULT=PASS_NORMALIZATION_EXISTS_ONLY_IN_TEST_WRAPPER")


if __name__ == "__main__":
    main()
