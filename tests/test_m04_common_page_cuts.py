"""Necessary shared UTF-8 page boundaries, not source authentication."""
import copy
import unittest
from jarvis.memory import DOCUMENT_SEGMENT_BYTES as B
from tests.test_m04_find_intervals import fixture
from tests import test_m04_find_intervals as interval_oracle
from jarvis.core import Refusal
from jarvis.hermes_document import _checked_projection

def hit(r,q):
    return next(s["matches"][0] for s in r["searches"] if s["query"]==q)

class CommonPageCutsTests(unittest.TestCase):
    def accept(self,g,a,r,d):
        # Reuse the independent byte and page oracle, not the old test methods.
        interval_oracle.FindIntervalTests().accept(g,a,r,d)
    def reject(self,g,a,r):
        with self.assertRaisesRegex(Refusal,"DOCUMENT_PROJECTION_INVALID"):
            _checked_projection(g,a,r)

    def test_reverse_page_order_in_single_find(self):
        for k in (1,2,3):
            with self.subTest(k=k):
                g,a,r,d=fixture(b"x"*(k*B-4)+b"\nQ\nQ\n"+b"x"*100,find="Q")
                self.accept(g,a,r,d)
                h,j=r["search"]["matches"]
                self.assertEqual((h["start_byte"],j["start_byte"]),(k*B-3,k*B-1))
                self.assertEqual(h["pages"],[k-1])
                self.assertEqual(j["pages"],[k-1])
                h["pages"]=[k]
                self.reject(g,a,r)

    def test_same_visible_excerpt_conflicting_page_membership(self):
        for k in (1,2,3):
            for qs in (["A","AB"],["AB","A"]):
                with self.subTest(k=k,qs=qs):
                    g,a,r,d=fixture(b"x"*(k*B-4)+b"\nAB\n"+b"x"*100,find_many=qs)
                    self.accept(g,a,r,d)
                    h,j=hit(r,"A"),hit(r,"AB")
                    self.assertEqual(h["excerpt"],j["excerpt"])
                    self.assertEqual(h["pages"],[k-1])
                    self.assertEqual(j["pages"],[k-1])
                    h["pages"]=[k]
                    self.reject(g,a,r)

    def test_disjoint_spanning_witnesses_require_one_cut(self):
        for k in (2,3,4):
            for qs in (["A","C"],["C","A"]):
                with self.subTest(k=k,qs=qs):
                    g,a,r,d=fixture(b"x"*(k*B-5)+b"\nAB\nCD\n"+b"x"*100,find_many=qs)
                    self.accept(g,a,r,d)
                    h,j=hit(r,"A"),hit(r,"C")
                    self.assertEqual((h["start_byte"],j["start_byte"]),(k*B-4,k*B-1))
                    self.assertEqual((h["pages"],j["pages"]),([k-1],[k-1,k]))
                    h["pages"]=[k-1,k]
                    self.reject(g,a,r)

    def test_source_tail_forces_boundary(self):
        for k in (1,2,3):
            with self.subTest(k=k):
                raw=b"x"*(k*B-4)+b"\nQ\n"
                raw+=b"x"*((k+1)*B-len(raw))
                g,a,r,d=fixture(raw,find="Q")
                self.accept(g,a,r,d)
                self.assertEqual(r["segment_count"],k+1)
                r["search"]["matches"][0]["pages"]=[k]
                self.reject(g,a,r)

    def test_nominal_utf8_cuts_and_independent_boundaries(self):
        for k in (1,2,3,4):
            for ch in ("x","é","€","😀"):
                for backoff in (1,2,3,4):
                    for qs in ({"find":"Q"},{"find_many":["Q",ch,"AB","absent"]} if ch!="x" else {"find_many":["Q","AB","absent"]}):
                        with self.subTest(k=k,ch=ch,backoff=backoff,qs=qs):
                            data=b"x"*(k*B-backoff)+ch.encode()+b"QAB\nQ\n"+b"x"*(B-4)+ch.encode()+b"QAB\n"
                            self.accept(*fixture(data,**qs))
        self.accept(*fixture(b"",find_many=["Q","AB"]))
        self.accept(*fixture(b"Q\nAB",find_many=["AB","Q"]))
if __name__=="__main__":
    unittest.main()
