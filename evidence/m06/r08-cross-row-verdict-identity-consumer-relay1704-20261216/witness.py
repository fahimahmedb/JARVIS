from itertools import product

def values(rows, observations):
    ids = sorted({v for row in rows for v in row})
    assert set(ids) == set(observations)
    unknown = [v for v in ids if observations[v] is None]
    result = set()
    for bits in product((0, 1), repeat=len(unknown)):
        m = observations | dict(zip(unknown, bits))
        result.add(sum(m[a] - m[b] for a, b in rows))
    return sorted(result)

# Distinct synthetic rows sharing a stipulated immutable verdict x.
rows = [('x','f'), ('p','x')]
obs = {'x':None,'f':0,'p':1}
shared = values(rows,obs)
# Independent row completions (also correct if identity is unverified).
separate = values([('x1','f'),('p','x2')],{'x1':None,'x2':None,'f':0,'p':1})
known_f = values(rows,obs | {'x':0})
known_p = values(rows,obs | {'x':1})
swapped = values([(b,a) for a,b in rows],obs)
assert shared == [1]
assert separate == [0,1,2]
assert known_f == known_p == [1]
assert swapped == [-1]
# Equal unknown labels alone do not link scopes.
assert values([('x1','x2')],{'x1':None,'x2':None}) == [-1,0,1]
# No global cross-row tightening when there is no verified identity edge.
assert set(shared) < set(separate)
print('PASS 6/6 synthetic checks')
print(f'coupled={shared} uncoupled={separate} known_F={known_f} known_P={known_p} swap={swapped}')
