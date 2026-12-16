from fractions import Fraction as F
from hashlib import sha256
from pathlib import Path

root = Path(__file__).resolve().parent
original = (root / 'original.py').read_bytes()
fixed = (root / 'pool_metrics.py').read_bytes()
assert sha256(original).hexdigest() == '42adfbc4053fa81da05785ef4ec20e7146d042c243490c4bb02d049d4c1406b1'
assert sha256(fixed).hexdigest() == '796f3d8d229f8815881f4019dde7085b2f52862ce78f06eb270ad6c3e627ef17'
needle = b'or brier_sum < 0:'
assert original.count(needle) == 1
assert fixed == original.replace(needle, b'or brier_sum < 0 or brier_sum > n:')
old_ns, new_ns = {}, {}
exec(compile(original, 'original.py', 'exec'), old_ns)
exec(compile(fixed, 'pool_metrics.py', 'exec'), new_ns)
old, new = old_ns['pool_metrics'], new_ns['pool_metrics']
invalid = [
    (('A', 1, F(2), 1, 0),),
    (('A', 1, F(1001, 1000), 1, 0),),
    (('A', 1, F(0), 1, 0), ('B', 2, F(3), 2, 0)),
    (('A', 1, F(-1, 1000), 1, 0),),
]
for rows in invalid:
    try:
        new(rows)
    except ValueError as exc:
        assert str(exc) == 'invalid Brier sum'
    else:
        raise AssertionError('invalid sum accepted')
print('invalid sums rejected: 4/4')
count = 0
for n in range(1, 5):
    for k in range(4*n + 1):
        for a in range(n + 1):
            for e in range(a + 1):
                b = F(k, 4)
                rows = (('A', n, b, a, e),)
                got = new(rows)
                assert got == old(rows)
                assert (got['brier'], got['coverage'], got['risk']) == (b/n, F(a,n), F(e,a) if a else None)
                count += 1
print(f'valid domain parity + rational oracle: {count}/{count}')
rows = (('A', 3, F(3), 2, 1), ('B', 2, F(0), 0, 0))
got = new(rows)
assert got == old(rows) == new(tuple(reversed(rows)))
assert (got['brier'], got['coverage'], got['risk']) == (F(3,5), F(2,5), F(1,2))
assert new((('A', 1, F(1), 0, 0), ('B', 2, F(0), 0, 0)))['risk'] is None
print('multi-origin, permutation, zero-answer controls: 3/3')
print('PASS_SCOPE_BRIER_SUM_BOUND_DEV')
