#!/usr/bin/env python3
"""M06 DEV: canonicalize independently verified bytes before native find comparison.

Run python -I -B probe.py original.py|candidate.py in a private scratch.
Inputs are exact M06 modules and selected core/memory bodies. No native loader,
transport, real grant, model or effects. Quote guard and GitMemory type are doubles.
"""
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any
import hashlib, json, os, re, sys, types, unittest

ROOT=Path(__file__).resolve().parent
PINS={"original.py":"903c058d9e318985a559b3bbb3883a0b9fae7250",
      "receipt.py":"457b1c8c70240cc6608a1c1221e63dd31f8b8165",
      "transfer.py":"e494599e204e6dbd5f1a30ae8210a467f2412a6a"}
EXCERPTS={"core_excerpt.py":(419,0xb4a88d7c),"memory_excerpt.py":(8679,0x4f411e7c)}
def blob(b): return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def fnv(b):
    n=2166136261
    for c in b: n=((n^c)*16777619)&0xffffffff
    return n

def mod(name):
    m=types.ModuleType(name);sys.modules[name]=m;return m

def run_module(name,file):
    m=mod(name);m.__dict__.update(dataclass=dataclass,hashlib=hashlib,json=json,re=re,Any=Any)
    exec(compile((ROOT/file).read_bytes(),file,"exec"),m.__dict__)
    return m

assert sys.flags.isolated and __debug__
assert len(sys.argv)==2 and sys.argv[1] in ("original.py","candidate.py")
for name,pin in PINS.items():
    b=(ROOT/name).read_bytes();assert blob(b)==pin,(name,blob(b))
for name,pin in EXCERPTS.items():
    b=(ROOT/name).read_bytes();assert (len(b),fnv(b))==pin,(name,len(b),fnv(b))
print("PINS_OK",len(PINS),"full blobs",len(EXCERPTS),"excerpts",flush=True)
print("PID",os.getpid(),"PYTHON",sys.version.split()[0],"SUBJECT",sys.argv[1],blob((ROOT/sys.argv[1]).read_bytes()),flush=True)
mod("jarvis");mod("tools")
core=run_module("jarvis.core","core_excerpt.py")
memory=mod("jarvis.memory")
memory.__dict__.update(dataclass=dataclass,hashlib=hashlib,re=re,**{n:getattr(core,n) for n in ("SAFE_NAME","MAX_BYTES","Refusal","digest")})
exec(compile((ROOT/"memory_excerpt.py").read_bytes(),"memory_excerpt.py","exec"),memory.__dict__)
memory.GitMemory=type("GitMemory",(),{})
quote_module=mod("tools.recovered_skill_guards")
@dataclass(frozen=True)
class SourceEvidence:
    url:str
    text_sha256:str
    text_bytes:bytes

def quote_double(source_id,quote,sources,ledger):
    src=sources[source_id]
    assert src.url==ledger[source_id] and core.digest(src.text_bytes)==src.text_sha256
    assert quote in src.text_bytes.decode("utf-8")
    return {"scope":"BOUND_TEXT_ONLY","quote":quote,"source_id":source_id,"url":src.url,"text_sha256":src.text_sha256}
quote_module.SourceEvidence=SourceEvidence;quote_module.verify_bound_quote=quote_double
run_module("tools.m06_l10_receipt_dev","receipt.py")
run_module("tools.m06_l10_transferred_receipt_dev","transfer.py")
verify=run_module("subject",sys.argv[1]).verify_find_receipt
P="receipts/decision.md";Q="archive transfer accepted"

def fixture(raw,cuts):
    g=memory.DocumentGrant("fixture","a"*40,((P,blob(raw)),))
    doc=memory.pinned_document_from_bytes(g,P,blob(raw),raw)
    points=[0]+cuts+[len(raw)]
    alt=replace(doc,segments=tuple(memory.TextSegment(a,b,raw[a:b].decode()) for a,b in zip(points,points[1:])))
    return g,doc,alt

def pages(doc): return [memory.document_page(doc,i) for i in range(max(1,len(doc.segments)))]
def response(doc):
    return {"commit":doc.commit,"path":P,"source_blob":doc.blob,
            "source_sha256":doc.sha256,"source_bytes":doc.size,
            "segment_count":len(doc.segments),"controller_coverage":"COMPLETE_VERIFIED",
            "model_coverage":"EXCERPTS_ONLY","search_semantics":"CASE_SENSITIVE_LITERAL_FIRST_MATCH_PER_LINE",
            "search":memory.document_matches(doc,Q,3)}
def check(g,doc,wire,guard=None):
    return verify(g,P,Q,Q,pages(doc),wire,guard if guard is not None else lambda gg,pp:gg==g and pp==P)
def normal():
    raw=b"x\n"*100+b"DECISION: not archive transfer accepted\n"
    raw+=b"z\n"*((16440-len(raw))//2)
    assert 16384<len(raw)<16484
    return fixture(raw,[100])

class Cases(unittest.TestCase):
    def valid(self,answer):
        self.assertEqual(answer["context"],"DECISION: not "+Q)
        self.assertEqual(answer["claim_status"],"UNKNOWN")
        self.assertIs(answer["authority_granted"],False)
        self.assertIs(answer["quote_visible_in_verified_excerpt"],True)
    def test_01_native(self):
        g,n,a=normal();self.valid(check(g,n,response(n)))
    def test_02_same_count_alternate_transport_native_projection(self):
        g,n,a=normal();self.assertEqual(len(n.segments),len(a.segments))
        self.assertEqual(memory.verify_document_pages(g,P,pages(a)),a)
        self.assertEqual(response(n)["search"]["matches"][0]["pages"],[0])
        self.assertEqual(response(a)["search"]["matches"][0]["pages"],[1])
        self.valid(check(g,a,response(n)))
    def test_03_matching_alternate_page_claim_rejected(self):
        g,n,a=normal()
        with self.assertRaisesRegex(core.Refusal,"FIND_RESULT_MISMATCH"):
            check(g,a,response(a))
    def test_04_different_count_native_projection(self):
        raw=b"x\n"*60+b"DECISION: not archive transfer accepted\n"
        g,n,a=fixture(raw,[100]);self.assertEqual((len(n.segments),len(a.segments)),(1,2))
        self.valid(check(g,a,response(n)))
    def test_05_different_count_alternate_claim_rejected(self):
        raw=b"x\n"*60+b"DECISION: not archive transfer accepted\n"
        g,n,a=fixture(raw,[100])
        with self.assertRaisesRegex(core.Refusal,"FIND_RESULT_MISMATCH"):
            check(g,a,response(a))
    def test_06_utf8_native_boundary(self):
        raw=b"x\n"*8191+b"\n"+"é\nDECISION: not archive transfer accepted\n".encode()
        g,n,a=fixture(raw,[16380]);self.assertEqual(n.segments[0].end,16383)
        self.valid(check(g,a,response(n)))
    def test_07_tampered_bytes_rejected(self):
        g,n,a=normal();p=pages(a);p[0]["text"]="!"+p[0]["text"][1:]
        p[0]["segment_sha256"]=core.digest(p[0]["text"].encode())
        with self.assertRaisesRegex(core.Refusal,"DOCUMENT_COVERAGE_IDENTITY"):
            verify(g,P,Q,Q,p,response(n),lambda gg,pp:True)
    def test_08_late_revocation(self):
        g,n,a=normal();calls=0
        def guard(gg,pp):
            nonlocal calls;calls+=1
            return calls<6 and gg==g and pp==P
        with self.assertRaisesRegex(core.Refusal,"TRANSFER_AUTHORITY_NOT_CURRENT"):
            check(g,n,response(n),guard)
        self.assertEqual(calls,6)
    def test_09_empty_quote_not_visible(self):
        raw=b"";g=memory.DocumentGrant("fixture","a"*40,((P,blob(raw)),))
        n=memory.pinned_document_from_bytes(g,P,blob(raw),raw)
        with self.assertRaisesRegex(core.Refusal,"QUOTE_NOT_IN_RETURNED_EXCERPTS"):
            check(g,n,response(n))

unittest.main(argv=[sys.argv[0]],verbosity=2)
