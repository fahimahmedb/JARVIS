#!/usr/bin/env python3
"""Illustrative synthetic ordinal agreement point, not QA adoption."""
from fractions import Fraction
from collections import Counter
import sys

def measure(pairs):
    if type(pairs) is not list or not pairs:
        return None, None
    if any(type(p) is not tuple or len(p) != 2 or
           any(type(v) is not int or v not in (0, 1, 2) for v in p)
           for p in pairs):
        return None, None
    n = len(pairs)
    raw = Fraction(sum(x == y for x, y in pairs), n)
    observed = Fraction(sum((x-y)**2 for x, y in pairs), n)
    left = Counter(x for x, y in pairs)
    right = Counter(y for x, y in pairs)
    expected = Fraction(sum(left[x]*right[y]*(x-y)**2
                            for x in (0, 1, 2) for y in (0, 1, 2)), n*n)
    return raw, (1-observed/expected if expected else None)

def main():
    F = Fraction
    near = [(0, 0), (1, 1), (2, 1)]
    far = [(0, 0), (1, 1), (2, 0)]
    cases = [
        ("empty", [], (None, None)),
        ("constant", [(0, 0)]*3, (F(1), None)),
        ("perfect_variable", [(0, 0), (1, 1), (2, 2)], (F(1), F(1))),
        ("independent_table", [(x, y) for x in range(3) for y in range(3)], (F(1, 3), F(0))),
        ("reversed", [(0, 2), (1, 1), (2, 0)], (F(1, 3), F(-1))),
        ("near", near, (F(2, 3), F(2, 3))),
        ("far", far, (F(2, 3), F(0))),
        ("swapped", [(y, x) for x, y in near], (F(2, 3), F(2, 3))),
        ("duplicated", near*10, (F(2, 3), F(2, 3))),
        ("invalid_bool", [(True, 1)], (None, None)),
        ("invalid_range", [(0, 3)], (None, None)),
        ("invalid_shape", [(0,)], (None, None)),
    ]
    print("PYTHON=" + sys.version.split()[0])
    for name, pairs, expected in cases:
        got = measure(pairs)
        assert got == expected, (name, got, expected)
        raw, kappa = ("UNKNOWN" if v is None else str(v) for v in got)
        print(name, "n_rows=" + str(len(pairs)), "raw=" + raw, "kappa=" + kappa, "PASS")
    print("CONTROLS=" + str(len(cases)) + "/" + str(len(cases)), "PASS")
    print("UNCERTAINTY=UNKNOWN; INDEPENDENCE=UNKNOWN; ORACLE_VALIDITY=UNKNOWN")
    print("SCOPE=SYNTHETIC_POINT_ONLY; C2=STOP_NON_EXECUTED")

if __name__ == "__main__":
    main()
