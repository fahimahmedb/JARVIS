"""Targeted DEV differential/counter witness for M01 #7704097202.
No SDK, network, host, model, evaluator reference or real credentials.
Baseline files are exact prior candidate, not re-execution of its unit suites.
"""
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import unittest
from contextlib import ExitStack
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
PINS = {
    'jarvis/core.py': '76fe599561f0851e8a6d5b000351993bc285b878',
    'jarvis/model.py': '1f5a3400e000b6f82f0b2fe34ac5795327ada287',
    'jarvis/memory.py': '2d42abdd3ebac3e59a817337751dfb36531f7a57',
    'jarvis/hermes_document.py': '74d914a9a3125c47a93474c9669c4edb102737c4',
    'baseline/m04_observed_projection.py': '16d4dc4dd3a00b47b361453022b4a320cc9e8cc4',
    'baseline/m04_observed_page_coverage.py': 'd45fd97ad6ada4e782e596aa4b218535e93b525c',
    'm04_observed_projection.py': 'c5054c6f9e2048b4387854b7a1f8b8bce423cd7f',
    'm04_observed_page_coverage.py': 'cd78e6fa0250172d90ce626ea52a37f2189ac063',
}


def blob(raw):
    return hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def wire(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':')).encode()


assert sys.flags.isolated and sys.dont_write_bytecode and __debug__
for name, expected in PINS.items():
    raw = (ROOT / name).read_bytes()
    assert blob(raw) == expected, name
    compile(raw, name, 'exec')
    print('PIN', name, expected, flush=True)
sys.path.insert(0, str(ROOT))
import m04_observed_projection as new_observer
import m04_observed_page_coverage as new_coverage
from jarvis.hermes_document import TOOL_NAME, _checked_projection, document_result
from jarvis.memory import DocumentGrant, pinned_document_from_bytes, MAX_DOCUMENT_SEGMENTS
from jarvis.model import strict_json


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


old_observer = load('baseline_observer', 'baseline/m04_observed_projection.py')
with patch.dict(sys.modules, {'m04_observed_projection': old_observer}):
    old_coverage = load('baseline_coverage', 'baseline/m04_observed_page_coverage.py')
assert old_coverage.observe_document_projection is old_observer.observe_document_projection
LIMIT = 4 * 1024 * 1024
OK = 'COMPLETE_PINNED_BYTES_IN_OBSERVED_FINAL_BATCH'


class Fixture:
    def __init__(self, raw):
        self.path = 'docs/fixture.md'
        self.grant = DocumentGrant('fixture', '1' * 40, ((self.path, blob(raw)),))
        self.doc = pinned_document_from_bytes(self.grant, self.path, blob(raw), raw)
        self.exchange = ('mission', 'run', 'attempt', 'scope', 'transition-A')
        self.receipts = [self.item({'index': i}, f'page-{i}')
                         for i in range(max(1, len(self.doc.segments)))]

    def item(self, args, cid):
        args = dict(path=self.path, commit=self.grant.commit, **args)
        row = document_result(self.grant, args, lambda g,p: self.doc, lambda: True)
        receipt = _checked_projection(self.grant, args, row).encode()
        return dict(args=args, call_id=cid, receipt=receipt, receipt_sha256=sha(receipt),
                    receipt_exchange=self.exchange, provenance_confirmed=True)

    def body(self, items=None, size=None):
        if items is None:
            items = self.receipts
        value = {'messages': [{'role': 'user', 'content': ''},
                 {'role': 'assistant', 'tool_calls': [
                    {'id': r['call_id'], 'type': 'function', 'function': {
                        'name': TOOL_NAME, 'arguments': wire(r['args']).decode()}} for r in items]},
                 *[{'role': 'tool', 'tool_call_id': r['call_id'], 'content': r['receipt'].decode()}
                   for r in items]]}
        if size is not None:
            pad = size - len(wire(value))
            assert pad >= 0
            value['messages'][0]['content'] = 'z' * pad
            assert len(wire(value)) == size
        return value

    def options(self, body=None, receipts=None):
        raw = wire(self.body()) if body is None else body
        return dict(grant=self.grant, path=self.path, body=raw, body_sha256=sha(raw),
                    expected_exchange=self.exchange, body_exchange=self.exchange,
                    body_provenance_confirmed=True,
                    receipts=self.receipts if receipts is None else receipts)


def counted(observer, coverage, opts):
    """Instrument actual hash and JSON calls, never skip/defer their work."""
    body = opts['body']
    body_text = body.decode('utf-8')
    receipts = [r['receipt'] for r in opts['receipts']]
    receipt_texts = {r.decode('utf-8') for r in receipts}
    arg_texts = {wire(r['args']).decode() for r in opts['receipts']}
    counts = dict(body_hash=0, body_hash_bytes=0, body_parse=0,
                  receipt_hash=0, receipt_parse=0, argument_parse=0)
    real_hash = hashlib.sha256

    def counted_hash(data=b'', *args, **kwargs):
        if data is body:
            counts['body_hash'] += 1
            counts['body_hash_bytes'] += len(data)
        if any(data is r for r in receipts):
            counts['receipt_hash'] += 1
        return real_hash(data, *args, **kwargs)

    def counted_parse(value):
        if value == body_text:
            counts['body_parse'] += 1
        elif value in receipt_texts:
            counts['receipt_parse'] += 1
        elif value in arg_texts:
            counts['argument_parse'] += 1
        return strict_json(value)

    with ExitStack() as stack:
        stack.enter_context(patch.object(hashlib, 'sha256', counted_hash))
        stack.enter_context(patch.object(observer, 'strict_json', counted_parse))
        if hasattr(coverage, 'strict_json'):
            stack.enter_context(patch.object(coverage, 'strict_json', counted_parse))
        verdict = coverage.observed_page_coverage(**opts)
    return verdict, counts


class SharedBatch(unittest.TestCase):
    def compare(self, opts, status):
        before = old_coverage.observed_page_coverage(**opts)
        after = new_coverage.observed_page_coverage(**opts)
        self.assertEqual(after, before)
        self.assertEqual(after['status'], status)
        self.assertEqual(after['delivery'], 'UNKNOWN')
        self.assertEqual(after['interpretation'], 'UNKNOWN')
        self.assertIs(after['authority_granted'], False)
        return after

    def test_hash_parse_counts_at_page_and_body_bounds(self):
        # UTF-8 crossing segment boundaries creates the maximum 65 pages.
        max_raw = (b'x' * 16383 + '€'.encode()) * 64
        max_raw = max_raw[:1024 * 1024]
        max_raw.decode('utf-8')
        for raw, p, size in [(b'x', 1, None), (b'x' * 16385, 2, None),
                             (b'x' * (16384 * 12 - 1), 12, LIMIT),
                             (max_raw, MAX_DOCUMENT_SEGMENTS, LIMIT)]:
            with self.subTest(p=p):
                f = Fixture(raw)
                self.assertEqual(len(f.receipts), p)
                opts = f.options(wire(f.body(size=size)))
                before, a = counted(old_observer, old_coverage, opts)
                after, b = counted(new_observer, new_coverage, opts)
                self.assertEqual(after, before)
                self.assertEqual(after['status'], OK)
                self.assertEqual(after['source_blob'], blob(raw))
                B = len(opts['body'])
                self.assertEqual(a, dict(body_hash=p, body_hash_bytes=p*B, body_parse=p,
                                         receipt_hash=p, receipt_parse=2*p, argument_parse=p*p))
                self.assertEqual(b, dict(body_hash=1, body_hash_bytes=B, body_parse=1,
                                         receipt_hash=p, receipt_parse=p, argument_parse=p))
                print('COUNTS', 'pages='+str(p), 'body_bytes='+str(B),
                      'before='+json.dumps(a,sort_keys=True),
                      'after='+json.dumps(b,sort_keys=True), flush=True)

    def test_no_reuse_across_invocations_or_changed_pins(self):
        f = Fixture(b'x' * 49153)
        valid = f.options()
        self.compare(valid, OK)
        # The exact same immutable body but an independently supplied wrong pin.
        wrong = dict(valid, body_sha256='0'*64)
        self.compare(wrong, 'UNKNOWN')
        # Same body/pin but another attempt. Old receipts cannot follow it.
        other = (*f.exchange[:2], 'attempt-B', *f.exchange[3:])
        self.compare(dict(valid, expected_exchange=other, body_exchange=other), 'UNKNOWN')
        self.compare(dict(valid, body_provenance_confirmed=False), 'UNKNOWN')
        # Fresh body and valid pin with a changed later response, same exchange.
        changed = f.body()
        changed['messages'][-1]['content'] = 'changed after earlier invocation'
        self.compare(f.options(wire(changed)), 'UNKNOWN')
        # Unchanged correct input remains usable after all rejected invocations.
        self.compare(valid, OK)
        print('PASS_NO_CROSS_INVOCATION_BODY_OR_PROVENANCE_REUSE', flush=True)

    def test_late_receipt_checks_not_shared(self):
        f = Fixture(b'x' * 49153)
        body = wire(f.body())
        for key, wrong in [('receipt_sha256', '0'*64), ('provenance_confirmed', False),
                           ('receipt_exchange', (*f.exchange[:-1], 'transition-B')),
                           ('call_id', 'absent-current-call')]:
            with self.subTest(key=key):
                items = copy.deepcopy(f.receipts)
                items[-1][key] = wrong
                opts = f.options(body, items)
                before, a = counted(old_observer, old_coverage, opts)
                after, b = counted(new_observer, new_coverage, opts)
                self.assertEqual(after, before)
                self.assertEqual(after['status'], 'UNKNOWN')
                self.assertEqual(b['body_hash'], 1)
                self.assertEqual(b['body_parse'], 1)
        print('PASS_LATE_RECEIPT_PIN_AND_EXCHANGE_CHECKS_REMAIN_PER_RECEIPT', flush=True)

    def test_shared_body_validation_and_single_observer_contract(self):
        f = Fixture(b'x' * 16385)
        extra = f.item({'find_many': ['x', 'absent']}, 'search-extra')
        find = f.item({'find': 'x'}, 'search-one')
        items = [f.receipts[0], extra, f.receipts[1], find]
        value = f.body(items)
        opts = f.options(wire(value))
        self.compare(opts, OK)
        # Verify public single-call contract for both search variants after extraction.
        for item, kind in [(extra, 'FIND_MANY'), (find, 'FIND')]:
            single = dict(grant=f.grant, body=opts['body'], body_sha256=opts['body_sha256'],
                          expected_exchange=f.exchange, body_exchange=f.exchange, **item)
            before = old_observer.observe_document_projection(**single)
            self.assertEqual(new_observer.observe_document_projection(**single), before)
            self.assertEqual(before['kind'], kind)
        variants = []
        # Unselected extra call invalidates the batch, even though all pages are valid.
        bad = copy.deepcopy(value)
        bad['messages'][1]['tool_calls'][1]['function']['arguments'] = wire(
            dict(path='ungranted.md', commit=f.grant.commit, find='x')).decode()
        variants.append(wire(bad))
        bad = copy.deepcopy(value)
        bad['messages'][0]['tool_calls'] = [{'id': 'search-extra'}]
        variants.append(wire(bad))
        # Strict JSON duplicate key outside the pages, and size limit unchanged.
        variants.append(b'{"messages":[],"messages":'+wire(value['messages'])+b'}')
        variants.append(wire(f.body(size=LIMIT+1)))
        for raw in variants:
            self.compare(f.options(raw), 'UNKNOWN')
        # Refusal ordering for an absent current ID even if old history is malformed.
        bad = copy.deepcopy(value)
        bad['messages'][0]['tool_calls'] = 1
        single = dict(grant=f.grant, body=wire(bad), body_sha256=sha(wire(bad)),
                      expected_exchange=f.exchange, body_exchange=f.exchange, **f.receipts[0])
        single['call_id'] = 'absent'
        before = old_observer.observe_document_projection(**single)
        self.assertEqual(before['reason'], 'CALL_NOT_CURRENT')
        self.assertEqual(new_observer.observe_document_projection(**single), before)
        print('PASS_UNSELECTED_CALL_HISTORY_STRICT_JSON_BOUND_AND_PUBLIC_CONTRACT', flush=True)


if __name__ == '__main__':
    print('PRIMARY_PID', os.getpid(), 'PYTHON', sys.version.split()[0], flush=True)
    unittest.main(verbosity=2)
