"""Necessary omission-count bounds from complete visible LF lines."""
import copy
import hashlib
import itertools
import json
import random
import unittest
from jarvis.core import Refusal
from jarvis.hermes_document import _checked_projection, document_result
from jarvis.memory import DocumentGrant, pinned_document_from_bytes


def fixture(lines, queries, trailing=False):
    raw = ('\n'.join(lines) + ('\n' if trailing else '')).encode('utf-8')
    oid = hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()
    grant = DocumentGrant('SYNTHETIC', 'a'*40, (('fixture.txt', oid),))
    doc = pinned_document_from_bytes(grant, 'fixture.txt', oid, raw)
    args = {'path': 'fixture.txt', 'commit': grant.commit, 'find_many': list(queries)}
    row = document_result(grant, args, lambda g,p: doc, lambda: True)
    return grant, args, row, raw


def inflate(row, args, amount):
    changed = copy.deepcopy(row)
    search = changed['searches'][args['find_many'].index('Q')]
    assert search['shown'] == 3
    search['matching_lines'] += amount
    search['omitted'] += amount
    return changed


class NegativeWitnessTests(unittest.TestCase):
    def accept(self, g, a, r, raw):
        self.assertEqual(json.loads(_checked_projection(g,a,r)), r)
        lines = raw.decode('utf-8').split('\n')
        for query, search in zip(a['find_many'], r['searches']):
            expected = [i+1 for i,line in enumerate(lines) if query in line]
            self.assertEqual(search['matching_lines'], len(expected))
            self.assertEqual(search['omitted'], max(0,len(expected)-3))
            self.assertEqual([x['line'] for x in search['matches']], expected[-3:])
            for hit in search['matches']:
                self.assertEqual(raw[hit['start_byte']:hit['end_byte']].decode('utf-8'), hit['excerpt'])

    def test_complete_negative_lines_bound_omissions(self):
        cases = [
            (['ALT','Q','Q','Q'], ['Q','ALT'], 1, {1}),
            (['ALT','hidden','ALT','Q','Q','Q'], ['Q','ALT'], 2, {1,3}),
            (['ALT OTHER','Q','Q','Q'], ['Q','ALT','OTHER'], 1, {1}),
            (['ALT'+'x'*237,'Q','Q','Q'], ['Q','ALT'], 1, {1}),
            (['EARLY'+'x'*245+'TAIL'+'x'*56,'Q','Q','Q'], ['Q','EARLY','TAIL'], 1, {1}),
            (['EARLY'+'x'*295+'TAIL'+'x'*16,'Q','Q','Q'], ['Q','EARLY','TAIL'], 1, {1}),
            (['ALT\u00e9\u2028\U0001f30d\r','Q','Q','Q'], ['Q','ALT'], 1, {1}),
            (['ALT'+'\U0001f30d'*4,'Q','Q','Q','x'*17000], ['Q','ALT'], 1, {1}),
        ]
        for lines,queries,amount,negatives in cases:
            for qs in itertools.permutations(queries):
                with self.subTest(qs=qs, amount=amount, size=sum(map(len,lines))):
                    g,a,r,raw = fixture(lines,qs)
                    self.accept(g,a,r,raw)
                    bad = inflate(r,a,amount)
                    search = bad['searches'][a['find_many'].index('Q')]
                    earliest = search['matches'][0]['line']
                    self.assertTrue(all(i<earliest and 'Q' not in lines[i-1] for i in negatives))
                    self.assertGreater(search['omitted'], earliest-1-len(negatives))
                    with self.assertRaisesRegex(Refusal, '^DOCUMENT_PROJECTION_INVALID$'):
                        _checked_projection(g,a,bad)

    def test_unknown_lines_and_duplicate_negatives_not_overcounted(self):
        cases = [
            (['hidden','Q','Q','Q'], ['Q','ALT'], 1),
            (['x'*280+'ALT','Q','Q','Q'], ['Q','ALT'], 1),
            (['ALT'+'x'*280,'Q','Q','Q'], ['Q','ALT'], 1),
            (['EARLY'+'x'*335+'TAIL'+'x'*10,'Q','Q','Q'], ['Q','EARLY','TAIL'], 1),
            (['ALT'+'x'*238,'Q','Q','Q'], ['Q','ALT'], 1),
            (['hidden','Q','ALT','Q','Q'], ['Q','ALT'], 1),
            (['ALT','hidden','Q','Q','Q'], ['Q','ALT'], 1),
            (['qQ','q','Q','Q','Q'], ['Q','q'], 0),
            (['ALT OTHER','hidden','Q','Q','Q'], ['Q','ALT','OTHER'], 1),
        ]
        for lines,queries,amount in cases:
            for qs in itertools.permutations(queries):
                with self.subTest(qs=qs, size=sum(map(len,lines))):
                    g,a,r,raw = fixture(lines,qs)
                    self.accept(g,a,r,raw)
                    bad = inflate(r,a,amount)
                    # No proof of the hidden bytes: acceptance is not authenticity.
                    self.assertEqual(json.loads(_checked_projection(g,a,bad)), bad)

    def test_nominal_producer_with_independent_line_oracle(self):
        rng = random.Random(47004)
        queries = ('Q','ALT','TAIL','\U0001f30d')
        patterns = ['', 'Q', 'ALT', 'TAIL', '\U0001f30d', 'Q ALT', 'ALT Q TAIL', 'qq',
                    '\u00e9\r\u2028\U0001f30d', 'ALT'+'x'*237, 'ALT'+'x'*238,
                    'x'*270+'Q', 'ALT'+'x'*280+'TAIL', '\U0001f30d'*90+'Q'+'\u00e9'*90,
                    'Q'*2+'x'*16380+'TAIL', 'ALT'+'x'*16400+'\U0001f30d']
        for i in range(240):
            lines = [rng.choice(patterns) for _ in range(rng.randrange(1,13))]
            qs = rng.sample(queries,rng.randrange(1,5))
            with self.subTest(i=i,qs=qs):
                self.accept(*fixture(lines,qs,rng.choice([True,False])))


if __name__ == '__main__':
    unittest.main()
