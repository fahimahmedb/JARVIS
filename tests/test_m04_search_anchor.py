"""Known LF line anchors constrain UTF-8 excerpt offsets, not authenticity."""
import copy
import hashlib
import json
import unittest

from jarvis.core import Refusal
from jarvis.hermes_document import _checked_projection, document_result
from jarvis.memory import DocumentGrant, pinned_document_from_bytes


def fixture(text, mode):
    data = text.encode('utf-8')
    blob = hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()
    grant = DocumentGrant('fixture', 'a'*40, (('f.md', blob),))
    doc = pinned_document_from_bytes(grant, 'f.md', blob, data)
    args = {'path':'f.md', 'commit':grant.commit}
    if mode == 'find':
        args['find'] = 'Q'
    else:
        args['find_many'] = ['Q', 'absent']
    return grant, args, document_result(grant, args, lambda g,p: doc, lambda: True)


def hits(row):
    return (row.get('search') or row['searches'][0])['matches']


def shifted(row, index, lo):
    result = copy.deepcopy(row)
    hit = hits(result)[index]
    delta = lo - hit['start_byte']
    hit['start_byte'] += delta
    hit['end_byte'] += delta
    return result


class SearchAnchorTests(unittest.TestCase):
    def test_known_anchor_impossible_offsets(self):
        cases = [('Q\n'+'z'*20,0,5), ('a'*61+'Q\n'+'z'*20,0,5),
                 ('Q\nQ\n'+'z'*20,1,6), ('Q\n'+'a'*61+'Q\n'+'z'*20,1,7)]
        for text, index, lo in cases:
            for mode in ('find','find_many'):
                with self.subTest(mode=mode, index=index, lo=lo):
                    g,a,r = fixture(text, mode)
                    with self.assertRaisesRegex(Refusal, 'DOCUMENT_PROJECTION_INVALID'):
                        _checked_projection(g,a,shifted(r,index,lo))

    def test_nominal_producer_offsets(self):
        cases = ['Q\n'+'z'*20, 'Q\nQ\n'+'z'*20, 'Q'+'a'*250+'\nQ\n'+'z'*20,
                 'z'*10+'\nQ\n'+'z'*20, 'Q\r\nQ\n'+'z'*20, 'Q\n\nQ\n'+'z'*20,
                 'Q\nQ\nQ\nQ\nQ\n'+'z'*20, 'Q'+'x'*16381+'\nQ\n'+'z'*20]
        for prefix in ['a','\u00e9','\u20ac','\U0001f600']:
            cases += [prefix+'a'*60+'Q\n'+'z'*20,
                      'Q\n'+prefix+'a'*60+'Q\n'+'z'*20,
                      prefix*101+'Q\n'+'z'*20]
        for text in cases:
            for mode in ('find','find_many'):
                with self.subTest(mode=mode, text_len=len(text)):
                    g,a,r = fixture(text, mode)
                    lines = text.split('\n')
                    for hit in hits(r):
                        line = hit['line']-1
                        first = hit['excerpt_start_column']-1
                        expected = sum(len(s.encode('utf-8'))+1 for s in lines[:line])
                        expected += len(lines[line][:first].encode('utf-8'))
                        self.assertEqual(hit['start_byte'], expected)
                    self.assertEqual(json.loads(_checked_projection(g,a,r)), r)

    def test_unknown_anchors_remain_shape_only(self):
        cases = [('z'*10+'\nQ\n'+'z'*20,0,12),
                 ('Q'+'a'*250+'\nQ\n'+'z'*20,1,253)]
        for text,index,lo in cases:
            g,a,r = fixture(text,'find')
            # Missing source bytes prevent this shape-only consumer deciding.
            mutated = shifted(r,index,lo)
            self.assertEqual(json.loads(_checked_projection(g,a,mutated)), mutated)


if __name__ == '__main__':
    unittest.main()
