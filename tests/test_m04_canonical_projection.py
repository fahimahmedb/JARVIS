"""M04: authenticated bytes must have canonical page/search coordinates."""
import dataclasses
import hashlib
import unittest
from jarvis.core import Refusal
from jarvis.memory import (DocumentGrant, TextSegment, pinned_document_from_bytes,
                           document_page, verify_document_pages)
from jarvis.hermes_document import document_result, _checked_projection


class CanonicalProjectionTests(unittest.TestCase):
    def fixture(self, raw, cuts):
        blob=hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()
        path="doc.md"
        grant=DocumentGrant("synthetic-p","1"*40,((path,blob),))
        canonical=pinned_document_from_bytes(grant,path,blob,raw)
        offsets=[0,*cuts,len(raw)]
        supplied=dataclasses.replace(canonical,segments=tuple(
            TextSegment(a,b,raw[a:b].decode("utf-8")) for a,b in zip(offsets,offsets[1:])))
        pages=[document_page(supplied,i) for i in range(len(supplied.segments))]
        # The independent coverage contract establishes the bytes, not canonical cuts.
        self.assertEqual(verify_document_pages(grant,path,pages),supplied)
        args={"path":path,"commit":grant.commit}
        return grant,args,canonical,supplied

    def compare(self,raw,cuts):
        grant,args,canonical,supplied=self.fixture(raw,cuts)
        for query in ({"find":"NEEDLE"},{"find_many":["NEEDLE","absent"]},
                      *({"index":i} for i in range(len(canonical.segments)))):
            request={**args,**query}
            expected=document_result(grant,request,lambda *_:canonical,lambda:True)
            actual=document_result(grant,request,lambda *_:supplied,lambda:True)
            self.assertEqual(actual,expected)
            self.assertEqual(_checked_projection(grant,request,actual),
                             _checked_projection(grant,request,expected))
        if len(supplied.segments)>len(canonical.segments):
            with self.assertRaises(Refusal):
                document_result(grant,{**args,"index":len(canonical.segments)},
                                lambda *_:supplied,lambda:True)

    def test_short_authenticated_alternate_cuts(self):
        self.compare(b"prefix\nNEEDLE\nsuffix",[7,10])

    def test_utf8_near_page_boundary_and_underfilled_cut(self):
        raw=b"x"*16381+"€".encode()+b"\nNEEDLE\n"
        self.compare(raw,[16380,16384])

    def test_canonical_multibyte_cut_unchanged(self):
        raw=b"x"*16383+"€".encode()+b"\nNEEDLE\n"
        self.compare(raw,[16383])

    def test_corrupt_content_is_not_normalized_into_success(self):
        grant,args,_,supplied=self.fixture(b"prefix\nNEEDLE\nsuffix",[7,10])
        changed=dataclasses.replace(supplied,segments=(
            TextSegment(0,7,"PREFIX\n"),*supplied.segments[1:]))
        with self.assertRaisesRegex(Refusal,"DOCUMENT_COVERAGE_IDENTITY"):
            document_result(grant,{**args,"find":"NEEDLE"},lambda *_:changed,lambda:True)
