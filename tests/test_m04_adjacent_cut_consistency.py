"""Necessary common adjacent cut geometry for M04 search projections."""
import copy
import unittest
from jarvis.core import Refusal
from jarvis.hermes_document import _checked_projection
from jarvis.memory import DOCUMENT_SEGMENT_BYTES as B, MAX_BYTES
from tests import test_m04_find_intervals as interval_oracle
from tests.test_m04_find_intervals import fixture


def hit(row, query):
    return next(s["matches"][0] for s in row["searches"] if s["query"] == query)


class AdjacentCutTests(unittest.TestCase):
    def contrast(self, raw, k, backoff, direction, query):
        g,a,r,d=fixture(raw,**query)
        interval_oracle.FindIntervalTests().accept(g,a,r,d)
        if "find" in query:
            first,second=r["search"]["matches"]
        else:
            first,second=hit(r,"A"),hit(r,"Q")
        cut=k*B-backoff
        self.assertEqual(d.segments[k-1].end,cut)
        self.assertEqual(first["pages"],[k-1,k])
        # Only one observed character boundary can be the first cut.
        boundaries=[first["start_byte"]+len(first["excerpt"][:i].encode())
                    for i in range(1,len(first["excerpt"]))]
        self.assertEqual([p for p in boundaries if k*(B-3)<=p<=k*B],[cut])
        if direction=="long":
            self.assertEqual(second["pages"],[k+1])
            self.assertGreater(second["end_byte"],cut+B)
            claimed=[k]
        else:
            self.assertEqual(second["pages"],[k])
            self.assertLess(second["start_byte"],cut+B-3)
            claimed=[k+1]
        bad=copy.deepcopy(r)
        target=bad["search"]["matches"][1] if "find" in query else hit(bad,"Q")
        target["pages"]=claimed
        with self.assertRaisesRegex(Refusal,"DOCUMENT_PROJECTION_INVALID"):
            _checked_projection(g,a,bad)

    def test_adjacent_cut_cannot_exceed_maximum(self):
        for k in (1,2,4):
            for backoff,ch in ((2,"€"),(3,"😀")):
                for query in ({"find_many":["A","Q"]},{"find_many":["Q","A"]},{"find":"Q"}):
                    with self.subTest(k=k,backoff=backoff,query=query):
                        first=b"Q" if "find" in query else b"A"
                        prefix=b"x"*(k*B-backoff-2)+b"\n"+first+ch.encode()+b"Z\n"
                        target=(k+1)*B-backoff+1
                        raw=prefix+b"x"*(target-len(prefix)-1)+b"\nQ\n"+b"x"*100
                        self.contrast(raw,k,backoff,"long",query)

    def test_adjacent_nonfinal_cut_cannot_be_too_short(self):
        for k in (1,2,4):
            for query in ({"find_many":["A","Q"]},{"find_many":["Q","A"]},{"find":"Q"}):
                with self.subTest(k=k,query=query):
                    first=b"Q" if "find" in query else b"A"
                    prefix=b"x"*(k*B-2)+b"\n"+first+b"Z\n"
                    target=(k+1)*B-4
                    raw=prefix+b"x"*(target-len(prefix)-1)+b"\nQ\n"+b"x"*100
                    self.contrast(raw,k,0,"short",query)

    def test_empty_and_maximum_size_nominal(self):
        for raw in (b"",b"x"*(MAX_BYTES-5)+"\nQé\n".encode()):
            for query in ({"find":"Q"},{"find_many":["Q","absent"]}):
                with self.subTest(size=len(raw),query=query):
                    interval_oracle.FindIntervalTests().accept(*fixture(raw,**query))
