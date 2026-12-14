"""Independent synthetic review: exact candidate, core/memory excerpts and two receipts.
The GitMemory type and recovered quote leaf are explicit doubles; no runtime/authority.
"""
import hashlib,json,subprocess,unittest,copy
from pathlib import Path
from dataclasses import replace
from jarvis.core import Refusal
from jarvis.memory import (DocumentGrant,TextSegment,pinned_document_from_bytes,
                           document_page,document_matches)
from candidate import verify_find_receipt
PINS={'core.excerpt':'4aa437b78c0e96714e17b1f65ae4fcfcf0298a39',
      'memory.excerpt':'b2f8ac4f2da7d297b07aebc174ffc0316bc27292',
      'candidate.py':'43539df98694422ba3a5495123ca91d144716f20',
      'tools/m06_l10_receipt_dev.py':'457b1c8c70240cc6608a1c1221e63dd31f8b8165',
      'tools/m06_l10_transferred_receipt_dev.py':'e494599e204e6dbd5f1a30ae8210a467f2412a6a'}
for f,h in PINS.items():
    assert subprocess.check_output(['git','hash-object',f],text=True).strip()==h,f
print('PINS_OK',len(PINS),flush=True)
def blob(raw): return hashlib.sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()
def fixture(raw,cuts=()):
    oid=blob(raw); g=DocumentGrant('synthetic','a'*40,(('receipt.txt',oid),))
    doc=pinned_document_from_bytes(g,'receipt.txt',oid,raw)
    t=(0,*cuts,len(raw))
    alt=replace(doc,segments=tuple(TextSegment(a,b,raw[a:b].decode()) for a,b in zip(t,t[1:]) if b>a))
    return g,doc,alt

def pages(doc): return [document_page(doc,i) for i in range(max(1,len(doc.segments)))]
def response(doc):
    return {'commit':doc.commit,'path':doc.path,'source_blob':doc.blob,'source_sha256':doc.sha256,
            'source_bytes':doc.size,'segment_count':len(doc.segments),'controller_coverage':'COMPLETE_VERIFIED',
            'model_coverage':'EXCERPTS_ONLY','search_semantics':'CASE_SENSITIVE_LITERAL_FIRST_MATCH_PER_LINE',
            'search':document_matches(doc,'needle',3)}
def pad(raw,n):
    k=n-len(raw); assert k>=2
    return raw + (b'zz\n' if k%2 else b'') + b'z\n'*((k-(3 if k%2 else 0))//2)
def corpus():
    raw=b'needle omitted alpha\nneedle omitted beta\n'
    expected=[]
    for pos,line,native_pages in [(16378,'é needle cross page', [0,1]),(32765,'needle second boundary needle',[1,2]),(33000,'needle final unique',[2])]:
        raw=pad(raw,pos); n=raw.count(b'\n')+1
        expected.append({'line':n,'column':line.index('needle')+1,'excerpt_start_column':1,
                         'excerpt':line,'excerpt_truncated':False,'start_byte':pos,
                         'end_byte':pos+len(line.encode()),'pages':native_pages})
        raw+=line.encode()+b'\n'
    return raw,expected

def use(g,doc,quote,result):
    return verify_find_receipt(g,'receipt.txt','needle',quote,pages(doc),result,lambda *_:True)
class Review(unittest.TestCase):
    def setUp(self):
        raw,self.expected=corpus(); self.g,self.doc,self.alt=fixture(raw,(12000,24000,32000));self.r=response(self.doc)
    def test_native_cross_boundary_oracle(self):
        self.assertEqual(self.r['search'],{'query':'needle','matching_lines':5,'shown':3,'omitted':2,
            'selection':'LAST_MATCHING_LINES_IN_FILE_ORDER','matches':self.expected})
        self.assertEqual(len(self.doc.segments),3); self.assertEqual(len(self.alt.segments),4)
        for hit in self.expected:
            out=use(self.g,self.alt,hit['excerpt'],self.r)
            self.assertEqual(out['line'],hit['line']);self.assertEqual(out['context'],hit['excerpt'])
            self.assertEqual(out['claim_status'],'UNKNOWN');self.assertIs(out['authority_granted'],False)
            self.assertIs(out['quote_visible_in_verified_excerpt'],True)
    def test_alt_pagination_rejected(self):
        with self.assertRaisesRegex(Refusal,'FIND_RESULT_MISMATCH'):
            use(self.g,self.alt,self.expected[0]['excerpt'],response(self.alt))
    def test_forged_byte_coordinate(self):
        altered=copy.deepcopy(self.r);altered['search']['matches'][0]['start_byte']+=1
        with self.assertRaisesRegex(Refusal,'FIND_RESULT_MISMATCH'):
            use(self.g,self.alt,self.expected[0]['excerpt'],altered)
    def test_omitted_quote_not_visible(self):
        with self.assertRaisesRegex(Refusal,'QUOTE_NOT_IN_RETURNED_EXCERPTS'):
            use(self.g,self.alt,'needle omitted alpha',self.r)
    def test_duplicate_quote_outside_shown_refused(self):
        raw=b'needle exact quote\nneedle filler one\nneedle filler two\nneedle filler three\nneedle exact quote\n'
        g,d,a=fixture(raw)
        with self.assertRaisesRegex(Refusal,'QUOTE_NOT_EXACT_OR_AMBIGUOUS'):
            use(g,a,'needle exact quote',response(d))
    def test_quote_outside_truncated_excerpt(self):
        raw=b'needle '+b'x'*250+b' unique distant quote\n';g,d,a=fixture(raw)
        with self.assertRaisesRegex(Refusal,'QUOTE_NOT_IN_RETURNED_EXCERPTS'):
            use(g,a,'unique distant quote',response(d))
    def test_crlf_control(self):
        raw=b'heading\r\nneedle exact quote\r\n';g,d,a=fixture(raw);r=response(d)
        self.assertEqual(r['search']['matches'][0]['line'],2)
        out=use(g,a,'needle exact quote',r);self.assertEqual(out['line'],2)
    def test_unicode_line_separator_discrepancy_witness(self):
        # Witness, not a normative acceptance test. Native LF and context splitlines disagree.
        for separator in ['\u2028','\r']:
            with self.subTest(separator=repr(separator)):
                raw=('heading'+separator+'needle exact quote\n').encode();g,d,a=fixture(raw);r=response(d)
                out=use(g,a,'needle exact quote',r)
                self.assertEqual(r['search']['matches'][0]['line'],1);self.assertEqual(out['line'],2)
                self.assertEqual(out['claim_status'],'UNKNOWN');self.assertIs(out['authority_granted'],False)
                print('DISCREPANCY',repr(separator),'native_line=1 context_line=2',flush=True)
if __name__=='__main__': unittest.main(verbosity=2)
