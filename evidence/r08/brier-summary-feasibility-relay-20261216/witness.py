from fractions import Fraction as F
from itertools import product
import sys

def bounds(n, a, e, t):
    if any(type(x) is not int for x in (n, a, e)):
        raise ValueError("counts")
    if type(t) is not F or not 0 <= t <= 1:
        raise ValueError("threshold")
    if not 0 <= e <= a <= n or n < 1 or (t == 0 and a != n):
        raise ValueError("counts")
    return e*t*t, e + (a-e)*(1-t)**2 + (n-a)

def consistent(n, a, e, t, s):
    if type(s) is not F:
        raise ValueError("sum must be exact")
    lo, hi = bounds(n, a, e, t)
    return lo <= s <= hi

def must_reject(f, *args):
    try:
        f(*args)
    except ValueError:
        return
    raise AssertionError(args)

def main():
    grid = tuple(F(i, 4) for i in range(5))
    rows = tuple(product(grid, (False, True)))
    extrema = {}
    total = 0
    for n in (1, 2, 3):
        for cohort in product(rows, repeat=n):
            s = sum((p-y)**2 for p,y in cohort)
            for t in grid:
                a = sum(p >= t for p,y in cohort)
                e = sum(p >= t and not y for p,y in cohort)
                assert consistent(n,a,e,t,s)
                k = n,a,e,t
                lo, hi = extrema.get(k,(s,s))
                extrema[k] = min(lo,s), max(hi,s)
                total += 1
    print("PASS exhaustive direct row oracle:", total)
    for k, expected in extrema.items():
        assert bounds(*k) == expected, (k,expected,bounds(*k))
    must_reject(bounds,2,1,0,F(0))
    print("PASS exact observed extrema:", len(extrema))
    assert not consistent(2,2,2,F(3,4),F(1))
    assert not consistent(2,2,0,F(3,4),F(1))
    print("PASS reject impossible sums inside [0,n]: 2")
    assert consistent(2,2,2,F(3,4),F(9,8))
    assert consistent(2,2,0,F(3,4),F(1,8))
    assert bounds(2,1,0,F(1)) == (0,1)
    assert bounds(3,0,0,F(1,4)) == (0,3)
    assert bounds(3,3,0,F(0)) == (0,3)
    print("PASS edge and boundary controls: 5")
    for args in [(True,1,0,F(1,2)),(1,True,0,F(1,2)),
                 (1,1,False,F(1,2)),(0,0,0,F(1,2)),
                 (1,2,0,F(1,2)),(1,1,2,F(1,2)),
                 (1,1,-1,F(1,2)),(1,1,0,F(-1)),
                 (1,1,0,F(2)),(1,1,0,0.5)]:
        must_reject(bounds,*args)
    must_reject(consistent,1,1,0,F(1,2),0.0)
    print("PASS malformed types/counts/thresholds: 11")
    print("PASS_SCOPE_THRESHOLD_AWARE_BRIER_SUMMARY_CONSISTENCY_DEV 5/5 groups")
    print("Python",sys.version.split()[0])

if __name__ == "__main__":
    main()
