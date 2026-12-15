"""DEV only: reuse Astra II effort on predeclared origin/time cohorts.
No router, data store, execution authority, promotion or native admission.
"""
from hashlib import sha256
from json import dumps

from astra2.reasoning import effort, fits
from astra2.strategy import label


def plan_digest(cohorts, membership):
    return sha256(dumps([cohorts, membership], ensure_ascii=True,
                        separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def stability(rows, *, cohorts, membership, expected_digest, **kwargs):
    """Rows: (parent, origin, period, stratum, base, candidate, cost, critical).
    Membership: (parent, origin, period), fixed independently before outcomes.
    Caller supplies independent evidence of provenance and the plan digest.
    All relevant cohorts must clear the original effort threshold; unknown
    coverage stays unknown. No inference about unobserved future cohorts.
    """
    base = dict(execution_authorized=False, promotion=False)
    def end(status, **fields):
        return dict(base, status=status, **fields)
    try:
        if kwargs.get('independent') is not True or kwargs.get('frozen') is not True:
            return end('UNKNOWN')
        if (type(cohorts) is not tuple or not 2 <= len(cohorts) <= 16
                or any(type(c) is not tuple or len(c) != 2 or not all(map(label, c)) for c in cohorts)
                or len(set(cohorts)) != len(cohorts)
                or type(membership) is not tuple or not 1 <= len(membership) <= 50000
                or type(rows) is not tuple or len(rows) != len(membership)
                or type(expected_digest) is not str
                or plan_digest(cohorts, membership) != expected_digest):
            return end('UNKNOWN')
        groups = {c: [] for c in cohorts}
        planned = {}
        for p, o, t in membership:
            if not label(p) or p in planned or (o, t) not in groups:
                return end('UNKNOWN')
            planned[p] = (o, t)
        seen = set()
        for p, o, t, s, b, x, cost, critical in rows:
            if p in seen or planned.get(p) != (o, t) or s != kwargs.get('signature'):
                return end('UNKNOWN')
            seen.add(p)
            groups[o, t].append((p, s, b, x, cost, critical))
        if seen != planned.keys() or not all(groups.values()):
            return end('UNKNOWN')
        # Validate all rows via the original evaluator before interpreting results.
        # A critical row may short circuit effort; validate each row separately
        # here by the same domain contract, without running a statistical test.
        def unit(v):
            return type(v) in (float, int) and 0 <= v <= 1
        if (not label(kwargs.get('target')) or not label(kwargs.get('signature'))
                or not unit(kwargs.get('alpha')) or not 0 < kwargs['alpha'] < 1
                or not unit(kwargs.get('minimum_net'))
                or any(p == kwargs['target'] or not all(map(unit, (b, x, cost)))
                       or type(critical) is not bool for p, _, _, _, b, x, cost, critical in rows)):
            return end('UNKNOWN')
        if not fits(kwargs['remaining'], kwargs['reserve'], kwargs['cap']):
            return end('BLOCK')
        pooled = effort(tuple(row for c in cohorts for row in groups[c]), **kwargs)
        adjusted = kwargs | {'alpha': kwargs['alpha'] / len(cohorts)}
        reports = {c: effort(tuple(groups[c]), **adjusted) for c in cohorts}
        statuses = {r['status'] for r in reports.values()}
        if 'VETO' in statuses:
            status = 'VETO'
        elif statuses == {'CONSIDER'}:
            status = 'CONSIDER'
        elif statuses <= {'CONSIDER', 'KEEP_BASELINE'}:
            status = 'KEEP_BASELINE'
        else:
            status = 'UNKNOWN'
        return end(status, pooled=pooled, by_cohort=reports)
    except (ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError):
        return end('UNKNOWN')
