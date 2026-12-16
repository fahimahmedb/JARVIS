"""Frozen five-resource DEV contrast; separate policy enumeration, same author."""
import itertools as it
import hashlib
from pathlib import Path
from allocation import allocate, Option, Probe
from joint_five import joint_allocate, joint_advice
from adapter import joint_advice as prior_scalar

ROOT = Path(__file__).parent
PINS = {'allocation.py': '5795b50a376c60c7147ca0478fb3d7b0c7f659f7',
        'information.py': '1427f314f6e9a252d89c5e34ab61c243d893ce49',
        'prototypes/information.py': '1427f314f6e9a252d89c5e34ab61c243d893ce49',
        'astra2/strategy.py': '522decfde339f7308e7dbe63fb6db9d0718581e5',
        'astra2/reasoning.py': 'a39ddec40f4c5d1bf2e158ad9a411dd5ce9a73f4',
        'adapter.py': 'aa90e15c6a91276baaf29a483d3bb7bd43878a9a'}
for name, sha in PINS.items():
    raw = (ROOT / name).read_bytes()
    assert hashlib.sha1(f'blob {len(raw)}\0'.encode() + raw).hexdigest() == sha, name
W = ('x', 'y')
O = {'act-x': Option({'x': 10, 'y': 0}, (2, 1, 3, 1, 2)),
     'act-y': Option({'x': 0, 'y': 10}, (1, 2, 1, 3, 2))}
P = {'p': Probe({'x': '?', 'y': '?'}, (1, 2, 1, 2, 1), 1, 'sig-p'),
     'q': Probe({'x': '?', 'y': '?'}, (2, 1, 2, 1, 1), 1, 'sig-q')}
R = (1, 2, 3, 4, 5)
FULL = tuple(it.product((0, 1), repeat=2))
PARITY = (((0, 0), (1, 1)), ((0, 1), (1, 0)))
F = dict(confirmed=True, current=True, running=True, objective='maximin')
SF = dict(support_confirmed=True, support_current=True)
# Componentwise max of terminal caps + both probe caps + reserve.
B = tuple(R[i] + P['p'].cap[i] + P['q'].cap[i] + max(a.cap[i] for a in O.values()) for i in range(5))


def c(support, left=B, seen=frozenset(), depth=2, **overrides):
    return joint_allocate(W, O, P, support, left=left, reserve=R, seen=seen, depth=depth,
                          **(F | SF | overrides))


def base(left=B, seen=frozenset(), depth=2):
    return allocate(W, O, P, left=left, reserve=R, seen=seen, depth=depth, **F)


def policies(probes, levels):
    for k in O:
        yield ('act', k)
    if levels:
        for p in probes:
            children = tuple(policies(tuple(q for q in probes if q != p), levels - 1))
            for a, b in it.product(children, repeat=2):
                yield ('probe', p, a, b)


def evaluate(tree, world, vector, left, fee=0):
    kind, k, *children = tree
    item = O[k] if kind == 'act' else P[k]
    balance = tuple(a - b for a, b in zip(left, item.cap))
    if any(a < b for a, b in zip(balance, R)):
        return None
    if kind == 'act':
        return item.net[world] - fee
    return evaluate(children[vector[('p', 'q').index(k)]], world, vector,
                    balance, fee + item.fee)


def oracle(support, left, seen, depth):
    values = []
    for tree in policies(tuple(k for k in P if P[k].signature not in seen), depth):
        scores = [evaluate(tree, w, v, left) for w, vectors in zip(W, support) for v in vectors]
        if all(v is not None for v in scores):
            values.append(min(scores))
    return max(values) if values else None


def check(result, expected):
    assert result['execution_authorized'] is False
    if expected is None:
        assert result['status'] == 'BLOCK', result
    else:
        assert result['status'] == 'DEV_ADVICE' and result['guarantee'] == expected, (result, expected)


assert base()['guarantee'] == 0
assert c(PARITY)['guarantee'] == 8
assert c(PARITY)['one_step'] == 0
assert c((FULL, FULL)) == base()
for i in range(5):
    left = tuple(x - (j == i) for j, x in enumerate(B))
    result = c(PARITY, left)
    check(result, oracle(PARITY, left, frozenset(), 2))
    assert result['status'] == 'BLOCK' or result['guarantee'] < 8
print(f'PARITY: budget={B} reserve={R} rectangle=0 joint=8; all 5 one-unit shortages remove gain')
count = strict = blocked = 0
for short, history, depth in it.product(it.product((0, 1), repeat=5), FULL, range(3)):
    left = tuple(b - s for b, s in zip(B, short))
    seen = frozenset(P[k].signature for i, k in enumerate(P) if history[i])
    r = c(PARITY, left, seen, depth)
    check(r, oracle(PARITY, left, seen, depth))
    rectangular = base(left, seen, depth)
    f = c((FULL, FULL), left, seen, depth)
    check(f, oracle((FULL, FULL), left, seen, depth))
    assert f == rectangular
    if r['status'] == 'BLOCK':
        blocked += 1
    else:
        strict += r['guarantee'] > rectangular['guarantee']
        if seen or depth < 2:
            assert r['guarantee'] == rectangular['guarantee']
    count += 1
assert count == 384
print(f'GRID: {count} resource/history/depth settings; {2*count} exact policy comparisons; {strict} strict parity gains; {blocked} BLOCK')
for left in (R, (0, 0, 0, 0, 0)):
    check(c(PARITY, left), None)
assert c(PARITY, running=False, support_confirmed=False)['status'] == 'STOP'
assert c(PARITY, support_confirmed=False)['status'] == 'UNKNOWN'
assert c(PARITY, support_current=False)['status'] == 'UNKNOWN'
assert c(((), PARITY[1]))['status'] == 'UNKNOWN'
# The extracted scalar wrapper is tested only on new raccord smoke, not old 441 grid.
scalar = ((10, 0), (0, 10)); signals = ((('?', '?'), 1), (('?', '?'), 1))
for support in (PARITY, (FULL, FULL), ((), PARITY[1])):
    assert joint_advice(scalar, signals, support, 2, 0, **F, **SF) == prior_scalar(scalar, signals, support, 2, 0, **F, **SF)
# Input dictionary order must not reassign the support vector's dimensions.
assert joint_allocate(W, O, dict(reversed(tuple(P.items()))), PARITY, left=B, reserve=R,
                      seen=frozenset(), depth=2, **F, **SF) == c(PARITY)
print('GUARDS: 2 BLOCK budgets, 4 status guards, 3 scalar smoke cases, 1 probe-order invariance PASS')
print('PASS_SCOPE_JOINT_SUPPORT_FIVE_RESOURCE_DEV')
