from fractions import Fraction as F
from hashlib import sha256
from math import isclose, isfinite
from pathlib import Path
from statistics import mean

root = Path(__file__).resolve().parent
pins = {
    'calibration_source.py': 'dc2b5718f44da91823c6e42d13de5a030b2279461c15fffbebc08b55fe09b9a2',
    'require_source.py': 'e8266987203d9b2be14a7bc4976d55795744d149748b4f8d27ebf9c148b9cabe',
    'pool_metrics.py': '42adfbc4053fa81da05785ef4ec20e7146d042c243490c4bb02d049d4c1406b1',
}
ns = {'mean': mean, 'isfinite': isfinite}
for name in ('require_source.py', 'calibration_source.py', 'pool_metrics.py'):
    data = (root / name).read_bytes()
    assert sha256(data).hexdigest() == pins[name]
    exec(compile(data, name, 'exec'), ns)
calibration, pool_metrics = ns['calibration'], ns['pool_metrics']
A = ((F(7,8), True, True), (F(1,8), False, True))
B1 = ((F(11,16), True, True), (F(10,16), False, True))
B2 = ((F(14,16), True, True), (F(11,16), False, True))
t, local = F(11,16), F(1,2)

def stats(name, rows, threshold):
    return (name, len(rows), sum((p-int(y))**2 for p,y,_ in rows),
            sum(p>=threshold for p,y,_ in rows),
            sum(p>=threshold and not y for p,y,_ in rows))

def source(rows, threshold):
    result = calibration(tuple((float(p),y,a) for p,y,a in rows), (float(threshold),))
    curve = result['curve'][0]
    return result['brier'], curve['coverage'], curve['risk']

def triple(result):
    return result['brier'], result['coverage'], result['risk']

def close(got, expected):
    assert all(x is None and y is None or x is not None and y is not None and
               isclose(float(x), float(y), rel_tol=0, abs_tol=1e-12)
               for x,y in zip(got,expected))

sA = stats('A', A, t)
sB1, sB2 = stats('B', B1, local), stats('B', B2, local)
assert sB1 == sB2 == ('B',2,F(125,256),2,1)
close(source(B1,local), (F(125,512),F(1),F(1,2)))
close(source(B2,local), (F(125,512),F(1),F(1,2)))
print('1/7 local summary collision and source confirmation')
m1, m2 = pool_metrics((sA,sB1)), pool_metrics((sA,sB2))
assert m1 == m2
mixed = (F(133,1024),F(3,4),F(1,3))
assert triple(m1) == mixed
print('2/7 mixed pools identical:', triple(m1))
e1 = (F(133,1024),F(1,2),F(0))
e2 = (F(133,1024),F(3,4),F(1,3))
close(source(A+B1,t), e1)
close(source(A+B2,t), e2)
assert e1 != e2 and triple(m1) != e1 and triple(m2) == e2
print('3/7 target source separates worlds:', e1, e2)
for rows,expected in ((B1,e1),(B2,e2)):
    common = pool_metrics((sA,stats('B',rows,t)))
    assert triple(common) == expected
    close(source(A+rows,t),triple(common))
print('4/7 common-threshold pool agrees with exact source')
for rows in (A+B1,A+B2):
    for threshold in (local,t):
        close((source(rows,threshold)[0],),(F(133,1024),))
print('5/7 Brier invariant under threshold in both worlds')
assert stats('B',B1,t)[3:] == (1,0)
assert stats('B',B2,t)[3:] == (2,1)
print('6/7 inclusive p=t boundary confirmed by oracle and source')
assert e2[1]-e1[1] == F(1,4) and e2[2]-e1[2] == F(1,3)
print('7/7 non-identifiability: same input, target coverage delta 1/4, risk delta 1/3')
print('PASS_SCOPE_THRESHOLD_POOLING_NON_IDENTIFIABILITY_DEV')
