"""Cross-query complete visible LF lines and visible literal claims."""
import copy
import json
import unittest
from jarvis.core import Refusal
from jarvis.hermes_document import _checked_projection
from tests.test_m04_cross_query import fixture
from tests.test_m04_disjoint_coordinates import by_query, relocate


def search(row, query):
    return next(s for s in row["searches"] if s["query"] == query)


class VisibleWitnessTests(unittest.TestCase):
    def contrast(self, text, mutation):
        for queries in (["ALPHA", "BETA"], ["BETA", "ALPHA"]):
            with self.subTest(order=queries):
                g,a,r,raw=fixture(text,queries)
                self.assertEqual(json.loads(_checked_projection(g,a,r)),r)
                for s in r["searches"]:
                    for h in s["matches"]:
                        self.assertEqual(raw[h["start_byte"]:h["end_byte"]],h["excerpt"].encode())
                mutation(r)
                with self.assertRaisesRegex(Refusal,"DOCUMENT_PROJECTION_INVALID"):
                    _checked_projection(g,a,r)

    def test_complete_line_extent(self):
        def mutate(r):
            h=by_query(r,"BETA")
            self.assertFalse(h["excerpt_truncated"])
            h["excerpt"]+="x"
            h["end_byte"]+=1
        self.contrast("p"*1000+"\nALPHA BETA\n"+"z"*2000,mutate)

    def test_complete_line_bounds_disjoint_hit(self):
        def mutate(r):
            x,y=(by_query(r,q) for q in ("ALPHA","BETA"))
            self.assertFalse(x["excerpt_truncated"])
            start=x["start_byte"]+339
            txt="x"*60+"BETA"+"z"*176
            y.update(column=400,excerpt_start_column=340,excerpt=txt,
                     excerpt_truncated=True,start_byte=start,end_byte=start+len(txt))
        self.contrast("p"*1000+"\nALPHA BETA\n"+"z"*2000,mutate)

    def test_conflicting_complete_truncation(self):
        def mutate(r):
            h=by_query(r,"BETA")
            self.assertEqual(len(h["excerpt"]),240)
            self.assertFalse(h["excerpt_truncated"])
            h["excerpt_truncated"]=True
        self.contrast("p"*1000+"\n"+"ALPHA BETA"+"x"*230+"\n"+"z"*1000,mutate)

    def test_complete_line_proves_earlier_occurrence(self):
        def mutate(r):
            x,y=(by_query(r,q) for q in ("ALPHA","BETA"))
            full=x["excerpt"]
            self.assertFalse(x["excerpt_truncated"])
            col=full.rfind("BETA")+1
            first=col-60
            self.assertGreater(first,full.find("BETA")+1)
            txt=full[first-1:]
            lo=x["start_byte"]+len(full[:first-1].encode())
            y.update(column=col,excerpt_start_column=first,excerpt=txt,
                     excerpt_truncated=True,start_byte=lo,end_byte=lo+len(txt.encode()))
        self.contrast("p"*1000+"\nALPHA BETA"+"x"*95+"BETA"+"z"*20+"\n"+"z"*1000,mutate)

    def test_adjacent_cross_query_lf_anchor(self):
        def mutate(r):
            x,y=(by_query(r,q) for q in ("ALPHA","BETA"))
            self.assertFalse(x["excerpt_truncated"])
            self.assertEqual(y["line"],x["line"]+1)
            self.assertEqual(y["excerpt_start_column"],1)
            relocate(y,y["start_byte"]+1)
        self.contrast("p"*1000+"\nALPHA\nBETA"+"z"*1000,mutate)

    def test_visible_literal_claimed_absent(self):
        def mutate(r):
            search(r,"BETA").update(matching_lines=0,shown=0,omitted=0,matches=[])
        self.contrast("p"*1000+"\nALPHA BETA\n"+"z"*1000,mutate)

    def test_later_visible_literal_claimed_omitted(self):
        def mutate(r):
            s=search(r,"BETA")
            self.assertEqual(s["matching_lines"],4)
            h=copy.deepcopy(s["matches"][0])
            self.assertEqual(h["line"],3)
            h["line"]-=1
            relocate(h,h["start_byte"]-5)
            s["matches"]=[h]+s["matches"][:2]
        self.contrast("p"*1000+"\nBETA\nBETA\nBETA\np\nALPHA BETA\n"+"z"*1000,mutate)

    def test_visible_omissions_exceed_claim(self):
        def mutate(r):
            s=search(r,"BETA")
            self.assertEqual(s["matching_lines"],6)
            s.update(matching_lines=4,omitted=1)
        self.contrast("ALPHA BETA\n"*3+"BETA\n"*3,mutate)

    def test_nominal_visible_witness(self):
        texts=[
            "", "ALPHA BETA", "BETA ALPHA", "ALPHA BETA"+"x"*230,
            "ALPHA BETA"+"x"*231,"ALPHA BETA"+"x"*95+"BETA"+"z"*20,
            "ALPHA\nBETA", "ALPHA\r\n"+"é😀"*70+"BETA",
            "ALPHA BETA\n"*3+"BETA\n"*3,
            "p"*1000+"\nBETA\nBETA\nBETA\np\nALPHA BETA\n",
            "ALPHA"+"x"*500+"BETA", "x"*16380+"ALPHA BETA\n",
            "ALPHA"+"x"*500+"BETA\nALPHA BETA\n",
        ]
        for text in texts:
            for queries in (["ALPHA","BETA"],["BETA","ALPHA"],["ALPHA","ALP","BETA","absent"]):
                with self.subTest(length=len(text),order=queries):
                    g,a,r,raw=fixture(text,queries)
                    self.assertEqual(json.loads(_checked_projection(g,a,r)),r)
                    for s in r["searches"]:
                        for h in s["matches"]:
                            self.assertEqual(raw[h["start_byte"]:h["end_byte"]],h["excerpt"].encode())


if __name__ == "__main__":
    unittest.main()
