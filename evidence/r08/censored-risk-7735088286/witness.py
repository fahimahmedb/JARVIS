from itertools import product
import os, sys


def require(ok):
    if not ok:
        raise ValueError("invalid report")


def bounds(report):
    """DEV only: counts on assigned risks, not FNR/FPR or adoption criteria."""
    unknown = dict(status='UNKNOWN', execution_authorized=False, promotion=False)
    if type(report) is not dict:
        return unknown
    if report.get('status') == 'STOP':
        return dict(unknown, status='STOP')
    try:
        require(report['execution_authorized'] is False and report['promotion'] is False)
        pending, details, r = report['pending'], report['details'], report['resolved']
        require(type(pending) is list and type(details) is dict and type(r) is int)
        require(all(type(k) is str and k for k in (*pending, *details)))
        require(len(set(pending)) == len(pending) and not set(pending) & details.keys())
        p = len(pending)
        require(r == len(details) and 1 <= r+p <= 64)
        require(report['status'] == ('CENSORED' if p else 'DESCRIPTIVE'))
        diag = report['diagnostics']
        if r:
            require(diag['violations'] == [])
            c = diag['counts']
            m, f = c['missed_risk'], c['false_alarm']
            warnings = [v['first_warning'] for v in details.values()]
            require(all(x is None or (type(x) is int and x >= 0) for x in warnings))
            w = sum(x is not None for x in warnings)
            require(type(m) is int and type(f) is int and 0 <= m <= r-w and 0 <= f <= w)
        else:
            require(diag is None)
            m = f = 0
        return dict(unknown, status='DEV_BOUNDS_ONLY', assigned=r+p, resolved=r,
                    pending=p, missed=(m,m+p), false=(f,f+p), any_error=(m+f,m+f+p))
    except (ValueError, KeyError, TypeError, AttributeError):
        return unknown


def fixture(states):
    d = {str(i): {'first_warning': 1 if x in 'FT' else None}
         for i,x in enumerate(states) if x != '?'}
    p = [str(i) for i,x in enumerate(states) if x == '?']
    diag = dict(violations=[], counts=dict(missed_risk=states.count('M'),
                                          false_alarm=states.count('F'))) if d else None
    return dict(status='CENSORED' if p else 'DESCRIPTIVE', pending=p, details=d,
                resolved=len(d), diagnostics=diag, execution_authorized=False, promotion=False)


def oracle(states):
    positions = [i for i,x in enumerate(states) if x == '?']
    results = []
    for completion in product('CMF', repeat=len(positions)):
        full = list(states)
        for i,x in zip(positions, completion):
            full[i] = x
        m, f = full.count('M'), full.count('F')
        results.append((m,f,m+f))
    return tuple((min(col),max(col)) for col in zip(*results)), len(results)


def main():
    print(f'PYTHON={sys.version.split()[0]} PID={os.getpid()}')
    ncases = ncompletions = 0
    for n in range(1,7):
        for states in product('CMF?', repeat=n):
            got = bounds(fixture(states))
            want, k = oracle(states)
            assert got['assigned'] == n and got['status'] == 'DEV_BOUNDS_ONLY'
            assert (got['missed'],got['false'],got['any_error']) == want
            assert got['promotion'] is False and got['execution_authorized'] is False
            ncases += 1
            ncompletions += k
    print('EXHAUSTIVE', ncases, 'COMPLETIONS', ncompletions)
    a,b = bounds(fixture('C???')), bounds(fixture('MCCC'))
    assert a['any_error'] == (0,3) and b['any_error'] == (1,1)
    print('RANK_REVERSAL', a['any_error'], b['any_error'], 'assigned',a['assigned'])
    c = bounds(fixture('MF?'))
    assert c['missed'] == c['false'] == (1,2) and c['any_error'] == (2,3)
    assert bounds(fixture('T'))['any_error'] == (0,0)
    print('JOINT_BOUND', c['missed'], c['false'], c['any_error'])
    bad = [dict(fixture('C?'), resolved=2), dict(fixture('C?'), pending=['0']),
           dict(fixture('C?'), pending=['1','1']), dict(fixture('C?'), status='DESCRIPTIVE'),
           dict(fixture('C'), execution_authorized=True), dict(fixture('?'),diagnostics={}),
           dict(fixture('F'), diagnostics=dict(violations=[],counts=dict(missed_risk=1,false_alarm=0))),
           dict(fixture('C'), diagnostics=dict(violations=['x'],counts=dict(missed_risk=0,false_alarm=0))),
           dict(fixture('C'), diagnostics=dict(violations=[],counts=dict(missed_risk=False,false_alarm=0)))]
    assert all(bounds(x)['status']=='UNKNOWN' for x in bad)
    assert bounds({'status':'STOP'})['status']=='STOP'
    print('GUARDS', len(bad)+1, 'PASS')
    print('PASS_SCOPE_DEV_CENSORED_RISK_BOUNDS; NO_NATIVE_EXECUTION')


if __name__ == '__main__':
    main()
