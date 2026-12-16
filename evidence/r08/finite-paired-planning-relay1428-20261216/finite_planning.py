"""Prospective bounded-mean planning only; no observed-data inference."""
from fractions import Fraction

M = 64
CAP = 10**6


def bound(n, h):
    # (1+x/M)^M <= exp(x), so the rational bound is conservative.
    return Fraction(2) / (1 + Fraction(n, 2*M)*h*h)**M


def plan(h, alpha, *, confirmed, current, running):
    base = dict(execution_authorized=False, promotion=False, qualification=False)
    if running is False:
        return dict(base, status='STOP')
    if confirmed is not True or current is not True or running is not True:
        return dict(base, status='UNKNOWN')
    if (type(h) is not Fraction or not 0 < h < 1
            or type(alpha) is not Fraction or not 0 < alpha < 1):
        return dict(base, status='UNKNOWN')
    if bound(CAP, h) > alpha:
        return dict(base, status='UNKNOWN', reason='cap')
    lo, hi = 1, CAP
    while lo < hi:
        mid = (lo + hi)//2
        if bound(mid, h) <= alpha:
            hi = mid
        else:
            lo = mid + 1
    return dict(base, status='DEV_SUFFICIENT_N_ONLY', n=lo,
                upper_tail_certificate=bound(lo, h),
                assumptions='independent fixed-n observations in [-1,1]')
