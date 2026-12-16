import hashlib
import json
import platform

BASE = b"fixture-state-v0"
OTHER = b"fixture-state-v1"
ROWS = [("a", 101, "PASS"), ("b", 101, "FAIL")]


def state_comparison(before, after):
    if not isinstance(before, bytes) or not isinstance(after, bytes):
        return "UNKNOWN"
    left = hashlib.sha256(before).digest()
    right = hashlib.sha256(after).digest()
    return "MATCH" if left == right else "DIFFERENT"


def index(rows):
    if not isinstance(rows, list) or not rows:
        return None
    result = {}
    for row in rows:
        if not isinstance(row, tuple) or len(row) != 3:
            return None
        mission, seed, verdict = row
        if not isinstance(mission, str) or not mission or type(seed) is not int:
            return None
        if verdict not in ("PASS", "FAIL"):
            return None
        key = (mission, seed)
        if key in result:
            return None
        result[key] = verdict
    return result


def behavior_comparison(before, after):
    a, b = index(before), index(after)
    if a is None or b is None or a.keys() != b.keys():
        return "UNKNOWN"
    return "MATCH" if a == b else "DIFFERENT"


def witness():
    swapped = [("a", 101, "FAIL"), ("b", 101, "PASS")]
    cases = [
        ("nominal", BASE, ROWS, "MATCH", "MATCH"),
        ("different_state_same_behavior", OTHER, ROWS, "DIFFERENT", "MATCH"),
        ("same_state_swapped_verdicts", BASE, swapped, "MATCH", "DIFFERENT"),
        ("missing_state", None, ROWS, "UNKNOWN", "MATCH"),
        ("substituted_mission", BASE, [("c", 101, "PASS"), ROWS[1]], "MATCH", "UNKNOWN"),
        ("different_seed", BASE, [("a", 202, "PASS"), ROWS[1]], "MATCH", "UNKNOWN"),
        ("unknown_terminal", BASE, [("a", 101, "UNKNOWN"), ROWS[1]], "MATCH", "UNKNOWN"),
        ("duplicate", BASE, ROWS + [ROWS[0]], "MATCH", "UNKNOWN"),
        ("permuted_rows", BASE, list(reversed(ROWS)), "MATCH", "MATCH"),
        ("both_different", OTHER, swapped, "DIFFERENT", "DIFFERENT"),
    ]
    results = []
    for name, state, rows, expected_state, expected_behavior in cases:
        actual = [state_comparison(BASE, state), behavior_comparison(ROWS, rows)]
        expected = [expected_state, expected_behavior]
        results.append({"case": name, "actual": actual, "expected": expected, "pass": actual == expected})
    baseline_rate = sum(row[2] == "PASS" for row in ROWS) / len(ROWS)
    swapped_rate = sum(row[2] == "PASS" for row in swapped) / len(swapped)
    assert baseline_rate == swapped_rate == 0.5
    assert behavior_comparison(ROWS, swapped) == "DIFFERENT"
    assert all(row["pass"] for row in results)
    return {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "passed": sum(row["pass"] for row in results),
        "total": len(results),
        "baseline_rate": baseline_rate,
        "swapped_rate": swapped_rate,
        "same_rate_different_pairs": True,
        "cases": results,
    }


if __name__ == "__main__":
    print(json.dumps(witness(), indent=2))
