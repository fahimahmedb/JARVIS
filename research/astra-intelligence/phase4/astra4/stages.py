"""Exact DEV planning only. No sequential inference about an observed agent."""
from fractions import Fraction
from math import comb

from astra2.strategy import require
from astra3.learning import tail
from .curtail import TOLERANCE, ALPHA, last_acceptable


def _check(looks):
    require(type(looks) is tuple and 1 <= len(looks) <= 512 and
            all(type(n) is int and 1 <= n <= 512 for n in looks) and
            list(looks) == sorted(set(looks)))


def _paths(active, step):
    # Number of strings, not probability. Append every block using Pascal's rule.
    for _ in range(step):
        active = [a+b for a,b in zip([0]+active, active+[0])]
    return active


def spending(looks):
    """Largest lower tails whose cumulative first-crossing mass fits linear spending."""
    _check(looks)
    active, bounds, used, prev = [1], [], Fraction(0), 0
    a, b = TOLERANCE.numerator, TOLERANCE.denominator
    for n in looks:
        active = _paths(active,n-prev)
        cap = ALPHA * n / looks[-1]
        cut = -1
        for k, count in enumerate(active):
            mass = Fraction(count * a**k * (b-a)**(n-k), b**n)
            if used + mass > cap:
                break
            used += mass
            active[k] = 0
            cut = k
        bounds.append(cut)
        prev = n
    return tuple(bounds)


def bonferroni(looks):
    _check(looks)
    return tuple(next((k for k in range(last_acceptable(n), -1, -1)
                       if tail(n, k, TOLERANCE) <= ALPHA / len(looks)), -1) for n in looks)


def evaluate(looks, cuts, p, *, futile):
    """Count first crossings on iid Bernoulli errors and mean number of trials.
    Only cut values at the registered looks can give a success. Futility here
    uses the largest future cut, never a conditional-power approximation.
    """
    _check(looks)
    require(type(p) is Fraction and 0 <= p <= 1 and type(futile) is bool
            and type(cuts) is tuple and len(cuts)==len(looks)
            and all(type(k) is int and -1 <= k <= n for k,n in zip(cuts, looks)))
    a, b = p.numerator, p.denominator
    active, prev = [1], 0
    passed = failed = mean = Fraction(0)
    for i, (n, cut) in enumerate(zip(looks, cuts)):
        active = _paths(active,n-prev)
        ceil = max(cuts[i+1:], default=-1) if futile or i+1 == len(looks) else n
        for k, count in enumerate(active):
            if count and (k <= cut or k > ceil):
                mass = Fraction(count * a**k * (b-a)**(n-k), b**n)
                if k <= cut:
                    passed += mass
                else:
                    failed += mass
                mean += n*mass
                active[k] = 0
        prev = n
    assert passed + failed == 1
    return passed, mean


def mean_fixed(n, limit, p):
    """Independent check via E[min(T, n)] = sum P(T>j); T is error limit+1."""
    require(type(n) is int and 1<=n<=512 and type(limit) is int and 0<=limit<=n
            and type(p) is Fraction and 0<=p<=1)
    a, b = p.numerator, p.denominator
    return sum(Fraction(sum(comb(j,k)*a**k*(b-a)**(j-k) for k in range(min(limit,j)+1)),
                        b**j) for j in range(n))
