"""Frozen synthetic contrast; independent policy-tree enumeration, same author."""
import itertools as it
import hashlib
from pathlib import Path
from information import advise
from adapter import joint_advice

ROOT = Path(__file__).parent
SOURCE = '1427f314f6e9a252d89c5e34ab61c243d893ce49'
raw = (ROOT / 'information.py').read_bytes()
assert hashlib.sha1(f'blob {len(raw)}\0'.encode() + raw).hexdigest() == SOURCE
VALUES = ((10, 0), (0, 10))
SIGNALS = ((('?', '?'), 1), (('?', '?'), 1))
FLAGS = dict(confirmed=True, current=True, running=True, objective='maximin')
SUPPORT_FLAGS = dict(support_confirmed=True, support_current=True)
FULL = tuple(it.product((0, 1), repeat=2))
PARITY = (((0, 0), (1, 1)), ((0, 1), (1, 0)))


def candidate(support, budget=2, depth=2, reserve=0, signals=SIGNALS, **overrides):
    return joint_advice(VALUES, signals, support, budget, reserve, depth=depth,
                        **(FLAGS | SUPPORT_FLAGS | overrides))


def trees(available, budget, depth, fees):
    """All deterministic feasible policies, not an optimal-substructure solver."""
    yield ('act', 0)
    yield ('act', 1)
    if depth:
        for j in available:
            if fees[j] <= budget:
                children = tuple(trees(tuple(k for k in available if k != j),
                                       budget - fees[j], depth - 1, fees))
                for left, right in it.product(children, repeat=2):
                    yield ('probe', j, left, right)


def payoff(tree, w, v, fees):
    if tree[0] == 'act':
        return VALUES[tree[1]][w]
    _, j, left, right = tree
    return payoff((left, right)[v[j]], w, v, fees) - fees[j]


def oracle(support, budget, depth, reserve=0, fees=(1, 1)):
    return max(min(payoff(tree, w, vector, fees)
                   for w, vectors in enumerate(support) for vector in vectors)
               for tree in trees((0, 1), budget - reserve, depth, fees))


assert advise(VALUES, SIGNALS, 2, 0, depth=2, **FLAGS)['guarantee'] == 0
assert candidate(PARITY)['guarantee'] == 8
assert candidate(PARITY, budget=1)['guarantee'] == 0
assert candidate(PARITY, depth=1)['guarantee'] == 0
print('PARITY: rectangular=0 joint=8 single_budget=0 single_depth=0')
subsets = tuple(s for size in range(1, 5) for s in it.combinations(FULL, size)
                if all({v[j] for v in s} == {0, 1} for j in (0, 1)))
count = strict = 0
for left, right in it.product(subsets, repeat=2):
    for depth, budget in it.product(range(3), repeat=2):
        result = candidate((left, right), budget, depth)
        baseline = advise(VALUES, SIGNALS, budget, 0, depth=depth, **FLAGS)
        assert result['status'] == 'DEV_ADVICE' and result['execution_authorized'] is False
        assert result['guarantee'] == oracle((left, right), budget, depth)
        assert baseline['guarantee'] <= result['guarantee'] <= baseline['ceiling']
        if (left, right) == (FULL, FULL):
            assert result['guarantee'] == baseline['guarantee']
        strict += result['guarantee'] > baseline['guarantee']
        count += 1
assert count == 441
print(f'GRID: {count} exact policy comparisons; {strict} strict improvements; all bounds PASS')
# False narrowing is a material risk: caller's attestation is not authentication.
assert candidate((FULL, FULL))['guarantee'] == 0
assert candidate(PARITY, support_confirmed=False)['status'] == 'UNKNOWN'
assert candidate(PARITY, support_current=False)['status'] == 'UNKNOWN'
assert candidate(PARITY, running=False, support_confirmed=False)['status'] == 'STOP'
assert candidate(PARITY, confirmed=False)['status'] == 'UNKNOWN'
assert candidate(PARITY, current=False)['status'] == 'UNKNOWN'
invalid = (((), PARITY[1]), ((PARITY[0][0],) * 2, PARITY[1]),
           (((False, 0), (1, 1)), PARITY[1]), (((0, 0), (0, 1)), PARITY[1]),
           (((0, 0, 0), (1, 1, 1)), PARITY[1]), (((0, 0), (2, 1)), PARITY[1]))
for support in invalid:
    assert candidate(support)['status'] == 'UNKNOWN'
values4 = ((10, 0, 0, 0), (0, 10, 10, 10))
signals4 = ((('?',) * 4, 1), (('?',) * 4, 1))
assert joint_advice(values4, signals4, (FULL,) * 4, 2, 0, **FLAGS,
                    **SUPPORT_FLAGS)['status'] == 'UNKNOWN'
assert candidate(PARITY, budget=1, reserve=2)['status'] == 'BLOCK'
assert candidate(PARITY, budget=2, reserve=1)['guarantee'] == 0
unequal = ((('?', '?'), 1), (('?', '?'), 2))
assert candidate(PARITY, budget=4, reserve=1, signals=unequal)['guarantee'] == oracle(PARITY, 4, 2, 1, (1, 2)) == 7
print('GUARDS: 12 negative cases incl. STOP, 2 reserve cases, unequal fee oracle PASS')
print('FALSE NARROWING: true full-support guarantee=0; incorrectly asserted parity=8; attestation remains external')
print('PASS_SCOPE_JOINT_SIGNAL_SUPPORT_DEV')
