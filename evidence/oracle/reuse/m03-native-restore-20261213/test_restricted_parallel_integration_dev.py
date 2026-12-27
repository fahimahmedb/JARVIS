"""Offline composition with the exact existing receipt validator; never invokes SSH."""
import ast
import hashlib
from pathlib import Path
import sys
import types

from restricted_parallel_dev import two_reports, BASE_PIN


def require(ok, label):
    if not ok:
        raise RuntimeError(label)


def read_pinned(name, pin):
    data = Path(__file__).with_name(name).read_bytes()
    require(hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest() == pin,
            'PIN_MISMATCH:' + name)
    print('PASS_PIN', name, pin, flush=True)
    return data


candidate = read_pinned('restricted_parallel_dev.py', '442fba8b0148d7b4e01ac8d595ade1e3e91d3c0d')
data = read_pinned('restricted_receipt_dev.py', BASE_PIN)
base = types.ModuleType('exact_receipt_validator')
exec(compile(data, 'pinned-receipt-validator', 'exec'), base.__dict__)
selftest = next(n for n in ast.parse(data).body if isinstance(n, ast.FunctionDef) and n.name == 'selftest')
cases = ast.literal_eval(selftest.body[0].value)


def report(pid):
    return dict(case_sha256=base.EXPECTED, cases=cases, cleanup=True, execution_authorized=False,
                gid=989, pid=pid, scope='SYNTHETIC_COMPARISON_ONLY', uid=996)


def emit(raw):
    return [sys.executable, '-I', '-B', '-c', 'import sys; sys.stdout.write(sys.argv[1])', raw]


def call(first, second):
    return two_reports([('amd01-fixture', emit(first)), ('amd02-fixture', emit(second))], base.checked_report)


one, two = base.canonical(report(123)).decode(), base.canonical(report(124)).decode()
results = call(one, two)
require([r['remote_pid'] for r in results] == [123, 124], 'WRONG_RESULT_ORDER')
require(all(r['comparison_verified'] and r['case_sha256'] == base.EXPECTED and
            r['resume_authorized'] is False and r['execution_authorized'] is False for r in results), 'SCOPE')
print('PASS_EXACT_VALIDATOR_TWO_LOCAL_CHILDREN', flush=True)

bad = base.canonical({**report(124), 'execution_authorized': True}).decode()
for label, a, b, error in [('second_authority', one, bad, 'BLOCK_SCOPE'),
                           ('first_authority', bad, two, 'BLOCK_SCOPE'),
                           ('duplicate_key', one, '{"uid":996,' + two[1:], 'BLOCK_DUPLICATE_JSON_KEY'),
                           ('stale_shape', one, base.canonical({**report(124), 'run_id':1}).decode(), 'BLOCK_REPORT_FIELDS')]:
    try:
        call(a, b)
    except ValueError as exc:
        require(str(exc) == error, 'WRONG_REFUSAL:' + label)
        print('PASS_PAIR_REFUSAL', label, error, flush=True)
    else:
        raise RuntimeError('PAIR_ACCEPTED:' + label)

# The deterministic historical receipt is not a nonce or proof of a new run.
replayed = call(one, one)
require(all(r['remote_pid'] == 123 and r['execution_authorized'] is False and
            r['resume_authorized'] is False for r in replayed), 'REPLAY_SCOPE_CHANGED')
print('OBSERVED_REPLAY_ACCEPTED_COMPARISON_ONLY_NO_RUN_AUTHORITY', flush=True)
print('PASS_SCOPE_M03_LOCAL_EXACT_VALIDATOR_COMPOSITION_6_OF_6', flush=True)
