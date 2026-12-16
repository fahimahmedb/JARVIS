from fractions import Fraction as F
from itertools import product
import sys

def interval(p, r):
    if type(p) is not tuple or type(r) is not tuple or len(p) != 3 or len(r) != 3:
        raise ValueError("shape")
    if any(type(x) is not F or not 0 <= x <= 1 for x in p+r):
        raise ValueError("probabilities")
    for (i,j), v in zip(((0,1),(0,2),(1,2)),r):
        if not max(0,p[i]+p[j]-1) <= v <= min(p[i],p[j]):
            raise ValueError("pairwise")
    a,b,c = p
    u,v,w = r
    return max(F(0),u+v-a,u+w-b,v+w-c), min(u,v,w,1-a-b-c+u+v+w)

def feasible(p,r):
    try:
        lo,hi = interval(p,r)
    except ValueError:
        return False
    return lo <= hi

def compositions(n,k):
    if k == 1:
        yield (n,)
    else:
        for i in range(n+1):
            for tail in compositions(n-i,k-1):
                yield (i,)+tail

def main():
    atoms = tuple(product((0,1), repeat=3))
    oracle = set()
    count = 0
    for mass in compositions(4,8):
        p = tuple(F(sum(m*a[i] for m,a in zip(mass,atoms)),4) for i in range(3))
        r = tuple(F(sum(m*a[i]*a[j] for m,a in zip(mass,atoms)),4)
                  for i,j in ((0,1),(0,2),(1,2)))
        oracle.add(p+r)
        count += 1
    grid = tuple(F(i,4) for i in range(5))
    checks = 0
    for margins in product(grid, repeat=6):
        assert feasible(margins[:3],margins[3:]) == (margins in oracle), margins
        checks += 1
    print("PASS complete grid oracle:", count, "atom laws;", len(oracle), "distinct feasible margins;", checks, "margin tuples")
    p,r = (F(1,2),)*3,(F(3,20),)*3
    assert interval(p,r) == (0,F(-1,20))
    variance = p[0]*(1-p[0])
    covariance = r[0]-p[0]*p[1]
    eig = variance+2*covariance, variance-covariance, variance-covariance
    assert eig == (F(1,20),F(7,20),F(7,20)) and min(eig)>0
    print("PASS positive-definite covariance cannot rescue incompatible triad:", eig)
    p,r = (F(2,3),)*3,(F(1,3),)*3
    assert interval(p,r) == (0,0) and feasible(p,r)
    print("PASS pairwise positive, triple simultaneous observation impossible")
    assert interval((F(1,2),)*3,(F(1,4),)*3) == (0,F(1,4))
    assert interval((F(1),)*3,(F(1),)*3) == (1,1)
    print("PASS two positive controls")
    for p,r in [((F(1,2),)*2,(F(1,4),)*3),
                ((0.5,)*3,(F(1,4),)*3),
                ((F(1,2),)*3,(F(3,4),)*3),
                ((F(3,4),)*3,(F(1,4),)*3),
                ((F(-1),)*3,(F(0),)*3)]:
        try:
            interval(p,r)
        except ValueError:
            continue
        raise AssertionError((p,r))
    print("PASS malformed or invalid margins: 5")
    print("PASS_SCOPE_TRIAD_INCLUSION_CONSISTENCY_DEV 5/5 groups")
    print("Python",sys.version.split()[0])

if __name__ == "__main__":
    main()
