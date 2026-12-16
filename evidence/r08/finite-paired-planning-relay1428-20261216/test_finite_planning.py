"""Exact integer convolution on preregistered trinomial grid, no sampled data."""
import itertools
from fractions import Fraction as F
from math import ceil
from pathlib import Path
import sys
import time
sys.path.insert(0, str(Path(__file__).resolve().parent))
from finite_planning import plan, bound, CAP

REF = {'ceil': ceil}
exec(compile(Path(__file__).with_name('reference.part').read_text(), 'reference.part', 'exec'), REF)
WIDTHS = (F(1, 2), F(2, 5), F(1, 3), F(1, 4))
ALPHA = F(1, 20)
FLAGS = dict(confirmed=True, current=True, running=True)


def tail(weights, n, coeff, h):
    loss, tie, win = weights
    # |S/n - (win-loss)/24| > h, exact integer boundary.
    count = sum(c for i, c in enumerate(coeff)
                if abs(24*(i-n)-n*(win-loss))*h.denominator > n*24*h.numerator)
    return F(count, 24**n)


def laws(weights, targets):
    loss, tie, win = weights
    coeff = [1]
    for n in range(1, max(targets)+1):
        after = [0]*(len(coeff)+2)
        for i, a in enumerate(coeff):
            after[i] += a*loss
            after[i+1] += a*tie
            after[i+2] += a*win
        coeff = after
        if n in targets:
            assert sum(coeff) == 24**n
            yield n, coeff


def run():
    t0 = time.perf_counter()
    plans = {}
    for h in WIDTHS:
        approx = REF['precision'](0, 0, 2, float(h))
        assert approx['approx_n'] is None and not approx['qualification']
        safe = plan(h, ALPHA, **FLAGS)
        assert safe['status'] == 'DEV_SUFFICIENT_N_ONLY'
        assert not any(safe[k] for k in ('execution_authorized', 'promotion', 'qualification'))
        n = safe['n']
        assert safe['upper_tail_certificate'] <= ALPHA
        assert n == 1 or bound(n-1, h) > ALPHA
        plans[h] = (approx['worst_variance_n'], n)
    targets = set(itertools.chain.from_iterable(plans.values()))
    maxima = {(h, i): (F(-1), None) for h in WIDTHS for i in (0, 1)}
    failures = {h: 0 for h in WIDTHS}
    first = {}
    cases = tails = distributions = 0
    for loss in range(25):
        for tie in range(25-loss):
            weights = (loss, tie, 24-loss-tie)
            distributions += 1
            for n, coeff in laws(weights, targets):
                for h, ns in plans.items():
                    for i, target in enumerate(ns):
                        if n != target:
                            continue
                        p = tail(weights, n, coeff, h)
                        tails += 1
                        if p > maxima[h, i][0]:
                            maxima[h, i] = (p, weights)
                        if i == 0 and p > ALPHA:
                            failures[h] += 1
                            first.setdefault(h, (weights, p))
                        if i == 1:
                            assert p <= bound(n, h) <= ALPHA
                            cases += 1
    assert distributions == 325 and cases == 1300 and tails == 2600
    def d(h=F(1, 2), alpha=ALPHA, **kw):
        return plan(h, alpha, **(FLAGS | kw))
    assert d(running=False)['status'] == 'STOP'
    assert d(current=False)['status'] == 'UNKNOWN'
    assert d(confirmed=False)['status'] == 'UNKNOWN'
    assert d(0.5)['status'] == 'UNKNOWN'
    assert d(True)['status'] == 'UNKNOWN'
    assert d(F(0))['status'] == 'UNKNOWN'
    assert d(F(1))['status'] == 'UNKNOWN'
    assert d(alpha=0.05)['status'] == 'UNKNOWN'
    assert d(alpha=F(0))['status'] == 'UNKNOWN'
    assert d(alpha=F(1))['status'] == 'UNKNOWN'
    assert d(F(1, 10**6))['reason'] == 'cap'
    print('runtime', sys.version.split()[0])
    print('distribution_count', distributions, 'certified_grid_cases', cases, 'tail_evaluations', tails)
    for h, ns in plans.items():
        print('h', h, 'normal_n', ns[0], 'cert_n', ns[1], 'normal_over_alpha', failures[h],
              'max_normal', float(maxima[h, 0][0]), 'max_cert', float(maxima[h, 1][0]),
              'certificate', float(bound(ns[1], h)), 'max_normal_weights', maxima[h, 0][1])
        if h in first:
            weights, p = first[h]
            print('first_normal_over_alpha', h, weights, 'exact_tail', p)
    print('4/4 certificate minimality, 11/11 guards; cap', CAP)
    print('elapsed_seconds', round(time.perf_counter()-t0, 4))
    print('PASS_SCOPE_R08_FINITE_PAIRED_PLANNING_DEV')

if __name__ == '__main__':
    run()
