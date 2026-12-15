"""Known LF end even if the excerpt prefix is hidden."""
import json
import unittest
from jarvis.core import Refusal
from jarvis.hermes_document import _checked_projection
from tests.test_m04_cross_query import fixture
from tests.test_m04_disjoint_coordinates import by_query, relocate


class KnownLineEndTests(unittest.TestCase):
    def contrast(self,text,mutation):
        for queries in (["ALPHA","BETA"],["BETA","ALPHA"]):
            with self.subTest(order=queries):
                g,a,r,raw=fixture(text,queries)
                self.assertEqual(json.loads(_checked_projection(g,a,r)),r)
                x=by_query(r,"ALPHA")
                self.assertTrue(x["excerpt_truncated"])
                self.assertGreater(x["excerpt_start_column"],1)
                self.assertLess(len(x["excerpt"]),240)
                mutation(r)
                with self.assertRaisesRegex(Refusal,"DOCUMENT_PROJECTION_INVALID"):
                    _checked_projection(g,a,r)

    def test_conflicting_short_tail_extension(self):
        def mutate(r):
            h=by_query(r,"BETA")
            h["excerpt"]+="z"
            h["end_byte"]+=1
        self.contrast("p"*1000+"\n"+"x"*100+"ALPHA"+"y"*90+"BETA"+"z"*10+"\n"+"z"*2000,mutate)

    def test_conflicting_short_tail_shortening(self):
        def mutate(r):
            h=by_query(r,"BETA")
            h["excerpt"]=h["excerpt"][:-1]
            h["end_byte"]-=1
        self.contrast("p"*1000+"\n"+"x"*100+"ALPHA"+"y"*90+"BETA"+"z"*10+"\n"+"z"*2000,mutate)

    def test_disjoint_window_beyond_known_tail(self):
        def mutate(r):
            x,y=(by_query(r,q) for q in ("ALPHA","BETA"))
            first=x["excerpt_start_column"]+len(x["excerpt"])+50
            txt="a"*60+"BETA"+"z"*10
            lo=x["end_byte"]+50
            y.update(column=first+60,excerpt_start_column=first,excerpt=txt,
                     excerpt_truncated=True,start_byte=lo,end_byte=lo+len(txt))
        self.contrast("p"*1000+"\n"+"x"*100+"ALPHA"+"y"*90+"BETA"+"z"*10+"\n"+"z"*2000,mutate)

    def test_adjacent_lf_from_short_tail(self):
        def mutate(r):
            y=by_query(r,"BETA")
            self.assertEqual(y["excerpt_start_column"],1)
            relocate(y,y["start_byte"]+1)
        self.contrast("p"*1000+"\n"+"x"*100+"ALPHA"+"z"*40+"\nBETA"+"z"*1000,mutate)

    def test_nominal_known_and_unknown_ends(self):
        texts=[
            "x"*100+"ALPHA"+"y"*90+"BETA"+"z"*10,
            "x"*100+"ALPHA"+"y"*90+"BETA"+"z"*240,
            "x"*100+"ALPHA"+"z"*175+"\nBETA",
            "x"*100+"ALPHA"+"z"*174+"\nBETA",
            "x"*100+"ALPHA"+"z"*174+"\n"+"é😀"*70+"BETA",
            "x"*100+"ALPHA"+"z"*20+"\n\nBETA",
            "x"*16330+"ALPHA"+"z"*100+"BETA",
            "é"*100+"ALPHA"+"😀"*90+"BETA"+"z"*10,
            "x"*100+"ALPHA"+"z"*20+"\r\nBETA",
            "ALPHA BETA",
        ]
        for text in texts:
            for queries in (["ALPHA","BETA"],["BETA","ALPHA"],["ALPHA","ALP","BETA","absent"]):
                with self.subTest(length=len(text),order=queries):
                    g,a,r,raw=fixture(text,queries)
                    self.assertEqual(json.loads(_checked_projection(g,a,r)),r)
                    for s in r["searches"]:
                        for h in s["matches"]:
                            self.assertEqual(raw[h["start_byte"]:h["end_byte"]],h["excerpt"].encode())


if __name__=="__main__":
    unittest.main()
