"""Only contiguous validated visible FIND witnesses; no authentication of gaps."""
import itertools
import json
import unittest
from jarvis.core import Refusal
from jarvis.hermes_document import _checked_projection
from jarvis.memory import pinned_document_from_bytes
from tests.test_m04_cross_query import fixture
from tests.test_m04_visible_witness import search
from tests.test_m04_disjoint_coordinates import by_query

Q = "Té😀RGT"

def shift_to_last(grant, row, raw, query):
    h = by_query(row, query)
    lines = raw.decode("utf-8").split("\n")
    line = lines[h["line"]-1]
    pos = line.rfind(query)
    first, end = max(0,pos-60), min(len(line),max(0,pos-60)+240)
    assert pos+1>h["column"] and line.find(query,first,end)==pos
    offset = sum(len(s.encode("utf-8"))+1 for s in lines[:h["line"]-1])
    lo = offset+len(line[:first].encode("utf-8"))
    hi = offset+len(line[:end].encode("utf-8"))
    doc = pinned_document_from_bytes(grant,"f.md",dict(grant.sources)["f.md"],raw)
    h.update(column=pos+1,excerpt_start_column=first+1,excerpt=line[first:end],
             excerpt_truncated=first>0 or end<len(line),start_byte=lo,end_byte=hi,
             pages=[i for i,s in enumerate(doc.segments) if s.start<hi and s.end>lo])
    assert raw[lo:hi]==h["excerpt"].encode("utf-8")

def seam_text(ch, overlap, prefix=""):
    line=list(ch*850)
    line[0:5]="ALPHA"
    line[300-overlap:304-overlap]="BETA"
    line[237:237+len(Q)]=Q
    line[650:650+len(Q)]=Q
    return prefix+"".join(line)

class PartialVisibleWitnessTests(unittest.TestCase):
    def accept(self,g,a,r):
        self.assertEqual(json.loads(_checked_projection(g,a,r)),r)

    def refuse(self,g,a,r):
        with self.assertRaisesRegex(Refusal,"DOCUMENT_PROJECTION_INVALID"):
            _checked_projection(g,a,r)

    def test_partial_witness_proves_first_occurrence(self):
        for ch in ("x","é","😀"):
            for qs in itertools.permutations(["ALPHA",Q]):
                with self.subTest(ch=ch,order=qs):
                    text="p"*1000+"\n"+ch*120+"ALPHA"+ch*20+Q+ch*300+Q+ch*220
                    g,a,r,raw=fixture(text,list(qs))
                    self.accept(g,a,r)
                    w=by_query(r,"ALPHA")
                    self.assertTrue(w["excerpt_truncated"])
                    self.assertIn(Q,w["excerpt"])
                    self.assertLess(w["excerpt_start_column"]+w["excerpt"].find(Q),
                                    raw.decode().split("\n")[1].rfind(Q)+1)
                    shift_to_last(g,r,raw,Q)
                    self.refuse(g,a,r)

    def test_touching_or_overlapping_witnesses_prove_first_occurrence(self):
        for ch in ("x","é","😀"):
            for overlap in (0,2):
                for qs in itertools.permutations(["ALPHA","BETA",Q]):
                    with self.subTest(ch=ch,overlap=overlap,order=qs):
                        g,a,r,raw=fixture(seam_text(ch,overlap,"p"*16300+"\n"),list(qs))
                        self.accept(g,a,r)
                        self.assertNotIn(Q,by_query(r,"ALPHA")["excerpt"])
                        self.assertNotIn(Q,by_query(r,"BETA")["excerpt"])
                        shift_to_last(g,r,raw,Q)
                        self.refuse(g,a,r)

    def test_contiguous_witnesses_refuse_false_absence(self):
        for overlap in (0,2):
            for qs in itertools.permutations(["ALPHA","BETA",Q]):
                with self.subTest(overlap=overlap,order=qs):
                    g,a,r,raw=fixture(seam_text("é",overlap),list(qs))
                    self.accept(g,a,r)
                    self.assertNotIn(Q,by_query(r,"ALPHA")["excerpt"])
                    self.assertNotIn(Q,by_query(r,"BETA")["excerpt"])
                    search(r,Q).update(matching_lines=0,shown=0,omitted=0,matches=[])
                    self.refuse(g,a,r)

    def test_unknown_gap_and_unknown_prefix_stay_unknown(self):
        for qs in itertools.permutations(["ALPHA","BETA",Q]):
            g,a,r,raw=fixture(seam_text("😀",-1),list(qs))
            self.accept(g,a,r)
            self.assertNotIn(Q,by_query(r,"ALPHA")["excerpt"])
            self.assertNotIn(Q,by_query(r,"BETA")["excerpt"])
            shift_to_last(g,r,raw,Q)
            self.accept(g,a,r)
            search(r,Q).update(matching_lines=0,shown=0,omitted=0,matches=[])
            self.accept(g,a,r)
        for qs in itertools.permutations(["ALPHA",Q]):
            g,a,r,raw=fixture(Q+"x"*350+"ALPHA"+"x"*350+Q+"x"*200,list(qs))
            self.accept(g,a,r)
            self.assertNotIn(Q,by_query(r,"ALPHA")["excerpt"])
            shift_to_last(g,r,raw,Q)
            self.accept(g,a,r)

if __name__=="__main__":
    unittest.main()
