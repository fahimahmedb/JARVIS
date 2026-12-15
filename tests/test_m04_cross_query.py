"""M04: overlapping FIND_MANY excerpts must agree; shape is not authenticity."""
import hashlib
import json
import random
import unittest
from jarvis.core import Refusal
from jarvis.hermes_document import document_result, _checked_projection
from jarvis.memory import DocumentGrant, pinned_document_from_bytes


def fixture(text, queries):
    data = text.encode('utf-8')
    oid = hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()
    grant = DocumentGrant('fixture', '1'*40, (('f.md', oid),))
    doc = pinned_document_from_bytes(grant, 'f.md', oid, data)
    args = {'path':'f.md', 'commit':grant.commit, 'find_many':queries}
    return grant, args, document_result(grant, args, lambda *_: doc, lambda: True), data


def hit(row, index):
    return row['searches'][index]['matches'][0]


class CrossQueryTests(unittest.TestCase):
    def reject(self, g, a, r):
        with self.assertRaisesRegex(Refusal, 'DOCUMENT_PROJECTION_INVALID'):
            _checked_projection(g, a, r)

    def accept(self, g, a, r):
        self.assertEqual(json.loads(_checked_projection(g, a, r)), r)

    def test_incompatible_visible_bytes(self):
        for original, replacement in [('x','y'), ('\u00e9','\u00f8'), ('\U0001f600','\U0001f601')]:
            with self.subTest(original=original):
                g,a,r,_ = fixture(f'ALPHA {original} BETA\n'+'z'*100, ['ALPHA','BETA'])
                self.accept(g,a,r)
                hit(r,1)['excerpt'] = hit(r,1)['excerpt'].replace(original,replacement)
                self.reject(g,a,r)

    def test_same_bytes_different_lf_line(self):
        g,a,r,_ = fixture('p'*100+'\nALPHA BETA\n'+'z'*100, ['ALPHA','BETA'])
        self.accept(g,a,r)
        hit(r,1)['line'] += 1
        self.reject(g,a,r)

    def test_same_coordinates_shifted_bytes(self):
        g,a,r,_ = fixture('p'*100+'\nALPHA BETA\n'+'z'*100, ['ALPHA','BETA'])
        self.accept(g,a,r)
        h = hit(r,1)
        h['start_byte'] += 40
        h['end_byte'] += 40
        self.reject(g,a,r)

    def test_disjoint_columns_cannot_share_bytes(self):
        g,a,r,_ = fixture('p'*1000+'\nALPHA'+'x'*500+'BETA'+'z'*200, ['ALPHA','BETA'])
        self.accept(g,a,r)
        h = hit(r,1)
        length = h['end_byte']-h['start_byte']
        h['start_byte'] = hit(r,0)['start_byte']
        h['end_byte'] = h['start_byte']+length
        self.reject(g,a,r)

    def test_nominal_producer_and_byte_oracle(self):
        corpus = ['', 'ALPHA BETA', 'BETA ALPHA', 'ALPHA\nBETA', 'ALPHA\r\nBETA',
                  'ALPHA BETA\n'*6, 'ALPHA'+'x'*500+'BETA', 'ALPHA'+'x'*65+'BETA',
                  '\u00e9'*16380+'ALPHA\U0001f600 BETA', 'x'*16380+'ALPHA\U0001f600 BETA',
                  'x'*16380+'ALPHA\nBETA', 'x'*100+'\nALPHA BETA\n',
                  'x'*16290+'ALPHA'+'\u00e9'*75+'BETA'+'z'*100]
        rng = random.Random(20261214)
        alphabet = ['x','ALPHA','BETA','\u00e9','\U0001f600','\n','\r','\u2028']
        for _ in range(80):
            corpus.append(''.join(rng.choice(alphabet) for _ in range(rng.randrange(1,500))))
        total = 0
        for text in corpus:
            for qs in (['ALPHA','BETA'], ['BETA','ALPHA','\u00e9','\U0001f600'], ['ALPHA','absent']):
                g,a,r,raw = fixture(text,qs)
                for search in r['searches']:
                    for h in search['matches']:
                        self.assertEqual(raw[h['start_byte']:h['end_byte']], h['excerpt'].encode())
                self.accept(g,a,r)
                total += 1
        print('NOMINAL',total,flush=True)

    def test_unknown_nonoverlapping_content_is_not_authenticated(self):
        g,a,r,_ = fixture('ALPHA'+'x'*500+'BETA'+'z'*200, ['ALPHA','BETA'])
        h = hit(r,1)
        h['excerpt'] = h['excerpt'].replace('z','y')
        self.accept(g,a,r)


if __name__ == '__main__':
    unittest.main()
