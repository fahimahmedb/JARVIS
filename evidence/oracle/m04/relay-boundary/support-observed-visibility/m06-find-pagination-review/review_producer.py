"""Cross-review PR45 producer prefix + exact PR28 consumer. Synthetic only."""
import subprocess,unittest
from unittest.mock import patch
from review_find import fixture,corpus,pages,response,use
from jarvis import hermes_document as bridge
from jarvis.core import Refusal
from jarvis.memory import document_page
from candidate import verify_find_receipt
assert subprocess.check_output(['git','hash-object','jarvis/hermes_document.py'],text=True).strip()=='d2adf5da35656716f776f24a6f5f9743e547c561'
print('PRODUCER_PREFIX_PIN_OK',flush=True)
def project(g,doc,**args):
    return bridge.document_result(g,{'path':'receipt.txt','commit':g.commit,**args},lambda *_:doc,lambda:True)
class Review(unittest.TestCase):
    def test_all_utf8_widths_maximal_and_underfilled(self):
        count=0
        for ch in ['A','é','€','😀']:
            w=len(ch.encode())
            for gap in range(w):
                n=16384-gap;raw=b'x'*n+ch.encode()+b'\nneedle exact quote\n'
                g,d,a=fixture(raw,(n-1,n))
                # n bytes is maximal: next scalar will not fit (including gap=0).
                self.assertEqual(d.segments[0].end,n)
                with patch.object(bridge,'pinned_document_from_bytes',wraps=bridge.pinned_document_from_bytes) as normalize:
                    self.assertEqual(project(g,d,index=0),document_page(d,0));normalize.assert_not_called()
                    self.assertEqual(project(g,a,index=0),document_page(d,0));normalize.assert_called_once()
                count+=1
        self.assertEqual(count,10);print('UTF8_WIDTH_GAP_CASES=10 canonical_fast_path_and_underfill',flush=True)
    def test_cross_component_alternate_transport(self):
        raw,expected=corpus();g,d,a=fixture(raw,(12000,24000,32000))
        produced=project(g,a,find='needle')
        self.assertEqual(produced['search']['matches'],expected)
        # Consumer sees separately transported complete coverage, not producer pages.
        for hit in expected:
            out=verify_find_receipt(g,'receipt.txt','needle',hit['excerpt'],pages(a),produced,lambda *_:True)
            self.assertEqual(out['line'],hit['line']);self.assertEqual(out['claim_status'],'UNKNOWN')
            self.assertIs(out['authority_granted'],False)
        self.assertEqual(project(g,a,find_many=['needle','absent'])['searches'],[produced['search'],project(g,d,find='absent')['search']])
    def test_stop_during_normalization(self):
        raw,expected=corpus();g,d,a=fixture(raw,(12000,24000,32000));state=[True]
        real=bridge.pinned_document_from_bytes
        def normalize(*args):
            result=real(*args);state[0]=False;return result
        with patch.object(bridge,'pinned_document_from_bytes',side_effect=normalize) as witness:
            with self.assertRaisesRegex(Refusal,'DOCUMENT_REVOKED'):
                bridge.document_result(g,{'path':'receipt.txt','commit':g.commit,'find':'needle'},lambda *_:a,lambda:state[0])
            witness.assert_called_once()
    def test_zero_page_control(self):
        g,d,a=fixture(b'')
        with patch.object(bridge,'pinned_document_from_bytes',wraps=bridge.pinned_document_from_bytes) as normalize:
            self.assertEqual(project(g,d,index=0),document_page(d,0))
            self.assertEqual(project(g,d,find='needle')['search']['matching_lines'],0)
            normalize.assert_not_called()
if __name__=='__main__':unittest.main(verbosity=2)
