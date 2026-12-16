"""Independent combinations oracle; run python -I -B test_min_root_cut.py."""
import itertools as it
import pathlib
import sys
import time
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from min_root_cut import diagnose

FLAGS = dict(confirmed=True, current=True, running=True)


def oracle_witnesses(families, k):
    # A family selection is independent in the supplied graph exactly when
    # the sum of individual root counts equals the root union cardinality.
    return tuple(group for group in it.combinations(sorted(families), k)
                 if sum(len(families[f]) for f in group)
                 == len(set().union(*(families[f] for f in group))))


def oracle(families, k):
    before = oracle_witnesses(families, k)
    if not before:
        return None, 0, 0
    roots = sorted(set().union(*families.values()))
    checked = 0
    for n in range(1, len(roots) + 1):
        for lost in it.combinations(roots, n):
            checked += 1
            survivors = {f: r for f, r in families.items() if not r.intersection(lost)}
            if not oracle_witnesses(survivors, k):
                return lost, len(before), checked
    raise AssertionError('all roots lost must remove all families')


def run():
    start = time.perf_counter()
    root_sets = [frozenset(s) for n in range(1, 4) for s in it.combinations('abc', n)]
    cases = supported = unsupported = oracle_checks = 0
    histogram = {}
    for dep_tuple in it.product(root_sets, repeat=4):
        families = dict(zip('ABCD', dep_tuple))
        for k in range(1, 5):
            cut, count, checked = oracle(families, k)
            status = 'SUPPORTED' if cut is not None else 'SHARED_ORIGIN'
            out = diagnose(families, k, nominal_status=status, **FLAGS)
            cases += 1
            assert not out['execution_authorized'] and not out['promotion']
            if cut is None:
                unsupported += 1
                assert out['status'] == 'NOT_SUPPORTED' and 'root_cut' not in out
                continue
            supported += 1
            oracle_checks += checked
            assert out['status'] == 'DEV_ROOT_CUT_ONLY', (families, k, out)
            assert out['root_cut'] == cut and out['minimum_losses'] == len(cut)
            assert out['nominal_witnesses'] == count
            survivors = {f: r for f, r in families.items() if not r.intersection(cut)}
            assert not oracle_witnesses(survivors, k)
            assert out['removed_families'] == tuple(sorted(set(families) - set(survivors)))
            assert out['states'] <= 2 ** len(families)
            histogram[len(cut)] = histogram.get(len(cut), 0) + 1
    # Targeted contrast: nominally 3 independent witnesses choose 2; 1 loss
    # cannot defeat the goal, but 2 can. Shared root lowers resilience.
    f = {'A': frozenset('a'), 'B': frozenset('b'), 'C': frozenset('c')}
    g = {'A': frozenset('a'), 'B': frozenset('ab'), 'C': frozenset('c')}
    def d(x, k=2, **kw):
        return diagnose(x, k, **(dict(FLAGS, nominal_status='SUPPORTED') | kw))
    assert d(f)['minimum_losses'] == 2
    assert d(g)['minimum_losses'] == 1
    for p in it.permutations('abc'):
        rename = dict(zip('abc', p))
        changed = {a: frozenset(rename[r] for r in v) for a, v in g.items()}
        assert d(changed)['minimum_losses'] == 1
    assert d(f, running=False)['status'] == 'STOP'
    assert d(f, current=False)['status'] == 'UNKNOWN'
    assert d(f, confirmed=False)['status'] == 'UNKNOWN'
    assert d(f, nominal_status='CONFLICT')['status'] == 'NOT_SUPPORTED'
    assert d(f, nominal_status='UNKNOWN')['status'] == 'UNKNOWN'
    assert d(f, k=True)['status'] == 'UNKNOWN'
    assert d(f, k=0)['status'] == 'UNKNOWN'
    assert d(f, k=4)['status'] == 'UNKNOWN'
    assert d({'A': frozenset(), 'B': frozenset('b')})['status'] == 'UNKNOWN'
    assert d({'A': {'a'}, 'B': frozenset('b')})['status'] == 'UNKNOWN'
    assert d({'A': frozenset('a'), 'B': frozenset('a')})['status'] == 'UNKNOWN'
    assert d({str(i): frozenset({str(i)}) for i in range(15)})['status'] == 'UNKNOWN'
    assert d({'A': frozenset(str(i) for i in range(65))}, k=1)['status'] == 'UNKNOWN'
    # exact upper-bound fixture: 14 disjoint families, 64 total necessary roots;
    # loss of any one required root removes exactly one family.
    cap = {f'f{i:02}': frozenset({f'r{i:02}'}) for i in range(14)}
    cap['f00'] |= frozenset(f'extra{i:02}' for i in range(50))
    edge = d(cap, k=7)
    assert edge['minimum_losses'] == 8 and edge['nominal_witnesses'] == 3432
    assert edge['states'] == 16384
    print('runtime', sys.version.split()[0])
    print('grid cases', cases, 'supported', supported, 'unsupported', unsupported)
    print('oracle root subsets checked', oracle_checks, 'cut histogram', sorted(histogram.items()))
    print('targeted contrasts 2/2; label permutations 6/6; guards 13/13; upper boundary 1/1')
    print('max boundary states', edge['states'], 'cut length', edge['minimum_losses'])
    print('elapsed_seconds', round(time.perf_counter()-start, 4))
    print('PASS_SCOPE_R08_MIN_ROOT_CUT_DEV')

if __name__ == '__main__':
    run()
