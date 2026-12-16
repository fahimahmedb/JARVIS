from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from itertools import product
from copy import deepcopy
from contrast import compare

FLAGS = dict(confirmed=True, current=True, running=True)
NAMES = ('A', 'B')

def oracle(u, fees, sig):
    # Enumerate complete policies, not the branchwise optimization in source.
    pairs = [(w, y) for w, s in enumerate(sig) for y in (0, 1)
             if s == '?' or s == y]
    floor, regret = {}, {}
    for first in NAMES:
        outcomes = []
        allowed = [x for x in NAMES if fees[first][x] is not None]
        for p in product(allowed, repeat=2):
            v = [u[p[y]][w] - fees[first][p[y]] for w, y in pairs]
            r = [max(u[x][w] for x in NAMES) - z for (w, y), z in zip(pairs, v)]
            outcomes.append((min(v), max(r)))
        floor[first] = max(x[0] for x in outcomes)
        regret[first] = min(x[1] for x in outcomes)
    return floor, regret


def run():
    count = disagreement = with_switch = static = 0
    example = None
    for a0,a1,b0,b1 in product((-1,0,2), repeat=4):
        u = {'A': (a0,a1), 'B': (b0,b1)}
        for ab,ba in product((None,0,1,3), repeat=2):
            fees = {'A': {'A':0,'B':ab}, 'B':{'A':ba,'B':0}}
            for sig in product((0,1,'?'), repeat=2):
                before = deepcopy((u,fees,sig))
                actual = compare(u,fees,sig,**FLAGS)
                f,r = oracle(u,fees,sig)
                assert actual['worst'] == f and actual['regret'] == r
                assert actual['maximin'] == tuple(k for k in NAMES if f[k] == max(f.values()))
                assert actual['minimax_regret'] == tuple(k for k in NAMES if r[k] == min(r.values()))
                assert all(x >= 0 for x in r.values())
                assert actual['execution_authorized'] is False
                assert before == (u,fees,sig)
                assert actual['preference_material'] == (not set(actual['maximin']) & set(actual['minimax_regret']))
                count += 1
                if actual['preference_material']:
                    disagreement += 1
                    if ab is not None or ba is not None:
                        with_switch += 1
                        if example is None and ab is not None and ba is not None:
                            example = (u,fees,sig,actual)
                if ab is None and ba is None:
                    assert f == {k:min(u[k]) for k in NAMES}
                    assert r == {k:max(max(u[x][w] for x in NAMES)-u[k][w] for w in range(2)) for k in NAMES}
                    static += 1
    assert count == 11664 and static == 729 and with_switch > 0 and example is not None
    assert compare(None,None,None,confirmed=True,current=True,running=False)['status'] == 'STOP'
    assert compare(None,None,None,confirmed=False,current=True,running=True)['status'] == 'UNKNOWN'
    assert compare(None,None,None,confirmed=True,current=False,running=True)['status'] == 'UNKNOWN'
    assert compare(None,None,None,confirmed=True,current=True,running=None)['status'] == 'UNKNOWN'
    print(f'grid={count} oracle_parity={count} static_parity={static} guards=4 input_preservation={count}')
    print(f'disjoint={disagreement} disjoint_with_switch_available={with_switch}')
    print('example=',example)
    print('PASS_SCOPE_R08_CONTINGENT_REGRET_CONTRAST_DEV')

if __name__ == '__main__':
    run()
