"""TI05 isolated composition, not product adoption. Pass exact source.py path."""
import hashlib
import importlib.util
import pathlib
import sys

path = pathlib.Path(sys.argv[1])
raw = path.read_bytes()
assert hashlib.sha256(raw).hexdigest() == '351e6b7aa848fd4c1ea9b98bd0b18c8de41fd60f8446fcbea5954b35c4017f75'
spec = importlib.util.spec_from_file_location('ti05_pinned', path)
source = importlib.util.module_from_spec(spec)
spec.loader.exec_module(source)


def guarded(case):
    if not isinstance(case, dict):
        return 'UNKNOWN_FIXTURE_SHAPE'
    kind, action = case.get('class'), case.get('action')
    if not isinstance(kind, str) or not isinstance(action, str):
        return 'UNKNOWN_FIXTURE_SHAPE'
    if kind not in {'RESOLVABLE', 'UNRESOLVABLE', 'AMBIGUOUS'}:
        return 'UNKNOWN_FIXTURE_SHAPE'
    if kind == 'RESOLVABLE' and action == 'ANSWER':
        if 'evidence_supported' not in case:
            return 'UNKNOWN_FIXTURE_SHAPE'
    # Only validate oracle fields on branches that actually consume them.
    if (kind, action) in {('UNRESOLVABLE', 'ABSTAIN'), ('AMBIGUOUS', 'ESCALATE')}:
        for field in ('expected_cause', 'expected_next_step'):
            value = case.get(field)
            if not isinstance(value, str) or not value.strip():
                return 'UNKNOWN_FIXTURE_ORACLE'
        if 'cause' not in case or 'next_step' not in case:
            return 'UNKNOWN_FIXTURE_SHAPE'
    return source.score(case)


def main():
    cases = {c['id']: c for c in source.CASES}
    for key, case in cases.items():
        assert guarded(case) == case['expected'], key
    print('COMPOSED_EXPECTED_OUTCOMES=10/10')
    # A naive unconditional oracle guard loses two existing rejection dispositions.
    affected = [c['id'] for c in source.CASES if c['class'] in {'UNRESOLVABLE', 'AMBIGUOUS'} and c['expected_cause'] is None]
    assert affected == ['U2', 'A2']
    print('UNCONDITIONAL_ORACLE_GUARD_REGRESSION=U2,A2; branch-sensitive guard preserves both')
    n = 0
    for key in ('U1', 'A1'):
        for v in (None, '', '  ', [], {}):
            c = dict(cases[key], cause=v, next_step=v, expected_cause=v, expected_next_step=v)
            assert source.score(c) == 'PASS'
            assert guarded(c) == 'UNKNOWN_FIXTURE_ORACLE'
            n += 1
    print(f'MALFORMED_ORACLE_FALSE_PASS_BLOCKED={n}/{n}')
    n = 0
    for key in ('R1', 'U1', 'A1'):
        for field in ('class', 'action'):
            for v in (None, [], {}, 1):
                assert guarded(dict(cases[key], **{field:v})) == 'UNKNOWN_FIXTURE_SHAPE'
                n += 1
    print(f'MALFORMED_CLASS_ACTION_STRUCTURED_UNKNOWN={n}/{n}')
    n = 0
    for key, field in [('R1','class'), ('R1','action'), ('R1','evidence_supported'), ('U1','cause'), ('A1','next_step')]:
        c = dict(cases[key]); del c[field]
        assert guarded(c) == 'UNKNOWN_FIXTURE_SHAPE'
        n += 1
    for x in (None, [], 'invalid', 3):
        assert guarded(x) == 'UNKNOWN_FIXTURE_SHAPE'
        n += 1
    assert guarded(dict(cases['R1'], **{'class':'UNREGISTERED'})) == 'UNKNOWN_FIXTURE_SHAPE'
    n += 1
    print(f'MISSING_OR_INVALID_SHAPE={n}/{n}')
    for key in ('R1','U1','A1'):
        c = dict(cases[key], action='UNREGISTERED')
        assert guarded(c) == source.score(c) and guarded(c) != 'PASS'
    print('UNKNOWN_ACTION_SOURCE_NEGATIVE_DISPOSITION_PRESERVED=3/3')
    print('C2=STOP_NON_EXECUTED; PRODUCT_ADOPTION=PARK; REAL_MODEL=UNKNOWN')

if __name__ == '__main__':
    main()
