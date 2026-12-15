"""DEV companion to the original F04 checklist; never a qualification."""
from hashlib import sha256
from json import dumps
from astra2.strategy import label
from astra2.science import replication

FIELDS = ('claim', 'protocol', 'source', 'code', 'author', 'verifier')
ROOTS = ('source_roots', 'method_roots', 'author_roots', 'verifier_roots')


def digest_id(x):
    return type(x) is str and len(x) == 64 and all(c in '0123456789abcdef' for c in x)


def normalize(plan):
    if type(plan) is not tuple or len(plan) != 2:
        raise ValueError('PLAN')
    out = []
    for row in plan:
        if type(row) is not dict or row.keys() != set(FIELDS + ROOTS):
            raise ValueError('FIELDS')
        if not all(label(row[k]) for k in FIELDS):
            raise ValueError('LABELS')
        roots = []
        for k in ROOTS:
            r = row[k]
            if (type(r) is not tuple or not 1 <= len(r) <= 32
                    or not all(map(digest_id, r)) or len(set(r)) != len(r)):
                raise ValueError('ROOTS')
            roots.append(tuple(sorted(r)))
        out.append(tuple(row[k] for k in FIELDS) + tuple(roots))
    return tuple(out)


def plan_pin(plan):
    return sha256(dumps(normalize(plan), ensure_ascii=True,
                        separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def compare_replication(first, second, *, expected, observed, pin, runs, artifacts,
                        provenance_verified, frozen, results_reconciled,
                        novelty_review, useful, clean):
    """External custodian must verify roots, physical runs, artifact IDs and digests.
    Material roots exclude the common protocol and generic infrastructure.
    This report never turns a declaration of disjoint roots into independence.
    """
    base = dict(execution_authorized=False, promotion=False,
                independent_review_required=True, N5='UNKNOWN')
    def unknown(reason):
        return dict(base, status='UNKNOWN', reason=reason)
    try:
        if (provenance_verified is not True or frozen is not True
                or results_reconciled is not True):
            return unknown('UNATTESTED')
        planned, delivered = normalize(expected), normalize(observed)
        if not digest_id(pin) or plan_pin(expected) != pin or planned != delivered:
            return unknown('PLAN_DRIFT')
        legacy = replication(first, second, novelty_review=novelty_review,
                             useful=useful, clean=clean)
        for i, record in enumerate((first, second)):
            if tuple(record[k] for k in FIELDS) != planned[i][:6]:
                return unknown('MEMBERSHIP')
            if not digest_id(record['result']):
                return unknown('RESULT_DIGEST')
        for ids in (runs, artifacts):
            if type(ids) is not tuple or len(ids) != 2 or not all(map(digest_id, ids)):
                return unknown('PHYSICAL_IDENTITY')
            if ids[0] == ids[1]:
                return unknown('REUSED_PHYSICAL_OBJECT')
        a, b = planned
        # All material input/method roots must be separated across studies.
        if (set(a[6]) | set(a[7])) & (set(b[6]) | set(b[7])):
            return unknown('SHARED_MATERIAL_ROOT')
        used = set()
        for r in (a[8], a[9], b[8], b[9]):
            if used.intersection(r):
                return unknown('SHARED_PERSON_ROOT')
            used.update(r)
        relation = 'MATCHING_RESULT_DIGEST' if first['result'] == second['result'] else 'DIFFERENT_RESULT_DIGEST'
        return dict(base, status='DIAGNOSTIC_ONLY', legacy_unresolved=legacy['unresolved'],
                    declared_roots='DISJOINT_ONLY', result_relation=relation,
                    outcome_agrees=first['outcome'] == second['outcome'])
    except (ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError):
        return unknown('INVALID')
