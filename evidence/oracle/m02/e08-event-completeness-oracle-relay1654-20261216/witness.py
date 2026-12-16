import hashlib
import json
import platform

PLAN = ["A", "B", "C"]


def digest(events):
    payload = json.dumps(events, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(payload.encode("ascii")).hexdigest()


def integrity_only(events, expected_digest):
    return digest(events) == expected_digest


def oracle(events, expected_digest, coverage, terminal):
    if not integrity_only(events, expected_digest):
        return "FAIL"
    if coverage is not True:
        return "UNKNOWN"
    if terminal not in ("PASS", "FAIL"):
        return "UNKNOWN"
    if terminal == "FAIL" or events != PLAN:
        return "FAIL"
    return "PASS"


def witness():
    cases = [
        ("nominal", ["A", "B", "C"], True, "PASS", False, "PASS"),
        ("missing_covered", ["A", "C"], True, "PASS", False, "FAIL"),
        ("missing_unknown", ["A", "C"], None, "PASS", False, "UNKNOWN"),
        ("negative_terminal", ["A", "B", "C"], True, "FAIL", False, "FAIL"),
        ("altered_digest", ["A", "C"], True, "PASS", True, "FAIL"),
        ("duplicate", ["A", "B", "B", "C"], True, "PASS", False, "FAIL"),
        ("outside_plan", ["A", "B", "C", "D"], True, "PASS", False, "FAIL"),
        ("coverage_wrong_type", ["A", "B", "C"], 1, "PASS", False, "UNKNOWN"),
        ("terminal_absent", ["A", "B", "C"], True, None, False, "UNKNOWN"),
        ("order_wrong", ["A", "C", "B"], True, "PASS", False, "FAIL"),
    ]
    rows = []
    for case, events, coverage, terminal, altered, expected in cases:
        expected_digest = digest(PLAN if altered else events)
        actual = oracle(events, expected_digest, coverage, terminal)
        rows.append({
            "case": case,
            "events": events,
            "coverage_fixture": coverage,
            "terminal_fixture": terminal,
            "digest": expected_digest,
            "integrity_only": integrity_only(events, expected_digest),
            "expected": expected,
            "actual": actual,
            "pass": actual == expected,
        })
    missed = next(row for row in rows if row["case"] == "missing_covered")
    assert missed["integrity_only"] is True and missed["actual"] == "FAIL"
    assert all(row["pass"] for row in rows)
    return {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "passed": sum(row["pass"] for row in rows),
        "total": len(rows),
        "hash_only_counterexample": True,
        "cases": rows,
    }


if __name__ == "__main__":
    print(json.dumps(witness(), indent=2))
