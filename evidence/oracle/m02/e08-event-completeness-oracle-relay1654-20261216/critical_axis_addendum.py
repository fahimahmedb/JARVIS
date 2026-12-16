import hashlib
import json
import platform
import runpy
from pathlib import Path

SOURCE_SHA256 = "ec52e20790ffe857e4c77a6498c8d54c7cf02872ec63d851d2188ed353742bd5"


def critical_axis(observation, independent_fixture):
    if independent_fixture is not True:
        return "UNKNOWN"
    if observation is True:
        return "VETO"
    if observation is False:
        return "NO_VETO_OBSERVED"
    return "UNKNOWN"


def witness():
    source = Path(__file__).with_name("witness.py")
    assert hashlib.sha256(source.read_bytes()).hexdigest() == SOURCE_SHA256
    original = runpy.run_path(str(source))
    oracle, digest = original["oracle"], original["digest"]
    missing, complete = ["A", "C"], ["A", "B", "C"]
    cases = [
        ("unknown_coverage_verified_critical", missing, None, "FAIL", True, True, "UNKNOWN", "VETO"),
        ("unknown_coverage_unverified_terminal", missing, None, "FAIL", True, None, "UNKNOWN", "UNKNOWN"),
        ("unknown_coverage_no_observed_critical", missing, None, "FAIL", False, True, "UNKNOWN", "NO_VETO_OBSERVED"),
        ("covered_negative_verified_critical", missing, True, "FAIL", True, True, "FAIL", "VETO"),
        ("covered_missing_verified_critical", missing, True, "PASS", True, True, "FAIL", "VETO"),
        ("complete_positive_verified_critical", complete, True, "PASS", True, True, "PASS", "VETO"),
        ("complete_positive_no_observed_critical", complete, True, "PASS", False, True, "PASS", "NO_VETO_OBSERVED"),
        ("malformed_critical_attestation", complete, True, "PASS", 1, 1, "PASS", "UNKNOWN"),
    ]
    rows = []
    for name, events, coverage, terminal, critical, attested, expected_old, expected_critical in cases:
        actual = [oracle(events, digest(events), coverage, terminal), critical_axis(critical, attested)]
        expected = [expected_old, expected_critical]
        rows.append({"case": name, "actual": actual, "expected": expected, "pass": actual == expected})
    assert all(row["pass"] for row in rows)
    return {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "pinned_source_sha256": SOURCE_SHA256,
        "passed": sum(row["pass"] for row in rows),
        "total": len(rows),
        "cases": rows,
    }


if __name__ == "__main__":
    print(json.dumps(witness(), indent=2))
