"""DEV only: bind Astra learning to a frozen material-lineage split."""
from hashlib import sha256
from json import dumps

from astra2.evidence import validate_episode
from astra2.strategy import label
from astra3.learning import validate


def _digest_id(value):
    return (type(value) is str and len(value) == 64
            and all(c in '0123456789abcdef' for c in value))


def _normalize(plan):
    if type(plan) is not tuple or not 2 <= len(plan) <= 1024:
        raise ValueError('plan')
    seen, normalized = set(), []
    for row in plan:
        if type(row) is not tuple or len(row) != 4:
            raise ValueError('row')
        split, parent, family, roots = row
        if (split not in ('train', 'holdout') or not label(parent)
                or not label(family) or parent in seen
                or type(roots) is not tuple or not 1 <= len(roots) <= 32
                or not all(map(_digest_id, roots)) or len(set(roots)) != len(roots)):
            raise ValueError('identity')
        seen.add(parent)
        normalized.append((split, parent, family, tuple(sorted(roots))))
    return tuple(sorted(normalized))


def plan_pin(plan):
    return sha256(dumps(_normalize(plan), ensure_ascii=True,
                        separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def validate_lineage(train, locked, holdout, *, expected, observed, pin,
                     provenance_verified, independent, frozen):
    """Roots represent canonical material parents/evidence, not shared software.
    Caller independently reconciles actual lineage and supplies the frozen pin.
    Disjoint roots are necessary here, not sufficient for independence.
    """
    base = dict(execution_authorized=False, promotion=False)
    def unknown(reason):
        return dict(base, status='UNKNOWN', reason=reason, conditional_p=None)
    try:
        if provenance_verified is not True or independent is not True or frozen is not True:
            return unknown('UNATTESTED')
        if not (type(train) is type(holdout) is tuple
                and 1 <= len(train) <= 512 and 1 <= len(holdout) <= 512):
            return unknown('ROWS')
        planned, delivered = _normalize(expected), _normalize(observed)
        if not _digest_id(pin) or plan_pin(expected) != pin or planned != delivered:
            return unknown('PLAN_DRIFT')
        actual = []
        for split, rows in (('train', train), ('holdout', holdout)):
            for e in rows:
                validate_episode(e)
                actual.append((split, e.origin, e.family))
        if sorted(actual) != [row[:3] for row in planned]:
            return unknown('MEMBERSHIP')
        used = set()
        for _, _, _, roots in planned:
            if not used.isdisjoint(roots):
                return unknown('SHARED_MATERIAL_ROOT')
            used.update(roots)
        result = validate(train, locked, holdout, independent=independent, frozen=frozen)
        return dict(result, **base, lineage='DISJOINT_DECLARED_ROOTS_ONLY')
    except (ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError):
        return unknown('INVALID')
