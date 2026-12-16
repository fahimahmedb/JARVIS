#!/usr/bin/env python3
"""Static predicate comparison; not an integration test of the TypeScript module."""
import re

# Exact source predicates observed in M04 memory.py / core.py.
SAFE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\Z")

def m04_accepts_path(path: object) -> bool:
    return (
        isinstance(path, str)
        and bool(path)
        and len(path) <= 512
        and all(SAFE_NAME.fullmatch(part) for part in path.split("/"))
    )

# Exact path-only guard observed in M05 m05-consultation-summary.ts.
def m05_accepts_path(path: object) -> bool:
    return isinstance(path, str) and len(path) > 0

path_512 = "/".join(["A" * 101] * 5 + ["BB"])
path_513 = "/".join(["A" * 101] * 5 + ["BBB"])
cases = [
    ("nominal", "docs/report.md", True, True),
    ("maximum-valid-path-512", path_512, True, True),
    ("path-length-513-with-valid-segments", path_513, True, False),
    ("segment-length-102", "A" * 102, True, False),
    ("traversal", "../secret", True, False),
    ("empty-segment", "a//b", True, False),
]

for name, path, expected_m05, expected_m04 in cases:
    actual = (m05_accepts_path(path), m04_accepts_path(path))
    expected = (expected_m05, expected_m04)
    assert actual == expected, (name, actual, expected)
    print(f"{name}: M05={actual[0]} M04={actual[1]} length={len(path)}")

print(f"RESULT: {len(cases)}/{len(cases)} predicate cases passed")
